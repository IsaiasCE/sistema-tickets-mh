import { useAvisoTemporal } from "../useAvisoTemporal";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { BriefcaseBusiness, RefreshCw } from "lucide-react";
import { adminRequest, errorMessage, jsonOptions } from "./adminApi";
import "./AdminCatalogs.css";

type Area = { id: number; nombre: string; activo: boolean };
type Puesto = { id: number; nombre: string; area_id: number; area_nombre: string; activo: boolean; area_activa: boolean };

export default function PuestosAdmin() {
    const [puestos, setPuestos] = useState<Puesto[]>([]);
    const [areas, setAreas] = useState<Area[]>([]);
    const [revision, setRevision] = useState(0);
    const [loading, setLoading] = useState(true);
    const [areasLoading, setAreasLoading] = useState(true);
    const [areasReady, setAreasReady] = useState(false);
    const [loaded, setLoaded] = useState(false);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useAvisoTemporal();
    const [search, setSearch] = useState("");
    const [areaFilter, setAreaFilter] = useState("");
    const [editing, setEditing] = useState<Puesto | null>(null);
    const [name, setName] = useState("");
    const [areaId, setAreaId] = useState("");

    useEffect(() => {
        let active = true;
        adminRequest<{ puestos: Puesto[] }>("/api/puestos/todos")
            .then((data) => { if (active) { if (!Array.isArray(data.puestos)) throw new Error("Formato de puestos inválido."); setPuestos(data.puestos); setLoaded(true); } })
            .catch((err) => { if (active) setError(errorMessage(err)); })
            .finally(() => { if (active) setLoading(false); });
        return () => { active = false; };
    }, [revision]);

    useEffect(() => {
        let active = true;
        adminRequest<{ areas: Area[] }>("/api/areas/todas")
            .then((data) => { if (active) { if (!Array.isArray(data.areas)) throw new Error("Formato de áreas inválido."); setAreas(data.areas); setAreasReady(true); } })
            .catch((err) => { if (active) setError(`No se pudieron cargar las áreas: ${errorMessage(err)}`); })
            .finally(() => { if (active) setAreasLoading(false); });
        return () => { active = false; };
    }, [revision]);

    function select(puesto: Puesto | null) {
        setEditing(puesto); setName(puesto?.nombre ?? ""); setAreaId(puesto ? String(puesto.area_id) : ""); setError(""); setNotice("");
    }

    function reload() { setLoading(true); setAreasLoading(true); setError(""); setRevision((n) => n + 1); }

    async function save(event: FormEvent) {
        event.preventDefault();
        const clean = name.trim();
        const area = areas.find((item) => String(item.id) === areaId);
        if (!clean || clean.length > 120) { setError("El nombre debe tener entre 1 y 120 caracteres."); return; }
        if (!area) { setError("Seleccioná un área."); return; }
        if (!area.activo && (!editing || editing.area_id !== area.id)) { setError("El área de destino debe estar activa."); return; }
        const changes = editing ? { ...(clean !== editing.nombre ? { nombre: clean } : {}), ...(area.id !== editing.area_id ? { area_id: area.id } : {}) } : { nombre: clean, area_id: area.id };
        if (!Object.keys(changes).length) { setNotice("No hubo cambios."); return; }
        setSaving(true); setError(""); setNotice("");
        try {
            await adminRequest(editing ? `/api/puestos/${editing.id}` : "/api/puestos", jsonOptions(editing ? "PATCH" : "POST", changes));
            setNotice(editing ? "Puesto actualizado." : "Puesto creado.");
            setEditing(null); setName(""); setAreaId(""); reload();
        } catch (err) { setError(errorMessage(err)); }
        finally { setSaving(false); }
    }

    async function changeState(puesto: Puesto) {
        setSaving(true); setError(""); setNotice("");
        try {
            await adminRequest(`/api/puestos/${puesto.id}/estado`, jsonOptions("PATCH", { activo: !puesto.activo }));
            setNotice(puesto.activo ? "Puesto desactivado." : "Puesto activado.");
            reload();
        } catch (err) { setError(errorMessage(err)); }
        finally { setSaving(false); }
    }

    const shown = puestos.filter((p) => (!areaFilter || String(p.area_id) === areaFilter) && `${p.nombre} ${p.area_nombre}`.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));
    return <section className="td-panel ac-panel">
        <div className="ac-header"><div><span className="ac-eyebrow">Estructura de la empresa</span><h2><BriefcaseBusiness size={21} /> Puestos</h2><p>Relacioná cada puesto con su área de trabajo.</p></div><button className="td-boton" type="button" onClick={reload} disabled={loading || saving}><RefreshCw size={17} /> Actualizar</button></div>
        <div className="ac-statline"><span>{loaded ? `${puestos.length} ${puestos.length === 1 ? "puesto" : "puestos"}` : loading ? "Cargando puestos…" : "Puestos no disponibles"}</span><span>{areasReady ? `${areas.length} ${areas.length === 1 ? "área disponible" : "áreas disponibles"}` : areasLoading ? "Cargando áreas…" : "Áreas no disponibles"}</span></div>
        {error && <p className="td-error-mensaje" role="alert">{error}</p>}
        {notice && <p className="td-exito-mensaje" role="status">{notice}</p>}
        <div className="ac-posts-layout"><form className="ac-form ac-posts-form" onSubmit={(e) => void save(e)}>
            <h3>{editing ? `Editar puesto #${editing.id}` : "Nuevo puesto"}</h3>
            <div className="ac-field"><label htmlFor="puesto-name">Nombre</label><input id="puesto-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required disabled={saving} /></div>
            <div className="ac-field"><label htmlFor="puesto-area">Área</label><select id="puesto-area" value={areaId} onChange={(e) => setAreaId(e.target.value)} required disabled={saving || areasLoading || !areasReady}><option value="">Seleccionar área</option>{areas.filter((a) => a.activo || a.id === editing?.area_id).map((a) => <option key={a.id} value={a.id}>{a.nombre}{a.activo ? "" : " (inactiva)"}</option>)}</select></div>
            <div className="ac-actions ac-full"><button className="td-enviar" type="submit" disabled={saving || areasLoading || !areasReady || !name.trim() || !areaId}>{saving ? "Guardando..." : editing ? "Guardar cambios" : "Crear puesto"}</button>{editing && <button className="td-boton" type="button" onClick={() => select(null)} disabled={saving}>Cancelar</button>}</div>
        </form>
        <div className="ac-toolbar"><div><h3>Puestos registrados <span className="ac-count">{loaded ? puestos.length : loading ? "…" : "—"}</span></h3>{(search.trim() || areaFilter) && loaded && <p className="ac-help">{shown.length} {shown.length === 1 ? "coincidencia" : "coincidencias"}</p>}</div><div className="ac-toolbar-actions"><select className="ac-filter-select" aria-label="Filtrar puestos por área" value={areaFilter} onChange={(e) => setAreaFilter(e.target.value)} disabled={areasLoading || !areasReady}><option value="">Todas las áreas</option>{areas.map((area) => <option key={area.id} value={area.id}>{area.nombre}</option>)}</select><input className="ac-search" aria-label="Buscar puestos" placeholder="Buscar puesto o área" value={search} onChange={(e) => setSearch(e.target.value)} /></div></div>
        {loading ? <p role="status">Cargando puestos...</p> : shown.length === 0 ? <p className="ac-empty">{puestos.length ? "No hay puestos que coincidan." : "No hay puestos registrados."}</p> : <div className="ac-posts-list">{shown.map((p) => <article className="ac-item" key={p.id}><div><strong>{p.nombre}</strong><span className={`ac-status ${p.activo ? "" : "ac-inactive"}`}>{p.activo ? "Activo" : "Inactivo"}</span><p>Área: {p.area_nombre}{p.area_activa ? "" : " (inactiva)"}</p></div><div className="ac-actions"><button className="td-boton" type="button" onClick={() => select(p)} disabled={saving || areasLoading || !areasReady}>Editar</button><button className="td-boton" type="button" onClick={() => void changeState(p)} disabled={saving || !p.activo && !p.area_activa} title={!p.activo && !p.area_activa ? "Activá primero el área" : undefined}>{p.activo ? "Desactivar" : "Activar"}</button></div></article>)}</div>}
        </div>
    </section>;
}
