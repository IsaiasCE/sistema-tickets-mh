"""La entrega siempre se simula y usa exclusivamente ticketflow_test."""
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.email_transport import ErrorAntesDeEnviar
from app.scripts import enviar_correos_tickets as worker

ORIGEN = {"Origin": "http://127.0.0.1:8000"}


def test_url_local_solo_con_excepcion_de_desarrollo(monkeypatch):
    monkeypatch.setattr(worker.settings, "frontend_base_url", "http://127.0.0.1:5173")
    monkeypatch.setattr(worker.settings, "email_mode", "smtp")
    monkeypatch.setattr(worker.settings, "ticket_email_allow_local_url", False)
    with pytest.raises(ValueError):
        worker.enlace_ticket(12)
    monkeypatch.setattr(worker.settings, "ticket_email_allow_local_url", True)
    assert worker.enlace_ticket(12) == "http://127.0.0.1:5173/?ticket=12"


@pytest.mark.parametrize("tipo,admin,tecnico,solicitante,esperado", [
    ("CREACION", True, False, False, False),
    ("ASIGNACION", False, True, False, False),
    ("CAMBIO_ESTADO", False, False, True, False),
    ("MENSAJE_PUBLICO", False, True, False, True),
    ("MENSAJE_PUBLICO", False, False, True, True),
    ("NOTA_INTERNA", True, False, False, False),
    ("NOTA_INTERNA", True, False, True, False),
    ("NOTA_INTERNA", False, True, False, False),
    ("SOLUCION_PROPUESTA", False, False, True, False),
    ("SOLUCION_ACEPTADA", False, True, False, False),
    ("SOLUCION_RECHAZADA", False, True, False, False),
    ("SOLICITUD_REASIGNACION", True, False, False, False),
    ("REASIGNACION_RECHAZADA", False, True, False, False),
    ("REASIGNACION_APROBADA", False, True, False, False),
])
def test_ruteo_por_evento(tipo, admin, tecnico, solicitante, esperado):
    fila = {"tipo": tipo, "mensaje_id": 12, "mensaje_autor_id": 9,
            "activo": True, "correo_verificado_en": True,
            "email_alertas_tickets": True, "actor_id": 9, "destinatario_id": 1,
            "creado_por_id": 1 if solicitante else 2, "asignado_a_id": 1 if tecnico else 2,
            "admin": admin, "tecnico": tecnico}
    assert worker.puede_recibir(fila) is esperado
    fila["actor_id"] = 1
    assert worker.puede_recibir(fila) is False


def test_mensaje_publico_sin_referencia_valida_se_omite():
    fila = {"tipo": "MENSAJE_PUBLICO", "mensaje_id": None, "mensaje_autor_id": None,
            "activo": True, "correo_verificado_en": True,
            "email_alertas_tickets": True, "actor_id": 9, "destinatario_id": 1,
            "creado_por_id": 1, "asignado_a_id": 2, "admin": False, "tecnico": False}
    assert worker.puede_recibir(fila) is False


def sesion(cliente, usuario):
    cliente.cookies.clear()
    cliente.cookies.set("mh_session", usuario["token"])


def preparar(monkeypatch, entorno):
    monkeypatch.setattr(worker, "SessionLocal", sessionmaker(
        bind=entorno["conexion"], join_transaction_mode="create_savepoint"))
    monkeypatch.setattr(worker.settings, "frontend_base_url", "https://tickets.example.test")


def test_cola_ruteo_y_contenido_minimo(monkeypatch, entorno_ticket):
    preparar(monkeypatch, entorno_ticket)
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    enviados = []
    monkeypatch.setattr(worker, "entregar", enviados.append)

    sesion(cliente, entorno_ticket["tecnico"])
    respuesta = cliente.post(f"/api/tickets/{ticket_id}/mensajes", headers=ORIGEN,
                            json={"contenido": "texto público privado del ticket", "visibilidad": "PUBLICO"})
    assert respuesta.status_code == 201, respuesta.text
    respuesta = cliente.post(f"/api/tickets/{ticket_id}/mensajes", headers=ORIGEN,
                            json={"contenido": "secreto de nota interna", "visibilidad": "INTERNO"})
    assert respuesta.status_code == 201, respuesta.text
    assert worker.procesar_uno()
    assert not worker.procesar_uno()
    assert len(enviados) == 1
    assert {m["To"] for m in enviados} == {
        entorno_ticket["conexion"].scalar(text("SELECT correo_electronico FROM usuarios WHERE id=:id"),
                                            {"id": entorno_ticket["solicitante"]["id"]}),
    }
    assert all("secreto" not in m.as_string()
               and f"https://tickets.example.test/?ticket={ticket_id}" in m.get_content() for m in enviados)
    respuesta_publica = enviados[0]
    assert "texto público privado del ticket" in respuesta_publica.get_content()
    assert "Respondé desde el sistema" in respuesta_publica.get_content()


def test_preferencia_y_perdida_de_permiso(monkeypatch, entorno_ticket):
    preparar(monkeypatch, entorno_ticket)
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    enviados = []
    monkeypatch.setattr(worker, "entregar", enviados.append)
    sesion(cliente, entorno_ticket["solicitante"])
    assert cliente.get("/api/notificaciones/preferencias").json()["email_alertas_tickets"] is True
    assert cliente.patch("/api/notificaciones/preferencias", headers=ORIGEN,
                         json={"email_alertas_tickets": False}).status_code == 200
    sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.post(f"/api/tickets/{ticket_id}/mensajes", headers=ORIGEN,
                        json={"contenido": "Mensaje uno", "visibilidad": "PUBLICO"}).status_code == 201
    assert not worker.procesar_uno()  # La preferencia evita crear el trabajo.
    sesion(cliente, entorno_ticket["solicitante"])
    assert cliente.patch("/api/notificaciones/preferencias", headers=ORIGEN,
                         json={"email_alertas_tickets": True}).status_code == 200
    sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.post(f"/api/tickets/{ticket_id}/mensajes", headers=ORIGEN,
                        json={"contenido": "Mensaje dos", "visibilidad": "PUBLICO"}).status_code == 201
    entorno_ticket["conexion"].execute(text("UPDATE usuarios SET activo=FALSE WHERE id=:id"),
                                      {"id": entorno_ticket["solicitante"]["id"]})
    assert worker.procesar_uno()
    assert not enviados  # El trabajador revalida la cuenta antes de entregar.


def test_respuesta_del_solicitante_envia_correo_al_tecnico(monkeypatch, entorno_ticket):
    preparar(monkeypatch, entorno_ticket)
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    enviados = []
    monkeypatch.setattr(worker, "entregar", enviados.append)
    sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.post(f"/api/tickets/{ticket_id}/mensajes", headers=ORIGEN,
                        json={"contenido": "¿Podés probar de nuevo?", "visibilidad": "PUBLICO"}).status_code == 201
    assert worker.procesar_uno()
    sesion(cliente, entorno_ticket["solicitante"])
    assert cliente.post(f"/api/tickets/{ticket_id}/mensajes", headers=ORIGEN,
                        json={"contenido": "Sigue sin funcionar", "visibilidad": "PUBLICO"}).status_code == 201
    assert worker.procesar_uno()
    assert len(enviados) == 2
    assert enviados[-1]["To"] == entorno_ticket["conexion"].scalar(
        text("SELECT correo_electronico FROM usuarios WHERE id=:id"), {"id": entorno_ticket["tecnico"]["id"]})
    assert "Sigue sin funcionar" in enviados[-1].get_content()


def test_error_smtp_no_revierte_ticket_y_reintenta_solo_antes_de_enviar(monkeypatch, entorno_ticket):
    preparar(monkeypatch, entorno_ticket)
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.post(f"/api/tickets/{ticket_id}/mensajes", headers=ORIGEN,
                        json={"contenido": "Mensaje persistente", "visibilidad": "PUBLICO"}).status_code == 201
    monkeypatch.setattr(worker, "entregar", lambda _m: (_ for _ in ()).throw(ErrorAntesDeEnviar()))
    assert worker.procesar_uno()
    fila = entorno_ticket["conexion"].execute(text("""
        SELECT estado, intentos FROM correos_ticket_pendientes ORDER BY id DESC LIMIT 1
    """)).first()
    assert fila == ("PENDIENTE", 1)
    assert entorno_ticket["conexion"].scalar(text("""
        SELECT COUNT(*) FROM mensajes_ticket WHERE ticket_id=:id AND contenido='Mensaje persistente'
    """), {"id": ticket_id}) == 1
    # Fallo posterior o ambiguo: se conserva para revisión, sin reintento automático.
    entorno_ticket["conexion"].execute(text("""
        UPDATE correos_ticket_pendientes SET proximo_intento_en=NOW() WHERE estado='PENDIENTE'
    """))
    monkeypatch.setattr(worker, "entregar", lambda _m: (_ for _ in ()).throw(RuntimeError()))
    assert worker.procesar_uno()
    assert entorno_ticket["conexion"].scalar(text("""
        SELECT estado FROM correos_ticket_pendientes ORDER BY id DESC LIMIT 1
    """)) == "INCIERTO"
    assert not worker.procesar_uno()


def test_interrupcion_no_reenvia_un_correo_incierto(monkeypatch, entorno_ticket):
    preparar(monkeypatch, entorno_ticket)
    worker.verificar_esquema()
    cliente = entorno_ticket["cliente"]
    sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.post(f"/api/tickets/{entorno_ticket['ticket_id']}/mensajes",
                        headers=ORIGEN, json={"contenido": "Mensaje público para cola",
                                              "visibilidad": "PUBLICO"}).status_code == 201
    entorno_ticket["conexion"].execute(text("""
        UPDATE correos_ticket_pendientes
        SET estado='ENVIANDO', proximo_intento_en=NOW() - INTERVAL '10 minutes'
        WHERE estado='PENDIENTE'
    """))
    assert worker.marcar_envios_interrumpidos() == 1
    assert entorno_ticket["conexion"].scalar(text("""
        SELECT estado FROM correos_ticket_pendientes ORDER BY id DESC LIMIT 1
    """)) == "INCIERTO"
    assert not worker.procesar_uno()
