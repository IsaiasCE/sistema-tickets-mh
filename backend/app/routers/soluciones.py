
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import (
    requerir_password_actualizado,
    validar_origen
)
from app.database.connection import get_db
from app.routers.mensajes import verificar_acceso_ticket


router = APIRouter(
    prefix="/api/tickets",
    tags=["Soluciones de tickets"]
)


# ==========================================
# ESQUEMAS
# ==========================================

class SolucionCrear(BaseModel):
    descripcion: str = Field(
        min_length=10,
        max_length=4000
    )

    @field_validator("descripcion")
    @classmethod
    def limpiar_descripcion(cls, valor):
        valor = valor.strip()

        if len(valor) < 10:
            raise ValueError(
                "La solucion debe tener al menos 10 caracteres"
            )

        return valor


class SolucionDecision(BaseModel):
    decision: Literal["ACEPTADA", "RECHAZADA"]

    comentario: str | None = Field(
        default=None,
        max_length=2000
    )

    @field_validator("comentario")
    @classmethod
    def limpiar_comentario(cls, valor):
        return valor.strip() or None if valor is not None else None


# ==========================================
# REGISTRAR HISTORIAL
# ==========================================

def registrar_historial(
    db,
    ticket_id,
    actor_id,
    accion,
    campo,
    anterior,
    nuevo,
    detalle
):
    db.execute(
        text("""
            INSERT INTO historial_ticket (
                ticket_id, actor_id, accion,
                campo_modificado,
                valor_anterior, valor_nuevo, detalle
            )
            VALUES (
                :ticket, :actor, :accion,
                :campo, :anterior, :nuevo, :detalle
            )
        """),
        {
            "ticket": ticket_id,
            "actor": actor_id,
            "accion": accion,
            "campo": campo,
            "anterior": anterior,
            "nuevo": nuevo,
            "detalle": detalle
        }
    )


# ==========================================
# 1. PROPONER SOLUCION
# ==========================================

@router.post(
    "/{ticket_id}/soluciones",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
def proponer_solucion(
    ticket_id: int,
    datos: SolucionCrear,
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    # Solo un usuario con rol TECNICO.
    if "TECNICO" not in usuario["roles"]:
        raise HTTPException(
            status_code=403,
            detail="Se requiere el rol TECNICO"
        )

    # Bloquear el ticket para impedir operaciones
    # simultaneas sobre su estado.
    ticket = db.execute(
        text("""
            SELECT id, estado
            FROM tickets
            WHERE id = :id
              AND asignado_a_id = :tecnico
            FOR UPDATE
        """),
        {
            "id": ticket_id,
            "tecnico": usuario["id"]
        }
    ).mappings().first()

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado o no asignado"
        )

    if ticket["estado"] not in (
        "ASIGNADO", "EN_PROGRESO", "EN_ESPERA_USUARIO", "REABIERTO"
    ):
        raise HTTPException(
            status_code=409,
            detail="El ticket no admite propuestas en su estado actual"
        )

    # Verificar que no haya una solucion pendiente.
    pendiente = db.scalar(
        text("""
            SELECT id
            FROM soluciones_ticket
            WHERE ticket_id = :ticket
              AND estado = 'PENDIENTE'
        """),
        {"ticket": ticket_id}
    )

    if pendiente is not None:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una solucion pendiente"
        )

    # Insertar propuesta.
    resultado = db.execute(
        text("""
            INSERT INTO soluciones_ticket (
                ticket_id,
                propuesto_por_id,
                descripcion
            )
            VALUES (
                :ticket,
                :tecnico,
                :descripcion
            )
            RETURNING id
        """),
        {
            "ticket": ticket_id,
            "tecnico": usuario["id"],
            "descripcion": datos.descripcion
        }
    )

    solucion_id = resultado.scalar_one()

    # Cambiar el estado del ticket.
    db.execute(
        text("""
            UPDATE tickets
            SET estado = 'SOLUCION_PROPUESTA'
            WHERE id = :ticket
        """),
        {"ticket": ticket_id}
    )

    registrar_historial(
        db, ticket_id, usuario["id"],
        "SOLUCION_PROPUESTA",
        "solucion_id", None, str(solucion_id),
        "El tecnico propuso una solucion"
    )

    registrar_historial(
        db, ticket_id, usuario["id"],
        "CAMBIO_ESTADO",
        "estado", ticket["estado"],
        "SOLUCION_PROPUESTA",
        "Pendiente de confirmacion del solicitante"
    )

    db.commit()

    return {
        "mensaje": "Solucion propuesta correctamente",
        "solucion_id": solucion_id,
        "estado_ticket": "SOLUCION_PROPUESTA"
    }


# ==========================================
# 2. CONSULTAR SOLUCIONES
# ==========================================

@router.get("/{ticket_id}/soluciones")
def listar_soluciones(
    ticket_id: int,
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    # Reutilizar la autorizacion del ticket.
    verificar_acceso_ticket(
        db, ticket_id, usuario
    )

    filas = db.execute(
        text("""
            SELECT
                s.id,
                s.descripcion,
                s.estado,
                s.propuesto_por_id,
                u.nombre_completo AS tecnico,
                s.respondido_por_id,
                s.comentario_respuesta,
                s.propuesto_en,
                s.respondido_en
            FROM soluciones_ticket s
            JOIN usuarios u
                ON u.id = s.propuesto_por_id
            WHERE s.ticket_id = :ticket
            ORDER BY s.propuesto_en DESC, s.id DESC
        """),
        {"ticket": ticket_id}
    ).mappings().all()

    return {
        "total": len(filas),
        "soluciones": [dict(fila) for fila in filas]
    }


# ==========================================
# 3. ACEPTAR O RECHAZAR
# ==========================================

@router.post(
    "/{ticket_id}/soluciones/{solucion_id}/decision",
    dependencies=[Depends(validar_origen)]
)
def decidir_solucion(
    ticket_id: int,
    solucion_id: int,
    datos: SolucionDecision,
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    # Solo el solicitante puede decidir.
    # El bloqueo serializa decisiones simultaneas.
    ticket = db.execute(
        text("""
            SELECT id, estado
            FROM tickets
            WHERE id = :ticket
              AND creado_por_id = :solicitante
            FOR UPDATE
        """),
        {
            "ticket": ticket_id,
            "solicitante": usuario["id"]
        }
    ).mappings().first()

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado"
        )

    if ticket["estado"] != "SOLUCION_PROPUESTA":
        raise HTTPException(
            status_code=409,
            detail="El ticket no espera confirmacion"
        )

    solucion = db.execute(
        text("""
            SELECT id, estado
            FROM soluciones_ticket
            WHERE id = :solucion
              AND ticket_id = :ticket
        """),
        {
            "solucion": solucion_id,
            "ticket": ticket_id
        }
    ).mappings().first()

    if solucion is None:
        raise HTTPException(
            status_code=404,
            detail="Solucion no encontrada"
        )

    if solucion["estado"] != "PENDIENTE":
        raise HTTPException(
            status_code=409,
            detail="Esta solucion ya fue respondida"
        )

    # El rechazo requiere una explicacion.
    if datos.decision == "RECHAZADA" and not datos.comentario:
        raise HTTPException(
            status_code=422,
            detail="Debes explicar por que rechazas la solucion"
        )

    estado_nuevo = (
        "CERRADO"
        if datos.decision == "ACEPTADA"
        else "REABIERTO"
    )

    # Guardar la decision.
    db.execute(
        text("""
            UPDATE soluciones_ticket
            SET estado = :decision,
                respondido_por_id = :usuario,
                comentario_respuesta = :comentario,
                respondido_en = NOW()
            WHERE id = :solucion
              AND ticket_id = :ticket
              AND estado = 'PENDIENTE'
        """),
        {
            "decision": datos.decision,
            "usuario": usuario["id"],
            "comentario": datos.comentario,
            "solucion": solucion_id,
            "ticket": ticket_id
        }
    )

    # Cambiar el estado del ticket.
    db.execute(
        text("""
            UPDATE tickets
            SET estado = :estado
            WHERE id = :ticket
        """),
        {
            "estado": estado_nuevo,
            "ticket": ticket_id
        }
    )

    accion = (
        "SOLUCION_ACEPTADA"
        if datos.decision == "ACEPTADA"
        else "SOLUCION_RECHAZADA"
    )

    registrar_historial(
        db, ticket_id, usuario["id"],
        accion, "solucion_id",
        "PENDIENTE", datos.decision,
        (
            f"Solucion {solucion_id}. "
            f"Comentario: {datos.comentario or 'Sin comentario'}"
        )
    )

    registrar_historial(
        db, ticket_id, usuario["id"],
        "CAMBIO_ESTADO", "estado",
        "SOLUCION_PROPUESTA", estado_nuevo,
        "Decision del solicitante"
    )

    db.commit()

    return {
        "mensaje": "Decision registrada correctamente",
        "solucion_id": solucion_id,
        "decision": datos.decision,
        "estado_ticket": estado_nuevo
    }
