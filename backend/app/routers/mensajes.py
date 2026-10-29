
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status
)

from pydantic import (
    BaseModel,
    Field,
    field_validator
)

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import (
    requerir_password_actualizado,
    validar_origen
)
from app.database.connection import get_db


router = APIRouter(
    prefix="/api/tickets",
    tags=["Mensajes de tickets"]
)


# ==========================================
# 1. ESQUEMA PARA CREAR MENSAJES
# ==========================================

class MensajeCrear(BaseModel):

    contenido: str = Field(
        min_length=1,
        max_length=5000
    )

    visibilidad: Literal[
        "PUBLICO",
        "INTERNO"
    ] = "PUBLICO"

    @field_validator("contenido")
    @classmethod
    def validar_contenido(cls, valor: str):

        valor = valor.strip()

        if not valor:
            raise ValueError(
                "El mensaje no puede estar vacio"
            )

        return valor


# ==========================================
# 2. VERIFICAR ACCESO AL TICKET
# ==========================================

def verificar_acceso_ticket(
    db: Session,
    ticket_id: int,
    usuario: dict,
    bloquear: bool = False
):
    """
    Verifica la relacion entre el usuario
    autenticado y el ticket.

    El solicitante puede leer sus tickets.
    El tecnico puede leer los asignados.
    El administrador puede consultar todos.

    Para operaciones de escritura, FOR UPDATE
    protege la fila frente a cambios concurrentes.
    """

    consulta = """
        SELECT
            id,
            estado,
            creado_por_id,
            asignado_a_id
        FROM tickets
        WHERE id = :ticket_id
    """

    if bloquear:
        consulta += " FOR UPDATE"

    ticket = db.execute(
        text(consulta),
        {"ticket_id": ticket_id}
    ).mappings().first()

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado"
        )

    roles = set(usuario["roles"])
    usuario_id = usuario["id"]

    es_solicitante = (
        ticket["creado_por_id"] == usuario_id
    )

    es_tecnico_asignado = (
        "TECNICO" in roles
        and ticket["asignado_a_id"] == usuario_id
    )

    es_admin = "ADMIN" in roles

    # No revelar informacion de tickets ajenos.
    if not (
        es_solicitante
        or es_tecnico_asignado
        or es_admin
    ):
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado"
        )

    return {
        "ticket": dict(ticket),
        "es_solicitante": es_solicitante,
        "es_tecnico_asignado": es_tecnico_asignado,
        "es_admin": es_admin
    }


# ==========================================
# 3. ENVIAR MENSAJE O NOTA INTERNA
# ==========================================

@router.post(
    "/{ticket_id}/mensajes",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
def enviar_mensaje(
    ticket_id: int,
    datos: MensajeCrear,

    usuario: dict = Depends(
        requerir_password_actualizado
    ),

    db: Session = Depends(get_db)
):
    """
    Permite:
    - Al solicitante responder publicamente.
    - Al tecnico asignado responder.
    - Al tecnico asignado escribir notas internas.

    El administrador puede consultar todos los
    tickets, pero debe estar asignado como tecnico
    para intervenir en la conversacion, salvo
    que sea el propio solicitante.
    """

    acceso = verificar_acceso_ticket(
        db=db,
        ticket_id=ticket_id,
        usuario=usuario,
        bloquear=True
    )

    ticket = acceso["ticket"]

    # No aceptar nuevos mensajes en tickets
    # cerrados o cancelados.
    if ticket["estado"] in ("CERRADO", "CANCELADO"):
        raise HTTPException(
            status_code=409,
            detail="No se pueden enviar mensajes "
                   "a un ticket finalizado"
        )

    # Solicitante o tecnico asignado pueden
    # participar en la conversacion.
    puede_responder = (
        acceso["es_solicitante"]
        or acceso["es_tecnico_asignado"]
    )

    if not puede_responder:
        raise HTTPException(
            status_code=403,
            detail="No puedes responder este ticket"
        )

    # Solo el tecnico asignado puede
    # crear notas internas.
    if (
        datos.visibilidad == "INTERNO"
        and not acceso["es_tecnico_asignado"]
    ):
        raise HTTPException(
            status_code=403,
            detail="No tienes permiso para "
                   "crear notas internas"
        )

    # Guardar el mensaje.
    resultado = db.execute(
        text("""
            INSERT INTO mensajes_ticket (
                ticket_id,
                autor_id,
                contenido,
                visibilidad
            )
            VALUES (
                :ticket_id,
                :autor_id,
                :contenido,
                :visibilidad
            )
            RETURNING
                id,
                ticket_id,
                autor_id,
                contenido,
                visibilidad,
                creado_en
        """),
        {
            "ticket_id": ticket_id,
            "autor_id": usuario["id"],
            "contenido": datos.contenido,
            "visibilidad": datos.visibilidad
        }
    )

    mensaje = dict(resultado.mappings().one())

    # La conversacion publica mueve el trabajo entre tecnico y solicitante.
    # Una nota interna no solicita una respuesta al usuario.
    estado_anterior = ticket["estado"]
    estado_nuevo = estado_anterior
    if datos.visibilidad == "PUBLICO":
        if acceso["es_tecnico_asignado"] and estado_anterior in (
            "ASIGNADO", "EN_PROGRESO", "REABIERTO"
        ):
            estado_nuevo = "EN_ESPERA_USUARIO"
        elif acceso["es_solicitante"] and estado_anterior == "EN_ESPERA_USUARIO":
            estado_nuevo = "EN_PROGRESO"

    if estado_nuevo != estado_anterior:
        db.execute(
            text("UPDATE tickets SET estado = :estado WHERE id = :ticket_id"),
            {"estado": estado_nuevo, "ticket_id": ticket_id}
        )
        # El mensaje ya genera la notificacion. Este evento conserva la
        # auditoria del estado sin enviar un aviso duplicado.
        db.execute(
            text("""
                INSERT INTO historial_ticket (
                    ticket_id, actor_id, accion, campo_modificado,
                    valor_anterior, valor_nuevo, detalle
                ) VALUES (
                    :ticket_id, :actor_id, 'CAMBIO_ESTADO_AUTO', 'estado',
                    :anterior, :nuevo, 'Transicion por mensaje publico'
                )
            """),
            {
                "ticket_id": ticket_id,
                "actor_id": usuario["id"],
                "anterior": estado_anterior,
                "nuevo": estado_nuevo,
            }
        )

    # Registrar el evento en el historial.
    # No duplicamos el contenido del mensaje.
    accion = (
        "NOTA_INTERNA"
        if datos.visibilidad == "INTERNO"
        else "MENSAJE_PUBLICO"
    )

    db.execute(
        text("""
            INSERT INTO historial_ticket (
                ticket_id,
                actor_id,
                accion,
                campo_modificado,
                valor_nuevo,
                detalle
            )
            VALUES (
                :ticket_id,
                :actor_id,
                :accion,
                'mensaje_id',
                :mensaje_id,
                :detalle
            )
        """),
        {
            "ticket_id": ticket_id,
            "actor_id": usuario["id"],
            "accion": accion,
            "mensaje_id": str(mensaje["id"]),
            "detalle": (
                f"Mensaje registrado con ID "
                f"{mensaje['id']}"
            )
        }
    )

    # Guardar mensaje e historial juntos.
    db.commit()

    return {
        "mensaje": "Mensaje registrado correctamente",
        "datos": mensaje,
        "estado_ticket": estado_nuevo
    }


# ==========================================
# 4. CONSULTAR MENSAJES DEL TICKET
# ==========================================

@router.get("/{ticket_id}/mensajes")
def listar_mensajes(
    ticket_id: int,

    pagina: int = Query(default=1, ge=1),

    limite: int = Query(
        default=50,
        ge=1,
        le=100
    ),

    usuario: dict = Depends(
        requerir_password_actualizado
    ),

    db: Session = Depends(get_db)
):
    """
    El solicitante ve los mensajes publicos.

    El tecnico asignado y el administrador
    pueden consultar tambien las notas internas.

    El filtro se aplica directamente en SQL.
    """

    acceso = verificar_acceso_ticket(
        db=db,
        ticket_id=ticket_id,
        usuario=usuario
    )

    puede_ver_internos = (
        acceso["es_tecnico_asignado"]
        or acceso["es_admin"]
    )

    parametros = {
        "ticket_id": ticket_id,
        "ver_internos": puede_ver_internos
    }

    # Contar solo los mensajes autorizados.
    total = db.scalar(
        text("""
            SELECT COUNT(*)
            FROM mensajes_ticket
            WHERE ticket_id = :ticket_id
              AND (
                visibilidad = 'PUBLICO'
                OR :ver_internos = TRUE
              )
        """),
        parametros
    )

    # Recuperar mensajes autorizados.
    filas = db.execute(
        text("""
            SELECT
                m.id,
                m.ticket_id,
                m.autor_id,
                u.nombre_completo AS autor,
                m.contenido,
                m.visibilidad,
                m.creado_en

            FROM mensajes_ticket m

            JOIN usuarios u
                ON u.id = m.autor_id

            WHERE m.ticket_id = :ticket_id
              AND (
                m.visibilidad = 'PUBLICO'
                OR :ver_internos = TRUE
              )

            ORDER BY m.creado_en ASC, m.id ASC

            LIMIT :limite
            OFFSET :desplazamiento
        """),
        {
            **parametros,
            "limite": limite,
            "desplazamiento": (
                pagina - 1
            ) * limite
        }
    ).mappings().all()

    return {
        "ticket_id": ticket_id,
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "mensajes": [
            dict(fila)
            for fila in filas
        ]
    }
