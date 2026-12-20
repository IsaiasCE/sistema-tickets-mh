"""Estadísticas globales de tickets, disponibles solo para ADMIN."""

import csv
import io
import logging
from datetime import date
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.permissions import requerir_admin
from app.database.connection import get_db


router = APIRouter(prefix="/api/reportes", tags=["Reportes"])
log = logging.getLogger(__name__)
ESTADOS = ("NUEVO", "ASIGNADO", "EN_PROGRESO", "EN_ESPERA_USUARIO", "SOLUCION_PROPUESTA", "REABIERTO", "CERRADO", "CANCELADO")
MAX_FILAS_EXPORTACION = 50000
MAX_FILAS_PDF = 2000


def filtros_reporte(desde, hasta, categoria_id, tecnico_id, estado):
    if desde and hasta and desde > hasta:
        raise HTTPException(status_code=422, detail="La fecha inicial debe ser anterior a la final")
    if estado and estado not in ESTADOS:
        raise HTTPException(status_code=422, detail="Estado no válido")
    return {"desde": desde, "hasta": hasta, "categoria_id": categoria_id,
            "tecnico_id": tecnico_id, "estado": estado}


CONDICIONES = """
    WHERE (CAST(:desde AS date) IS NULL OR t.creado_en >= CAST(:desde AS date))
      AND (CAST(:hasta AS date) IS NULL OR t.creado_en < CAST(:hasta AS date) + INTERVAL '1 day')
      AND (CAST(:categoria_id AS bigint) IS NULL OR t.categoria_id = :categoria_id)
      AND (CAST(:tecnico_id AS bigint) IS NULL OR t.asignado_a_id = :tecnico_id)
      AND (CAST(:estado AS text) IS NULL OR t.estado = :estado)
"""


def celda_csv(valor):
    dato = "" if valor is None else str(valor)
    # Excel interpreta fórmulas incluso tras espacios iniciales o controles.
    if dato.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + dato
    return dato


def linea_csv(fila):
    salida = io.StringIO()
    csv.writer(salida).writerow([celda_csv(valor) for valor in fila])
    return salida.getvalue()


def respuesta_csv(filas, nombre):
    return StreamingResponse(filas, media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"',
                 "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/resumen")
def resumen_tickets(
    desde: date | None = None,
    hasta: date | None = None,
    categoria_id: int | None = Query(default=None, gt=0),
    tecnico_id: int | None = Query(default=None, gt=0),
    estado: str | None = None,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db),
):
    """Agrega todos los tickets que cumplen los filtros, sin paginación ni escrituras.

    El período filtra la fecha de creación. La tendencia de cierres cuenta la
    aceptación de soluciones de ese mismo conjunto de tickets.
    """
    params = filtros_reporte(desde, hasta, categoria_id, tecnico_id, estado)
    condiciones = CONDICIONES
    filtro = "FROM tickets t " + condiciones

    def filas(sql: str):
        return [dict(fila) for fila in db.execute(text(sql), params).mappings().all()]

    indicadores = db.execute(text(f"""
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE t.estado NOT IN ('CERRADO', 'CANCELADO')) AS activos,
               COUNT(*) FILTER (WHERE t.estado NOT IN ('CERRADO', 'CANCELADO') AND t.asignado_a_id IS NULL) AS sin_asignar,
               COUNT(*) FILTER (WHERE t.prioridad IS NULL) AS sin_prioridad
        {filtro}
    """), params).mappings().one()

    estados = filas(f"""
        SELECT t.estado AS codigo, COUNT(*) AS total
        {filtro}
        GROUP BY t.estado ORDER BY total DESC, t.estado
    """)
    prioridades = filas(f"""
        SELECT COALESCE(t.prioridad, 'SIN_DEFINIR') AS codigo, COUNT(*) AS total
        {filtro}
        GROUP BY t.prioridad ORDER BY total DESC, codigo
    """)
    categorias = filas(f"""
        SELECT c.id, c.nombre, COUNT(*) AS total
        FROM tickets t JOIN categorias c ON c.id = t.categoria_id
        {condiciones}
        GROUP BY c.id, c.nombre ORDER BY total DESC, c.nombre
    """)
    tecnicos = filas(f"""
        SELECT u.id, u.nombre_completo AS nombre,
               COUNT(*) AS total,
               COUNT(*) FILTER (WHERE t.estado NOT IN ('CERRADO', 'CANCELADO')) AS activos
        FROM tickets t JOIN usuarios u ON u.id = t.asignado_a_id
        {condiciones}
        GROUP BY u.id, u.nombre_completo ORDER BY activos DESC, total DESC, u.nombre_completo
    """)
    creados = filas(f"""
        SELECT TO_CHAR(DATE_TRUNC('month', t.creado_en), 'YYYY-MM') AS periodo,
               COUNT(*) AS total
        {filtro}
        GROUP BY DATE_TRUNC('month', t.creado_en) ORDER BY periodo
    """)
    cerrados = filas(f"""
        SELECT TO_CHAR(DATE_TRUNC('month', s.respondido_en), 'YYYY-MM') AS periodo,
               COUNT(DISTINCT t.id) AS total
        FROM tickets t JOIN soluciones_ticket s ON s.ticket_id = t.id
        {condiciones}
          AND s.estado = 'ACEPTADA' AND s.respondido_en IS NOT NULL
          AND t.estado = 'CERRADO'
        GROUP BY DATE_TRUNC('month', s.respondido_en) ORDER BY periodo
    """)
    opciones_categorias = [dict(fila) for fila in db.execute(text(
        "SELECT id, nombre FROM categorias ORDER BY nombre"
    )).mappings().all()]
    opciones_tecnicos = [dict(fila) for fila in db.execute(text("""
        SELECT DISTINCT u.id, u.nombre_completo AS nombre
        FROM usuarios u
        JOIN usuarios_roles ur ON ur.usuario_id = u.id
        JOIN roles r ON r.id = ur.rol_id AND r.codigo = 'TECNICO'
        ORDER BY nombre
    """)).mappings().all()]

    return {
        "filtros": params,
        "indicadores": dict(indicadores),
        "estados": estados,
        "prioridades": prioridades,
        "categorias": categorias,
        "tecnicos": tecnicos,
        "tendencia": {"creados": creados, "cerrados": cerrados},
        "opciones": {"categorias": opciones_categorias, "tecnicos": opciones_tecnicos},
    }


@router.get("/exportar/resumen.csv")
def exportar_resumen(
    desde: date | None = None, hasta: date | None = None,
    categoria_id: int | None = Query(default=None, gt=0),
    tecnico_id: int | None = Query(default=None, gt=0),
    estado: str | None = None,
    admin: dict = Depends(requerir_admin), db: Session = Depends(get_db),
):
    datos = resumen_tickets(desde, hasta, categoria_id, tecnico_id, estado, admin, db)
    def filas():
        yield "\ufeff" + linea_csv(("Sección", "Código", "Nombre", "Total", "Activos"))
        for clave, valor in datos["indicadores"].items():
            yield linea_csv(("Indicadores", clave, "", valor, ""))
        for grupo in ("estados", "prioridades", "categorias", "tecnicos"):
            for item in datos[grupo]:
                yield linea_csv((grupo, item.get("codigo", item.get("id", "")),
                                 item.get("nombre", ""), item["total"], item.get("activos", "")))
        for grupo, items in datos["tendencia"].items():
            for item in items:
                yield linea_csv(("tendencia_" + grupo, item["periodo"], "", item["total"], ""))
    log.info("Exportación resumen por admin_id=%s", admin["id"])
    return respuesta_csv(filas(), "reporte_resumen_tickets.csv")


@router.get("/exportar/detalle.csv")
def exportar_detalle(
    desde: date | None = None, hasta: date | None = None,
    categoria_id: int | None = Query(default=None, gt=0),
    tecnico_id: int | None = Query(default=None, gt=0),
    estado: str | None = None,
    admin: dict = Depends(requerir_admin), db: Session = Depends(get_db),
):
    params = filtros_reporte(desde, hasta, categoria_id, tecnico_id, estado)
    cantidad = db.scalar(text("SELECT COUNT(*) FROM tickets t " + CONDICIONES), params)
    if cantidad > MAX_FILAS_EXPORTACION:
        raise HTTPException(status_code=413, detail="El reporte supera 50.000 tickets; acotá el período o los filtros")

    def filas():
        yield "\ufeff" + linea_csv(("Número", "Fecha creación", "Estado", "Categoría", "Impacto", "Prioridad", "Técnico asignado"))
        resultado = filas_detalle(db, params, MAX_FILAS_EXPORTACION)
        for fila in resultado:
            yield linea_csv(fila)
    log.info("Exportación detalle por admin_id=%s filas=%s", admin["id"], cantidad)
    return respuesta_csv(filas(), "reporte_detalle_tickets.csv")


def filas_detalle(db, params, limite):
    consulta = text("""
        SELECT t.numero, t.creado_en, t.estado, c.nombre AS categoria,
               t.impacto, t.prioridad, u.nombre_completo AS tecnico
        FROM tickets t JOIN categorias c ON c.id = t.categoria_id
        LEFT JOIN usuarios u ON u.id = t.asignado_a_id
    """ + CONDICIONES + " ORDER BY t.creado_en DESC, t.id DESC LIMIT :limite")
    return db.execute(consulta, {**params, "limite": limite}).yield_per(500)


@router.get("/exportar/{tipo}.pdf")
def exportar_pdf(
    tipo: str,
    desde: date | None = None, hasta: date | None = None,
    categoria_id: int | None = Query(default=None, gt=0),
    tecnico_id: int | None = Query(default=None, gt=0),
    estado: str | None = None,
    admin: dict = Depends(requerir_admin), db: Session = Depends(get_db),
):
    params = filtros_reporte(desde, hasta, categoria_id, tecnico_id, estado)
    estilos = getSampleStyleSheet()
    cuerpo = estilos["BodyText"]
    cuerpo.fontSize = 9
    filtros = [f"{clave.replace('_', ' ').capitalize()}: {valor}"
               for clave, valor in params.items() if valor is not None]
    contenido = [
        Paragraph("Martínez Hnos. | Reporte de tickets", estilos["Title"]),
        Paragraph(escape(" · ".join(filtros) or "Sin filtros"), cuerpo),
        Spacer(1, 12),
    ]

    def agregar_tabla(titulo, encabezados, filas, anchos):
        contenido.append(Paragraph(titulo, estilos["Heading2"]))
        datos_tabla = [list(encabezados)]
        datos_tabla.extend([
            Paragraph(escape(str(valor if valor is not None else "—")), cuerpo)
            for valor in fila
        ] for fila in filas)
        if len(datos_tabla) == 1:
            contenido.append(Paragraph("Sin resultados", cuerpo))
            return
        tabla = LongTable(datos_tabla, colWidths=anchos, repeatRows=1, hAlign="LEFT")
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#70232D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F1F2")]),
        ]))
        contenido.extend([tabla, Spacer(1, 12)])

    if tipo == "resumen":
        datos = resumen_tickets(desde, hasta, categoria_id, tecnico_id, estado, admin, db)
        agregar_tabla("Indicadores", ("Indicador", "Total"),
                      ((k.replace("_", " ").capitalize(), v) for k, v in datos["indicadores"].items()),
                      (350, 85))
        for clave, titulo in (("estados", "Estados"), ("prioridades", "Prioridades"),
                              ("categorias", "Categorías"), ("tecnicos", "Técnicos")):
            encabezados = ("Nombre", "Total", "Activos") if clave == "tecnicos" else ("Nombre", "Total")
            filas = [(item.get("nombre", item.get("codigo")), item["total"], item["activos"])
                     if clave == "tecnicos" else (item.get("nombre", item.get("codigo")), item["total"])
                     for item in datos[clave]]
            agregar_tabla(titulo, encabezados, filas, (350, 85, 85) if clave == "tecnicos" else (350, 85))
        for clave, titulo in (("creados", "Tickets creados por mes"), ("cerrados", "Tickets cerrados por mes")):
            agregar_tabla(titulo, ("Mes", "Total"),
                          ((item["periodo"], item["total"]) for item in datos["tendencia"][clave]), (350, 85))
    elif tipo == "detalle":
        filas = filas_detalle(db, params, MAX_FILAS_PDF + 1).all()
        if len(filas) > MAX_FILAS_PDF:
            raise HTTPException(status_code=413, detail="El PDF admite hasta 2.000 tickets. Acotá los filtros o descargá el CSV.")
        agregar_tabla("Detalle de tickets", ("Número", "Fecha de creación", "Estado", "Categoría",
                      "Impacto", "Prioridad", "Técnico asignado"),
                      filas, (80, 120, 110, 115, 70, 70, 125))
    else:
        raise HTTPException(status_code=404, detail="Tipo de reporte desconocido")

    archivo = io.BytesIO()
    SimpleDocTemplate(archivo, pagesize=landscape(A4), leftMargin=24, rightMargin=24,
                      title="Reporte de tickets").build(contenido)
    return Response(archivo.getvalue(), media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="reporte_{tipo}_tickets.pdf"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })
