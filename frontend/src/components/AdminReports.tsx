import { useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, BarChart3, CalendarDays, RefreshCw } from "lucide-react";
import { adminRequest, errorMessage } from "./adminApi";
import "./AdminReports.css";

type Grupo = { codigo: string; total: number };
type Categoria = { id: number; nombre: string; total: number };
type Tecnico = { id: number; nombre: string; total: number; activos: number };
type Periodo = { periodo: string; total: number };
type Resumen = {
    indicadores: { total: number; activos: number; sin_asignar: number; sin_prioridad: number };
    estados: Grupo[];
    prioridades: Grupo[];
    categorias: Categoria[];
    tecnicos: Tecnico[];
    tendencia: { creados: Periodo[]; cerrados: Periodo[] };
    opciones: { categorias: { id: number; nombre: string }[]; tecnicos: { id: number; nombre: string }[] };
};
type Filtros = { desde: string; hasta: string; categoria_id: string; tecnico_id: string };

const inicial: Filtros = { desde: "", hasta: "", categoria_id: "", tecnico_id: "" };
const nombreEstado: Record<string, string> = {
    NUEVO: "Nuevo", ASIGNADO: "Asignado", EN_PROGRESO: "En progreso",
    EN_ESPERA_USUARIO: "En espera", SOLUCION_PROPUESTA: "Solución propuesta",
    REABIERTO: "Reabierto", CERRADO: "Cerrado", CANCELADO: "Cancelado",
};
const nombrePrioridad: Record<string, string> = {
    BAJA: "Baja", MEDIA: "Media", ALTA: "Alta", URGENTE: "Urgente", SIN_DEFINIR: "Sin definir",
};
const numero = new Intl.NumberFormat("es-PY");

function Barras({ items, total, tipo }: { items: Grupo[]; total: number; tipo: "estado" | "prioridad" }) {
    const codigos = tipo === "estado" ? Object.keys(nombreEstado) : Object.keys(nombrePrioridad);
    const valores = new Map(items.map((item) => [item.codigo, item.total]));
    const filas = [...codigos, ...items.map((item) => item.codigo).filter((codigo) => !codigos.includes(codigo))]
        .map((codigo) => ({ codigo, total: valores.get(codigo) ?? 0 }));
    return <div className="ar-barras">{filas.map((item) => <div className="ar-barra" key={item.codigo}>
        <div className="ar-barra-leyenda"><span>{tipo === "estado" ? nombreEstado[item.codigo] ?? item.codigo : nombrePrioridad[item.codigo] ?? item.codigo}</span><strong>{numero.format(item.total)}</strong></div>
        <div className="ar-pista" role="img" aria-label={`${item.codigo}: ${item.total} de ${total}`}><span className={`ar-relleno ar-${tipo}`} style={{ width: `${total ? item.total / total * 100 : 0}%` }} /></div>
    </div>)}</div>;
}

export default function AdminReports() {
    const [filtros, setFiltros] = useState<Filtros>(inicial);
    const [aplicados, setAplicados] = useState<Filtros>(inicial);
    const [revision, setRevision] = useState(0);
    const [datos, setDatos] = useState<Resumen | null>(null);
    const [cargando, setCargando] = useState(true);
    const [error, setError] = useState("");

    useEffect(() => {
        const controller = new AbortController();
        const params = new URLSearchParams();
        Object.entries(aplicados).forEach(([clave, valor]) => { if (valor) params.set(clave, valor); });
        adminRequest<Resumen>(`/api/reportes/resumen?${params}`, { signal: controller.signal })
            .then((resultado) => { if (!controller.signal.aborted) setDatos(resultado); })
            .catch((fallo: unknown) => { if (!controller.signal.aborted) { setDatos(null); setError(errorMessage(fallo)); } })
            .finally(() => { if (!controller.signal.aborted) setCargando(false); });
        return () => controller.abort();
    }, [aplicados, revision]);

    const tendencia = useMemo(() => {
        if (!datos) return [];
        const creados = new Map(datos.tendencia.creados.map((p) => [p.periodo, p.total]));
        const cerrados = new Map(datos.tendencia.cerrados.map((p) => [p.periodo, p.total]));
        return [...new Set([...creados.keys(), ...cerrados.keys()])].sort().slice(-12)
            .map((periodo) => ({ periodo, creados: creados.get(periodo) ?? 0, cerrados: cerrados.get(periodo) ?? 0 }));
    }, [datos]);
    const maxTendencia = Math.max(1, ...tendencia.flatMap((p) => [p.creados, p.cerrados]));
    const total = datos?.indicadores.total ?? 0;

    function actualizar() {
        setCargando(true);
        setError("");
        setRevision((actual) => actual + 1);
    }

    function aplicar(evento: FormEvent) {
        evento.preventDefault();
        if (filtros.desde && filtros.hasta && filtros.desde > filtros.hasta) {
            setError("La fecha inicial debe ser anterior a la final.");
            return;
        }
        setCargando(true);
        setError("");
        setAplicados({ ...filtros });
        setRevision((actual) => actual + 1);
    }

    return <section className="ar-panel" aria-label="Estadísticas administrativas">
        <div className="ar-encabezado"><div>
            <span className="ar-etiqueta"><BarChart3 size={16} /> ANÁLISIS DE SOPORTE</span>
            <h2>Visión general</h2>
            <p>Datos completos de tickets, actualizados al consultar el reporte.</p>
        </div><button className="ar-actualizar" onClick={actualizar} disabled={cargando}><RefreshCw size={17} /> Actualizar</button></div>

        <form className="ar-filtros" onSubmit={aplicar}>
            <label>Desde <input type="date" value={filtros.desde} onChange={(e) => setFiltros({ ...filtros, desde: e.target.value })} /></label>
            <label>Hasta <input type="date" value={filtros.hasta} onChange={(e) => setFiltros({ ...filtros, hasta: e.target.value })} /></label>
            <label>Categoría <select value={filtros.categoria_id} onChange={(e) => setFiltros({ ...filtros, categoria_id: e.target.value })}><option value="">Todas</option>{datos?.opciones.categorias.map((c) => <option value={c.id} key={c.id}>{c.nombre}</option>)}</select></label>
            <label>Técnico <select value={filtros.tecnico_id} onChange={(e) => setFiltros({ ...filtros, tecnico_id: e.target.value })}><option value="">Todos</option>{datos?.opciones.tecnicos.map((t) => <option value={t.id} key={t.id}>{t.nombre}</option>)}</select></label>
            <button className="ar-aplicar" type="submit">Aplicar filtros</button>
            <button className="ar-limpiar" type="button" onClick={() => { setFiltros(inicial); setAplicados(inicial); actualizar(); }}>Limpiar</button>
        </form>
        <p className="ar-nota"><CalendarDays size={14} /> Las fechas filtran la creación del ticket. Sin fechas se incluye todo el historial.</p>

        {error && <div className="ar-error" role="alert"><AlertCircle size={18} /> {error}</div>}
        {cargando && <p className="ar-cargando" role="status">Cargando estadísticas…</p>}
        {!cargando && datos && <>
            <div className="ar-indicadores">
                <article className="ar-indicador ar-destacado"><span>Tickets totales</span><strong>{numero.format(total)}</strong><small>En el período seleccionado</small></article>
                <article className="ar-indicador"><span>En atención</span><strong>{numero.format(datos.indicadores.activos)}</strong><small>Todos salvo cerrados y cancelados</small></article>
                <article className="ar-indicador"><span>Sin asignar</span><strong>{numero.format(datos.indicadores.sin_asignar)}</strong><small>Tickets activos</small></article>
                <article className="ar-indicador"><span>Sin prioridad</span><strong>{numero.format(datos.indicadores.sin_prioridad)}</strong><small>Del conjunto filtrado</small></article>
            </div>
            {total === 0 && <div className="ar-sin-datos">No hay tickets para estos filtros. Cambiá el período o limpiá los filtros.</div>}
            {total > 0 && <>
                <div className="ar-grid">
                    <article className="ar-card"><div className="ar-card-titulo"><h3>Estados</h3><span>{numero.format(total)} tickets</span></div><Barras items={datos.estados} total={total} tipo="estado" /></article>
                    <article className="ar-card"><div className="ar-card-titulo"><h3>Prioridades</h3><span>Distribución actual</span></div><Barras items={datos.prioridades} total={total} tipo="prioridad" /></article>
                    <article className="ar-card"><div className="ar-card-titulo"><h3>Categorías</h3><span>{datos.categorias.length} con tickets</span></div><div className="ar-lista">{datos.categorias.map((c) => <div key={c.id}><span>{c.nombre}</span><strong>{numero.format(c.total)}</strong></div>)}</div></article>
                    <article className="ar-card"><div className="ar-card-titulo"><h3>Carga por técnico</h3><span>Asignación actual</span></div>{datos.tecnicos.length ? <div className="ar-lista">{datos.tecnicos.map((t) => <div key={t.id}><span>{t.nombre}<small>{numero.format(t.total)} asignados</small></span><strong>{numero.format(t.activos)} activos</strong></div>)}</div> : <p className="ar-vacio">No hay tickets asignados a técnicos en este conjunto.</p>}</article>
                </div>
                <article className="ar-card ar-tendencia"><div className="ar-card-titulo"><div><h3>Tendencia mensual</h3><p>Últimos 12 meses con actividad · tickets creados y soluciones aceptadas de este conjunto</p></div><div className="ar-leyenda"><span>● Creados</span><span>● Cerrados</span></div></div>
                    {tendencia.length ? <div className="ar-meses">{tendencia.map((p) => <div className="ar-mes" key={p.periodo}><div className="ar-columnas"><span className="ar-columna ar-creados" title={`${p.creados} creados`} style={{ height: `${p.creados / maxTendencia * 100}%` }} /><span className="ar-columna ar-cerrados" title={`${p.cerrados} cerrados`} style={{ height: `${p.cerrados / maxTendencia * 100}%` }} /></div><strong>{p.periodo}</strong><small>{p.creados} / {p.cerrados}</small></div>)}</div> : <p className="ar-vacio">Sin fechas disponibles.</p>}
                </article>
            </>}
        </>}
    </section>;
}
