import { useAvisoTemporal } from "../useAvisoTemporal";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { createPortal } from "react-dom";
import { Plus, RefreshCw, Users, X } from "lucide-react";
import { adminRequest, errorMessage, jsonOptions } from "./adminApi";
import "./AdminCatalogs.css";

type Usuario = { id: number; ci: string; nombre_completo: string; correo_electronico: string; correo_verificado_en: string | null; telefono: string | null; puesto_id: number | null; activo: boolean; debe_cambiar_password: boolean; roles: string[] };
type Puesto = { id: number; nombre: string; area_nombre: string; activo: boolean; area_activa: boolean };
type Form = { ci: string; nombre_completo: string; correo_electronico: string; telefono: string; puesto_id: string; rol: "USUARIO" | "TECNICO" };
const empty: Form = { ci: "", nombre_completo: "", correo_electronico: "", telefono: "", puesto_id: "", rol: "USUARIO" };
const limit = 20;

export default function UsuariosAdmin({ adminId, usuarioSeleccionado = null }: { adminId: number; usuarioSeleccionado?: number | null }) {
    const [users, setUsers] = useState<Usuario[]>([]);
    const [posts, setPosts] = useState<Puesto[]>([]);
    const [total, setTotal] = useState(0);
    const [page, setPage] = useState(1);
    const [revision, setRevision] = useState(0);
    const [loading, setLoading] = useState(true);
    const [postsLoading, setPostsLoading] = useState(true);
    const [postsReady, setPostsReady] = useState(false);
    const [loaded, setLoaded] = useState(false);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useAvisoTemporal();
    const [search, setSearch] = useState("");
    const [editing, setEditing] = useState<Usuario | null>(null);
    const [perfil, setPerfil] = useState<Usuario | null>(null);
    const [errorPerfil, setErrorPerfil] = useState("");
    const [modalOpen, setModalOpen] = useState(false);
    const [form, setForm] = useState<Form>(empty);
    const dialogRef = useRef<HTMLDivElement>(null);
    const firstFieldRef = useRef<HTMLInputElement>(null);
    const openerRef = useRef<HTMLElement | null>(null);
    const savingRef = useRef(false);

    useEffect(() => { savingRef.current = saving; }, [saving]);

    useEffect(() => {
        if (usuarioSeleccionado === null) { setPerfil(null); return; }
        let active = true;
        adminRequest<Usuario>(`/api/usuarios/${usuarioSeleccionado}`)
            .then((data) => { if (active) { setPerfil(data); setErrorPerfil(""); } })
            .catch((err) => { if (active) setErrorPerfil(errorMessage(err)); });
        return () => { active = false; };
    }, [usuarioSeleccionado, revision]);

    useEffect(() => {
        let active = true;
        adminRequest<{ usuarios: Usuario[]; total: number }>(`/api/usuarios?pagina=${page}&limite=${limit}`).then((u) => {
            if (!active) return;
            if (!Array.isArray(u.usuarios) || typeof u.total !== "number") throw new Error("Formato de usuarios inválido.");
            // El total de la API nunca debe quedar por debajo de las filas recibidas.
            setUsers(u.usuarios);
            setTotal(Math.max(u.total, (page - 1) * limit + u.usuarios.length));
            setLoaded(true);
        }).catch((err) => { if (active) setError(errorMessage(err)); })
            .finally(() => { if (active) setLoading(false); });
        return () => { active = false; };
    }, [page, revision]);

    useEffect(() => {
        let active = true;
        adminRequest<{ puestos: Puesto[] }>("/api/puestos/todos")
            .then((data) => { if (active) { if (!Array.isArray(data.puestos)) throw new Error("Formato de puestos inválido."); setPosts(data.puestos); setPostsReady(true); } })
            .catch((err) => { if (active) setError(`No se pudieron cargar los puestos: ${errorMessage(err)}`); })
            .finally(() => { if (active) setPostsLoading(false); });
        return () => { active = false; };
    }, [revision]);

    useEffect(() => {
        if (!modalOpen) return;
        const previousOverflow = document.body.style.overflow;
        const app = document.querySelector<HTMLElement>(".mh-app");
        const previousInert = app?.inert ?? false;
        document.body.style.overflow = "hidden";
        if (app) app.inert = true;
        firstFieldRef.current?.focus();
        function onKeyDown(event: KeyboardEvent) {
            if (event.key === "Escape") {
                if (!savingRef.current) { event.preventDefault(); setModalOpen(false); }
                return;
            }
            if (event.key !== "Tab" || !dialogRef.current) return;
            const focusables = Array.from(dialogRef.current.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'));
            if (!focusables.length) return;
            const first = focusables[0], last = focusables[focusables.length - 1];
            if (!dialogRef.current.contains(document.activeElement)) { event.preventDefault(); first.focus(); return; }
            if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
            else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        }
        document.addEventListener("keydown", onKeyDown);
        return () => {
            document.body.style.overflow = previousOverflow;
            if (app) app.inert = previousInert;
            document.removeEventListener("keydown", onKeyDown);
            openerRef.current?.focus();
        };
    }, [modalOpen]);

    function reload() { setLoading(true); setPostsLoading(true); setError(""); setRevision((n) => n + 1); }
    function goPage(next: number) { setLoading(true); setError(""); setPage(next); }

    function update<K extends keyof Form>(key: K, value: Form[K]) { setForm((current) => ({ ...current, [key]: value })); }
    function openForm(user: Usuario | null, opener: HTMLElement) {
        openerRef.current = opener;
        setEditing(user);
        setForm(user ? { ci: user.ci, nombre_completo: user.nombre_completo, correo_electronico: user.correo_electronico, telefono: user.telefono ?? "", puesto_id: user.puesto_id === null ? "" : String(user.puesto_id), rol: "USUARIO" } : empty);
        setError(""); setNotice(""); setModalOpen(true);
    }

    function closeForm() {
        if (saving) return;
        setModalOpen(false); setEditing(null); setForm(empty); setError("");
    }

    async function save(event: FormEvent) {
        event.preventDefault();
        const ci = form.ci.trim(), name = form.nombre_completo.trim(), email = form.correo_electronico.trim().toLowerCase(), phone = form.telefono.trim();
        const post = posts.find((p) => String(p.id) === form.puesto_id);
        if (!ci || ci.length > 20 || !name || name.length > 150 || !email || email.length > 150 || phone.length > 30) { setError("Revisá los campos obligatorios y sus longitudes."); return; }
        if (form.puesto_id && !post) { setError("Seleccioná un puesto válido."); return; }
        if (post && (!post.activo || !post.area_activa) && (!editing || editing.puesto_id !== post.id)) { setError("El puesto y su área deben estar activos."); return; }
        const data = { nombre_completo: name, correo_electronico: email, telefono: phone || null, puesto_id: post?.id ?? null };
        const changes = editing ? Object.fromEntries(Object.entries(data).filter(([key, value]) => editing[key as keyof Usuario] !== value)) : { ...data, ci, rol: form.rol };
        if (!Object.keys(changes).length) { setNotice("No hubo cambios."); closeForm(); return; }
        setSaving(true); setError(""); setNotice("");
        try {
            if (editing) {
                const result = await adminRequest<{ mensaje: string }>(`/api/usuarios/${editing.id}`, jsonOptions("PATCH", changes));
                setNotice(result.mensaje);
            } else {
                const result = await adminRequest<{ mensaje: string }>("/api/usuarios", jsonOptions("POST", changes));
                setNotice(result.mensaje);
                setSearch("");
                setPage(Math.ceil((total + 1) / limit));
            }
            setModalOpen(false); setEditing(null); setForm(empty); reload();
        } catch (err) { setError(errorMessage(err)); }
        finally { setSaving(false); }
    }

    async function changeState(user: Usuario) {
        setSaving(true); setError(""); setNotice("");
        try {
            await adminRequest(`/api/usuarios/${user.id}/estado`, jsonOptions("PATCH", { activo: !user.activo }));
            setNotice(user.activo ? "Usuario desactivado. Sus sesiones fueron revocadas." : "Usuario activado. El backend exigirá cambio de contraseña al ingresar.");
            reload();
        } catch (err) { setError(errorMessage(err)); }
        finally { setSaving(false); }
    }

    async function resetPassword(user: Usuario) {
        if (!window.confirm(`¿Enviar un enlace para establecer una nueva contraseña a ${user.nombre_completo} (${user.correo_electronico})? La contraseña actual seguirá vigente hasta que use el enlace.`)) return;
        setSaving(true); setError(""); setNotice("");
        try {
            const result = await adminRequest<{ mensaje: string }>(`/api/usuarios/${user.id}/reset-password`, jsonOptions("POST", {}));
            setNotice(`${result.mensaje}: ${user.correo_electronico}.`);
            reload();
        } catch (err) { setError(errorMessage(err)); }
        finally { setSaving(false); }
    }

    const shown = users.filter((u) => `${u.ci} ${u.nombre_completo} ${u.correo_electronico}`.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));
    const pages = Math.max(1, Math.ceil(total / limit));
    const roleLabel: Record<string, string> = { ADMIN: "Administrador", TECNICO: "Técnico", USUARIO: "Usuario" };
    return <section className="td-panel ac-panel ac-users">
        <div className="ac-header"><div><span className="ac-eyebrow">Administración de cuentas</span><h2><Users size={22} /> Directorio de usuarios</h2><p>Consultá cuentas, roles y estado. Editá los datos desde cada fila.</p></div><button className="td-boton" type="button" onClick={reload} disabled={loading || saving}><RefreshCw size={17} /> Actualizar</button></div>
        {errorPerfil && <p className="td-error-mensaje" role="alert">{errorPerfil}</p>}
        {perfil && <section className="ac-perfil-directo" aria-label={`Perfil de ${perfil.nombre_completo}`}>
            <div><span className="ac-eyebrow">Perfil seleccionado</span><h3>{perfil.nombre_completo}</h3>
                <p>{perfil.correo_electronico} · {perfil.roles.join(", ")} · {perfil.activo ? "Activo" : "Inactivo"}</p>
                <p>CI: {perfil.ci} · Teléfono: {perfil.telefono || "No registrado"}</p></div>
            <button className="td-boton" type="button" onClick={(e) => openForm(perfil, e.currentTarget)} disabled={saving || !postsReady}>Editar perfil</button>
        </section>}
        {!modalOpen && error && <p className="td-error-mensaje" role="alert">{error}</p>}
        {notice && <p className="td-exito-mensaje" role="status">{notice}</p>}
        <div className="ac-toolbar ac-toolbar-users"><div><h3>Usuarios registrados <span className="ac-count">{loaded ? total : loading ? "…" : "—"}</span></h3><p className="ac-help">{!loaded ? loading ? "Cargando usuarios…" : "Total no disponible." : search.trim() ? `${shown.length} ${shown.length === 1 ? "coincidencia" : "coincidencias"} en esta página` : `Mostrando ${users.length ? (page - 1) * limit + 1 : 0}–${(page - 1) * limit + users.length} de ${total}`}</p></div><div className="ac-toolbar-actions"><input className="ac-search" aria-label="Buscar usuarios en esta página" placeholder="Nombre, cédula o correo" value={search} onChange={(e) => setSearch(e.target.value)} /><button className="td-enviar ac-add" type="button" onClick={(e) => openForm(null, e.currentTarget)} disabled={loading || postsLoading || !postsReady || saving}><Plus size={17} /> Añadir usuario</button></div></div>
        {loading ? <p role="status">Cargando usuarios...</p> : shown.length === 0 ? <p className="ac-empty">{users.length ? "No hay coincidencias en esta página." : "No hay usuarios en esta página."}</p> : <div className="ac-list">{shown.map((u) => <article className="ac-item ac-user-item" key={u.id}>
            <div className="ac-user-main"><div className="ac-user-title"><strong>{u.nombre_completo}</strong><span className={`ac-status ${u.activo ? "" : "ac-inactive"}`}>{u.activo ? "Activo" : "Inactivo"}</span></div><div className="ac-user-meta"><span>CI {u.ci}</span><span>{u.correo_electronico}</span>{u.puesto_id && <span>{posts.find((p) => p.id === u.puesto_id)?.nombre ?? `Puesto #${u.puesto_id}`}</span>}</div><div className="ac-user-tags">{u.roles.length ? u.roles.map((role) => <span className="ac-role" key={role}>{roleLabel[role] ?? role}</span>) : <span className="ac-role">Sin rol</span>}{!u.correo_verificado_en && <span className="ac-password-pending">Correo pendiente de verificación</span>}{u.debe_cambiar_password && <span className="ac-password-pending">Cambio de contraseña pendiente</span>}</div></div>
            <div className="ac-actions"><button className="td-boton" type="button" onClick={(e) => openForm(u, e.currentTarget)} disabled={postsLoading || !postsReady || saving}>Editar</button>{u.id !== adminId && <button className="td-boton" type="button" onClick={() => void resetPassword(u)} disabled={saving || !u.activo}>Restablecer contraseña</button>}{!u.roles.includes("ADMIN") && u.id !== adminId && <button className="td-boton" type="button" onClick={() => void changeState(u)} disabled={saving}>{u.activo ? "Desactivar" : "Activar"}</button>}</div>
        </article>)}</div>}
        <div className="ac-pagination"><button className="td-boton" type="button" onClick={() => goPage(page - 1)} disabled={loading || page <= 1}>Anterior</button><span>Página {page} de {pages}</span><button className="td-boton" type="button" onClick={() => goPage(page + 1)} disabled={loading || page >= pages}>Siguiente</button></div>
        {modalOpen && createPortal(<div className="ac-modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) closeForm(); }}><div className="ac-modal" ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="ac-modal-title" aria-describedby="ac-modal-description" tabIndex={-1}>
            <div className="ac-modal-header"><div><span className="ac-eyebrow">Administración de cuentas</span><h2 id="ac-modal-title">{editing ? "Editar usuario" : "Añadir usuario"}</h2><p id="ac-modal-description">{editing ? "Actualizá los datos de esta cuenta." : "Completá los datos para crear una cuenta nueva."}</p></div><button className="ac-close" type="button" aria-label="Cerrar ventana" onClick={closeForm} disabled={saving}><X size={20} /></button></div>
            {error && <p className="td-error-mensaje ac-modal-error" role="alert">{error}</p>}
            <form className="ac-form ac-modal-form" onSubmit={(e) => void save(e)}>
                <div className="ac-field"><label htmlFor="user-ci">Cédula{editing ? " (solo lectura)" : ""}</label><input ref={firstFieldRef} id="user-ci" value={form.ci} onChange={(e) => update("ci", e.target.value)} maxLength={20} required readOnly={!!editing} disabled={saving} /></div>
                <div className="ac-field"><label htmlFor="user-name">Nombre completo</label><input id="user-name" value={form.nombre_completo} onChange={(e) => update("nombre_completo", e.target.value)} maxLength={150} required disabled={saving} /></div>
                <div className="ac-field"><label htmlFor="user-email">Correo electrónico</label><input id="user-email" type="email" value={form.correo_electronico} onChange={(e) => update("correo_electronico", e.target.value)} maxLength={150} required disabled={saving} /></div>
                <div className="ac-field"><label htmlFor="user-phone">Teléfono (opcional)</label><input id="user-phone" value={form.telefono} onChange={(e) => update("telefono", e.target.value)} maxLength={30} disabled={saving} /></div>
                <div className="ac-field"><label htmlFor="user-post">Puesto (opcional)</label><select id="user-post" value={form.puesto_id} onChange={(e) => update("puesto_id", e.target.value)} disabled={saving}><option value="">Sin puesto</option>{posts.filter((p) => (p.activo && p.area_activa) || p.id === editing?.puesto_id).map((p) => <option key={p.id} value={p.id}>{p.nombre} · {p.area_nombre}{p.activo && p.area_activa ? "" : " (inactivo)"}</option>)}</select></div>
                {!editing && <div className="ac-field"><label htmlFor="user-role">Rol inicial</label><select id="user-role" value={form.rol} onChange={(e) => update("rol", e.target.value as Form["rol"])} disabled={saving}><option value="USUARIO">Usuario</option><option value="TECNICO">Técnico</option></select></div>}
                {editing && <p className="ac-help ac-full">Roles de acceso (solo lectura): {editing.roles.map((rol) => roleLabel[rol] ?? rol).join(", ") || "Ninguno"}.</p>}
                <div className="ac-actions ac-full ac-modal-footer"><button className="td-boton" type="button" onClick={closeForm} disabled={saving}>Cancelar</button><button className="td-enviar" type="submit" disabled={saving}>{saving ? "Guardando..." : editing ? "Guardar cambios" : "Crear usuario"}</button></div>
            </form>
        </div></div>, document.body)}
    </section>;
}
