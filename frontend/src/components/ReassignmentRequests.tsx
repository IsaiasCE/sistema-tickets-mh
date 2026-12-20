import { useAvisoTemporal } from "../useAvisoTemporal";
import { useEffect, useState } from "react";
import useAutoRefresh from "../useAutoRefresh";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, RefreshCw } from "lucide-react";
import "./CategoriesAdmin.css";

type Solicitud = { id: number; ticket_id: number; numero_ticket: string; titulo_ticket: string; tipo: string; motivo: string; tecnico_sugerido_id: number | null; solicitado_por: string; solicitado_en: string };
type Tecnico = { id: number; nombre_completo: string; activo: boolean; roles: string[] };

async function errorHttp(respuesta: Response): Promise<string> {
    const datos: unknown = await respuesta.json().catch(() => null);
    const detalle = datos && typeof datos === "object" && "detail" in datos ? datos.detail : null;
    const texto = typeof detalle === "string" ? detalle : Array.isArray(detalle) ? detalle.map((item) => item?.msg).filter((item): item is string => typeof item === "string").join(". ") : "";
    return `${texto || "No se pudo completar la operación."} (HTTP ${respuesta.status})`;
}

type Props = {
    onAbrirTicket?: (id: number) => void;
    ticketId?: number;
    tecnicoActualId?: number;
    onResuelto?: () => void;
};

export default function ReassignmentRequests({ onAbrirTicket, ticketId, tecnicoActualId, onResuelto }: Props) {
    const [solicitudes, setSolicitudes] = useState<Solicitud[]>([]);
    const [tecnicos, setTecnicos] = useState<Tecnico[]>([]);
    const [recarga, setRecarga] = useState(0);
    useAutoRefresh(setRecarga, 5000);
    const [cargando, setCargando] = useState(true);
    const [guardando, setGuardando] = useState(false);
    const [error, setError] = useState("");
    const [aviso, setAviso] = useAvisoTemporal();
    const [seleccionada, setSeleccionada] = useState<number | null>(null);
    const [decision, setDecision] = useState<"APROBADA" | "RECHAZADA">("APROBADA");
    const [tecnicoId, setTecnicoId] = useState("");
    const [respuesta, setRespuesta] = useState("");

    useEffect(() => {
        const controller = new AbortController();
        async function cargar() {
            setError("");
            try {
                const respuestaSolicitudes = await fetch("/api/reasignaciones/pendientes", { credentials: "same-origin", signal: controller.signal });
                if (!respuestaSolicitudes.ok) throw new Error(await errorHttp(respuestaSolicitudes));
                const datos: { solicitudes?: Solicitud[] } = await respuestaSolicitudes.json();
                if (!Array.isArray(datos.solicitudes)) throw new Error("El listado de solicitudes no tiene el formato esperado.");
                const encontrados: Tecnico[] = [];
                let pagina = 1; let total = 0;
                do {
                    const respuestaUsuarios = await fetch(`/api/usuarios?pagina=${pagina}&limite=100`, { credentials: "same-origin", signal: controller.signal });
                    if (!respuestaUsuarios.ok) throw new Error(await errorHttp(respuestaUsuarios));
                    const usuarios: { usuarios?: Tecnico[]; total?: number } = await respuestaUsuarios.json();
                    if (!Array.isArray(usuarios.usuarios) || typeof usuarios.total !== "number") throw new Error("El catálogo de usuarios no tiene el formato esperado.");
                    encontrados.push(...usuarios.usuarios); total = usuarios.total; pagina += 1;
                    if (usuarios.usuarios.length === 0) break;
                } while (encontrados.length < total);
                if (!controller.signal.aborted) {
                    setSolicitudes(ticketId === undefined ? datos.solicitudes : datos.solicitudes.filter((item) => item.ticket_id === ticketId));
                    setTecnicos(encontrados.filter((item) => item.activo && item.roles?.includes("TECNICO")));
                }
            } catch (err) {
                if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "No se pudieron cargar las solicitudes.");
            } finally { if (!controller.signal.aborted) setCargando(false); }
        }
        void cargar();
        return () => controller.abort();
    }, [recarga, ticketId]);

    async function resolver(evento: FormEvent) {
        evento.preventDefault();
        if (seleccionada === null || respuesta.trim().length < 3 || (decision === "APROBADA" && (!tecnicoId || Number(tecnicoId) === tecnicoActualId))) return;
        setGuardando(true); setError(""); setAviso("");
        try {
            const respuestaHttp = await fetch(`/api/reasignaciones/${seleccionada}/resolver`, {
                method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ decision, tecnico_destino_id: decision === "APROBADA" ? Number(tecnicoId) : null, respuesta_admin: respuesta.trim() }),
            });
            if (!respuestaHttp.ok) throw new Error(await errorHttp(respuestaHttp));
            setAviso(decision === "APROBADA" ? "Reasignación aprobada." : "Solicitud rechazada.");
            setSeleccionada(null); setTecnicoId(""); setRespuesta("");
            setRecarga((n) => n + 1);
            onResuelto?.();
        } catch (err) { setError(err instanceof Error ? err.message : "No se pudo resolver la solicitud."); }
        finally { setGuardando(false); }
    }

    return <section className="td-panel ca-panel">
        <div className="ca-cabecera"><div><h2>Solicitudes de reasignación</h2><p>{ticketId === undefined ? "Revisá los pedidos de los técnicos asignados." : "Resolvé las solicitudes pendientes de este ticket."}</p></div><button className="td-boton" type="button" onClick={() => setRecarga((n) => n + 1)} disabled={cargando || guardando}><RefreshCw size={17} /> Actualizar</button></div>
        {error && <p className="td-error-mensaje" role="alert"><AlertCircle size={17} /> {error}</p>}
        {aviso && <p className="td-exito-mensaje" role="status"><CheckCircle2 size={17} /> {aviso}</p>}
        {cargando ? <p>Cargando solicitudes y técnicos...</p> : solicitudes.length === 0 ? <p>{ticketId === undefined ? "No hay solicitudes pendientes." : "No hay solicitudes pendientes para este ticket. La reasignación requiere una solicitud del técnico asignado."}</p> : <div className="ca-lista">{solicitudes.map((solicitud) => <article className="ca-item" key={solicitud.id}><div><strong>{solicitud.numero_ticket} · {solicitud.titulo_ticket}</strong><p>{solicitud.tipo} solicitada por {solicitud.solicitado_por}</p><p>Motivo: {solicitud.motivo}</p>{solicitud.tecnico_sugerido_id && <p>Técnico sugerido: #{solicitud.tecnico_sugerido_id}</p>}</div><div className="ca-acciones">{onAbrirTicket && <button className="td-boton" type="button" onClick={() => onAbrirTicket(solicitud.ticket_id)}>Ver ticket</button>}<button className="td-boton" type="button" onClick={() => { setSeleccionada(solicitud.id); setDecision("APROBADA"); setTecnicoId(""); setRespuesta(""); }} disabled={guardando}>Resolver</button></div></article>)}</div>}
        {seleccionada !== null && <form className="ca-form" onSubmit={(e) => void resolver(e)}>
            <h3>Resolver solicitud #{seleccionada}</h3>
            <label htmlFor="rr-decision">Decisión</label><select id="rr-decision" value={decision} onChange={(e) => setDecision(e.target.value as "APROBADA" | "RECHAZADA")} disabled={guardando}><option value="APROBADA">Aprobar</option><option value="RECHAZADA">Rechazar</option></select>
            {decision === "APROBADA" && <><label htmlFor="rr-tecnico">Nuevo técnico activo</label><select id="rr-tecnico" value={tecnicoId} onChange={(e) => setTecnicoId(e.target.value)} required disabled={guardando}><option value="">Elegí un técnico</option>{tecnicos.filter((tecnico) => tecnico.id !== tecnicoActualId).map((tecnico) => <option key={tecnico.id} value={tecnico.id}>{tecnico.nombre_completo} (#{tecnico.id})</option>)}</select></>}
            <label htmlFor="rr-respuesta">Respuesta y justificación</label><textarea id="rr-respuesta" minLength={3} maxLength={1500} rows={3} required value={respuesta} onChange={(e) => setRespuesta(e.target.value)} disabled={guardando} />
            <div className="ca-acciones"><button className="td-enviar" type="submit" disabled={guardando || respuesta.trim().length < 3 || (decision === "APROBADA" && !tecnicoId)}>{guardando ? "Guardando..." : "Confirmar decisión"}</button><button className="td-boton" type="button" onClick={() => setSeleccionada(null)} disabled={guardando}>Cancelar</button></div>
        </form>}
    </section>;
}
