"""Enlaces de acceso y verificacion de correo.

Los usuarios existentes conservan acceso: su correo se considera verificado
al migrar. Las cuentas nuevas empiezan sin verificar.
"""
from alembic import op
import sqlalchemy as sa

revision = "9c3f1d2e4a67"
down_revision = "7d41bd1cd569"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("chk_auditoria_usuarios_accion", "auditoria_usuarios", type_="check")
    op.create_check_constraint(
        "chk_auditoria_usuarios_accion", "auditoria_usuarios",
        "accion IN ('CREACION', 'ACTIVACION', 'DESACTIVACION', 'ACTUALIZACION', 'RESET_PASSWORD', 'VERIFICACION_CORREO', 'PASSWORD_ACTUALIZADA')",
    )
    op.add_column("usuarios", sa.Column("correo_verificado_en", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE usuarios SET correo_verificado_en = NOW()")
    op.create_table(
        "enlaces_acceso",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("usuario_id", sa.BigInteger(), sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("correo_destino", sa.String(150), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usado_en", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("tipo IN ('VERIFICACION', 'RESET')", name="ck_enlaces_acceso_tipo"),
    )
    op.create_index("ix_enlaces_acceso_usuario_tipo", "enlaces_acceso", ["usuario_id", "tipo", "creado_en"])
    op.create_table(
        "limites_correo",
        sa.Column("clave_hash", sa.String(64), primary_key=True),
        sa.Column("ventana_desde", sa.DateTime(timezone=True), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_constraint("chk_auditoria_usuarios_accion", "auditoria_usuarios", type_="check")
    op.create_check_constraint(
        "chk_auditoria_usuarios_accion", "auditoria_usuarios",
        "accion IN ('CREACION', 'ACTIVACION', 'DESACTIVACION', 'ACTUALIZACION', 'RESET_PASSWORD')",
    )
    op.drop_table("limites_correo")
    op.drop_index("ix_enlaces_acceso_usuario_tipo", table_name="enlaces_acceso")
    op.drop_table("enlaces_acceso")
    op.drop_column("usuarios", "correo_verificado_en")
