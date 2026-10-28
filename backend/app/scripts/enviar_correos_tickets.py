"""Procesador separado de la cola de avisos; ejecutar una sola instancia."""
import argparse
import logging
import time
from email.message import EmailMessage
from urllib.parse import urlencode, urlsplit, urlunsplit

from sqlalchemy import text

from app.core.config import settings
from app.core.email_transport import ErrorAntesDeEnviar, entregar
from app.database.connection import SessionLocal

log = logging.getLogger(__name__)
MAX_INTENTOS = 3
TIPOS = {
    "CREACION", "ASIGNACION", "CAMBIO_TECNICO", "CAMBIO_ESTADO",
    "MENSAJE_PUBLICO", "NOTA_INTERNA", "SOLUCION_PROPUESTA",
    "SOLUCION_ACEPTADA", "SOLUCION_RECHAZADA",
    "SOLICITUD_REASIGNACION", "REASIGNACION_RECHAZADA",
}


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
            SET estado = 'ENVIANDO', intentos = intentos + 1
            FROM siguiente WHERE c.id = siguiente.id
            RETURNING c.id, c.notificacion_id, c.intentos
        """)).mappings().first()


def destinatario(db, notificacion_id: int):
    return db.execute(text("""
        SELECT n.tipo, n.titulo, n.destinatario_id, h.actor_id,
               t.id AS ticket_id, t.numero, t.creado_por_id, t.asignado_a_id,
               u.correo_electronico, u.activo, u.correo_verificado_en, u.email_alertas_tickets,
               EXISTS (SELECT 1 FROM usuarios_roles ur JOIN roles r ON r.id = ur.rol_id
                       WHERE ur.usuario_id = u.id AND r.codigo = 'ADMIN') AS admin,
               EXISTS (SELECT 1 FROM usuarios_roles ur JOIN roles r ON r.id = ur.rol_id
                       WHERE ur.usuario_id = u.id AND r.codigo = 'TECNICO') AS tecnico
        FROM notificaciones n JOIN usuarios u ON u.id = n.destinatario_id
        JOIN tickets t ON t.id = n.ticket_id JOIN historial_ticket h ON h.id = n.historial_id
        WHERE n.id = :id
    """), {"id": notificacion_id}).mappings().first()


def puede_recibir(fila) -> bool:
    if not fila or fila["tipo"] not in TIPOS or not fila["activo"] or not fila["correo_verificado_en"] \
            or not fila["email_alertas_tickets"] or fila["actor_id"] == fila["destinatario_id"]:
        return False
    tipo = fila["tipo"]
    es_admin = fila["admin"]
    es_tecnico = fila["tecnico"] and fila["asignado_a_id"] == fila["destinatario_id"]
    es_solicitante = fila["creado_por_id"] == fila["destinatario_id"]
    if tipo == "NOTA_INTERNA":
        return es_admin and not es_solicitante
    if tipo in {"CREACION", "SOLICITUD_REASIGNACION"}:
        return es_admin
    if tipo in {"ASIGNACION", "CAMBIO_TECNICO", "SOLUCION_ACEPTADA", "SOLUCION_RECHAZADA", "REASIGNACION_RECHAZADA"}:
        return es_tecnico
    if tipo in {"CAMBIO_ESTADO", "SOLUCION_PROPUESTA"}:
        return es_solicitante
    return es_admin or es_tecnico or es_solicitante


def mensaje_para(fila) -> EmailMessage:
    mensaje = EmailMessage()
    mensaje["From"] = settings.email_from
    mensaje["To"] = fila["correo_electronico"]
    mensaje["Subject"] = f"Ticket {fila['numero']}: {fila['titulo']}"
    mensaje.set_content(
        f"{fila['titulo']}\nTicket {fila['numero']}\n\n"
        f"Abrir ticket: {enlace_ticket(fila['ticket_id'])}\n\n"
        "El detalle está disponible únicamente al iniciar sesión en el sistema.\n"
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
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    intervalo = max(3.0, 60.0 / max(1, min(settings.ticket_email_max_per_minute, 60)))
    if args.once:
        procesar_uno()
        return
    while True:
        procesar_uno()
        time.sleep(intervalo)


if __name__ == "__main__":
    main()
