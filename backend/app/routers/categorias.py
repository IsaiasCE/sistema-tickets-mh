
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
    prefix="/api/categorias",
    tags=["Categorias"]
)


# ==========================================
# 1. VALIDACION DE DATOS
# ==========================================

def limpiar_nombre(valor: str) -> str:
    valor = valor.strip()

    if not valor:
        raise ValueError("El nombre no puede estar vacio")

    return valor


class CategoriaCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    descripcion: str | None = Field(
        default=None,
        max_length=1000
    )

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, valor: str):
        return limpiar_nombre(valor)


class CategoriaActualizar(BaseModel):
    nombre: str | None = Field(
        default=None,
        max_length=120
    )
    descripcion: str | None = Field(
        default=None,
        max_length=1000
    )

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, valor: str | None):
        if valor is None:
            return None

        return limpiar_nombre(valor)


class CategoriaEstado(BaseModel):
    activo: bool


# ==========================================
# 2. REGISTRAR AUDITORIA
# ==========================================

def registrar_auditoria(
    db: Session,
    actor_id: int,
    categoria_id: int,
    accion: str,
    anterior: dict | None,
    nuevo: dict | None
):
    """
    Guarda la accion realizada sobre una categoria.

    Se ejecuta dentro de la misma transaccion
    que la operacion principal.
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
                'CATEGORIA',
                :registro,
                :accion,
                CAST(:anterior AS JSONB),
                CAST(:nuevo AS JSONB)
            )
        """),
        {
            "actor": actor_id,
            "registro": categoria_id,
            "accion": accion,
            "anterior": json.dumps(
                anterior, ensure_ascii=False
            ) if anterior is not None else None,
            "nuevo": json.dumps(
                nuevo, ensure_ascii=False
            ) if nuevo is not None else None
        }
    )


# ==========================================
# 3. LISTAR CATEGORIAS ACTIVAS
# ==========================================

@router.get("")
def listar_categorias(
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    """
    Disponible para usuarios autenticados.

    Solo devuelve categorias activas.
    """

    filas = db.execute(
        text("""
            SELECT
                id,
                nombre,
                descripcion
            FROM categorias
            WHERE activo = TRUE
            ORDER BY nombre
        """)
    ).mappings().all()

    return {
        "total": len(filas),
        "categorias": [dict(fila) for fila in filas]
    }


# ==========================================
# 4. LISTAR TODAS - SOLO ADMIN
# ==========================================

@router.get("/todas")
def listar_todas_categorias(
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Permite al administrador consultar
    categorias activas e inactivas.
    """

    filas = db.execute(
        text("""
            SELECT
                id,
                nombre,
                descripcion,
                activo
            FROM categorias
            ORDER BY nombre
        """)
    ).mappings().all()

    return {
        "total": len(filas),
        "categorias": [dict(fila) for fila in filas]
    }


# ==========================================
# 5. CREAR CATEGORIA - SOLO ADMIN
# ==========================================

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
def crear_categoria(
    datos: CategoriaCrear,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    try:
        resultado = db.execute(
            text("""
                INSERT INTO categorias (
                    nombre,
                    descripcion,
                    activo
                )
                VALUES (
                    :nombre,
                    :descripcion,
                    TRUE
                )
                RETURNING
                    id, nombre, descripcion, activo
            """),
            {
                "nombre": datos.nombre,
                "descripcion": datos.descripcion
            }
        )

        categoria = dict(
            resultado.mappings().one()
        )

        # Guardar quien creo la categoria.
        registrar_auditoria(
            db=db,
            actor_id=admin["id"],
            categoria_id=categoria["id"],
            accion="CREACION",
            anterior=None,
            nuevo=categoria
        )

        db.commit()

        return {
            "mensaje": "Categoria creada correctamente",
            "categoria": categoria
        }

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Ya existe una categoria con ese nombre"
        )


# ==========================================
# 6. MODIFICAR CATEGORIA - SOLO ADMIN
# ==========================================

@router.patch(
    "/{categoria_id}",
    dependencies=[Depends(validar_origen)]
)
def actualizar_categoria(
    categoria_id: int,
    datos: CategoriaActualizar,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    campos = datos.model_fields_set

    if not campos:
        raise HTTPException(
            status_code=422,
            detail="Debes indicar al menos un campo"
        )

    if "nombre" in campos and datos.nombre is None:
        raise HTTPException(
            status_code=422,
            detail="El nombre no puede ser nulo"
        )

    # Bloquear la fila mientras se modifica.
    fila = db.execute(
        text("""
            SELECT id, nombre, descripcion, activo
            FROM categorias
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": categoria_id}
    ).mappings().first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail="Categoria no encontrada"
        )

    anterior = dict(fila)

    # Solo modificar los campos recibidos.
    nombre = (
        datos.nombre
        if "nombre" in campos
        else anterior["nombre"]
    )

    descripcion = (
        datos.descripcion
        if "descripcion" in campos
        else anterior["descripcion"]
    )

    nuevo = {
        **anterior,
        "nombre": nombre,
        "descripcion": descripcion
    }

    if nuevo == anterior:
        return {
            "mensaje": "No hubo cambios",
            "categoria": anterior
        }

    try:
        db.execute(
            text("""
                UPDATE categorias
                SET nombre = :nombre,
                    descripcion = :descripcion
                WHERE id = :id
            """),
            {
                "nombre": nombre,
                "descripcion": descripcion,
                "id": categoria_id
            }
        )

        registrar_auditoria(
            db=db,
            actor_id=admin["id"],
            categoria_id=categoria_id,
            accion="ACTUALIZACION",
            anterior=anterior,
            nuevo=nuevo
        )

        db.commit()

        return {
            "mensaje": "Categoria actualizada",
            "categoria": nuevo
        }

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Ya existe una categoria con ese nombre"
        )


# ==========================================
# 7. ACTIVAR / DESACTIVAR CATEGORIA
# ==========================================

@router.patch(
    "/{categoria_id}/estado",
    dependencies=[Depends(validar_origen)]
)
def cambiar_estado_categoria(
    categoria_id: int,
    datos: CategoriaEstado,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    fila = db.execute(
        text("""
            SELECT id, nombre, descripcion, activo
            FROM categorias
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": categoria_id}
    ).mappings().first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail="Categoria no encontrada"
        )

    anterior = dict(fila)

    if anterior["activo"] == datos.activo:
        return {
            "mensaje": "La categoria ya tiene ese estado",
            "categoria": anterior
        }

    nuevo = {
        **anterior,
        "activo": datos.activo
    }

    db.execute(
        text("""
            UPDATE categorias
            SET activo = :activo
            WHERE id = :id
        """),
        {
            "activo": datos.activo,
            "id": categoria_id
        }
    )

    accion = (
        "ACTIVACION"
        if datos.activo
        else "DESACTIVACION"
    )

    registrar_auditoria(
        db=db,
        actor_id=admin["id"],
        categoria_id=categoria_id,
        accion=accion,
        anterior=anterior,
        nuevo=nuevo
    )

    db.commit()

    return {
        "mensaje": "Estado actualizado correctamente",
        "categoria": nuevo
    }
