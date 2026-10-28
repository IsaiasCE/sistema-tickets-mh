"""Estadísticas globales de tickets, disponibles solo para ADMIN."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.permissions import requerir_admin
from app.database.connection import get_db


router = APIRouter(prefix="/api/reportes", tags=["Reportes"])


@router.get("/resumen")
def resumen_tickets(
    desde: date | None = None,
    hasta: date | None = None,
    categoria_id: int | None = Query(default=None, gt=0),
    tecnico_id: int | None = Query(default=None, gt=0),
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db),
):
    """Agrega todos los tickets que cumplen los filtros, sin paginación ni escrituras.

    El período filtra la fecha de creación. La tendencia de cierres cuenta la
    aceptación de soluciones de ese mismo conjunto de tickets.
    """
    if desde and hasta and desde > hasta:
        raise HTTPException(status_code=422, detail="La fecha inicial debe ser anterior a la final")

    params = {
        "desde": desde,
        "hasta": hasta,
        "categoria_id": categoria_id,
        "tecnico_id": tecnico_id,
    }
    condiciones = """
        WHERE (CAST(:desde AS date) IS NULL OR t.creado_en >= CAST(:desde AS date))
          AND (CAST(:hasta AS date) IS NULL OR t.creado_en < CAST(:hasta AS date) + INTERVAL '1 day')
          AND (CAST(:categoria_id AS bigint) IS NULL OR t.categoria_id = :categoria_id)
          AND (CAST(:tecnico_id AS bigint) IS NULL OR t.asignado_a_id = :tecnico_id)
    """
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
        "filtros": {"desde": desde, "hasta": hasta, "categoria_id": categoria_id, "tecnico_id": tecnico_id},
        "indicadores": dict(indicadores),
        "estados": estados,
        "prioridades": prioridades,
        "categorias": categorias,
        "tecnicos": tecnicos,
        "tendencia": {"creados": creados, "cerrados": cerrados},
        "opciones": {"categorias": opciones_categorias, "tecnicos": opciones_tecnicos},
    }
