
from fastapi import (
    APIRouter,
    HTTPException,
    status
)

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database.connection import engine


router = APIRouter(
    prefix="/api",
    tags=["Sistema"]
)


@router.get("/health")
def verificar_conexion():
    """
    Comprueba la conexion con PostgreSQL
    y cuenta las tablas existentes.

    Endpoint temporal de diagnostico local.
    """

    try:
        with engine.connect() as conexion:

            # Verificar que PostgreSQL responda.
            conexion.execute(text("SELECT 1"))

            # Contar las tablas del esquema public.
            resultado = conexion.execute(
                text("""
                    SELECT COUNT(*)
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_type = 'BASE TABLE'
                """)
            )

            total_tablas = resultado.scalar_one()

        return {
            "estado": "ok",
            "base_datos": "conectada",
            "tablas_detectadas": total_tablas
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo conectar con PostgreSQL"
        )
