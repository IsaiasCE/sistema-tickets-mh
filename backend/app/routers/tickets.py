from app.core.permissions import requerir_admin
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
    ValidationInfo,
    field_validator
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import (
    requerir_password_actualizado,
    validar_origen
)
from app.database.connection import get_db


router = APIRouter(
    prefix="/api/tickets",
    tags=["Tickets"]
)


# ==========================================
# 1. DATOS PARA CREAR UN TICKET
# ==========================================

class TicketCrear(BaseModel):
    titulo: str = Field(min_length=5, max_length=200)

    descripcion: str = Field(
        min_length=10,
        max_length=10000
    )

    categoria_id: int = Field(gt=0)

    impacto: Literal[
        "BAJO", "MEDIO", "ALTO", "CRITICO"
    ]

    @field_validator("titulo", "descripcion")
    @classmethod
    def validar_texto(
        cls,
        valor: str,
        info: ValidationInfo
    ):
        valor = valor.strip()

        minimo = (
            5 if info.field_name == "titulo"
            else 10
        )

        if len(valor) < minimo:
            raise ValueError(
                f"Se requieren al menos {minimo} caracteres"
            )

        return valor


# ==========================================
# DATOS PARA ESTABLECER LA PRIORIDAD
# ==========================================

class TicketPrioridad(BaseModel):
    prioridad: Literal[
        "BAJA",
        "MEDIA",
        "ALTA",
        "URGENTE"
    ]


# ==========================================
# DATOS PARA ASIGNAR UN TECNICO
# ==========================================

class TicketAsignacion(BaseModel):
    tecnico_id: int = Field(gt=0)


# ==========================================
# CAMBIO DE ESTADO POR EL TECNICO
# ==========================================

class TicketCambioEstado(BaseModel):

    estado: Literal[
        "EN_PROGRESO",
        "EN_ESPERA_USUARIO"
    ]

    motivo: str = Field(
        min_length=3,
        max_length=500
    )



# ==========================================
# DATOS PARA CANCELAR UN TICKET
# ==========================================

class TicketCancelar(BaseModel):

    # El motivo es opcional.
    motivo: str | None = Field(
        default=None,
        max_length=500
    )

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo(cls, valor):
        if valor is None:
            return None

        return valor.strip() or None


# ==========================================
# CAMBIO DE CATEGORIA DEL TICKET
# ==========================================

class TicketCambioCategoria(BaseModel):

    # Identificador de la nueva categoria
    categoria_id: int = Field(gt=0)

    # Justificacion obligatoria del cambio
    motivo: str = Field(
        min_length=10,
        max_length=500
    )

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, valor: str):
        valor = valor.strip()

        if len(valor) < 10:
            raise ValueError(
                "El motivo debe tener al menos 10 caracteres"
            )

        return valor



# ==========================================
# 2. CONTROL DE VISIBILIDAD
# ==========================================

def construir_filtro_acceso(usuario: dict) -> str:
    """
    Devuelve una condicion SQL de autorizacion.

    ADMIN:
        Puede consultar todos los tickets.

    TECNICO:
        Solo tickets asignados.

    USUARIO:
        Solo tickets creados por el usuario.

    Las condiciones son constantes internas,
    nunca texto recibido desde el cliente.
    """

    roles = set(usuario["roles"])

    if "ADMIN" in roles:
        return "TRUE"

    condiciones = []

    if "TECNICO" in roles:
        condiciones.append(
            "t.asignado_a_id = :usuario_id"
        )

    if "USUARIO" in roles:
        condiciones.append(
            "t.creado_por_id = :usuario_id"
        )

    if not condiciones:
        raise HTTPException(
            status_code=403,
            detail="No tienes permisos para consultar tickets"
        )

    return "(" + " OR ".join(condiciones) + ")"


# ==========================================
# 3. CREAR TICKET
# ==========================================

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
def crear_ticket(
    datos: TicketCrear,
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    """
    El rol USUARIO puede registrar solicitudes.

    El backend determina automaticamente:
    - Quien crea el ticket.
    - Estado inicial NUEVO.
    - Sin tecnico asignado.
    - Prioridad sin definir.
    """

    if "USUARIO" not in usuario["roles"]:
        raise HTTPException(
            status_code=403,
            detail="Se requiere el rol USUARIO para crear tickets"
        )

    # Verificar que la categoria exista y este activa.
    categoria = db.scalar(
        text("""
            SELECT id
            FROM categorias
            WHERE id = :id
              AND activo = TRUE
            FOR SHARE
        """),
        {"id": datos.categoria_id}
    )

    if categoria is None:
        raise HTTPException(
            status_code=422,
            detail="La categoria no existe o esta desactivada"
        )

    try:
        # Crear el ticket.
        # numero y fechas se generan en PostgreSQL.
        resultado = db.execute(
            text("""
                INSERT INTO tickets (
                    titulo,
                    descripcion,
                    creado_por_id,
                    categoria_id,
                    impacto,
                    estado
                )
                VALUES (
                    :titulo,
                    :descripcion,
                    :creado_por,
                    :categoria,
                    :impacto,
                    'NUEVO'
                )
                RETURNING
                    id,
                    numero,
                    titulo,
                    estado,
                    impacto,
                    prioridad,
                    creado_en
            """),
            {
                "titulo": datos.titulo,
                "descripcion": datos.descripcion,
                "creado_por": usuario["id"],
                "categoria": datos.categoria_id,
                "impacto": datos.impacto
            }
        )

        ticket = dict(resultado.mappings().one())

        # Registrar la creacion en el historial.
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
                    :ticket_id,
                    :actor_id,
                    'CREACION',
                    'estado',
                    NULL,
                    'NUEVO',
                    'Ticket creado por el solicitante'
                )
            """),
            {
                "ticket_id": ticket["id"],
                "actor_id": usuario["id"]
            }
        )

        # Ticket e historial se guardan juntos.
        db.commit()

        return {
            "mensaje": "Ticket creado correctamente",
            "ticket": ticket
        }

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="No se pudo registrar el ticket"
        )


# ==========================================
# 4. CONSULTAR MIS TICKETS
# ==========================================

@router.get("")
def listar_tickets(
    estado: Literal[
        "NUEVO",
        "ASIGNADO",
        "EN_PROGRESO",
        "EN_ESPERA_USUARIO",
        "SOLUCION_PROPUESTA",
        "REABIERTO",
        "CERRADO",
        "CANCELADO"
    ] | None = None,

    pagina: int = Query(default=1, ge=1),

    limite: int = Query(
        default=20,
        ge=1,
        le=100
    ),

    usuario: dict = Depends(
        requerir_password_actualizado
    ),

    db: Session = Depends(get_db)
):
    """
    Listado de tickets segun el rol.
    Los filtros de permisos se aplican en SQL.
    """

    filtro = construir_filtro_acceso(usuario)

    condiciones = f"WHERE {filtro}"

    parametros = {
        "usuario_id": usuario["id"]
    }

    if estado is not None:
        condiciones += " AND t.estado = :estado"
        parametros["estado"] = estado

    # Contar solamente tickets autorizados.
    total = db.scalar(
        text(f"""
            SELECT COUNT(*)
            FROM tickets t
            {condiciones}
        """),
        parametros
    )

    # Obtener pagina solicitada.
    filas = db.execute(
        text(f"""
            SELECT
                t.id,
                t.numero,
                t.titulo,
                t.estado,
                t.impacto,
                t.prioridad,
                t.creado_por_id,
                t.asignado_a_id,
                t.creado_en,
                c.nombre AS categoria,
                tecnico.nombre_completo AS tecnico_nombre

            FROM tickets t

            JOIN categorias c
                ON c.id = t.categoria_id

            LEFT JOIN usuarios tecnico
                ON tecnico.id = t.asignado_a_id

            {condiciones}

            ORDER BY CASE
                WHEN t.estado = 'CANCELADO' THEN 6
                WHEN t.estado = 'CERRADO' THEN 5
                WHEN t.impacto = 'CRITICO' THEN 0
                WHEN t.impacto = 'ALTO' THEN 1
                WHEN t.impacto = 'MEDIO' THEN 2
                WHEN t.impacto = 'BAJO' THEN 3
                ELSE 4
            END, t.creado_en DESC, t.id DESC

            LIMIT :limite
            OFFSET :desplazamiento
        """),
        {
            **parametros,
            "limite": limite,
            "desplazamiento": (pagina - 1) * limite
        }
    ).mappings().all()

    return {
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "tickets": [dict(fila) for fila in filas]
    }


# ==========================================
# 5. CONSULTAR DETALLE DE UN TICKET
# ==========================================

@router.get("/{ticket_id}")
def obtener_ticket(
    ticket_id: int,
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    """
    Muestra un ticket solo si el usuario
    tiene permiso para consultarlo.
    """

    filtro = construir_filtro_acceso(usuario)

    fila = db.execute(
        text(f"""
            SELECT
                t.id,
                t.numero,
                t.titulo,
                t.descripcion,
                t.estado,
                t.impacto,
                t.prioridad,
                t.categoria_id,
                c.nombre AS categoria,
                solicitante.nombre_completo AS solicitante_nombre,
                tecnico.nombre_completo AS tecnico_nombre,
                t.creado_por_id,
                t.asignado_a_id,
                t.creado_en,
                t.actualizado_en,
                t.cerrado_en

            FROM tickets t

            JOIN categorias c
                ON c.id = t.categoria_id

            JOIN usuarios solicitante
                ON solicitante.id = t.creado_por_id

            LEFT JOIN usuarios tecnico
                ON tecnico.id = t.asignado_a_id

            WHERE t.id = :ticket_id
              AND {filtro}
        """),
        {
            "ticket_id": ticket_id,
            "usuario_id": usuario["id"]
        }
    ).mappings().first()

    if fila is None:
        # No revelamos si un ticket ajeno existe.
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado"
        )

    return dict(fila)

# ==========================================
# 6. ESTABLECER O CAMBIAR PRIORIDAD
# SOLO ADMINISTRADOR
# ==========================================

@router.patch(
    "/{ticket_id}/prioridad",
    dependencies=[Depends(validar_origen)]
)
def cambiar_prioridad_ticket(
    ticket_id: int,
    datos: TicketPrioridad,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Permite al administrador establecer o
    modificar la prioridad de un ticket.

    Registra cada cambio en el historial.
    """

    # Bloquear el ticket durante la operacion.
    ticket = db.execute(
        text("""
            SELECT
                id,
                numero,
                prioridad,
                estado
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

    # No modificar tickets finalizados.
    if ticket["estado"] in (
        "CERRADO",
        "CANCELADO"
    ):
        raise HTTPException(
            status_code=409,
            detail="No se puede cambiar la prioridad "
                   "de un ticket finalizado"
        )

    anterior = ticket["prioridad"]

    # No generar historial cuando no hay cambios.
    if anterior == datos.prioridad:
        return {
            "mensaje": "El ticket ya tiene esa prioridad",
            "ticket_id": ticket_id,
            "prioridad": anterior
        }

    # Actualizar la prioridad.
    db.execute(
        text("""
            UPDATE tickets
            SET prioridad = :prioridad
            WHERE id = :id
        """),
        {
            "prioridad": datos.prioridad,
            "id": ticket_id
        }
    )

    # Registrar quien modifico la prioridad.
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
                'CAMBIO_PRIORIDAD',
                'prioridad',
                :anterior,
                :nuevo,
                'Prioridad establecida por administrador'
            )
        """),
        {
            "ticket": ticket_id,
            "actor": admin["id"],
            "anterior": anterior,
            "nuevo": datos.prioridad
        }
    )

    # Guardar ambas operaciones juntas.
    db.commit()

    return {
        "mensaje": "Prioridad actualizada correctamente",
        "numero": ticket["numero"],
        "prioridad_anterior": anterior,
        "prioridad_actual": datos.prioridad
    }


# ==========================================
# 7. ASIGNAR TICKET A UN TECNICO
# SOLO ADMINISTRADOR
# ==========================================

@router.patch(
    "/{ticket_id}/asignacion",
    dependencies=[Depends(validar_origen)]
)
def asignar_tecnico(
    ticket_id: int,
    datos: TicketAsignacion,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Asigna inicialmente un ticket a un tecnico.

    Condiciones:
    - Ticket en estado NUEVO.
    - No ha sido asignado anteriormente.
    - Prioridad establecida.
    - Tecnico activo con rol TECNICO.
    """

    # 1. Bloquear ticket para evitar
    # asignaciones simultaneas.
    ticket = db.execute(
        text("""
            SELECT
                id,
                numero,
                estado,
                prioridad,
                asignado_a_id,
                primera_asignacion_en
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

    # 2. Comprobar que sea una asignacion inicial.
    if (
        ticket["estado"] != "NUEVO"
        or ticket["asignado_a_id"] is not None
        or ticket["primera_asignacion_en"] is not None
    ):
        raise HTTPException(
            status_code=409,
            detail="Este ticket no admite una "
                   "asignacion inicial"
        )

    # 3. La prioridad debe estar definida.
    if ticket["prioridad"] is None:
        raise HTTPException(
            status_code=409,
            detail="Primero debes establecer "
                   "la prioridad del ticket"
        )

    # 4. Validar al tecnico seleccionado.
    tecnico = db.execute(
        text("""
            SELECT u.id, u.nombre_completo
            FROM usuarios u

            JOIN usuarios_roles ur
                ON ur.usuario_id = u.id

            JOIN roles r
                ON r.id = ur.rol_id

            WHERE u.id = :tecnico_id
              AND u.activo = TRUE
              AND r.codigo = 'TECNICO'

            FOR SHARE OF u
        """),
        {
            "tecnico_id": datos.tecnico_id
        }
    ).mappings().first()

    if tecnico is None:
        raise HTTPException(
            status_code=422,
            detail="El usuario seleccionado "
                   "no es un tecnico activo"
        )

    # 5. Asignar el tecnico.
    # El trigger PostgreSQL registra
    # automaticamente la primera asignacion.
    resultado = db.execute(
        text("""
            UPDATE tickets
            SET
                asignado_a_id = :tecnico_id,
                estado = 'ASIGNADO'
            WHERE id = :ticket_id

            RETURNING
                id,
                numero,
                estado,
                prioridad,
                asignado_a_id,
                primera_asignacion_en
        """),
        {
            "tecnico_id": datos.tecnico_id,
            "ticket_id": ticket_id
        }
    )

    actualizado = dict(resultado.mappings().one())

    # 6. Registrar asignacion.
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
                'ASIGNACION',
                'asignado_a_id',
                NULL,
                :nuevo,
                'Asignacion inicial de tecnico'
            )
        """),
        {
            "ticket": ticket_id,
            "actor": admin["id"],
            "nuevo": str(datos.tecnico_id)
        }
    )

    # 7. Registrar cambio de estado.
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
                'CAMBIO_ESTADO',
                'estado',
                'NUEVO',
                'ASIGNADO',
                'Ticket asignado a soporte tecnico'
            )
        """),
        {
            "ticket": ticket_id,
            "actor": admin["id"]
        }
    )

    # Guardar asignacion e historial juntos.
    db.commit()

    return {
        "mensaje": "Ticket asignado correctamente",
        "ticket": actualizado,
        "tecnico": {
            "id": tecnico["id"],
            "nombre_completo":
                tecnico["nombre_completo"]
        }
    }


# ==========================================
# 8. CAMBIAR ESTADO DEL TICKET
# SOLO TECNICO ASIGNADO
# ==========================================

@router.patch(
    "/{ticket_id}/estado",
    dependencies=[Depends(validar_origen)]
)
def cambiar_estado_ticket(
    ticket_id: int,
    datos: TicketCambioEstado,

    usuario: dict = Depends(
        requerir_password_actualizado
    ),

    db: Session = Depends(get_db)
):
    """
    Permite modificar el estado solamente
    al tecnico responsable del ticket.

    Registra la transicion en el historial.
    """

    # 1. Verificar rol tecnico.
    if "TECNICO" not in usuario["roles"]:
        raise HTTPException(
            status_code=403,
            detail="Se requiere el rol TECNICO"
        )

    # 2. Buscar y bloquear exclusivamente
    # un ticket asignado al usuario actual.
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
            "ticket_id": ticket_id,
            "usuario_id": usuario["id"]
        }
    ).mappings().first()

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado o no asignado"
        )

    # 3. Definir transiciones permitidas.
    transiciones = {
        "ASIGNADO": ["EN_PROGRESO"],
        "EN_PROGRESO": ["EN_ESPERA_USUARIO"],
        "EN_ESPERA_USUARIO": ["EN_PROGRESO"],
        "REABIERTO": ["EN_PROGRESO"]
    }

    estado_anterior = ticket["estado"]
    estado_nuevo = datos.estado

    permitidos = transiciones.get(
        estado_anterior, []
    )

    if estado_nuevo not in permitidos:
        raise HTTPException(
            status_code=409,
            detail=(
                f"No se permite pasar de "
                f"{estado_anterior} a {estado_nuevo}"
            )
        )

    # 4. Validar el motivo.
    motivo = datos.motivo.strip()

    if len(motivo) < 3:
        raise HTTPException(
            status_code=422,
            detail="Debes indicar un motivo valido"
        )

    try:
        # 5. Actualizar el estado.
        db.execute(
            text("""
                UPDATE tickets
                SET estado = :estado
                WHERE id = :ticket_id
            """),
            {
                "estado": estado_nuevo,
                "ticket_id": ticket_id
            }
        )

        # 6. Registrar el historial.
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
                    :ticket_id,
                    :actor_id,
                    'CAMBIO_ESTADO',
                    'estado',
                    :anterior,
                    :nuevo,
                    :motivo
                )
            """),
            {
                "ticket_id": ticket_id,
                "actor_id": usuario["id"],
                "anterior": estado_anterior,
                "nuevo": estado_nuevo,
                "motivo": motivo
            }
        )

        # 7. Guardar estado e historial juntos.
        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "mensaje": "Estado actualizado correctamente",
        "numero": ticket["numero"],
        "estado_anterior": estado_anterior,
        "estado_actual": estado_nuevo,
        "motivo": motivo
    }



# ==========================================
# 9. CANCELAR TICKET
# SOLO EL SOLICITANTE ORIGINAL
# ==========================================

@router.post(
    "/{ticket_id}/cancelar",
    dependencies=[Depends(validar_origen)]
)
def cancelar_ticket(
    ticket_id: int,
    datos: TicketCancelar,

    usuario: dict = Depends(
        requerir_password_actualizado
    ),

    db: Session = Depends(get_db)
):
    """
    Permite al solicitante cancelar su ticket
    siempre que nunca haya sido asignado.

    No elimina el ticket de la base de datos.
    """

    # 1. Comprobar el rol del usuario.
    if "USUARIO" not in usuario["roles"]:
        raise HTTPException(
            status_code=403,
            detail="Se requiere el rol USUARIO"
        )

    # 2. Buscar el ticket y comprobar
    # que pertenezca al usuario autenticado.
    # FOR UPDATE evita modificaciones simultaneas.
    ticket = db.execute(
        text("""
            SELECT
                id,
                numero,
                estado,
                asignado_a_id,
                primera_asignacion_en
            FROM tickets
            WHERE id = :ticket_id
              AND creado_por_id = :usuario_id
            FOR UPDATE
        """),
        {
            "ticket_id": ticket_id,
            "usuario_id": usuario["id"]
        }
    ).mappings().first()

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado"
        )

    # 3. Solo un ticket NUEVO puede cancelarse.
    if ticket["estado"] != "NUEVO":
        raise HTTPException(
            status_code=409,
            detail="Solo se pueden cancelar tickets NUEVOS"
        )

    # 4. Comprobar que nunca haya sido asignado.
    if (
        ticket["asignado_a_id"] is not None
        or ticket["primera_asignacion_en"] is not None
    ):
        raise HTTPException(
            status_code=409,
            detail="No puedes cancelar un ticket asignado"
        )

    # 5. Preparar el motivo para auditoria.
    motivo = (
        datos.motivo
        or "Cancelado por el solicitante"
    )

    # 6. Cambiar estado sin eliminar el ticket.
    db.execute(
        text("""
            UPDATE tickets
            SET estado = 'CANCELADO'
            WHERE id = :ticket_id
        """),
        {"ticket_id": ticket_id}
    )

    # 7. Registrar la cancelacion.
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
                :ticket_id,
                :actor_id,
                'CANCELACION',
                'estado',
                'NUEVO',
                'CANCELADO',
                :motivo
            )
        """),
        {
            "ticket_id": ticket_id,
            "actor_id": usuario["id"],
            "motivo": motivo
        }
    )

    # 8. Guardar estado e historial juntos.
    db.commit()

    return {
        "mensaje": "Ticket cancelado correctamente",
        "numero": ticket["numero"],
        "estado_anterior": "NUEVO",
        "estado_actual": "CANCELADO",
        "motivo": motivo
    }


# ==========================================
# 10. CAMBIAR CATEGORIA DEL TICKET
# SOLO TECNICO ASIGNADO
# ==========================================

@router.patch(
    "/{ticket_id}/categoria",
    dependencies=[Depends(validar_origen)]
)
def cambiar_categoria_ticket(
    ticket_id: int,
    datos: TicketCambioCategoria,

    usuario: dict = Depends(
        requerir_password_actualizado
    ),

    db: Session = Depends(get_db)
):
    """
    Permite cambiar la categoria de un ticket.

    Reglas:
    - Solo el tecnico asignado.
    - Categoria de destino activa.
    - Ticket en estado operativo.
    - Motivo obligatorio.
    - Cambio registrado en historial.
    """

    # 1. Verificar el rol del usuario.
    if "TECNICO" not in usuario["roles"]:
        raise HTTPException(
            status_code=403,
            detail="Se requiere el rol TECNICO"
        )

    # 2. Buscar el ticket y bloquearlo.
    # Solo se permite trabajar sobre tickets
    # asignados al usuario autenticado.
    ticket = db.execute(
        text("""
            SELECT
                t.id,
                t.numero,
                t.estado,
                t.categoria_id,
                c.nombre AS categoria_anterior

            FROM tickets t

            JOIN categorias c
                ON c.id = t.categoria_id

            WHERE t.id = :ticket_id
              AND t.asignado_a_id = :tecnico_id

            FOR UPDATE OF t
        """),
        {
            "ticket_id": ticket_id,
            "tecnico_id": usuario["id"]
        }
    ).mappings().first()

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket no encontrado o no asignado"
        )

    # 3. Solo permitir cambios mientras
    # el ticket este en un estado operativo.
    estados_permitidos = (
        "ASIGNADO",
        "EN_PROGRESO",
        "EN_ESPERA_USUARIO",
        "REABIERTO"
    )

    if ticket["estado"] not in estados_permitidos:
        raise HTTPException(
            status_code=409,
            detail="No se puede cambiar la categoria "
                   "en el estado actual del ticket"
        )

    # 4. Verificar la categoria de destino.
    categoria_nueva = db.execute(
        text("""
            SELECT id, nombre
            FROM categorias
            WHERE id = :categoria_id
              AND activo = TRUE
            FOR SHARE
        """),
        {"categoria_id": datos.categoria_id}
    ).mappings().first()

    if categoria_nueva is None:
        raise HTTPException(
            status_code=422,
            detail="La categoria no existe "
                   "o esta desactivada"
        )

    # 5. Evitar cambios innecesarios.
    categoria_anterior_id = ticket["categoria_id"]

    if categoria_anterior_id == datos.categoria_id:
        return {
            "mensaje": "El ticket ya tiene esa categoria",
            "categoria_id": categoria_anterior_id
        }

    try:
        # 6. Actualizar solamente la categoria.
        db.execute(
            text("""
                UPDATE tickets
                SET categoria_id = :nueva_categoria
                WHERE id = :ticket_id
            """),
            {
                "nueva_categoria": datos.categoria_id,
                "ticket_id": ticket_id
            }
        )

        # 7. Preparar el detalle de auditoria.
        detalle = (
            f"Categoria anterior: "
            f"{ticket['categoria_anterior']}. "
            f"Categoria nueva: "
            f"{categoria_nueva['nombre']}. "
            f"Motivo: {datos.motivo}"
        )

        # 8. Registrar la modificacion.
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
                    :ticket_id,
                    :actor_id,
                    'CAMBIO_CATEGORIA',
                    'categoria_id',
                    :anterior,
                    :nuevo,
                    :detalle
                )
            """),
            {
                "ticket_id": ticket_id,
                "actor_id": usuario["id"],
                "anterior": str(categoria_anterior_id),
                "nuevo": str(datos.categoria_id),
                "detalle": detalle
            }
        )

        # 9. Confirmar ambos cambios juntos.
        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "mensaje": "Categoria actualizada correctamente",
        "ticket": ticket["numero"],
        "categoria_anterior": {
            "id": categoria_anterior_id,
            "nombre": ticket["categoria_anterior"]
        },
        "categoria_actual": {
            "id": categoria_nueva["id"],
            "nombre": categoria_nueva["nombre"]
        },
        "motivo": datos.motivo
    }
