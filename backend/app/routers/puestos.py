
import json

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
    prefix="/api/puestos",
    tags=["Puestos"]
)


# ==========================================
# 1. VALIDACIONES
# ==========================================

def limpiar_nombre(nombre: str) -> str:
    nombre = nombre.strip()

    if not nombre:
        raise ValueError("El nombre es obligatorio")

    return nombre


class PuestoCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    area_id: int = Field(gt=0)

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, valor):
        return limpiar_nombre(valor)


class PuestoActualizar(BaseModel):
    nombre: str | None = Field(
        default=None,
        max_length=120
    )
    area_id: int | None = Field(
        default=None,
        gt=0
    )

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, valor):
        if valor is None:
            return None
        return limpiar_nombre(valor)


class PuestoEstado(BaseModel):
    activo: bool


# ==========================================
# 2. VALIDAR AREA
# ==========================================

def verificar_area_activa(db: Session, area_id: int):
    """
    Comprueba que el area exista y este activa.

    FOR SHARE bloquea cambios concurrentes
    sobre esa fila durante la transaccion.
    """

    area = db.execute(
        text("""
            SELECT id
            FROM areas
            WHERE id = :id
              AND activo = TRUE
            FOR SHARE
        """),
        {"id": area_id}
    ).first()

    if area is None:
        raise HTTPException(
            status_code=422,
            detail="El area no existe o esta desactivada"
        )


# ==========================================
# 3. AUDITORIA
# ==========================================

def auditar_puesto(
    db: Session,
    administrador_id: int,
    puesto_id: int,
    accion: str,
    anterior: dict | None,
    nuevo: dict | None
):
    """
    Registra la operacion en auditoria_catalogos.
    """

    db.execute(
        text("""
            INSERT INTO auditoria_catalogos (
                actor_id,
                entidad,
                registro_id,
                accion,
                datos_anteriores,
                datos_nuevos
            )
            VALUES (
                :actor,
                'PUESTO',
                :registro,
                :accion,
                CAST(:anterior AS JSONB),
                CAST(:nuevo AS JSONB)
            )
        """),
        {
            "actor": administrador_id,
            "registro": puesto_id,
            "accion": accion,
            "anterior": (
                json.dumps(anterior, ensure_ascii=False)
                if anterior is not None else None
            ),
            "nuevo": (
                json.dumps(nuevo, ensure_ascii=False)
                if nuevo is not None else None
            )
        }
    )


# ==========================================
# 4. LISTAR PUESTOS ACTIVOS
# ==========================================

@router.get("")
def listar_puestos(
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    """
    Disponible para usuarios autenticados.

    Devuelve solamente puestos activos
    que pertenecen a areas activas.
    """

    filas = db.execute(
        text("""
            SELECT
                p.id,
                p.nombre,
                p.area_id,
                a.nombre AS area_nombre
            FROM puestos p
            JOIN areas a ON a.id = p.area_id
            WHERE p.activo = TRUE
              AND a.activo = TRUE
            ORDER BY a.nombre, p.nombre
        """)
    ).mappings().all()

    return {
        "total": len(filas),
        "puestos": [dict(fila) for fila in filas]
    }


# ==========================================
# 5. LISTAR TODOS - ADMINISTRADOR
# ==========================================

@router.get("/todos")
def listar_todos_puestos(
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Incluye puestos activos e inactivos
    y muestra tambien el estado de su area.
    """

    filas = db.execute(
        text("""
            SELECT
                p.id,
                p.nombre,
                p.area_id,
                a.nombre AS area_nombre,
                p.activo,
                a.activo AS area_activa
            FROM puestos p
            JOIN areas a ON a.id = p.area_id
            ORDER BY a.nombre, p.nombre
        """)
    ).mappings().all()

    return {
        "total": len(filas),
        "puestos": [dict(fila) for fila in filas]
    }


# ==========================================
# 6. CREAR PUESTO - ADMINISTRADOR
# ==========================================

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
def crear_puesto(
    datos: PuestoCrear,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    # No permitir crear puestos en areas inactivas.
    verificar_area_activa(db, datos.area_id)

    try:
        resultado = db.execute(
            text("""
                INSERT INTO puestos (
                    nombre,
                    area_id,
                    activo
                )
                VALUES (
                    :nombre,
                    :area_id,
                    TRUE
                )
                RETURNING
                    id, nombre, area_id, activo
            """),
            {
                "nombre": datos.nombre,
                "area_id": datos.area_id
            }
        )

        puesto = dict(resultado.mappings().one())

        auditar_puesto(
            db,
            admin["id"],
            puesto["id"],
            "CREACION",
            None,
            puesto
        )

        db.commit()

        return {
            "mensaje": "Puesto creado correctamente",
            "puesto": puesto
        }

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Ya existe ese puesto en el area"
        )


# ==========================================
# 7. MODIFICAR PUESTO - ADMINISTRADOR
# ==========================================

@router.patch(
    "/{puesto_id}",
    dependencies=[Depends(validar_origen)]
)
def modificar_puesto(
    puesto_id: int,
    datos: PuestoActualizar,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    campos = datos.model_fields_set

    if not campos:
        raise HTTPException(
            status_code=422,
            detail="Debes indicar algun campo"
        )

    if (
        ("nombre" in campos and datos.nombre is None)
        or ("area_id" in campos and datos.area_id is None)
    ):
        raise HTTPException(
            status_code=422,
            detail="Nombre y area no pueden ser nulos"
        )

    fila = db.execute(
        text("""
            SELECT id, nombre, area_id, activo
            FROM puestos
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": puesto_id}
    ).mappings().first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail="Puesto no encontrado"
        )

    anterior = dict(fila)

    nombre = (
        datos.nombre if "nombre" in campos
        else anterior["nombre"]
    )

    area_id = (
        datos.area_id if "area_id" in campos
        else anterior["area_id"]
    )

    # Si cambia de area, el destino debe estar activo.
    if area_id != anterior["area_id"]:
        verificar_area_activa(db, area_id)

    nuevo = {
        **anterior,
        "nombre": nombre,
        "area_id": area_id
    }

    if nuevo == anterior:
        return {
            "mensaje": "No hubo cambios",
            "puesto": anterior
        }

    try:
        resultado = db.execute(
            text("""
                UPDATE puestos
                SET nombre = :nombre,
                    area_id = :area_id
                WHERE id = :id
                RETURNING id, nombre, area_id, activo
            """),
            {
                "nombre": nombre,
                "area_id": area_id,
                "id": puesto_id
            }
        )

        nuevo = dict(resultado.mappings().one())

        auditar_puesto(
            db,
            admin["id"],
            puesto_id,
            "ACTUALIZACION",
            anterior,
            nuevo
        )

        db.commit()

        return {
            "mensaje": "Puesto actualizado",
            "puesto": nuevo
        }

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Ya existe ese puesto en el area"
        )


# ==========================================
# 8. ACTIVAR / DESACTIVAR PUESTO
# ==========================================

@router.patch(
    "/{puesto_id}/estado",
    dependencies=[Depends(validar_origen)]
)
def cambiar_estado_puesto(
    puesto_id: int,
    datos: PuestoEstado,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    fila = db.execute(
        text("""
            SELECT id, nombre, area_id, activo
            FROM puestos
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": puesto_id}
    ).mappings().first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail="Puesto no encontrado"
        )

    anterior = dict(fila)

    if anterior["activo"] == datos.activo:
        return {
            "mensaje": "El puesto ya tiene ese estado",
            "puesto": anterior
        }

    # Para reactivar, el area debe estar habilitada.
    if datos.activo:
        verificar_area_activa(db, anterior["area_id"])

    resultado = db.execute(
        text("""
            UPDATE puestos
            SET activo = :activo
            WHERE id = :id
            RETURNING id, nombre, area_id, activo
        """),
        {
            "activo": datos.activo,
            "id": puesto_id
        }
    )

    nuevo = dict(resultado.mappings().one())

    accion = (
        "ACTIVACION"
        if datos.activo else "DESACTIVACION"
    )

    auditar_puesto(
        db,
        admin["id"],
        puesto_id,
        accion,
        anterior,
        nuevo
    )

    db.commit()

    return {
        "mensaje": "Estado actualizado correctamente",
        "puesto": nuevo
    }
