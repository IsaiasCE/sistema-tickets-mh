"""El reporte usa la base ticketflow_test y el fixture revierte sus datos."""

from sqlalchemy import text


def iniciar_sesion(cliente, usuario):
    cliente.cookies.clear()
    cliente.cookies.set("mh_session", usuario["token"])


def test_reporte_solo_admin(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    assert cliente.get("/api/reportes/resumen").status_code == 401
    for rol in ("solicitante", "tecnico"):
        iniciar_sesion(cliente, entorno_ticket[rol])
        assert cliente.get("/api/reportes/resumen").status_code == 403


def test_reporte_agrega_todos_los_tickets_y_filtra(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    conexion = entorno_ticket["conexion"]
    iniciar_sesion(cliente, entorno_ticket["admin"])

    respuesta = cliente.get("/api/reportes/resumen")
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    total_real = conexion.scalar(text("SELECT COUNT(*) FROM tickets"))
    assert datos["indicadores"]["total"] == total_real
    assert sum(fila["total"] for fila in datos["estados"]) == total_real
    assert sum(fila["total"] for fila in datos["prioridades"]) == total_real
    assert sum(fila["total"] for fila in datos["categorias"]) == total_real

    tecnico_id = entorno_ticket["tecnico"]["id"]
    filtrado = cliente.get("/api/reportes/resumen", params={"tecnico_id": tecnico_id})
    assert filtrado.status_code == 200, filtrado.text
    esperado = conexion.scalar(text(
        "SELECT COUNT(*) FROM tickets WHERE asignado_a_id = :id"
    ), {"id": tecnico_id})
    assert filtrado.json()["indicadores"]["total"] == esperado


def test_reporte_valida_fechas(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    iniciar_sesion(cliente, entorno_ticket["admin"])
    respuesta = cliente.get("/api/reportes/resumen", params={"desde": "2026-10-28", "hasta": "2026-10-27"})
    assert respuesta.status_code == 422
