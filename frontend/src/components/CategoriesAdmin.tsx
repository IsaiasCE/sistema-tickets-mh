import { useAvisoTemporal } from "../useAvisoTemporal";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, Tags } from "lucide-react";
import "./CategoriesAdmin.css";
import "./AdminCatalogs.css";

type Categoria = { id: number; nombre: string; descripcion: string | null; activo: boolean };

async function errorHttp(respuesta: Response): Promise<string> {
    const datos: unknown = await respuesta.json().catch(() => null);
    const detalle = datos && typeof datos === "object" && "detail" in datos ? datos.detail : null;
    const texto = typeof detalle === "string" ? detalle : Array.isArray(detalle) ? detalle.map((item) => item?.msg).filter((item): item is string => typeof item === "string").join(". ") : "";
    return `${texto || "No se pudo completar la operación."} (HTTP ${respuesta.status})`;
}

export default function CategoriesAdmin() {
    const [categorias, setCategorias] = useState<Categoria[]>([]);
    const [recarga, setRecarga] = useState(0);
    const [cargando, setCargando] = useState(true);
    const [cargado, setCargado] = useState(false);
    const [guardando, setGuardando] = useState(false);
    const [error, setError] = useState("");
    const [aviso, setAviso] = useAvisoTemporal();
    const [editando, setEditando] = useState<number | null>(null);
    const [nombre, setNombre] = useState("");
    const [descripcion, setDescripcion] = useState("");
    const [busqueda, setBusqueda] = useState("");

    useEffect(() => {
        const controller = new AbortController();
        async function cargar() {
            setCargando(true);
            setError("");
            try {
                const respuesta = await fetch("/api/categorias/todas", { credentials: "same-origin", signal: controller.signal });
                if (!respuesta.ok) throw new Error(await errorHttp(respuesta));
                const datos: { categorias?: Categoria[] } = await respuesta.json();
                if (!Array.isArray(datos.categorias)) throw new Error("El catálogo de categorías no tiene el formato esperado.");
                if (!controller.signal.aborted) { setCategorias(datos.categorias); setCargado(true); }
            } catch (err) {
                if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "No se pudieron cargar las categorías.");
            } finally {
                if (!controller.signal.aborted) setCargando(false);
            }
        }
        void cargar();
        return () => controller.abort();
    }, [recarga]);

    function seleccionar(categoria: Categoria | null) {
        setEditando(categoria?.id ?? null);
        setNombre(categoria?.nombre ?? "");
        setDescripcion(categoria?.descripcion ?? "");
        setError("");
        setAviso("");
    }

    async function guardar(evento: FormEvent) {
        evento.preventDefault();
        const limpio = nombre.trim();
        if (!limpio || limpio.length > 120 || descripcion.length > 1000) return;
        setGuardando(true);
        setError("");
        setAviso("");
        try {
            const respuesta = await fetch(editando === null ? "/api/categorias" : `/api/categorias/${editando}`, {
                method: editando === null ? "POST" : "PATCH",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ nombre: limpio, descripcion: descripcion.trim() || null }),
            });
            if (!respuesta.ok) throw new Error(await errorHttp(respuesta));
            setAviso(editando === null ? "Categoría creada." : "Categoría actualizada.");
            setEditando(null); setNombre(""); setDescripcion("");
            setRecarga((n) => n + 1);
        } catch (err) {
            setError(err instanceof Error ? err.message : "No se pudo guardar la categoría.");
        } finally { setGuardando(false); }
    }

    async function cambiarEstado(categoria: Categoria) {
        setGuardando(true); setError(""); setAviso("");
        try {
            const respuesta = await fetch(`/api/categorias/${categoria.id}/estado`, {
                method: "PATCH", credentials: "same-origin", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ activo: !categoria.activo }),
            });
            if (!respuesta.ok) throw new Error(await errorHttp(respuesta));
            setAviso(categoria.activo ? "Categoría desactivada." : "Categoría activada.");
            setRecarga((n) => n + 1);
        } catch (err) {
            setError(err instanceof Error ? err.message : "No se pudo cambiar el estado.");
        } finally { setGuardando(false); }
    }

    async function eliminar(categoria: Categoria) {
        if (!window.confirm(`¿Eliminar la categoría «${categoria.nombre}»?`)) return;
        setGuardando(true); setError(""); setAviso("");
        try {
            const respuesta = await fetch(`/api/categorias/${categoria.id}`, {
                method: "DELETE", credentials: "same-origin",
            });
            if (!respuesta.ok) throw new Error(await errorHttp(respuesta));
            if (editando === categoria.id) seleccionar(null);
            setAviso("Categoría eliminada.");
            setRecarga((n) => n + 1);
        } catch (err) {
            setError(err instanceof Error ? err.message : "No se pudo eliminar la categoría.");
        } finally { setGuardando(false); }
    }

    const visibles = categorias.filter((categoria) => `${categoria.nombre} ${categoria.descripcion ?? ""}`.toLocaleLowerCase().includes(busqueda.trim().toLocaleLowerCase()));

    return <section className="td-panel ca-panel">
        <div className="ca-cabecera"><div><span className="ac-eyebrow">Clasificación de solicitudes</span><h2><Tags size={21} /> Categorías</h2><p>Administrá las categorías que aparecen al crear un ticket.</p></div><button className="td-boton" type="button" onClick={() => setRecarga((n) => n + 1)} disabled={cargando || guardando}><RefreshCw size={17} /> Actualizar</button></div>
        {error && <p className="td-error-mensaje" role="alert"><AlertCircle size={17} /> {error}</p>}
        {aviso && <p className="td-exito-mensaje" role="status"><CheckCircle2 size={17} /> {aviso}</p>}
        <div className="ca-layout"><div className="ca-main"><div className="ca-toolbar"><div><h3>Categorías registradas <span className="ac-count">{cargado ? categorias.length : cargando ? "…" : "—"}</span></h3><p>{!cargado ? cargando ? "Cargando categorías…" : "Datos no disponibles." : busqueda.trim() ? `${visibles.length} ${visibles.length === 1 ? "coincidencia" : "coincidencias"}` : "Elegí una categoría para editarla o cambiar su estado."}</p></div><input aria-label="Buscar categorías" placeholder="Buscar categoría" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} /></div>
        {cargando ? <p role="status">Cargando categorías...</p> : visibles.length === 0 ? <p className="ac-empty">{categorias.length ? "No hay categorías que coincidan." : "No hay categorías registradas."}</p> : <div className="ca-lista">{visibles.map((categoria) => <article key={categoria.id} className="ca-item"><div><strong>{categoria.nombre}</strong> <span>{categoria.activo ? "Activa" : "Inactiva"}</span><p>{categoria.descripcion || "Sin descripción"}</p></div><div className="ca-acciones"><button className="td-boton" type="button" onClick={() => seleccionar(categoria)} disabled={guardando}>Editar</button><button className="td-boton" type="button" onClick={() => void cambiarEstado(categoria)} disabled={guardando}>{categoria.activo ? "Desactivar" : "Activar"}</button><button className="td-boton" type="button" onClick={() => void eliminar(categoria)} disabled={guardando}>Eliminar</button></div></article>)}</div>}</div>
        <form className="ca-form" onSubmit={(e) => void guardar(e)}>
            <h3>{editando === null ? "Nueva categoría" : `Editar categoría #${editando}`}</h3>
            <label htmlFor="ca-nombre">Nombre</label><input id="ca-nombre" value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={120} required disabled={guardando} />
            <label htmlFor="ca-descripcion">Descripción</label><textarea id="ca-descripcion" value={descripcion} onChange={(e) => setDescripcion(e.target.value)} maxLength={1000} rows={3} disabled={guardando} />
            <div className="ca-acciones"><button className="td-enviar" type="submit" disabled={guardando || !nombre.trim()}>{guardando ? "Guardando..." : editando === null ? "Crear categoría" : "Guardar cambios"}</button>{editando !== null && <button className="td-boton" type="button" onClick={() => seleccionar(null)} disabled={guardando}>Cancelar</button>}</div>
        </form></div>
    </section>;
}
