
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
    status
)
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    generar_hash,
    verificar_password
)
from app.core.auth import (
    NOMBRE_COOKIE,
    calcular_hash_token,
    obtener_usuario_actual,
    validar_origen
)
from app.database.connection import get_db


router = APIRouter(
    prefix="/api/auth",
    tags=["Autenticacion"]
)

# Hash ficticio para reducir diferencias de tiempo
# cuando se intenta ingresar un correo inexistente.
HASH_FICTICIO = generar_hash(
    "CuentaFicticiaNoUtilizable123!"
)


# DATOS QUE RECIBIMOS EN EL LOGIN
class Credenciales(BaseModel):
    correo_electronico: str = Field(
        min_length=5,
        max_length=150
    )
    contrasena: str = Field(min_length=1)


# DATOS PARA CAMBIAR CONTRASENA
class CambioPassword(BaseModel):
    actual: str = Field(min_length=1)
    nueva: str = Field(
        min_length=12,
        max_length=128
    )


# 1. INICIAR SESION
@router.post(
    "/login",
    dependencies=[Depends(validar_origen)]
)
def iniciar_sesion(
    datos: Credenciales,
    response: Response,
    db: Session = Depends(get_db)
):
    correo = datos.correo_electronico.strip().lower()

    # Buscar usuario por correo.
    usuario = db.execute(
        text("""
            SELECT
                id,
                password_hash,
                activo,
                debe_cambiar_password
            FROM usuarios
            WHERE LOWER(correo_electronico) = :correo
        """),
        {"correo": correo}
    ).mappings().first()

    # Mismo error para cuentas inexistentes,
    # desactivadas o con contrasena incorrecta.
    if not usuario:
        verificar_password(
            datos.contrasena, HASH_FICTICIO
        )
        raise HTTPException(
            status_code=401,
            detail="Credenciales incorrectas"
        )

    if not usuario["activo"] or not verificar_password(
        datos.contrasena, usuario["password_hash"]
    ):
        raise HTTPException(
            status_code=401,
            detail="Credenciales incorrectas"
        )

    # Crear token aleatorio criptograficamente seguro.
    token = secrets.token_urlsafe(32)

    # Solo almacenamos su hash en PostgreSQL.
    token_hash = calcular_hash_token(token)

    # Duracion de la sesion.
    duracion = settings.session_hours * 3600
    expira = datetime.now(timezone.utc) + timedelta(
        seconds=duracion
    )

    # Guardar sesion.
    db.execute(
        text("""
            INSERT INTO sesiones_usuario (
                usuario_id,
                token_hash,
                expira_en
            )
            VALUES (
                :usuario_id,
                :token_hash,
                :expira_en
            )
        """),
        {
            "usuario_id": usuario["id"],
            "token_hash": token_hash,
            "expira_en": expira
        }
    )

    # Registrar ultimo acceso.
    db.execute(
        text("""
            UPDATE usuarios
            SET ultimo_acceso = NOW()
            WHERE id = :usuario_id
        """),
        {"usuario_id": usuario["id"]}
    )

    db.commit()

    # Guardar token en cookie protegida.
    response.set_cookie(
        key=NOMBRE_COOKIE,
        value=token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
        max_age=duracion,
        path="/"
    )

    return {
        "mensaje": "Inicio de sesion correcto",
        "debe_cambiar_password":
            usuario["debe_cambiar_password"]
    }


# 2. CONSULTAR MI PERFIL
@router.get("/me")
def mi_perfil(
    usuario: dict = Depends(obtener_usuario_actual)
):
    return usuario


# 3. CERRAR SESION
@router.post(
    "/logout",
    dependencies=[Depends(validar_origen)]
)
def cerrar_sesion(
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    token = request.cookies.get(NOMBRE_COOKIE)

    if token:
        db.execute(
            text("""
                UPDATE sesiones_usuario
                SET revocado_en = NOW()
                WHERE token_hash = :token_hash
                  AND revocado_en IS NULL
            """),
            {"token_hash": calcular_hash_token(token)}
        )
        db.commit()

    # Eliminar cookie del navegador.
    response.delete_cookie(
        key=NOMBRE_COOKIE,
        path="/"
    )

    return {"mensaje": "Sesion cerrada correctamente"}


# 4. CAMBIAR CONTRASENA
@router.post(
    "/change-password",
    dependencies=[Depends(validar_origen)]
)
def cambiar_password(
    datos: CambioPassword,
    request: Request,
    usuario: dict = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db)
):
    # Recuperar hash actual.
    hash_actual = db.scalar(
        text("""
            SELECT password_hash
            FROM usuarios
            WHERE id = :usuario_id
        """),
        {"usuario_id": usuario["id"]}
    )

    if not hash_actual or not verificar_password(
        datos.actual, hash_actual
    ):
        raise HTTPException(
            status_code=400,
            detail="Contrasena actual incorrecta"
        )

    if datos.nueva == datos.actual:
        raise HTTPException(
            status_code=400,
            detail="La nueva contrasena debe ser diferente"
        )

    nuevo_hash = generar_hash(datos.nueva)

    # Actualizar contrasena y desactivar
    # el cambio obligatorio.
    db.execute(
        text("""
            UPDATE usuarios
            SET password_hash = :nuevo_hash,
                debe_cambiar_password = FALSE,
                actualizado_en = NOW()
            WHERE id = :usuario_id
        """),
        {
            "nuevo_hash": nuevo_hash,
            "usuario_id": usuario["id"]
        }
    )

    # Invalidar otras sesiones de este usuario.
    token_actual = request.cookies[NOMBRE_COOKIE]

    db.execute(
        text("""
            UPDATE sesiones_usuario
            SET revocado_en = NOW()
            WHERE usuario_id = :usuario_id
              AND token_hash <> :token_actual
              AND revocado_en IS NULL
        """),
        {
            "usuario_id": usuario["id"],
            "token_actual":
                calcular_hash_token(token_actual)
        }
    )

    db.commit()

    return {
        "mensaje": "Contrasena actualizada correctamente"
    }
