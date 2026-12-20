ORIGEN = {"Origin": "http://127.0.0.1:8000"}


def iniciar_sesion(cliente, usuario):
    cliente.cookies.clear()
    cliente.cookies.set("mh_session", usuario["token"])


def test_usuario_crea_ticket_con_categoria_activa(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    iniciar_sesion(cliente, entorno_ticket["solicitante"])

    categorias = cliente.get("/api/categorias")
    assert categorias.status_code == 200
    categoria = categorias.json()["categorias"][0]

    respuesta = cliente.post(
        "/api/tickets",
        headers=ORIGEN,
        json={
            "titulo": "Solicitud de soporte",
            "descripcion": "El equipo no inicia desde esta mañana.",
            "categoria_id": categoria["id"],
            "impacto": "MEDIO",
        },
    )

    assert respuesta.status_code == 201
    ticket = respuesta.json()["ticket"]
    assert ticket["id"] > 0
    assert ticket["numero"]
    assert ticket["estado"] == "NUEVO"

    detalle = cliente.get(f"/api/tickets/{ticket['id']}")
    assert detalle.status_code == 200
    assert detalle.json()["categoria_id"] == categoria["id"]
    assert detalle.json()["creado_por_id"] == entorno_ticket["solicitante"]["id"]
    assert detalle.json()["id"] == ticket["id"]
    assert detalle.json()["numero"] == ticket["numero"]
    assert detalle.json()["titulo"] == "Solicitud de soporte"

    listado = cliente.get("/api/tickets")
    assert listado.status_code == 200
    assert any(item["id"] == ticket["id"] for item in listado.json()["tickets"])

    iniciar_sesion(cliente, entorno_ticket["ajeno"])
    assert cliente.get(f"/api/tickets/{ticket['id']}").status_code == 404

    iniciar_sesion(cliente, entorno_ticket["admin"])
    assert cliente.get(f"/api/tickets/{ticket['id']}").status_code == 200


def test_tecnico_sin_rol_usuario_no_crea_ticket(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    iniciar_sesion(cliente, entorno_ticket["tecnico"])
    categorias = cliente.get("/api/categorias")
    assert categorias.status_code == 200

    respuesta = cliente.post(
        "/api/tickets",
        headers=ORIGEN,
        json={
            "titulo": "Solicitud de soporte",
            "descripcion": "El equipo no inicia desde esta mañana.",
            "categoria_id": categorias.json()["categorias"][0]["id"],
            "impacto": "MEDIO",
        },
    )

    assert respuesta.status_code == 403


def test_categoria_de_solicitante_y_moderacion(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    ruta = "/api/categorias/desde-ticket"
    datos = {"nombre": "Categoría propuesta para la prueba"}
    iniciar_sesion(cliente, entorno_ticket["tecnico"])
    assert cliente.post(ruta, headers=ORIGEN, json=datos).status_code == 403

    iniciar_sesion(cliente, entorno_ticket["solicitante"])
    creada = cliente.post(ruta, headers=ORIGEN, json=datos)
    assert creada.status_code == 201
    categoria = creada.json()["categoria"]
    assert categoria["activo"]
    equivalente = cliente.post(ruta, headers=ORIGEN, json={"nombre": " CATEGORIA   propuesta para la prueba "})
    assert equivalente.status_code == 200
    assert equivalente.json()["categoria"]["id"] == categoria["id"]
    ruta_categoria = f"/api/categorias/{categoria['id']}"
    assert cliente.delete(ruta_categoria, headers=ORIGEN).status_code == 403
    usada = cliente.post("/api/tickets", headers=ORIGEN, json={
        "titulo": "Ticket con categoría propuesta",
        "descripcion": "Prueba de creación con una categoría nueva",
        "impacto": "ALTO",
        "categoria_id": categoria["id"],
    })
    assert usada.status_code == 201
    otra = cliente.post(ruta, headers=ORIGEN, json={"nombre": "Otra categoría de prueba"})
    assert otra.status_code == 201

    iniciar_sesion(cliente, entorno_ticket["admin"])
    assert cliente.delete(ruta_categoria, headers=ORIGEN).status_code == 409
    assert cliente.patch(f"{ruta_categoria}/estado", headers=ORIGEN, json={"activo": False}).status_code == 200
    iniciar_sesion(cliente, entorno_ticket["solicitante"])
    assert cliente.post(ruta, headers=ORIGEN, json=datos).status_code == 409
    iniciar_sesion(cliente, entorno_ticket["admin"])
    sin_uso = otra.json()["categoria"]["id"]
    assert cliente.delete(f"/api/categorias/{sin_uso}", headers=ORIGEN).status_code == 200
    visibles = {item["id"] for item in cliente.get("/api/categorias").json()["categorias"]}
    assert categoria["id"] not in visibles and sin_uso not in visibles
