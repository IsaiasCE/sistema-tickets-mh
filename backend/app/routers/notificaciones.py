"""Avisos privados del usuario autenticado."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import requerir_password_actualizado, validar_origen
from app.database.connection import get_db
from app.routers.tickets import construir_filtro_acceso

router = APIRouter(prefix="/api/notificaciones", tags=["Notificaciones"])


class PreferenciasCorreo(BaseModel):
    email_alertas_tickets: bool


@router.get("/preferencias")
def obtener_preferencias(
    usuario: dict = Depends(requerir_password_actualizado),
    db: Session = Depends(get_db),
):
    activo = db.scalar(text("SELECT email_alertas_tickets FROM usuarios WHERE id = :id"), {"id": usuario["id"]})
    return {"email_alertas_tickets": activo}


@router.patch("/preferencias", dependencies=[Depends(validar_origen)])
def guardar_preferencias(
    datos: PreferenciasCorreo,
    usuario: dict = Depends(requerir_password_actualizado),
    db: Session = Depends(get_db),
):
    db.execute(text("""
        UPDATE usuarios SET email_alertas_tickets = :activo WHERE id = :id
    """), {"activo": datos.email_alertas_tickets, "id": usuario["id"]})
    db.commit()
    return {"email_alertas_tickets": datos.email_alertas_tickets}


def filtro_visible(usuario: dict) -> str:
    acceso = construir_filtro_acceso(usuario)
    # Un solicitante con otro rol solo puede ver notas internas si conserva
    # privilegio ADMIN o es el técnico actualmente asignado.
    internos = "TRUE" if "ADMIN" in usuario["roles"] else (
        "t.asignado_a_id = :usuario_id" if "TECNICO" in usuario["roles"] else "FALSE"
    )
    return f"(({acceso} AND (n.tipo <> 'NOTA_INTERNA' OR ({internos}))) OR n.tipo = 'REASIGNACION_APROBADA')"


@router.get("")
def listar_notificaciones(
    limite: int = Query(default=30, ge=1, le=100),
    usuario: dict = Depends(requerir_password_actualizado),
    db: Session = Depends(get_db),
):
    filtro = filtro_visible(usuario)
    acceso = construir_filtro_acceso(usuario)
    parametros = {"usuario_id": usuario["id"]}
    # El contador y la página comparten una sola consulta por cada sondeo.
    resultado = db.execute(text(f"""
        SELECT contador.no_leidas, v.id, v.ticket_id, v.tipo, v.titulo,
               v.creado_en, v.leido_en, v.numero_ticket, v.accesible
        FROM (
            SELECT COUNT(*) AS no_leidas FROM notificaciones n
            JOIN tickets t ON t.id = n.ticket_id
            WHERE n.destinatario_id = :usuario_id AND n.leido_en IS NULL AND {filtro}
        ) contador LEFT JOIN LATERAL (
            SELECT n.id, n.ticket_id, n.tipo, n.titulo, n.creado_en, n.leido_en,
                   t.numero AS numero_ticket, ({acceso}) AS accesible
            FROM notificaciones n JOIN tickets t ON t.id = n.ticket_id
            WHERE n.destinatario_id = :usuario_id AND {filtro}
            ORDER BY n.creado_en DESC, n.id DESC LIMIT :limite
        ) v ON TRUE
    """), {**parametros, "limite": limite}).mappings().all()
    no_leidas = resultado[0]["no_leidas"] if resultado else 0
    filas = [{clave: valor for clave, valor in fila.items() if clave != "no_leidas"}
             for fila in resultado if fila["id"] is not None]
    return {"no_leidas": no_leidas, "notificaciones": filas}


@router.patch("/{notificacion_id}/leer", dependencies=[Depends(validar_origen)])
def marcar_leida(
    notificacion_id: int,
    usuario: dict = Depends(requerir_password_actualizado),
    db: Session = Depends(get_db),
):
    filtro = filtro_visible(usuario)
    fila = db.execute(text(f"""
        UPDATE notificaciones n SET leido_en = COALESCE(n.leido_en, NOW())
        WHERE n.id = :id AND n.destinatario_id = :usuario_id
          AND EXISTS (SELECT 1 FROM tickets t WHERE t.id = n.ticket_id AND {filtro})
        RETURNING n.id
    """), {"id": notificacion_id, "usuario_id": usuario["id"]}).first()
    if fila is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Notificación no encontrada")
    db.commit()
    return {"id": notificacion_id, "leida": True}


@router.patch("/leer-todas", dependencies=[Depends(validar_origen)])
def marcar_todas_leidas(
    usuario: dict = Depends(requerir_password_actualizado),
    db: Session = Depends(get_db),
):
    filtro = filtro_visible(usuario)
    resultado = db.execute(text(f"""
        UPDATE notificaciones n SET leido_en = NOW()
        WHERE n.destinatario_id = :usuario_id AND n.leido_en IS NULL
          AND EXISTS (SELECT 1 FROM tickets t WHERE t.id = n.ticket_id AND {filtro})
    """), {"usuario_id": usuario["id"]})
    db.commit()
    return {"marcadas": resultado.rowcount}
