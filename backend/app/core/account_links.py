"""Enlaces de un solo uso. Nunca se registra ni devuelve el token original."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import quote
from unicodedata import normalize

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.email_transport import entregar


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def enviar_enlace(correo: str, tipo: str, token: str) -> None:
    if settings.email_mode not in {"file", "smtp"}:
        raise RuntimeError("El envio de correo no esta configurado")
    base = settings.frontend_base_url.rstrip("/")
    if not base.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
        raise RuntimeError("FRONTEND_BASE_URL debe ser HTTPS fuera de localhost")
    enlace = f"{base}/#/acceso?tipo={tipo.lower()}&token={quote(token)}"
    mensaje = EmailMessage()
    mensaje["From"] = settings.email_from
    mensaje["To"] = correo
    mensaje["Subject"] = "Verifica tu correo" if tipo == "VERIFICACION" else "Establece una nueva contraseña"
    contenido = (
        f"Abre este enlace para {'verificar tu correo y establecer tu contraseña' if tipo == 'VERIFICACION' else 'establecer una nueva contraseña'}:\n\n"
        f"{enlace}\n\nEl enlace vence en {settings.access_link_minutes} minutos y solo se puede usar una vez.\n"
        "Si no esperabas este mensaje, puedes ignorarlo.\n"
    )
    if settings.email_mode == "file":
        # Con 7bit el enlace queda íntegro al abrir el .eml en un editor.
        contenido = normalize("NFKD", contenido).encode("ascii", "ignore").decode("ascii")
        mensaje.set_content(contenido, cte="7bit")
    else:
        mensaje.set_content(contenido)
    entregar(mensaje)


def emitir_enlace(db: Session, usuario_id: int, correo: str, tipo: str, *, limite_segundos: int = 60) -> None:
    """El llamador confirma o revierte la transaccion tras el envio."""
    reciente = db.scalar(text("""
        SELECT EXISTS (SELECT 1 FROM enlaces_acceso
        WHERE usuario_id = :id AND tipo = :tipo
          AND creado_en > NOW() - (:segundos * INTERVAL '1 second'))
    """), {"id": usuario_id, "tipo": tipo, "segundos": limite_segundos})
    if reciente:
        raise HTTPException(status_code=429, detail="Esperá antes de solicitar otro enlace")
    token = secrets.token_urlsafe(32)
    db.execute(text("""
        UPDATE enlaces_acceso SET usado_en = NOW()
        WHERE usuario_id = :id AND usado_en IS NULL
    """), {"id": usuario_id})
    db.execute(text("""
        INSERT INTO enlaces_acceso (usuario_id, token_hash, tipo, correo_destino, expira_en)
        VALUES (:id, :hash, :tipo, :correo, :expira)
    """), {
        "id": usuario_id, "hash": token_hash(token), "tipo": tipo,
        "correo": correo,
        "expira": datetime.now(timezone.utc) + timedelta(minutes=settings.access_link_minutes),
    })
    enviar_enlace(correo, tipo, token)


def consumir_enlace(db: Session, token: str, tipo: str):
    # Bloquear el enlace y el usuario evita dos usos concurrentes.
    fila = db.execute(text("""
        SELECT e.id, e.usuario_id, e.correo_destino, u.correo_electronico,
               u.activo, u.correo_verificado_en
        FROM enlaces_acceso e JOIN usuarios u ON u.id = e.usuario_id
        WHERE e.token_hash = :hash AND e.tipo = :tipo
          AND e.usado_en IS NULL AND e.expira_en > NOW()
        FOR UPDATE OF e, u
    """), {"hash": token_hash(token), "tipo": tipo}).mappings().first()
    if not fila or not fila["activo"] or fila["correo_destino"].lower() != fila["correo_electronico"].lower():
        raise HTTPException(status_code=400, detail="Enlace inválido o vencido")
    if tipo == "RESET" and fila["correo_verificado_en"] is None:
        raise HTTPException(status_code=400, detail="El correo no está verificado")
    return fila
