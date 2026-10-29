"""Procesador separado de la cola de avisos; ejecutar una sola instancia."""
import argparse
import logging
import smtplib
import ssl
import time
from email.message import EmailMessage
from urllib.parse import urlencode, urlsplit, urlunsplit

from sqlalchemy import text

from app.core.config import settings
from app.core.email_transport import ErrorAntesDeEnviar, entregar
from app.database.connection import SessionLocal, engine

log = logging.getLogger(__name__)
MAX_INTENTOS = 3
PLAZO_ENVIO_INTERRUMPIDO_MINUTOS = 5


def enlace_ticket(ticket_id: int) -> str:
    partes = urlsplit(settings.frontend_base_url)
    local = partes.hostname in {"127.0.0.1", "localhost"}
    permitir_local = local and (settings.email_mode == "file" or settings.ticket_email_allow_local_url)
    if (local and not permitir_local) or (partes.scheme != "https" and not (partes.scheme == "http" and permitir_local)) \
            or not partes.netloc or partes.username or partes.password or partes.query or partes.fragment:
        raise ValueError("FRONTEND_BASE_URL debe ser HTTPS; HTTP local requiere modo de desarrollo")
    return urlunsplit((partes.scheme, partes.netloc, partes.path or "/", urlencode({"ticket": ticket_id}), ""))


def reclamar():
    with SessionLocal.begin() as db:
        return db.execute(text("""
            WITH siguiente AS (
              SELECT id FROM correos_ticket_pendientes
              WHERE estado = 'PENDIENTE' AND proximo_intento_en <= NOW()
              ORDER BY proximo_intento_en, id LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            UPDATE correos_ticket_pendientes c
            SET estado = 'ENVIANDO', intentos = intentos + 1,
                proximo_intento_en = NOW()
            FROM siguiente WHERE c.id = siguiente.id
            RETURNING c.id, c.notificacion_id, c.intentos
        """)).mappings().first()


def verificar_esquema() -> None:
    """Impedir entregas antes de instalar el trigger que encola solo mensajes públicos."""
    with SessionLocal() as db:
        definicion = db.scalar(text("""
            SELECT pg_get_functiondef(p.oid) FROM pg_proc p
            WHERE p.proname = 'encolar_correo_ticket'
              AND pg_get_function_identity_arguments(p.oid) = ''
        """))
    if not definicion or "NEW.tipo = 'MENSAJE_PUBLICO'" not in definicion:
        raise RuntimeError(
            "La migración de correo público no está aplicada. "
            "Respaldar la base y aplicar las migraciones antes de activar el worker."
        )


def marcar_envios_interrumpidos() -> int:
    """Una caída durante SMTP deja resultado incierto; nunca reenviar automáticamente."""
    with SessionLocal.begin() as db:
        resultado = db.execute(text("""
            UPDATE correos_ticket_pendientes
            SET estado = 'INCIERTO', ultimo_error = 'Proceso interrumpido durante entrega',
                procesado_en = NOW()
            WHERE estado = 'ENVIANDO'
              AND proximo_intento_en < NOW() - (:minutos * INTERVAL '1 minute')
        """), {"minutos": PLAZO_ENVIO_INTERRUMPIDO_MINUTOS})
        return resultado.rowcount


def destinatario(db, notificacion_id: int):
    return db.execute(text("""
        SELECT n.tipo, n.titulo, n.destinatario_id, h.actor_id,
               t.id AS ticket_id, t.numero, t.creado_por_id, t.asignado_a_id,
               actor.nombre_completo AS actor_nombre, m.contenido AS mensaje_publico,
               m.id AS mensaje_id, m.autor_id AS mensaje_autor_id,
               u.correo_electronico, u.activo, u.correo_verificado_en, u.email_alertas_tickets,
               EXISTS (SELECT 1 FROM usuarios_roles ur JOIN roles r ON r.id = ur.rol_id
                       WHERE ur.usuario_id = u.id AND r.codigo = 'ADMIN') AS admin,
               EXISTS (SELECT 1 FROM usuarios_roles ur JOIN roles r ON r.id = ur.rol_id
                       WHERE ur.usuario_id = u.id AND r.codigo = 'TECNICO') AS tecnico
        FROM notificaciones n JOIN usuarios u ON u.id = n.destinatario_id
        JOIN tickets t ON t.id = n.ticket_id JOIN historial_ticket h ON h.id = n.historial_id
        JOIN usuarios actor ON actor.id = h.actor_id
        LEFT JOIN mensajes_ticket m ON m.id = CASE
            WHEN h.accion = 'MENSAJE_PUBLICO' AND h.campo_modificado = 'mensaje_id'
                 AND h.valor_nuevo ~ '^[0-9]+$' THEN h.valor_nuevo::bigint
            ELSE NULL END AND m.ticket_id = t.id AND m.visibilidad = 'PUBLICO'
        WHERE n.id = :id
    """), {"id": notificacion_id}).mappings().first()


def puede_recibir(fila) -> bool:
    if not fila or fila["tipo"] != "MENSAJE_PUBLICO" or not fila["mensaje_id"] \
            or fila["mensaje_autor_id"] != fila["actor_id"] \
            or not fila["activo"] or not fila["correo_verificado_en"] \
            or not fila["email_alertas_tickets"] or fila["actor_id"] == fila["destinatario_id"]:
        return False
    es_tecnico = fila["tecnico"] and fila["asignado_a_id"] == fila["destinatario_id"]
    es_solicitante = fila["creado_por_id"] == fila["destinatario_id"]
    return fila["admin"] or es_tecnico or es_solicitante


def mensaje_para(fila) -> EmailMessage:
    mensaje = EmailMessage()
    mensaje["From"] = settings.email_from
    mensaje["To"] = fila["correo_electronico"]
    mensaje["Subject"] = (f"Nueva respuesta en {fila['numero']}" if fila["tipo"] == "MENSAJE_PUBLICO"
                          else f"Ticket {fila['numero']}: {fila['titulo']}")
    respuesta = (f"{fila['actor_nombre']} escribió:\n\n{fila['mensaje_publico']}\n\n"
                 if fila["tipo"] == "MENSAJE_PUBLICO" and fila["mensaje_publico"] else "")
    mensaje.set_content(
        f"{fila['titulo']}\nTicket {fila['numero']}\n\n"
        f"{respuesta}"
        f"Abrir ticket: {enlace_ticket(fila['ticket_id'])}\n\n"
        "El detalle está disponible únicamente al iniciar sesión en el sistema.\n"
        "Respondé desde el sistema; este correo no recibe respuestas.\n"
        "Puedes desactivar estas alertas en tu perfil.\n"
    )
    return mensaje


def finalizar(identificador: int, estado: str, error: str | None = None, intentos: int = 0):
    with SessionLocal.begin() as db:
        db.execute(text("""
            UPDATE correos_ticket_pendientes
            SET estado = CAST(:estado AS VARCHAR), ultimo_error = :error,
                procesado_en = CASE WHEN CAST(:estado AS VARCHAR) = 'PENDIENTE' THEN NULL ELSE NOW() END,
                proximo_intento_en = CASE WHEN CAST(:estado AS VARCHAR) = 'PENDIENTE'
                    THEN NOW() + (:demora * INTERVAL '1 minute') ELSE proximo_intento_en END
            WHERE id = :id AND estado = 'ENVIANDO'
        """), {"id": identificador, "estado": estado, "error": error,
               "demora": 2 ** intentos})


def procesar_uno() -> bool:
    tarea = reclamar()
    if not tarea:
        return False
    identificador = tarea["id"]
    try:
        with SessionLocal() as db:
            fila = destinatario(db, tarea["notificacion_id"])
        if not puede_recibir(fila):
            finalizar(identificador, "OMITIDO")
            return True
        mensaje = mensaje_para(fila)
        entregar(mensaje)
    except ErrorAntesDeEnviar:
        estado = "PENDIENTE" if tarea["intentos"] < MAX_INTENTOS else "FALLIDO"
        finalizar(identificador, estado, "Fallo antes del envío", tarea["intentos"])
        log.warning("Correo de ticket %s: fallo previo al envío; estado %s", identificador, estado)
    except ValueError:
        finalizar(identificador, "FALLIDO", "Configuración de URL inválida")
        log.error("Correo de ticket %s: URL de frontend inválida", identificador)
    except Exception:
        # SMTP puede haber aceptado DATA antes del error. Reintentar aquí
        # crearía correos duplicados, por eso queda pendiente de revisión manual.
        finalizar(identificador, "INCIERTO", "Entrega no confirmada")
        log.error("Correo de ticket %s: entrega no confirmada", identificador)
    else:
        finalizar(identificador, "ENVIADO")
        log.info("Correo de ticket %s enviado", identificador)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Envío de avisos de tickets pendientes")
    parser.add_argument("--once", action="store_true", help="Procesar como máximo un correo")
    parser.add_argument("--status", action="store_true", help="Mostrar conteos de cola, sin enviar")
    parser.add_argument("--check-smtp", action="store_true", help="Verificar conexión y autenticación, sin enviar")
    parser.add_argument("--live", action="store_true", help="Autorizar entrega SMTP real")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.status:
        with engine.connect() as conexion:
            libre = conexion.scalar(text("SELECT pg_try_advisory_lock(1904705201)"))
            if libre:
                conexion.execute(text("SELECT pg_advisory_unlock(1904705201)"))
            print("worker=" + ("sin instancia activa" if libre else "instancia activa"))
        with SessionLocal() as db:
            for estado, tipo, cantidad, listos, reintentos in db.execute(text("""
                SELECT c.estado, n.tipo, COUNT(*),
                       COUNT(*) FILTER (WHERE c.estado = 'PENDIENTE' AND c.proximo_intento_en <= NOW()),
                       COUNT(*) FILTER (WHERE c.intentos > 0)
                FROM correos_ticket_pendientes c
                JOIN notificaciones n ON n.id = c.notificacion_id
                GROUP BY c.estado, n.tipo ORDER BY c.estado, n.tipo
            """)):
                print(f"{estado} | {tipo} | total={cantidad} | listos={listos} | con_intentos={reintentos}")
        return
    if args.check_smtp:
        if settings.email_mode != "smtp" or not settings.smtp_host:
            parser.error("SMTP no está configurado")
        try:
            if settings.smtp_ssl:
                smtp = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port,
                                        timeout=10, context=ssl.create_default_context())
            else:
                smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
            with smtp:
                if not settings.smtp_ssl:
                    smtp.starttls(context=ssl.create_default_context())
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
        except (smtplib.SMTPException, OSError):
            parser.exit(1, "No se pudo verificar la conexión o autenticación SMTP. No se envió correo.\n")
        print("Conexión y autenticación SMTP correctas. No se envió correo.")
        return
    if settings.email_mode == "smtp" and not args.live:
        parser.error("SMTP real requiere --live; revisar antes la cola con --status")
    try:
        verificar_esquema()
    except RuntimeError as exc:
        parser.exit(2, f"{exc}\n")
    intervalo = max(3.0, 60.0 / max(1, min(settings.ticket_email_max_per_minute, 60)))
    # El bloqueo dura toda la vida del proceso y evita que dos workers
    # multipliquen el ritmo de entrega al mismo tiempo.
    with engine.connect() as conexion:
        adquirido = conexion.scalar(text("SELECT pg_try_advisory_lock(1904705201)"))
        if not adquirido:
            parser.exit(2, "Ya hay un procesador de correos activo.\n")
        try:
            interrumpidos = marcar_envios_interrumpidos()
            if interrumpidos:
                log.warning("%s envíos interrumpidos quedaron INCIERTOS para revisión manual", interrumpidos)
            if args.once:
                procesar_uno()
                return
            while True:
                # Un reinicio muy rápido puede hallar trabajos ENVIANDO aún
                # dentro del plazo; volver a comprobarlos en cada vuelta.
                interrumpidos = marcar_envios_interrumpidos()
                if interrumpidos:
                    log.warning("%s envíos interrumpidos quedaron INCIERTOS para revisión manual", interrumpidos)
                procesar_uno()
                time.sleep(intervalo)
        finally:
            conexion.execute(text("SELECT pg_advisory_unlock(1904705201)"))


if __name__ == "__main__":
    main()
