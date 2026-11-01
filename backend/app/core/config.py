
from pathlib import Path

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict
)

# Ruta principal del backend.
BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """
    Configuracion general del sistema.
    Los valores se obtienen del archivo .env.
    """

    # Configuracion PostgreSQL
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str
    db_user: str
    db_password: str

    # Dominios de correo autorizados.
    # Inicialmente utilizaremos Gmail.
    allowed_email_domains: str = "gmail.com"

    attachment_storage_dir: str = "storage/private"

    # Configuracion de las sesiones.
    session_hours: int = 12
    session_cookie_secure: bool = False

    # file guarda el mensaje solo en el servidor local; smtp entrega correo real.
    email_mode: str = "file"
    email_outbox_dir: str = "storage/private/mail_outbox"
    email_from: str = "Sistema de Tickets <no-reply@localhost>"
    frontend_base_url: str = "tampa-instant-joel-assist.trycloudflare.com"
    access_link_minutes: int = 30
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_ssl: bool = False
    ticket_email_max_per_minute: int = 5
    ticket_email_allow_local_url: bool = False

    # Origenes autorizados para realizar solicitudes.
    trusted_origins: str = (
        "http://127.0.0.1:8000,"
        "http://localhost:8000,"
        "http://127.0.0.1:5173,"
        "http://localhost:5173"
    )

    # Configuracion del archivo .env
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


# Instancia global de configuracion
settings = Settings()
