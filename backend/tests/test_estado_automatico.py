from sqlalchemy import text


ORIGEN = {"Origin": "http://127.0.0.1:8000"}


def sesion(cliente, usuario):
    cliente.cookies.clear()
    cliente.cookies.set("mh_session", usuario["token"])


def test_respuestas_publicas_mueven_estado_sin_reasignar(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    ruta = f"/api/tickets/{ticket_id}/mensajes"
    tecnico_id = entorno_ticket["tecnico"]["id"]

    sesion(cliente, entorno_ticket["tecnico"])
    nota = cliente.post(ruta, headers=ORIGEN, json={
        "contenido": "Reviso los datos internamente", "visibilidad": "INTERNO",
    })
    assert nota.status_code == 201
    assert nota.json()["estado_ticket"] == "ASIGNADO"

    consulta = cliente.post(ruta, headers=ORIGEN, json={
        "contenido": "¿Podés confirmar si el equipo enciende?", "visibilidad": "PUBLICO",
    })
    assert consulta.status_code == 201
    assert consulta.json()["estado_ticket"] == "EN_ESPERA_USUARIO"
    ticket = cliente.get(f"/api/tickets/{ticket_id}").json()
    assert ticket["estado"] == "EN_ESPERA_USUARIO"
    assert ticket["asignado_a_id"] == tecnico_id

    sesion(cliente, entorno_ticket["solicitante"])
    respuesta = cliente.post(ruta, headers=ORIGEN, json={
        "contenido": "Sí, enciende pero muestra un error.", "visibilidad": "PUBLICO",
    })
    assert respuesta.status_code == 201
    assert respuesta.json()["estado_ticket"] == "EN_PROGRESO"

    sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.get(f"/api/tickets/{ticket_id}").json()["asignado_a_id"] == tecnico_id
    historial = entorno_ticket["conexion"].execute(text("""
        SELECT valor_anterior, valor_nuevo FROM historial_ticket
        WHERE ticket_id = :ticket AND accion = 'CAMBIO_ESTADO_AUTO'
        ORDER BY id
    """), {"ticket": ticket_id}).all()
    assert historial == [
        ("ASIGNADO", "EN_ESPERA_USUARIO"),
        ("EN_ESPERA_USUARIO", "EN_PROGRESO"),
    ]

    # El técnico puede cerrar el trabajo sin pedir un cambio manual de estado.
    otra_consulta = cliente.post(ruta, headers=ORIGEN, json={
        "contenido": "Voy a aplicar la corrección.", "visibilidad": "PUBLICO",
    })
    assert otra_consulta.status_code == 201
    assert otra_consulta.json()["estado_ticket"] == "EN_ESPERA_USUARIO"
    propuesta = cliente.post(f"/api/tickets/{ticket_id}/soluciones", headers=ORIGEN, json={
        "descripcion": "Se aplicó la corrección y se verificó el funcionamiento.",
    })
    assert propuesta.status_code == 201
    assert propuesta.json()["estado_ticket"] == "SOLUCION_PROPUESTA"
    anterior = entorno_ticket["conexion"].execute(text("""
        SELECT valor_anterior FROM historial_ticket
        WHERE ticket_id = :ticket AND accion = 'CAMBIO_ESTADO'
          AND valor_nuevo = 'SOLUCION_PROPUESTA' ORDER BY id DESC LIMIT 1
    """), {"ticket": ticket_id}).scalar_one()
    assert anterior == "EN_ESPERA_USUARIO"
