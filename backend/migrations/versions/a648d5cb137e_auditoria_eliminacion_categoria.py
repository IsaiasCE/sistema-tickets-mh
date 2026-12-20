"""Registrar la eliminación de categorías en la auditoría."""

from alembic import op

revision = "a648d5cb137e"
down_revision = "f3c8a17d502e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE auditoria_catalogos
        DROP CONSTRAINT IF EXISTS auditoria_catalogos_accion_check
    """)
    op.create_check_constraint(
        "auditoria_catalogos_accion_check",
        "auditoria_catalogos",
        "accion IN ('CREACION', 'ACTUALIZACION', 'ACTIVACION', 'DESACTIVACION')"
        " OR (entidad = 'CATEGORIA' AND accion = 'ELIMINACION')",
    )


def downgrade() -> None:
    op.drop_constraint("auditoria_catalogos_accion_check", "auditoria_catalogos", type_="check")
    # Mantener las eliminaciones históricas y restringir nuevas escrituras.
    op.execute("""
        ALTER TABLE auditoria_catalogos ADD CONSTRAINT auditoria_catalogos_accion_check
        CHECK (accion IN ('CREACION', 'ACTUALIZACION', 'ACTIVACION', 'DESACTIVACION'))
        NOT VALID
    """)
