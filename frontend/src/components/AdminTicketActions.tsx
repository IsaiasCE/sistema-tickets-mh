import { useAvisoTemporal } from "../useAvisoTemporal";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, Flag, UserRound } from "lucide-react";

import "./AdminTicketActions.css";

type Tecnico = { id: number; nombre_completo: string; activo: boolean; roles: string[] };
type PaginaUsuarios = { total: number; usuarios: Tecnico[] };
type Prioridad = "BAJA" | "MEDIA" | "ALTA" | "URGENTE";

type Props = {
    ticketId: number;
    estado: string;
    prioridad: string | null;
    asignadoAId: number | null;
    onActualizado: () => void;
};

async function mensajeError(respuesta: Response): Promise<string> {
    const datos: unknown = await respuesta.json().catch(() => null);
    const detalle = datos && typeof datos === "object" && "detail" in datos ? datos.detail : null;
    const mensaje = typeof detalle === "string" ? detalle :
        Array.isArray(detalle) ? detalle.map((item) => item?.msg).filter((item): item is string => typeof item === "string").join(". ") : "";
    return `${mensaje || "No se pudo completar la operación."} (HTTP ${respuesta.status})`;
}

export default function AdminTicketActions({ ticketId, estado, prioridad, asignadoAId, onActualizado }: Props) {
    const [tecnicos, setTecnicos] = useState<Tecnico[]>([]);
    const [cargandoTecnicos, setCargandoTecnicos] = useState(true);
    const [errorTecnicos, setErrorTecnicos] = useState("");
    const [prioridadNueva, setPrioridadNueva] = useState<Prioridad | "">("");
    const [tecnicoId, setTecnicoId] = useState("");
    const [guardando, setGuardando] = useState<"prioridad" | "asignacion" | null>(null);
    const [error, setError] = useState("");
    const [aviso, setAviso] = useAvisoTemporal();
    const finalizado = estado === "CERRADO" || estado === "CANCELADO";
    const asignacionInicial = estado === "NUEVO" && asignadoAId === null;
    const tecnicoActual = tecnicos.find((item) => item.id === asignadoAId);

    useEffect(() => {
        const controller = new AbortController();
        async function cargar() {
            setCargandoTecnicos(true);
            setErrorTecnicos("");
            try {
                const encontrados: Tecnico[] = [];
                let pagina = 1;
                let total = 0;
                do {
                    const respuesta = await fetch(`/api/usuarios?pagina=${pagina}&limite=100`, {
                        credentials: "same-origin", signal: controller.signal,
                    });
                    if (!respuesta.ok) throw new Error(await mensajeError(respuesta));
                    const datos: PaginaUsuarios = await respuesta.json();
                    if (!Array.isArray(datos.usuarios) || typeof datos.total !== "number") {
                        throw new Error("El catálogo de usuarios no tiene el formato esperado.");
                    }
                    encontrados.push(...datos.usuarios);
                    total = datos.total;
                    pagina += 1;
                    if (datos.usuarios.length === 0) break;
                } while (encontrados.length < total);
                if (!controller.signal.aborted) {
                    setTecnicos(encontrados.filter((item) => item.activo && item.roles?.includes("TECNICO")));
                }
            } catch (err) {
                if (!controller.signal.aborted) setErrorTecnicos(err instanceof Error ? err.message : "No se pudieron consultar los técnicos.");
            } finally {
                if (!controller.signal.aborted) setCargandoTecnicos(false);
            }
        }
        void cargar();
        return () => controller.abort();
    }, []);

    async function guardar(evento: FormEvent, tipo: "prioridad" | "asignacion") {
        evento.preventDefault();
        setError("");
        setAviso("");
        if (tipo === "prioridad" && (!prioridadNueva || prioridadNueva === prioridad)) return;
        if (tipo === "asignacion" && (!asignacionInicial || !prioridad || !tecnicoId)) return;
        setGuardando(tipo);
        try {
            const respuesta = await fetch(`/api/tickets/${ticketId}/${tipo}`, {
                method: "PATCH",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(tipo === "prioridad" ? { prioridad: prioridadNueva } : { tecnico_id: Number(tecnicoId) }),
            });
            if (!respuesta.ok) throw new Error(await mensajeError(respuesta));
            setAviso(tipo === "prioridad" ? "Prioridad actualizada." : "Técnico asignado.");
            onActualizado();
        } catch (err) {
            setError(err instanceof Error ? err.message : "No se pudo guardar el cambio.");
        } finally {
            setGuardando(null);
        }
    }

    return <section className="td-panel at-panel" aria-label="Gestión administrativa del ticket">
        <h3>Gestión administrativa</h3>
        <div className="at-formularios">
            <form onSubmit={(evento) => void guardar(evento, "prioridad")}>
                <label htmlFor="at-prioridad"><Flag size={17} /> Prioridad actual: {prioridad ?? "sin definir"}</label>
                <select id="at-prioridad" value={prioridadNueva} onChange={(e) => setPrioridadNueva(e.target.value as Prioridad | "")} disabled={finalizado || guardando !== null} required>
                    <option value="">Elegí una prioridad</option>
                    {(["BAJA", "MEDIA", "ALTA", "URGENTE"] as const).map((valor) => <option key={valor} value={valor}>{valor}</option>)}
                </select>
                <button className="td-enviar" type="submit" disabled={finalizado || guardando !== null || !prioridadNueva || prioridadNueva === prioridad}>
                    {guardando === "prioridad" ? "Guardando..." : "Guardar prioridad"}
                </button>
                {finalizado && <small>Los tickets finalizados no admiten cambios de prioridad.</small>}
            </form>
            <form onSubmit={(evento) => void guardar(evento, "asignacion")}>
                <label htmlFor="at-tecnico"><UserRound size={17} /> Técnico asignado: {asignadoAId === null ? "ninguno" : tecnicoActual ? tecnicoActual.nombre_completo : "Nombre no disponible"}</label>
                <select id="at-tecnico" value={tecnicoId} onChange={(e) => setTecnicoId(e.target.value)} disabled={!asignacionInicial || !prioridad || cargandoTecnicos || !!errorTecnicos || guardando !== null} required>
                    <option value="">{cargandoTecnicos ? "Cargando técnicos..." : "Elegí un técnico activo"}</option>
                    {tecnicos.map((tecnico) => <option key={tecnico.id} value={tecnico.id}>{tecnico.nombre_completo} (#{tecnico.id})</option>)}
                </select>
                <button className="td-enviar" type="submit" disabled={!asignacionInicial || !prioridad || !tecnicoId || cargandoTecnicos || guardando !== null}>
                    {guardando === "asignacion" ? "Asignando..." : "Asignar técnico"}
                </button>
                {asignacionInicial && !prioridad && <small>Establecé primero la prioridad.</small>}
                {!asignacionInicial && <small>La asignación inicial solo está disponible para tickets nuevos sin técnico. Las reasignaciones requieren una solicitud pendiente del técnico asignado; podés resolverla abajo.</small>}
                {errorTecnicos && <p className="td-error-mensaje" role="alert"><AlertCircle size={17} /> {errorTecnicos}</p>}
                {!cargandoTecnicos && !errorTecnicos && tecnicos.length === 0 && <small>No hay técnicos activos disponibles.</small>}
            </form>
        </div>
        {error && <p className="td-error-mensaje" role="alert"><AlertCircle size={17} /> {error}</p>}
        {aviso && <p className="td-exito-mensaje" role="status"><CheckCircle2 size={17} /> {aviso}</p>}
    </section>;
}
