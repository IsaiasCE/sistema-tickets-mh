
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

    # Origenes autorizados para realizar solicitudes.
    trusted_origins: str = (
        "http://127.0.0.1:8000,"
        "http://localhost:8000"
    )

    # Configuracion del archivo .env
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


# Instancia global de configuracion
settings = Settings()
