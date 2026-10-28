"""Eventos y privacidad del centro de notificaciones en ticketflow_test."""
from sqlalchemy import text

ORIGEN = {"Origin": "http://127.0.0.1:8000"}


def sesion(cliente, usuario):
    cliente.cookies.clear()
    cliente.cookies.set("mh_session", usuario["token"])


def avisos(cliente):
    respuesta = cliente.get("/api/notificaciones")
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def test_creacion_asignacion_y_lectura_privada(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    cliente.cookies.clear()
    assert cliente.get("/api/notificaciones").status_code == 401

    sesion(cliente, entorno_ticket["solicitante"])
    categoria = cliente.get("/api/categorias").json()["categorias"][0]["id"]
    creado = cliente.post("/api/tickets", headers=ORIGEN, json={
        "titulo": "Aviso para soporte", "descripcion": "Necesito revisar mi equipo de trabajo.",
        "categoria_id": categoria, "impacto": "MEDIO",
    })
    assert creado.status_code == 201, creado.text
    ticket_id = creado.json()["ticket"]["id"]
    assert not any(n["ticket_id"] == ticket_id for n in avisos(cliente)["notificaciones"])

    sesion(cliente, entorno_ticket["admin"])
    nuevos = [n for n in avisos(cliente)["notificaciones"] if n["ticket_id"] == ticket_id]
    assert len(nuevos) == 1 and nuevos[0]["tipo"] == "CREACION"
    identificador = nuevos[0]["id"]
    assert cliente.patch(f"/api/notificaciones/{identificador}/leer").status_code == 403
    assert cliente.patch(f"/api/notificaciones/{identificador}/leer", headers=ORIGEN).status_code == 200
    assert cliente.patch(f"/api/notificaciones/{identificador}/leer", headers=ORIGEN).status_code == 200
    assert any(n["id"] == identificador and n["leido_en"] for n in avisos(cliente)["notificaciones"])

    assert cliente.patch(f"/api/tickets/{ticket_id}/prioridad", headers=ORIGEN,
                        json={"prioridad": "MEDIA"}).status_code == 200
    asignado = cliente.patch(f"/api/tickets/{ticket_id}/asignacion", headers=ORIGEN,
                             json={"tecnico_id": entorno_ticket["tecnico"]["id"]})
    assert asignado.status_code == 200, asignado.text

    sesion(cliente, entorno_ticket["tecnico"])
    propios = [n for n in avisos(cliente)["notificaciones"] if n["ticket_id"] == ticket_id]
    assert len(propios) == 1 and propios[0]["tipo"] == "ASIGNACION"
    assert cliente.patch(f"/api/notificaciones/{identificador}/leer", headers=ORIGEN).status_code == 404
    assert cliente.patch("/api/notificaciones/leer-todas", headers=ORIGEN).status_code == 200
    assert avisos(cliente)["no_leidas"] == 0


def test_mensaje_publico_nota_interna_y_perdida_de_acceso(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    ruta = f"/api/tickets/{ticket_id}/mensajes"
    sesion(cliente, entorno_ticket["tecnico"])
    publico = cliente.post(ruta, headers=ORIGEN, json={
        "contenido": "Respuesta visible para el solicitante", "visibilidad": "PUBLICO",
    })
    interno = cliente.post(ruta, headers=ORIGEN, json={
        "contenido": "Dato interno muy confidencial", "visibilidad": "INTERNO",
    })
    assert publico.status_code == interno.status_code == 201

    sesion(cliente, entorno_ticket["solicitante"])
    solicitante = avisos(cliente)["notificaciones"]
    assert [n["tipo"] for n in solicitante] == ["MENSAJE_PUBLICO"]
    assert "confidencial" not in str(solicitante)

    sesion(cliente, entorno_ticket["admin"])
    admin = avisos(cliente)["notificaciones"]
    assert [n["tipo"] for n in admin] == ["NOTA_INTERNA"]
    assert "confidencial" not in str(admin)

    # El aviso conserva la referencia, pero deja de aparecer si cambia el permiso.
    sesion(cliente, entorno_ticket["solicitante"])
    respuesta = cliente.post(ruta, headers=ORIGEN, json={
        "contenido": "Otro aviso público para técnico", "visibilidad": "PUBLICO",
    })
    assert respuesta.status_code == 201
    sesion(cliente, entorno_ticket["tecnico"])
    assert any(n["ticket_id"] == ticket_id for n in avisos(cliente)["notificaciones"])
    with entorno_ticket["conexion"].begin_nested():
        entorno_ticket["conexion"].execute(text("""
            UPDATE tickets SET asignado_a_id = NULL WHERE id = :id
        """), {"id": ticket_id})
        assert all(n["ticket_id"] != ticket_id for n in avisos(cliente)["notificaciones"])


def test_estado_y_solucion_sin_avisos_duplicados(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.patch(f"/api/tickets/{ticket_id}/estado", headers=ORIGEN,
                        json={"estado": "EN_PROGRESO", "motivo": "Diagnóstico iniciado"}).status_code == 200
    propuesta = cliente.post(f"/api/tickets/{ticket_id}/soluciones", headers=ORIGEN,
                             json={"descripcion": "Se reemplazó la pieza y se probó el equipo."})
    assert propuesta.status_code == 201, propuesta.text
    sesion(cliente, entorno_ticket["solicitante"])
    tipos = [n["tipo"] for n in avisos(cliente)["notificaciones"]]
    assert tipos.count("CAMBIO_ESTADO") == 1
    assert tipos.count("SOLUCION_PROPUESTA") == 1
    decision = cliente.post(f"/api/tickets/{ticket_id}/soluciones/{propuesta.json()['solucion_id']}/decision",
                           headers=ORIGEN, json={"decision": "ACEPTADA"})
    assert decision.status_code == 200, decision.text
    sesion(cliente, entorno_ticket["tecnico"])
    assert [n["tipo"] for n in avisos(cliente)["notificaciones"]].count("SOLUCION_ACEPTADA") == 1


def test_solicitud_reasignacion_y_respuesta(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    sesion(cliente, entorno_ticket["tecnico"])
    solicitud = cliente.post("/api/reasignaciones", headers=ORIGEN, json={
        "ticket_id": ticket_id, "tipo": "REASIGNACION",
        "motivo": "Se necesita otro especialista para esta incidencia.",
    })
    assert solicitud.status_code == 201, solicitud.text

    sesion(cliente, entorno_ticket["admin"])
    assert [n["tipo"] for n in avisos(cliente)["notificaciones"]].count("SOLICITUD_REASIGNACION") == 1
    resuelta = cliente.post(f"/api/reasignaciones/{solicitud.json()['solicitud_id']}/resolver",
                            headers=ORIGEN, json={
                                "decision": "RECHAZADA", "respuesta_admin": "Continuar con el mismo técnico.",
                            })
    assert resuelta.status_code == 200, resuelta.text
    sesion(cliente, entorno_ticket["tecnico"])
    assert [n["tipo"] for n in avisos(cliente)["notificaciones"]].count("REASIGNACION_RECHAZADA") == 1


def test_reasignacion_aprobada_informa_sin_abrir_ticket_ajeno(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    nuevo_id = entorno_ticket["ajeno"]["id"]
    entorno_ticket["conexion"].execute(text("""
        INSERT INTO usuarios_roles (usuario_id, rol_id)
        SELECT :usuario_id, id FROM roles WHERE codigo = 'TECNICO'
    """), {"usuario_id": nuevo_id})
    sesion(cliente, entorno_ticket["tecnico"])
    solicitud = cliente.post("/api/reasignaciones", headers=ORIGEN, json={
        "ticket_id": ticket_id, "tipo": "REASIGNACION",
        "motivo": "Este caso necesita la atención de otro técnico.",
    })
    assert solicitud.status_code == 201, solicitud.text
    sesion(cliente, entorno_ticket["admin"])
    respuesta = cliente.post(f"/api/reasignaciones/{solicitud.json()['solicitud_id']}/resolver",
                            headers=ORIGEN, json={
                                "decision": "APROBADA", "tecnico_destino_id": nuevo_id,
                                "respuesta_admin": "Transferencia aprobada.",
                            })
    assert respuesta.status_code == 200, respuesta.text

    sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.get(f"/api/tickets/{ticket_id}").status_code == 404
    aprobados = [n for n in avisos(cliente)["notificaciones"] if n["tipo"] == "REASIGNACION_APROBADA"]
    assert len(aprobados) == 1 and aprobados[0]["accesible"] is False
    assert cliente.patch(f"/api/notificaciones/{aprobados[0]['id']}/leer", headers=ORIGEN).status_code == 200

    sesion(cliente, entorno_ticket["ajeno"])
    nuevos = [n for n in avisos(cliente)["notificaciones"] if n["ticket_id"] == ticket_id]
    assert len(nuevos) == 1 and nuevos[0]["tipo"] == "CAMBIO_TECNICO"
    assert nuevos[0]["accesible"] is True
