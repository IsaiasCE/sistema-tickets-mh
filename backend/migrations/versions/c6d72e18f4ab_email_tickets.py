"""Cola durable y preferencia para avisos de tickets por correo."""
from alembic import op
import sqlalchemy as sa

revision = "c6d72e18f4ab"
down_revision = "b84d6a219e10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("email_alertas_tickets", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.create_table(
        "correos_ticket_pendientes",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("notificacion_id", sa.BigInteger(), sa.ForeignKey("notificaciones.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("estado", sa.String(20), server_default="PENDIENTE", nullable=False),
        sa.Column("intentos", sa.Integer(), server_default="0", nullable=False),
        sa.Column("proximo_intento_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("procesado_en", sa.DateTime(timezone=True)),
        sa.Column("ultimo_error", sa.String(80)),
    )
    op.create_index("ix_correos_ticket_pendientes", "correos_ticket_pendientes", ["proximo_intento_en", "id"], postgresql_where=sa.text("estado = 'PENDIENTE'"))
    op.execute("""
        CREATE FUNCTION encolar_correo_ticket() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM usuarios u WHERE u.id = NEW.destinatario_id
                       AND u.email_alertas_tickets AND u.correo_verificado_en IS NOT NULL) THEN
                INSERT INTO correos_ticket_pendientes (notificacion_id) VALUES (NEW.id)
                ON CONFLICT (notificacion_id) DO NOTHING;
            END IF;
            RETURN NEW;
        END; $$
    """)
    op.execute("""
        CREATE TRIGGER trg_encolar_correo_ticket AFTER INSERT ON notificaciones
        FOR EACH ROW EXECUTE FUNCTION encolar_correo_ticket()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER trg_encolar_correo_ticket ON notificaciones")
    op.execute("DROP FUNCTION encolar_correo_ticket()")
    op.drop_index("ix_correos_ticket_pendientes", table_name="correos_ticket_pendientes")
    op.drop_table("correos_ticket_pendientes")
    op.drop_column("usuarios", "email_alertas_tickets")
