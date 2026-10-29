"""Bloqueo temporal de inicio de sesión después de errores consecutivos."""
from alembic import op
import sqlalchemy as sa

revision = "e7a42c9d810b"
down_revision = "c6d72e18f4ab"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bloqueos_login",
        sa.Column("clave_hash", sa.String(64), primary_key=True),
        sa.Column("ventana_desde", sa.DateTime(timezone=True), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bloqueado_hasta", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("bloqueos_login")
