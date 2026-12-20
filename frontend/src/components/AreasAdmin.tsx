import { useAvisoTemporal } from "../useAvisoTemporal";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Building2, RefreshCw } from "lucide-react";
import { adminRequest, errorMessage, jsonOptions } from "./adminApi";
import "./AdminCatalogs.css";

type Area = { id: number; nombre: string; activo: boolean };

export default function AreasAdmin() {
    const [areas, setAreas] = useState<Area[]>([]);
    const [revision, setRevision] = useState(0);
    const [loading, setLoading] = useState(true);
    const [loaded, setLoaded] = useState(false);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useAvisoTemporal();
    const [search, setSearch] = useState("");
    const [editing, setEditing] = useState<Area | null>(null);
    const [name, setName] = useState("");

    useEffect(() => {
        let active = true;
        adminRequest<{ areas: Area[] }>("/api/areas/todas")
            .then((data) => { if (active) { if (!Array.isArray(data.areas)) throw new Error("Formato de áreas inválido."); setAreas(data.areas); setLoaded(true); } })
            .catch((err) => { if (active) setError(errorMessage(err)); })
            .finally(() => { if (active) setLoading(false); });
        return () => { active = false; };
    }, [revision]);

    function select(area: Area | null) {
        setEditing(area); setName(area?.nombre ?? ""); setError(""); setNotice("");
    }

    function reload() { setLoading(true); setError(""); setRevision((n) => n + 1); }

    async function save(event: FormEvent) {
        event.preventDefault();
        const clean = name.trim();
        if (!clean || clean.length > 120) { setError("El nombre debe tener entre 1 y 120 caracteres."); return; }
        if (editing && clean === editing.nombre) { setNotice("No hubo cambios."); return; }
        setSaving(true); setError(""); setNotice("");
        try {
            await adminRequest(editing ? `/api/areas/${editing.id}` : "/api/areas", jsonOptions(editing ? "PATCH" : "POST", { nombre: clean }));
            setNotice(editing ? "Área actualizada." : "Área creada.");
            setEditing(null); setName(""); reload();
        } catch (err) { setError(errorMessage(err)); }
        finally { setSaving(false); }
    }

    async function changeState(area: Area) {
        setSaving(true); setError(""); setNotice("");
        try {
            await adminRequest(`/api/areas/${area.id}/estado`, jsonOptions("PATCH", { activo: !area.activo }));
            setNotice(area.activo ? "Área desactivada." : "Área activada.");
            reload();
        } catch (err) { setError(errorMessage(err)); }
        finally { setSaving(false); }
    }

    const shown = areas.filter((area) => area.nombre.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));
    return <section className="td-panel ac-panel">
        <div className="ac-header"><div><span className="ac-eyebrow">Estructura de la empresa</span><h2><Building2 size={21} /> Áreas</h2><p>Organizá las áreas que se usan para clasificar puestos.</p></div><button className="td-boton" type="button" onClick={reload} disabled={loading || saving}><RefreshCw size={17} /> Actualizar</button></div>
        <div className="ac-statline">{loaded ? <><span>{areas.length} {areas.length === 1 ? "área" : "áreas"}</span><span>{areas.filter((area) => area.activo).length} {areas.filter((area) => area.activo).length === 1 ? "activa" : "activas"}</span></> : <span>{loading ? "Cargando áreas…" : "Datos no disponibles"}</span>}</div>
        {error && <p className="td-error-mensaje" role="alert">{error}</p>}
        {notice && <p className="td-exito-mensaje" role="status">{notice}</p>}
        <div className="ac-area-layout"><div className="ac-area-list">
        <div className="ac-toolbar"><div><h3>Áreas registradas <span className="ac-count">{loaded ? areas.length : loading ? "…" : "—"}</span></h3>{search.trim() && loaded && <p className="ac-help">{shown.length} {shown.length === 1 ? "coincidencia" : "coincidencias"}</p>}</div><input className="ac-search" aria-label="Buscar áreas" placeholder="Buscar área" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
        {loading ? <p role="status">Cargando áreas...</p> : shown.length === 0 ? <p className="ac-empty">{areas.length ? "No hay áreas que coincidan." : "No hay áreas registradas."}</p> : <div className="ac-list">{shown.map((area) => <article className="ac-item" key={area.id}><div><strong>{area.nombre}</strong><span className={`ac-status ${area.activo ? "" : "ac-inactive"}`}>{area.activo ? "Activa" : "Inactiva"}</span></div><div className="ac-actions"><button className="td-boton" type="button" onClick={() => select(area)} disabled={saving}>Editar</button><button className="td-boton" type="button" onClick={() => void changeState(area)} disabled={saving}>{area.activo ? "Desactivar" : "Activar"}</button></div></article>)}</div>}
        </div><form className="ac-form ac-area-form" onSubmit={(e) => void save(e)}>
            <h3>{editing ? `Editar área #${editing.id}` : "Nueva área"}</h3>
            <div className="ac-field ac-full"><label htmlFor="area-name">Nombre</label><input id="area-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required disabled={saving} /></div>
            <div className="ac-actions ac-full"><button className="td-enviar" type="submit" disabled={saving || !name.trim()}>{saving ? "Guardando..." : editing ? "Guardar cambios" : "Crear área"}</button>{editing && <button className="td-boton" type="button" onClick={() => select(null)} disabled={saving}>Cancelar</button>}</div>
        </form></div>
    </section>;
}
