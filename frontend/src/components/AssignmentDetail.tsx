import { useEffect, useState } from "react";
import useAutoRefresh from "../useAutoRefresh";
import { AlertCircle, ArrowLeft, RefreshCw } from "lucide-react";
import AdminTicketActions from "./AdminTicketActions";
import ReassignmentRequests from "./ReassignmentRequests";
import "./TicketDetail.css";

type Ticket = {
    id: number;
    numero: string;
    titulo: string;
    estado: string;
    prioridad: string | null;
    asignado_a_id: number | null;
};

type Props = {
    ticketId: number;
    onVolver: () => void;
};

export default function AssignmentDetail({ ticketId, onVolver }: Props) {
    const [ticket, setTicket] = useState<Ticket | null>(null);
    const [cargando, setCargando] = useState(true);
    const [error, setError] = useState("");
    const [recarga, setRecarga] = useState(0);
    useAutoRefresh(setRecarga, 5000);

    useEffect(() => {
        const controller = new AbortController();

        async function cargar() {
            if (recarga === 0) setCargando(true);
            setError("");
            try {
                const respuesta = await fetch(`/api/tickets/${ticketId}`, {
                    credentials: "same-origin",
                    signal: controller.signal,
                    headers: { Accept: "application/json" },
                });
                if (!respuesta.ok) {
                    throw new Error(respuesta.status === 404
                        ? "Ticket no encontrado o sin permisos de acceso."
                        : `No se pudo cargar el ticket (HTTP ${respuesta.status}).`);
                }
                const datos: unknown = await respuesta.json();
                if (!datos || typeof datos !== "object" || !("id" in datos)) {
                    throw new Error("La API no devolvió un ticket válido.");
                }
                if (!controller.signal.aborted) setTicket(datos as Ticket);
            } catch (err) {
                if (!controller.signal.aborted) {
                    setError(err instanceof Error ? err.message : "No se pudo cargar el ticket.");
                }
            } finally {
                if (!controller.signal.aborted) setCargando(false);
            }
        }

        void cargar();
        return () => controller.abort();
    }, [ticketId, recarga]);

    return <div className="td-contenedor">
        <div className="td-superior">
            <button className="td-volver" type="button" onClick={onVolver}>
                <ArrowLeft size={18} /> Volver a asignaciones
            </button>
            <button className="td-boton" type="button" onClick={() => setRecarga((n) => n + 1)} disabled={cargando}>
                <RefreshCw size={17} /> Actualizar
            </button>
        </div>

        {cargando && <p role="status">Cargando ticket...</p>}
        {error && <p className="td-error-mensaje" role="alert"><AlertCircle size={17} /> {error}</p>}
        {!cargando && !error && ticket && <>
            <section className="td-panel td-cabecera">
                <span className="td-identificador">{ticket.numero}</span>
                <div className="td-titulo-fila">
                    <h2>{ticket.titulo}</h2>
                    <span className="td-estado" data-estado={ticket.estado}>{ticket.estado.replaceAll("_", " ")}</span>
                </div>
            </section>
            <AdminTicketActions
                ticketId={ticket.id}
                estado={ticket.estado}
                prioridad={ticket.prioridad}
                asignadoAId={ticket.asignado_a_id}
                onActualizado={() => setRecarga((n) => n + 1)}
            />
            {ticket.asignado_a_id !== null && <ReassignmentRequests
                ticketId={ticket.id}
                tecnicoActualId={ticket.asignado_a_id}
                onResuelto={() => setRecarga((n) => n + 1)}
            />}
        </>}
    </div>;
}
