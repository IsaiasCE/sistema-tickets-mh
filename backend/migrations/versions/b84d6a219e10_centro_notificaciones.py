"""Centro de notificaciones para eventos futuros del historial."""
from alembic import op
import sqlalchemy as sa

revision = "b84d6a219e10"
down_revision = "9c3f1d2e4a67"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notificaciones",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("destinatario_id", sa.BigInteger(), sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ticket_id", sa.BigInteger(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("historial_id", sa.BigInteger(), sa.ForeignKey("historial_ticket.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tipo", sa.String(40), nullable=False),
        sa.Column("titulo", sa.String(120), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("leido_en", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("destinatario_id", "historial_id", name="uq_notificacion_destinatario_evento"),
    )
    op.create_index("ix_notificaciones_destinatario_fecha", "notificaciones", ["destinatario_id", "creado_en", "id"])
    op.create_index("ix_notificaciones_no_leidas", "notificaciones", ["destinatario_id", "id"], postgresql_where=sa.text("leido_en IS NULL"))
    # El trigger se instala al migrar: no recorre ni inventa eventos anteriores.
    op.execute("""
        CREATE FUNCTION crear_notificaciones_historial() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            ticket_actual tickets%ROWTYPE;
            nombre_evento varchar(120);
        BEGIN
            SELECT * INTO ticket_actual FROM tickets WHERE id = NEW.ticket_id;
            IF NOT FOUND THEN RETURN NEW; END IF;

            nombre_evento := CASE NEW.accion
                WHEN 'CREACION' THEN 'Nuevo ticket creado'
                WHEN 'ASIGNACION' THEN 'Ticket asignado a ti'
                WHEN 'CAMBIO_TECNICO' THEN 'Ticket reasignado a ti'
                WHEN 'CAMBIO_ESTADO' THEN 'Estado del ticket actualizado'
                WHEN 'MENSAJE_PUBLICO' THEN 'Nuevo mensaje en el ticket'
                WHEN 'NOTA_INTERNA' THEN 'Nueva nota interna en el ticket'
                WHEN 'SOLUCION_PROPUESTA' THEN 'Solución propuesta para tu ticket'
                WHEN 'SOLUCION_ACEPTADA' THEN 'Solución aceptada'
                WHEN 'SOLUCION_RECHAZADA' THEN 'Solución rechazada'
                WHEN 'SOLICITUD_REASIGNACION' THEN 'Nueva solicitud de reasignación'
                WHEN 'REASIGNACION_APROBADA' THEN 'Solicitud de reasignación aprobada'
                WHEN 'REASIGNACION_RECHAZADA' THEN 'Solicitud de reasignación rechazada'
                ELSE NULL
            END;
            IF nombre_evento IS NULL THEN RETURN NEW; END IF;
            -- La asignación y las soluciones registran además CAMBIO_ESTADO.
            IF NEW.accion = 'CAMBIO_ESTADO' AND NEW.valor_nuevo IN
                ('ASIGNADO', 'SOLUCION_PROPUESTA', 'CERRADO', 'REABIERTO') THEN
                RETURN NEW;
            END IF;

            INSERT INTO notificaciones (destinatario_id, ticket_id, historial_id, tipo, titulo)
            SELECT DISTINCT candidatos.id, NEW.ticket_id, NEW.id, NEW.accion, nombre_evento
            FROM (
                SELECT ur.usuario_id AS id
                FROM usuarios_roles ur JOIN roles r ON r.id = ur.rol_id
                WHERE r.codigo = 'ADMIN' AND NEW.accion IN
                    ('CREACION', 'NOTA_INTERNA', 'SOLICITUD_REASIGNACION')
                UNION
                SELECT ticket_actual.creado_por_id
                WHERE NEW.accion IN ('CAMBIO_ESTADO', 'MENSAJE_PUBLICO', 'SOLUCION_PROPUESTA')
                UNION
                SELECT ticket_actual.asignado_a_id
                WHERE NEW.accion IN ('ASIGNACION', 'CAMBIO_TECNICO', 'MENSAJE_PUBLICO',
                    'SOLUCION_ACEPTADA', 'SOLUCION_RECHAZADA', 'REASIGNACION_RECHAZADA')
                UNION
                SELECT solicitud.solicitado_por_id FROM (
                    SELECT s.solicitado_por_id FROM solicitudes_reasignacion s
                    WHERE NEW.accion = 'REASIGNACION_APROBADA'
                      AND s.ticket_id = NEW.ticket_id AND s.estado = 'APROBADA'
                      AND s.revisado_por_id = NEW.actor_id
                    ORDER BY s.revisado_en DESC, s.id DESC LIMIT 1
                ) solicitud
            ) AS candidatos
            JOIN usuarios u ON u.id = candidatos.id AND u.activo = TRUE
            WHERE candidatos.id IS NOT NULL AND candidatos.id <> NEW.actor_id
            ON CONFLICT ON CONSTRAINT uq_notificacion_destinatario_evento DO NOTHING;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER trg_notificaciones_historial
        AFTER INSERT ON historial_ticket
        FOR EACH ROW EXECUTE FUNCTION crear_notificaciones_historial()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER trg_notificaciones_historial ON historial_ticket")
    op.execute("DROP FUNCTION crear_notificaciones_historial()")
    op.drop_index("ix_notificaciones_no_leidas", table_name="notificaciones")
    op.drop_index("ix_notificaciones_destinatario_fecha", table_name="notificaciones")
    op.drop_table("notificaciones")
