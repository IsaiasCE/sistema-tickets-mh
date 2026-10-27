
# ==========================================
# PRUEBAS DE PERMISOS DEL SISTEMA
# ==========================================

ORIGEN = {
    "Origin": "http://127.0.0.1:8000"
}


def iniciar_sesion(cliente, usuario):
    """
    Simular una sesion autenticada.

    El token ya existe en sesiones_usuario
    y fue registrado por nuestro fixture.
    """
    cliente.cookies.clear()
    cliente.cookies.set(
        "mh_session",
        usuario["token"]
    )


# ==========================================
# PRUEBA 1: TICKET AJENO
# ==========================================

def test_usuario_no_ve_ticket_ajeno(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]

    iniciar_sesion(
        cliente,
        entorno_ticket["ajeno"]
    )

    respuesta = cliente.get(
        f"/api/tickets/{entorno_ticket['ticket_id']}"
    )

    assert respuesta.status_code == 404


# ==========================================
# PRUEBA 2: TECNICO NO ASIGNADO
# ==========================================

def test_tecnico_no_modifica_ticket_ajeno(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]

    iniciar_sesion(
        cliente,
        entorno_ticket["tecnico"]
    )

    respuesta = cliente.patch(
        (
            "/api/tickets/"
            f"{entorno_ticket['ticket_ajeno_id']}"
            "/estado"
        ),
        headers=ORIGEN,
        json={
            "estado": "EN_PROGRESO",
            "motivo": "Intento de modificar un ticket ajeno"
        }
    )

    assert respuesta.status_code == 404


# ==========================================
# PRUEBA 3: PRIORIDAD SOLO ADMIN
# ==========================================

def test_usuario_no_cambia_prioridad(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]

    iniciar_sesion(
        cliente,
        entorno_ticket["solicitante"]
    )

    respuesta = cliente.patch(
        (
            "/api/tickets/"
            f"{entorno_ticket['ticket_id']}"
            "/prioridad"
        ),
        headers=ORIGEN,
        json={"prioridad": "URGENTE"}
    )

    assert respuesta.status_code == 403


# ==========================================
# PRUEBA 4: TECNICO AUTORIZADO
# ==========================================

def test_tecnico_puede_iniciar_trabajo(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]

    iniciar_sesion(
        cliente,
        entorno_ticket["tecnico"]
    )

    respuesta = cliente.patch(
        (
            "/api/tickets/"
            f"{entorno_ticket['ticket_id']}"
            "/estado"
        ),
        headers=ORIGEN,
        json={
            "estado": "EN_PROGRESO",
            "motivo": "Se inicia el trabajo de prueba"
        }
    )

    assert respuesta.status_code == 200
    assert (
        respuesta.json()["estado_actual"]
        == "EN_PROGRESO"
    )


# ==========================================
# PRUEBA 5: PRIVACIDAD DE NOTAS INTERNAS
# ==========================================

def test_solicitante_no_ve_notas_internas(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]

    iniciar_sesion(
        cliente,
        entorno_ticket["solicitante"]
    )

    respuesta = cliente.get(
        (
            "/api/tickets/"
            f"{entorno_ticket['ticket_id']}"
            "/mensajes"
        )
    )

    assert respuesta.status_code == 200

    mensajes = respuesta.json()["mensajes"]

    ids_visibles = {
        mensaje["id"]
        for mensaje in mensajes
    }

    # El mensaje publico debe ser visible.
    assert (
        entorno_ticket["mensaje_publico_id"]
        in ids_visibles
    )

    # La nota interna debe estar oculta.
    assert (
        entorno_ticket["nota_interna_id"]
        not in ids_visibles
    )

    # Tampoco debe filtrarse su contenido.
    assert all(
        mensaje["visibilidad"] == "PUBLICO"
        for mensaje in mensajes
    )
