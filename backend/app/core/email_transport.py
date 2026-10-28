"""Entrega de correo para enlaces de acceso y avisos de tickets."""
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

from app.core.config import BASE_DIR, settings


class ErrorAntesDeEnviar(Exception):
    """El servidor aún no recibió el mensaje; es seguro reintentar."""


def entregar(mensaje: EmailMessage) -> None:
    if settings.email_mode == "file":
        carpeta = Path(settings.email_outbox_dir)
        if not carpeta.is_absolute():
            carpeta = BASE_DIR / carpeta
        carpeta.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (carpeta / f"{secrets.token_hex(16)}.eml").open("x", encoding="utf-8") as archivo:
            archivo.write(mensaje.as_string())
        return
    if settings.email_mode != "smtp" or not settings.smtp_host:
        raise ErrorAntesDeEnviar("Transporte SMTP no configurado")
    envio_iniciado = False
    try:
        if settings.smtp_ssl:
            smtp = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10,
                                    context=ssl.create_default_context())
        else:
            smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
        with smtp:
            if not settings.smtp_ssl:
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            # Cualquier error a partir de aquí puede ser ambiguo: no reintentar.
            envio_iniciado = True
            smtp.send_message(mensaje)
    except (smtplib.SMTPException, OSError):
        # El llamador no conoce en qué fase ocurrió el error hasta comprobar
        # la bandera que se establece justo antes de enviar los datos.
        if not envio_iniciado:
            raise ErrorAntesDeEnviar("Fallo antes de transmitir el mensaje") from None
        raise
