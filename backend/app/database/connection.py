
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from app.core.config import settings


# Construir la URL de conexion.
# URL.create permite manejar contrasenas
# que contienen caracteres especiales.
database_url = URL.create(
    drivername="postgresql+psycopg",
    username=settings.db_user,
    password=settings.db_password,
    host=settings.db_host,
    port=settings.db_port,
    database=settings.db_name
)


# Crear el motor de conexion PostgreSQL.
engine = create_engine(
    database_url,
    pool_pre_ping=True,
    echo=False
)


# Crear sesiones para ejecutar consultas.
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False
)


def get_db():
    """
    Proporciona una sesion de base de datos
    y la cierra al finalizar su uso.
    """
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
