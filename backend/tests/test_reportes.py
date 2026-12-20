"""El reporte usa la base ticketflow_test y el fixture revierte sus datos."""

from sqlalchemy import text
import csv
import io
from app.routers import reportes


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


def test_exportaciones_solo_admin_y_filtros(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    for ruta in ("resumen", "detalle"):
        url = f"/api/reportes/exportar/{ruta}.csv"
        cliente.cookies.clear()
        assert cliente.get(url).status_code == 401
        for rol in ("solicitante", "tecnico"):
            iniciar_sesion(cliente, entorno_ticket[rol])
            assert cliente.get(url).status_code == 403
        iniciar_sesion(cliente, entorno_ticket["admin"])
        respuesta = cliente.get(url, params={"tecnico_id": entorno_ticket["tecnico"]["id"], "estado": "ASIGNADO"})
        assert respuesta.status_code == 200, respuesta.text
        assert respuesta.content.startswith(b"\xef\xbb\xbf")
        assert "attachment" in respuesta.headers["content-disposition"]
        filas = list(csv.reader(io.StringIO(respuesta.content.decode("utf-8-sig"))))
        assert len(filas) > 1
        if ruta == "detalle":
            assert len(filas) == 2
            assert filas[1][2] == "ASIGNADO"
            assert "@" not in respuesta.text  # El detalle no exporta correos.


def test_exportaciones_pdf(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    for tipo in ("resumen", "detalle"):
        url = f"/api/reportes/exportar/{tipo}.pdf"
        iniciar_sesion(cliente, entorno_ticket["solicitante"])
        assert cliente.get(url).status_code == 403
        iniciar_sesion(cliente, entorno_ticket["admin"])
        respuesta = cliente.get(url, params={"estado": "ASIGNADO"})
        assert respuesta.status_code == 200
        assert respuesta.headers["content-type"] == "application/pdf"
        assert f'reporte_{tipo}_tickets.pdf' in respuesta.headers["content-disposition"]
        assert respuesta.content.startswith(b"%PDF-")
        assert cliente.get(url, params={"estado": "INEXISTENTE"}).status_code == 422


def test_exportacion_valida_y_neutraliza_formula(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    iniciar_sesion(cliente, entorno_ticket["admin"])
    assert cliente.get("/api/reportes/exportar/detalle.csv", params={"estado": "INEXISTENTE"}).status_code == 422
    assert cliente.get("/api/reportes/exportar/resumen.csv", params={"desde": "2026-10-29", "hasta": "2026-10-28"}).status_code == 422
    conexion = entorno_ticket["conexion"]
    conexion.execute(text("UPDATE categorias SET nombre=' =2+2' WHERE id=(SELECT categoria_id FROM tickets WHERE id=:id)"),
                     {"id": entorno_ticket["ticket_id"]})
    respuesta = cliente.get("/api/reportes/exportar/detalle.csv", params={"tecnico_id": entorno_ticket["tecnico"]["id"]})
    assert respuesta.status_code == 200
    filas = list(csv.reader(io.StringIO(respuesta.content.decode("utf-8-sig"))))
    assert filas[1][3] == "' =2+2"


def test_exportacion_detalle_exige_acotar_resultado(entorno_ticket, monkeypatch):
    cliente = entorno_ticket["cliente"]
    iniciar_sesion(cliente, entorno_ticket["admin"])
    monkeypatch.setattr(reportes, "MAX_FILAS_EXPORTACION", 1)
    respuesta = cliente.get("/api/reportes/exportar/detalle.csv")
    assert respuesta.status_code == 413
