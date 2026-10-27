
from sqlalchemy import text

from app.database.connection import engine


def test_conexion_base_pruebas():
    """
    Verifica que:
    1. Estamos en ticketflow_test.
    2. Las tablas principales existen.
    """

    with engine.connect() as conexion:

        # Verificar el nombre real.
        nombre = conexion.scalar(
            text("SELECT current_database()")
        )

        assert nombre == "ticketflow_test"

        # Verificar que la estructura fue restaurada.
        tablas = conexion.execute(
            text("""
                SELECT
                    to_regclass('public.usuarios'),
                    to_regclass('public.tickets'),
                    to_regclass('public.mensajes_ticket'),
                    to_regclass('public.historial_ticket')
            """)
        ).one()

        # Todas deben existir.
        assert all(tabla is not None for tabla in tablas)
