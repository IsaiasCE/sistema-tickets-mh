ORIGEN = {"Origin": "http://127.0.0.1:8000"}


def iniciar_sesion(cliente, usuario):
    cliente.cookies.clear()
    cliente.cookies.set("mh_session", usuario["token"])


def test_propuestas_decisiones_y_permisos(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    ruta = f"/api/tickets/{ticket_id}/soluciones"

    iniciar_sesion(cliente, entorno_ticket["tecnico"])
    propuesta = {"descripcion": "Se reparó el equipo y se verificó su funcionamiento."}

    # El técnico asignado debe iniciar el trabajo antes de proponer.
    assert cliente.post(ruta, headers=ORIGEN, json=propuesta).status_code == 409
    assert cliente.patch(
        f"/api/tickets/{ticket_id}/estado",
        headers=ORIGEN,
        json={"estado": "EN_PROGRESO", "motivo": "Inicio del diagnóstico"},
    ).status_code == 200

    respuesta = cliente.post(ruta, headers=ORIGEN, json=propuesta)
    assert respuesta.status_code == 201
    primera_id = respuesta.json()["solucion_id"]
    assert respuesta.json()["estado_ticket"] == "SOLUCION_PROPUESTA"
    assert cliente.post(ruta, headers=ORIGEN, json=propuesta).status_code == 409

    iniciar_sesion(cliente, entorno_ticket["ajeno"])
    assert cliente.get(ruta).status_code == 404
    assert cliente.post(
        f"{ruta}/{primera_id}/decision",
        headers=ORIGEN,
        json={"decision": "ACEPTADA"},
    ).status_code == 404

    iniciar_sesion(cliente, entorno_ticket["solicitante"])
    soluciones = cliente.get(ruta)
    assert soluciones.status_code == 200
    assert soluciones.json()["soluciones"][0]["estado"] == "PENDIENTE"
    assert cliente.post(
        f"{ruta}/{primera_id}/decision",
        headers=ORIGEN,
        json={"decision": "RECHAZADA", "comentario": "   "},
    ).status_code == 422

    rechazo = cliente.post(
        f"{ruta}/{primera_id}/decision",
        headers=ORIGEN,
        json={"decision": "RECHAZADA", "comentario": "El problema continúa."},
    )
    assert rechazo.status_code == 200
    assert rechazo.json()["estado_ticket"] == "REABIERTO"

    iniciar_sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.patch(
        f"/api/tickets/{ticket_id}/estado",
        headers=ORIGEN,
        json={"estado": "EN_PROGRESO", "motivo": "Se revisa de nuevo"},
    ).status_code == 200
    nueva = cliente.post(
        ruta,
        headers=ORIGEN,
        json={"descripcion": "Se reemplazó el componente defectuoso y se probó el equipo."},
    )
    assert nueva.status_code == 201
    segunda_id = nueva.json()["solucion_id"]

    iniciar_sesion(cliente, entorno_ticket["solicitante"])
    aceptacion = cliente.post(
        f"{ruta}/{segunda_id}/decision",
        headers=ORIGEN,
        json={"decision": "ACEPTADA", "comentario": None},
    )
    assert aceptacion.status_code == 200
    assert aceptacion.json()["estado_ticket"] == "CERRADO"
    assert cliente.get(f"/api/tickets/{ticket_id}").json()["estado"] == "CERRADO"

    estados = {solucion["id"]: solucion["estado"] for solucion in cliente.get(ruta).json()["soluciones"]}
    assert estados == {primera_id: "RECHAZADA", segunda_id: "ACEPTADA"}
