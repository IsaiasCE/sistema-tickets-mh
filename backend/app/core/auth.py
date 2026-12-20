
import hashlib
from urllib.parse import urlsplit

from fastapi import (
    Depends,
    HTTPException,
    Request,
    status
)
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.connection import get_db


# Nombre de la cookie que guardara el navegador.
NOMBRE_COOKIE = "mh_session"


def calcular_hash_token(token: str) -> str:
    """
    Genera el hash SHA-256 del token de sesion.
    PostgreSQL guarda el hash, no el token original.
    """
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def validar_origen(request: Request):
    """
    Proteccion CSRF para peticiones que modifican datos.

    Comprueba Origin y, cuando no esta disponible,
    utiliza Referer.
    """
    origen = request.headers.get("origin")

    if not origen:
        referer = request.headers.get("referer")

        if referer:
            partes = urlsplit(referer)
            origen = f"{partes.scheme}://{partes.netloc}"

    permitidos = {
        url.strip().rstrip("/")
        for url in settings.trusted_origins.split(",")
        if url.strip()
    }

    if origen not in permitidos:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origen de solicitud no autorizado"
        )


def obtener_usuario_actual(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Identifica al usuario por su cookie de sesion.
    Comprueba:
    - Que exista la sesion.
    - Que no haya expirado.
    - Que no este revocada.
    - Que el usuario siga activo.
    """
    token = request.cookies.get(NOMBRE_COOKIE)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No has iniciado sesion"
        )

    token_hash = calcular_hash_token(token)

    usuario = db.execute(
        text("""
            SELECT
                u.id,
                u.nombre_completo,
                u.correo_electronico,
                u.debe_cambiar_password,
                u.puesto_id,
                p.nombre AS puesto_nombre,
                a.nombre AS area_nombre
            FROM sesiones_usuario s
            JOIN usuarios u ON u.id = s.usuario_id
            LEFT JOIN puestos p ON p.id = u.puesto_id
            LEFT JOIN areas a ON a.id = p.area_id
            WHERE s.token_hash = :token_hash
              AND s.revocado_en IS NULL
              AND s.expira_en > NOW()
              AND u.activo = TRUE
              AND u.correo_verificado_en IS NOT NULL
        """),
        {"token_hash": token_hash}
    ).mappings().first()

    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesion invalida o expirada"
        )

    # Recuperar los roles del usuario.
    roles = db.execute(
        text("""
            SELECT r.codigo
            FROM roles r
            JOIN usuarios_roles ur ON ur.rol_id = r.id
            WHERE ur.usuario_id = :usuario_id
            ORDER BY r.codigo
        """),
        {"usuario_id": usuario["id"]}
    ).scalars().all()

    return {
        **dict(usuario),
        "roles": roles
    }


def requerir_password_actualizado(
    usuario: dict = Depends(obtener_usuario_actual)
):
    """
    Dependencia para futuras rutas protegidas.

    Impide operar en el sistema mientras el usuario
    deba cambiar su contrasena inicial.
    """
    if usuario["debe_cambiar_password"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Debes cambiar tu contrasena inicial"
        )

    return usuario
