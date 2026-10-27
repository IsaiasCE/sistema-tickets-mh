
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import (
    requerir_password_actualizado,
    validar_origen
)
from app.core.permissions import requerir_admin
from app.database.connection import get_db


router = APIRouter(
    prefix="/api/reasignaciones",
    tags=["Reasignaciones y escalamientos"]
)


# ==========================================
# 1. ESQUEMAS DE ENTRADA
# ==========================================

class ReasignacionCrear(BaseModel):
    ticket_id: int = Field(gt=0)

    tipo: Literal[
        "REASIGNACION",
        "ESCALAMIENTO"
    ]

    motivo: str = Field(
        min_length=10,
        max_length=1500
    )

    # El tecnico puede sugerir un compañero.
    # La decision final pertenece al admin.
    tecnico_sugerido_id: int | None = Field(
        default=None,
        gt=0
    )

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, valor):
        valor = valor.strip()
        if len(valor) < 10:
            raise ValueError(
                "El motivo debe tener al menos 10 caracteres"
            )
        return valor


class ReasignacionResolver(BaseModel):
    decision: Literal[
        "APROBADA",
        "RECHAZADA"
    ]

    # Obligatorio cuando se aprueba.
    tecnico_destino_id: int | None = Field(
        default=None,
        gt=0
    )

    respuesta_admin: str = Field(
        min_length=3,
        max_length=1500
    )

    @field_validator("respuesta_admin")
    @classmethod
    def validar_respuesta(cls, valor):
        valor = valor.strip()
        if len(valor) < 3:
            raise ValueError(
                "Debes indicar una respuesta valida"
            )
        return valor


# Estados desde los que se permite solicitar
# o aprobar una reasignacion.
ESTADOS_OPERATIVOS = (
    "ASIGNADO",
    "EN_PROGRESO",
    "EN_ESPERA_USUARIO",
    "REABIERTO"
)


# ==========================================
# 2. VALIDAR TECNICO DE DESTINO
# ==========================================

def obtener_tecnico_activo(
    db: Session,
    tecnico_id: int
):
    """
    Comprueba que el usuario:
    - Exista.
    - Este activo.
    - Tenga el rol TECNICO.

    El bloqueo compartido protege su estado
    durante la transaccion.
    """

    tecnico = db.execute(
        text("""
            SELECT
                u.id,
                u.nombre_completo
            FROM usuarios u
            JOIN usuarios_roles ur
                ON ur.usuario_id = u.id
            JOIN roles r
                ON r.id = ur.rol_id
            WHERE u.id = :id
              AND u.activo = TRUE
              AND r.codigo = 'TECNICO'
            FOR SHARE OF u
        """),
        {"id": tecnico_id}
    ).mappings().first()

    if tecnico is None:
        raise HTTPException(
            status_code=422,
            detail="El tecnico indicado no existe "
                   "o no esta habilitado"
        )

    return dict(tecnico)


# ==========================================
# 3. REGISTRAR EVENTO EN HISTORIAL
# ==========================================

def registrar_evento(
    db: Session,
    ticket_id: int,
    actor_id: int,
    accion: str,
    detalle: str,
    campo: str | None = None,
    anterior: str | None = None,
    nuevo: str | None = None
):
    db.execute(
        text("""
            INSERT INTO historial_ticket (
                ticket_id,
                actor_id,
                accion,
                campo_modificado,
                valor_anterior,
                valor_nuevo,
                detalle
            )
            VALUES (
                :ticket,
                :actor,
                :accion,
                :campo,
                :anterior,
                :nuevo,
                :detalle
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
# 4. SOLICITAR REASIGNACION O ESCALAMIENTO
# ==========================================

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
def solicitar_reasignacion(
    datos: ReasignacionCrear,
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    """
    Solo el tecnico asignado puede solicitar
    una reasignacion o escalamiento.
    """

    if "TECNICO" not in usuario["roles"]:
        raise HTTPException(
            status_code=403,
            detail="Se requiere el rol TECNICO"
        )

    # Bloquear el ticket para evitar que cambie
    # mientras se registra la solicitud.
    ticket = db.execute(
        text("""
            SELECT
                id,
                numero,
                estado,
                asignado_a_id
            FROM tickets
            WHERE id = :ticket_id
              AND asignado_a_id = :usuario_id
            FOR UPDATE
        """),
        {
            "ticket_id": datos.ticket_id,
            "usuario_id": usuario["id"]
        }
    ).mappings().first()

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado o no asignado"
        )

    if ticket["estado"] not in ESTADOS_OPERATIVOS:
        raise HTTPException(
            status_code=409,
            detail="El ticket no admite reasignaciones "
                   "en su estado actual"
        )

    # Solo una solicitud pendiente por ticket.
    pendiente = db.scalar(
        text("""
            SELECT id
            FROM solicitudes_reasignacion
            WHERE ticket_id = :ticket
              AND estado = 'PENDIENTE'
        """),
        {"ticket": datos.ticket_id}
    )

    if pendiente is not None:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una solicitud pendiente"
        )

    sugerido = datos.tecnico_sugerido_id

    if sugerido is not None:
        if sugerido == usuario["id"]:
            raise HTTPException(
                status_code=422,
                detail="No puedes sugerirte a ti mismo"
            )

        obtener_tecnico_activo(db, sugerido)

    try:
        resultado = db.execute(
            text("""
                INSERT INTO solicitudes_reasignacion (
                    ticket_id,
                    solicitado_por_id,
                    tecnico_sugerido_id,
                    tipo,
                    motivo,
                    estado
                )
                VALUES (
                    :ticket,
                    :solicitante,
                    :sugerido,
                    :tipo,
                    :motivo,
                    'PENDIENTE'
                )
                RETURNING id, solicitado_en
            """),
            {
                "ticket": datos.ticket_id,
                "solicitante": usuario["id"],
                "sugerido": sugerido,
                "tipo": datos.tipo,
                "motivo": datos.motivo
            }
        ).mappings().one()

        solicitud_id = resultado["id"]

        registrar_evento(
            db=db,
            ticket_id=datos.ticket_id,
            actor_id=usuario["id"],
            accion="SOLICITUD_REASIGNACION",
            detalle=(
                f"Solicitud {solicitud_id}. "
                f"Tipo: {datos.tipo}. "
                f"Motivo: {datos.motivo}"
            )
        )

        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="No se pudo crear la solicitud. "
                   "Verifica si ya existe una pendiente"
        )

    return {
        "mensaje": "Solicitud registrada correctamente",
        "solicitud_id": solicitud_id,
        "ticket": ticket["numero"],
        "tipo": datos.tipo,
        "estado": "PENDIENTE"
    }


# ==========================================
# 5. CONSULTAR SOLICITUDES PENDIENTES
# SOLO ADMINISTRADOR
# ==========================================

@router.get("/pendientes")
def listar_pendientes(
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    El administrador puede consultar todas
    las solicitudes que esperan su decision.
    """

    filas = db.execute(
        text("""
            SELECT
                s.id,
                s.ticket_id,
                t.numero AS numero_ticket,
                t.titulo AS titulo_ticket,
                s.tipo,
                s.motivo,
                s.tecnico_sugerido_id,
                s.solicitado_por_id,
                u.nombre_completo AS solicitado_por,
                s.solicitado_en
            FROM solicitudes_reasignacion s
            JOIN tickets t ON t.id = s.ticket_id
            JOIN usuarios u
                ON u.id = s.solicitado_por_id
            WHERE s.estado = 'PENDIENTE'
            ORDER BY s.solicitado_en ASC, s.id ASC
        """)
    ).mappings().all()

    return {
        "total": len(filas),
        "solicitudes": [dict(fila) for fila in filas]
    }


# ==========================================
# 6. RESOLVER SOLICITUD
# SOLO ADMINISTRADOR
# ==========================================

@router.post(
    "/{solicitud_id}/resolver",
    dependencies=[Depends(validar_origen)]
)
def resolver_reasignacion(
    solicitud_id: int,
    datos: ReasignacionResolver,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    El administrador aprueba o rechaza
    una solicitud de reasignacion.

    Si aprueba:
      - Valida al nuevo tecnico.
      - Cambia el responsable.
      - Pasa el ticket a ASIGNADO.

    Si rechaza:
      - Conserva tecnico y estado.

    Todas las operaciones se auditan.
    """

    # Obtener el ticket asociado a la solicitud.
    referencia = db.execute(
        text("""
            SELECT ticket_id
            FROM solicitudes_reasignacion
            WHERE id = :id
        """),
        {"id": solicitud_id}
    ).mappings().first()

    if referencia is None:
        raise HTTPException(
            status_code=404,
            detail="Solicitud no encontrada"
        )

    ticket_id = referencia["ticket_id"]

    # Bloquear primero el ticket.
    ticket = db.execute(
        text("""
            SELECT
                id,
                numero,
                estado,
                asignado_a_id
            FROM tickets
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": ticket_id}
    ).mappings().first()

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado"
        )

    # Bloquear la solicitud y verificar su estado.
    solicitud = db.execute(
        text("""
            SELECT *
            FROM solicitudes_reasignacion
            WHERE id = :id
              AND ticket_id = :ticket
            FOR UPDATE
        """),
        {
            "id": solicitud_id,
            "ticket": ticket_id
        }
    ).mappings().first()

    if solicitud["estado"] != "PENDIENTE":
        raise HTTPException(
            status_code=409,
            detail="La solicitud ya fue resuelta"
        )

    tecnico_anterior = ticket["asignado_a_id"]
    estado_anterior = ticket["estado"]

    nuevo_tecnico = None

    # ======================================
    # APROBACION
    # ======================================

    if datos.decision == "APROBADA":

        if ticket["estado"] not in ESTADOS_OPERATIVOS:
            raise HTTPException(
                status_code=409,
                detail="El ticket ya no permite reasignacion"
            )

        # El solicitante debe continuar siendo
        # el tecnico actualmente asignado.
        if (
            tecnico_anterior
            != solicitud["solicitado_por_id"]
        ):
            raise HTTPException(
                status_code=409,
                detail="El responsable del ticket cambio"
            )

        if datos.tecnico_destino_id is None:
            raise HTTPException(
                status_code=422,
                detail="Debes seleccionar un nuevo tecnico"
            )

        if datos.tecnico_destino_id == tecnico_anterior:
            raise HTTPException(
                status_code=422,
                detail="El nuevo tecnico debe ser diferente"
            )

        # Validar cuenta activa y rol.
        nuevo_tecnico = obtener_tecnico_activo(
            db,
            datos.tecnico_destino_id
        )

        # Asignar el nuevo responsable.
        db.execute(
            text("""
                UPDATE tickets
                SET
                    asignado_a_id = :nuevo_tecnico,
                    estado = 'ASIGNADO'
                WHERE id = :ticket
            """),
            {
                "nuevo_tecnico":
                    datos.tecnico_destino_id,
                "ticket": ticket_id
            }
        )

    # ======================================
    # RECHAZO
    # ======================================

    else:
        if datos.tecnico_destino_id is not None:
            raise HTTPException(
                status_code=422,
                detail="No indiques un tecnico al rechazar"
            )

    # Guardar la decision del administrador.
    db.execute(
        text("""
            UPDATE solicitudes_reasignacion
            SET
                estado = :decision,
                revisado_por_id = :admin,
                respuesta_admin = :respuesta,
                revisado_en = NOW()
            WHERE id = :id
        """),
        {
            "decision": datos.decision,
            "admin": admin["id"],
            "respuesta": datos.respuesta_admin,
            "id": solicitud_id
        }
    )

    # Registrar aprobacion o rechazo.
    accion = (
        "REASIGNACION_APROBADA"
        if datos.decision == "APROBADA"
        else "REASIGNACION_RECHAZADA"
    )

    registrar_evento(
        db=db,
        ticket_id=ticket_id,
        actor_id=admin["id"],
        accion=accion,
        campo="estado_solicitud",
        anterior="PENDIENTE",
        nuevo=datos.decision,
        detalle=(
            f"Solicitud {solicitud_id}. "
            f"Tipo: {solicitud['tipo']}. "
            f"Respuesta: {datos.respuesta_admin}"
        )
    )

    if datos.decision == "APROBADA":

        # Registrar cambio de responsable.
        registrar_evento(
            db=db,
            ticket_id=ticket_id,
            actor_id=admin["id"],
            accion="CAMBIO_TECNICO",
            campo="asignado_a_id",
            anterior=str(tecnico_anterior),
            nuevo=str(datos.tecnico_destino_id),
            detalle=(
                f"Reasignacion aprobada. "
                f"Solicitud {solicitud_id}"
            )
        )

        # Registrar cambio de estado
        # solo cuando realmente cambia.
        if estado_anterior != "ASIGNADO":
            registrar_evento(
                db=db,
                ticket_id=ticket_id,
                actor_id=admin["id"],
                accion="CAMBIO_ESTADO",
                campo="estado",
                anterior=estado_anterior,
                nuevo="ASIGNADO",
                detalle="Ticket asignado a nuevo tecnico"
            )

    # Confirmar todos los cambios juntos.
    db.commit()

    return {
        "mensaje": "Solicitud resuelta correctamente",
        "solicitud_id": solicitud_id,
        "numero_ticket": ticket["numero"],
        "decision": datos.decision,
        "tecnico_anterior_id": tecnico_anterior,
        "tecnico_actual_id": (
            datos.tecnico_destino_id
            if datos.decision == "APROBADA"
            else tecnico_anterior
        ),
        "estado_ticket": (
            "ASIGNADO"
            if datos.decision == "APROBADA"
            else estado_anterior
        )
    }
