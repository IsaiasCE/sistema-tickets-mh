"""Encolar correo solo para respuestas públicas nuevas."""
from alembic import op

revision = "f3c8a17d502e"
down_revision = "e7a42c9d810b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION encolar_correo_ticket() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.tipo = 'MENSAJE_PUBLICO'
               AND EXISTS (SELECT 1 FROM usuarios u WHERE u.id = NEW.destinatario_id
                           AND u.email_alertas_tickets AND u.correo_verificado_en IS NOT NULL) THEN
                INSERT INTO correos_ticket_pendientes (notificacion_id) VALUES (NEW.id)
                ON CONFLICT (notificacion_id) DO NOTHING;
            END IF;
            RETURN NEW;
        END; $$
    """)


def downgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION encolar_correo_ticket() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM usuarios u WHERE u.id = NEW.destinatario_id
                       AND u.email_alertas_tickets AND u.correo_verificado_en IS NOT NULL) THEN
                INSERT INTO correos_ticket_pendientes (notificacion_id) VALUES (NEW.id)
                ON CONFLICT (notificacion_id) DO NOTHING;
            END IF;
            RETURN NEW;
        END; $$
    """)
