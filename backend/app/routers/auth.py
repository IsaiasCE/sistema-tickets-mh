
import secrets
import hashlib
import math
from typing import Any
from datetime import datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
    status
)
from pydantic import BaseModel, EmailStr, Field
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
from app.core.account_links import consumir_enlace, emitir_enlace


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
    contrasena: Any


# DATOS PARA CAMBIAR CONTRASENA
class CambioPassword(BaseModel):
    actual: Any
    nueva: Any


class SolicitudEnlace(BaseModel):
    correo_electronico: EmailStr


class ConfirmacionEnlace(BaseModel):
    token: Any
    tipo: Any
    nueva: Any


def _limitar_solicitud(db: Session, clave: str, maximo: int) -> bool:
    clave_hash = hashlib.sha256(clave.encode("utf-8")).hexdigest()
    intentos = db.scalar(text("""
        INSERT INTO limites_correo (clave_hash, ventana_desde, intentos)
        VALUES (:clave, NOW(), 1)
        ON CONFLICT (clave_hash) DO UPDATE SET
            ventana_desde = CASE WHEN limites_correo.ventana_desde < NOW() - INTERVAL '1 hour'
                THEN NOW() ELSE limites_correo.ventana_desde END,
            intentos = CASE WHEN limites_correo.ventana_desde < NOW() - INTERVAL '1 hour'
                THEN 1 ELSE limites_correo.intentos + 1 END
        RETURNING intentos
    """), {"clave": clave_hash})
    return intentos <= maximo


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
    clave = hashlib.sha256(f"login:{correo}".encode("utf-8")).hexdigest()
    db.execute(text("""
        INSERT INTO bloqueos_login (clave_hash, ventana_desde, intentos)
        VALUES (:clave, NOW(), 0) ON CONFLICT (clave_hash) DO NOTHING
    """), {"clave": clave})
    limite = db.execute(text("""
        SELECT intentos, ventana_desde, bloqueado_hasta
        FROM bloqueos_login WHERE clave_hash = :clave FOR UPDATE
    """), {"clave": clave}).mappings().one()
    ahora = datetime.now(timezone.utc)
    bloqueado_hasta = limite["bloqueado_hasta"]
    if bloqueado_hasta and bloqueado_hasta > ahora:
        segundos = max(1, math.ceil((bloqueado_hasta - ahora).total_seconds()))
        db.commit()
        raise HTTPException(status_code=429, detail="Demasiados intentos. Probá de nuevo en una hora.",
                            headers={"Retry-After": str(segundos)})

    # Buscar usuario por correo.
    usuario = db.execute(
        text("""
            SELECT
                id,
                password_hash,
                activo,
                debe_cambiar_password,
                correo_verificado_en
            FROM usuarios
            WHERE LOWER(correo_electronico) = :correo
        """),
        {"correo": correo}
    ).mappings().first()

    # Mismo error para cuentas inexistentes,
    # desactivadas o con contrasena incorrecta.
    hash_actual = usuario["password_hash"] if usuario else HASH_FICTICIO
    password_valido = isinstance(datos.contrasena, str) and bool(datos.contrasena) and verificar_password(
        datos.contrasena, hash_actual
    )
    if not usuario or not usuario["activo"] or usuario["correo_verificado_en"] is None or not password_valido:
        ventana = limite["ventana_desde"]
        intentos = 1 if ventana <= ahora - timedelta(hours=1) else limite["intentos"] + 1
        desde = ahora if intentos == 1 else ventana
        bloqueo = ahora + timedelta(hours=1) if intentos >= 5 else None
        db.execute(text("""
            UPDATE bloqueos_login SET intentos = :intentos, ventana_desde = :desde,
                bloqueado_hasta = :bloqueo WHERE clave_hash = :clave
        """), {"intentos": intentos, "desde": desde, "bloqueo": bloqueo, "clave": clave})
        db.commit()
        if bloqueo:
            raise HTTPException(status_code=429, detail="Demasiados intentos. Probá de nuevo en una hora.",
                                headers={"Retry-After": "3600"})
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")

    db.execute(text("DELETE FROM bloqueos_login WHERE clave_hash = :clave"), {"clave": clave})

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


@router.post("/request-access-link", dependencies=[Depends(validar_origen)])
def solicitar_enlace(datos: SolicitudEnlace, request: Request, db: Session = Depends(get_db)):
    """Respuesta identica para correos existentes, desconocidos e inactivos."""
    respuesta = {"mensaje": "Si la cuenta está activa, se procesará la solicitud de enlace"}
    correo = str(datos.correo_electronico).lower()
    ip = request.client.host if request.client else "desconocida"
    permitido = _limitar_solicitud(db, f"ip:{ip}", 10)
    permitido = _limitar_solicitud(db, f"correo:{correo}", 3) and permitido
    db.commit()  # Los límites se conservan incluso cuando no existe la cuenta.
    if not permitido:
        return respuesta
    usuario = db.execute(text("""
        SELECT id, correo_electronico, activo, correo_verificado_en
        FROM usuarios WHERE LOWER(correo_electronico) = :correo FOR UPDATE
    """), {"correo": correo}).mappings().first()
    if not usuario or not usuario["activo"]:
        return respuesta
    tipo = "RESET" if usuario["correo_verificado_en"] else "VERIFICACION"
    try:
        emitir_enlace(db, usuario["id"], usuario["correo_electronico"], tipo)
        db.commit()
    except Exception:
        db.rollback()
    return respuesta


@router.post("/complete-access-link", dependencies=[Depends(validar_origen)])
def completar_enlace(datos: ConfirmacionEnlace, response: Response, db: Session = Depends(get_db)):
    if (not isinstance(datos.token, str) or not 32 <= len(datos.token) <= 128
            or datos.tipo not in ("VERIFICACION", "RESET")
            or not isinstance(datos.nueva, str) or not 12 <= len(datos.nueva) <= 128):
        raise HTTPException(status_code=422, detail="Enlace o contraseña inválidos")
    fila = consumir_enlace(db, datos.token, datos.tipo)
    nuevo_hash = generar_hash(datos.nueva)
    db.execute(text("""
        UPDATE usuarios SET password_hash = :hash, debe_cambiar_password = FALSE,
            correo_verificado_en = CASE WHEN :tipo = 'VERIFICACION' THEN NOW()
                ELSE correo_verificado_en END, actualizado_en = NOW()
        WHERE id = :id
    """), {"hash": nuevo_hash, "tipo": datos.tipo, "id": fila["usuario_id"]})
    db.execute(text("""
        UPDATE enlaces_acceso SET usado_en = NOW()
        WHERE usuario_id = :id AND usado_en IS NULL
    """), {"id": fila["usuario_id"]})
    db.execute(text("""
        UPDATE sesiones_usuario SET revocado_en = NOW()
        WHERE usuario_id = :id AND revocado_en IS NULL
    """), {"id": fila["usuario_id"]})
    db.execute(text("""
        INSERT INTO auditoria_usuarios (actor_id, usuario_id, accion, detalle)
        VALUES (:id, :id, :accion, 'Enlace de un solo uso confirmado')
    """), {"id": fila["usuario_id"], "accion": "VERIFICACION_CORREO" if datos.tipo == "VERIFICACION" else "PASSWORD_ACTUALIZADA"})
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"mensaje": "Contraseña establecida. Ya podés iniciar sesión"}


# 2. CONSULTAR MI PERFIL
@router.get("/me")
def mi_perfil(
    response: Response,
    usuario: dict = Depends(obtener_usuario_actual)
):
    response.headers["Cache-Control"] = "no-store"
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
    if (not isinstance(datos.actual, str) or not datos.actual
            or not isinstance(datos.nueva, str) or not 12 <= len(datos.nueva) <= 128):
        raise HTTPException(status_code=422, detail="Contraseña inválida")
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
