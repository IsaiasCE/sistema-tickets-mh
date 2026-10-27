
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
    prefix="/api/areas",
    tags=["Areas"]
)


# ==========================================
# MODELOS DE ENTRADA
# ==========================================

class AreaCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, valor):
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacio")
        return valor


class AreaActualizar(AreaCrear):
    pass


class AreaEstado(BaseModel):
    activo: bool


# ==========================================
# FUNCION PARA REGISTRAR AUDITORIA
# ==========================================

def auditar_area(
    db: Session,
    admin_id: int,
    area_id: int,
    accion: str,
    anterior: dict | None,
    nuevo: dict | None
):
    """
    Registra las modificaciones realizadas
    sobre las areas de la empresa.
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
                'AREA',
                :registro,
                :accion,
                CAST(:anterior AS JSONB),
                CAST(:nuevo AS JSONB)
            )
        """),
        {
            "actor": admin_id,
            "registro": area_id,
            "accion": accion,
            "anterior": json.dumps(anterior)
                if anterior is not None else None,
            "nuevo": json.dumps(nuevo)
                if nuevo is not None else None
        }
    )


# ==========================================
# 1. LISTAR AREAS ACTIVAS
# ==========================================

@router.get("")
def listar_areas(
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    """
    Todos los usuarios autenticados pueden
    consultar las areas activas.
    """

    filas = db.execute(
        text("""
            SELECT id, nombre
            FROM areas
            WHERE activo = TRUE
            ORDER BY nombre
        """)
    ).mappings().all()

    return {
        "total": len(filas),
        "areas": [dict(fila) for fila in filas]
    }


# ==========================================
# 2. LISTAR TODAS LAS AREAS
# ==========================================

@router.get("/todas")
def listar_todas_areas(
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Incluye areas activas e inactivas.
    Solo disponible para administradores.
    """

    filas = db.execute(
        text("""
            SELECT id, nombre, activo
            FROM areas
            ORDER BY nombre
        """)
    ).mappings().all()

    return {
        "total": len(filas),
        "areas": [dict(fila) for fila in filas]
    }


# ==========================================
# 3. CREAR AREA
# ==========================================

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
def crear_area(
    datos: AreaCrear,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    try:
        resultado = db.execute(
            text("""
                INSERT INTO areas (nombre, activo)
                VALUES (:nombre, TRUE)
                RETURNING id, nombre, activo
            """),
            {"nombre": datos.nombre}
        )

        area = dict(resultado.mappings().one())

        auditar_area(
            db,
            admin["id"],
            area["id"],
            "CREACION",
            None,
            area
        )

        db.commit()

        return {
            "mensaje": "Area creada correctamente",
            "area": area
        }

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Ya existe un area con ese nombre"
        )


# ==========================================
# 4. MODIFICAR AREA
# ==========================================

@router.patch(
    "/{area_id}",
    dependencies=[Depends(validar_origen)]
)
def modificar_area(
    area_id: int,
    datos: AreaActualizar,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    fila = db.execute(
        text("""
            SELECT id, nombre, activo
            FROM areas
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": area_id}
    ).mappings().first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail="Area no encontrada"
        )

    anterior = dict(fila)

    if anterior["nombre"] == datos.nombre:
        return {
            "mensaje": "No hubo cambios",
            "area": anterior
        }

    try:
        resultado = db.execute(
            text("""
                UPDATE areas
                SET nombre = :nombre
                WHERE id = :id
                RETURNING id, nombre, activo
            """),
            {
                "nombre": datos.nombre,
                "id": area_id
            }
        )

        nuevo = dict(resultado.mappings().one())

        auditar_area(
            db,
            admin["id"],
            area_id,
            "ACTUALIZACION",
            anterior,
            nuevo
        )

        db.commit()

        return {
            "mensaje": "Area actualizada correctamente",
            "area": nuevo
        }

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Ya existe un area con ese nombre"
        )


# ==========================================
# 5. ACTIVAR / DESACTIVAR AREA
# ==========================================

@router.patch(
    "/{area_id}/estado",
    dependencies=[Depends(validar_origen)]
)
def cambiar_estado_area(
    area_id: int,
    datos: AreaEstado,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    fila = db.execute(
        text("""
            SELECT id, nombre, activo
            FROM areas
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": area_id}
    ).mappings().first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail="Area no encontrada"
        )

    anterior = dict(fila)

    if anterior["activo"] == datos.activo:
        return {
            "mensaje": "El area ya tiene ese estado",
            "area": anterior
        }

    resultado = db.execute(
        text("""
            UPDATE areas
            SET activo = :activo
            WHERE id = :id
            RETURNING id, nombre, activo
        """),
        {
            "activo": datos.activo,
            "id": area_id
        }
    )

    nuevo = dict(resultado.mappings().one())

    accion = (
        "ACTIVACION"
        if datos.activo
        else "DESACTIVACION"
    )

    auditar_area(
        db,
        admin["id"],
        area_id,
        accion,
        anterior,
        nuevo
    )

    db.commit()

    return {
        "mensaje": "Estado actualizado correctamente",
        "area": nuevo
    }
