
from logging.config import fileConfig

from alembic import context

# Reutilizamos la conexion PostgreSQL
# que ya utiliza nuestro backend.
from app.database.connection import engine


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# Por ahora no usamos autogeneracion:
# varias tablas actuales se administran
# mediante SQL y no modelos ORM completos.
target_metadata = None


def run_migrations_offline():
    """Generar migraciones SQL sin conectarse."""

    context.configure(
        url=engine.url.render_as_string(
            hide_password=False
        ),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"}
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Ejecutar migraciones en PostgreSQL."""

    with engine.connect() as connection:

        context.configure(
            connection=connection,
            target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
