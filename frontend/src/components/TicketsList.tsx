
import { useEffect, useMemo, useRef, useState } from "react";
import useAutoRefresh from "../useAutoRefresh";
import {
    AlertCircle,
    ArrowUpRight,
    Inbox,
    RefreshCw,
    Search,
    Ticket as TicketIcon,
} from "lucide-react";

import "./TicketsList.css";

// ==========================================
// TIPOS
// ==========================================

type Modo = "todos" | "asignaciones" | "asignados" | "mis-tickets";

type Usuario = {
    id: number;
    nombre_completo: string;
    roles: string[];
};

type Ticket = {
    id: number;
    numero: string;
    titulo: string;
    estado: string;
    impacto: string;
    prioridad: string | null;
    creado_en?: string | null;

    categoria_id?: number | null;
    categoria_nombre?: string | null;
    categoria?: string | null;

    asignado_a_id?: number | null;
    tecnico_nombre?: string | null;
    creado_por_id?: number | null;
};

type Props = {
    modo: Modo;
    usuario: Usuario;
    onAbrirTicket: (ticketId: number) => void;
};

// ==========================================
// EXTRAER TICKETS DE LA RESPUESTA
// ==========================================

function extraerTickets(datos: unknown): Ticket[] {
    let lista: unknown;
    // Algunas APIs devuelven un arreglo directamente.
    if (Array.isArray(datos)) {
        lista = datos;
    }

    // Otras utilizan un objeto con tickets y paginacion.
    if (datos && typeof datos === "object") {
        const resultado = datos as Record<string, unknown>;

        for (const clave of [
            "tickets",
            "resultados",
            "items",
            "datos",
        ]) {
            if (Array.isArray(resultado[clave])) {
                lista = resultado[clave];
                break;
            }
        }
    }

    if (Array.isArray(lista) && lista.every((item) =>
        item && typeof item === "object" &&
        typeof item.id === "number" && Number.isSafeInteger(item.id) && item.id > 0 &&
        typeof item.numero === "string" && typeof item.titulo === "string" &&
        typeof item.estado === "string" && typeof item.impacto === "string" &&
        (item.prioridad == null || typeof item.prioridad === "string")
    )) return lista as Ticket[];

    throw new Error(
        "La API devolvió un listado de tickets inesperado. Probá actualizar."
    );
}

// ==========================================
// UTILIDADES DE PRESENTACION
// ==========================================

const estados: Record<string, string> = {
    NUEVO: "Nuevo",
    ASIGNADO: "Asignado",
    EN_PROGRESO: "En progreso",
    EN_ESPERA_USUARIO: "En espera",
    SOLUCION_PROPUESTA: "Solución propuesta",
    REABIERTO: "Reabierto",
    CERRADO: "Cerrado",
    CANCELADO: "Cancelado",
};

function nombreEstado(estado: string): string {
    return estados[estado] ?? estado.replaceAll("_", " ");
}

function mostrarValor(valor?: string | null): string {
    if (!valor) return "Sin definir";

    return valor.charAt(0) + valor.slice(1).toLowerCase();
}

function mostrarFecha(valor?: string | null): string {
    if (!valor) return "Sin fecha";

    const fecha = new Date(valor);

    if (Number.isNaN(fecha.getTime())) {
        return "Sin fecha";
    }

    return new Intl.DateTimeFormat("es-PY", {
        dateStyle: "short",
        timeStyle: "short",
    }).format(fecha);
}

// ==========================================
// COMPONENTE PRINCIPAL
// ==========================================

export default function TicketsList({
    modo,
    usuario,
    onAbrirTicket,
}: Props) {
    const [tickets, setTickets] = useState<Ticket[]>([]);
    const [cargando, setCargando] = useState(true);
    const [error, setError] = useState("");

    const [busqueda, setBusqueda] = useState("");
    const [filtroEstado, setFiltroEstado] = useState("");
    const [filtroPrioridad, setFiltroPrioridad] = useState("");

    const [recarga, setRecarga] = useState(0);
    const consultaPendiente = useRef(false);
    const consultaActual = useRef<AbortController | null>(null);
    useAutoRefresh(setRecarga, 5000, consultaPendiente);
    const [pagina, setPagina] = useState(1);
    const [total, setTotal] = useState(0);

    const titulo =
        modo === "asignaciones"
            ? "Asignaciones y prioridades"
            : modo === "todos"
            ? "Todos los tickets"
            : modo === "asignados"
                ? "Mis tickets asignados"
                : "Mis tickets";

    // ========================================
    // CONSULTAR FASTAPI
    // ========================================

    useEffect(() => {
        const controller = new AbortController();
        consultaActual.current = controller;
        consultaPendiente.current = true;
        let vencioPlazo = false;
        const plazo = window.setTimeout(() => {
            vencioPlazo = true;
            controller.abort();
        }, 15000);

        async function cargarTickets() {
            setError("");

            try {
                const respuesta = await fetch(`/api/tickets?pagina=${pagina}&limite=20`, {
                    method: "GET",
                    credentials: "same-origin",
                    signal: controller.signal,
                    headers: {
                        Accept: "application/json",
                    },
                });

                if (respuesta.status === 401) {
                    throw new Error(
                        "Tu sesion ha expirado. Volve a iniciar sesion."
                    );
                }

                if (!respuesta.ok) {
                    throw new Error(
                        `No se pudieron obtener los tickets. HTTP ${respuesta.status}`
                    );
                }

                const datos: unknown = await respuesta.json();
                const listado = extraerTickets(datos);

                if (!controller.signal.aborted) {
                    setTickets(listado);
                    const reportedTotal = datos && typeof datos === "object" && "total" in datos && typeof datos.total === "number" ? datos.total : listado.length;
                    setTotal(Math.max(reportedTotal, (pagina - 1) * 20 + listado.length));
                }
            } catch (err) {
                if (!controller.signal.aborted || vencioPlazo) {
                    setError(
                        vencioPlazo ? "La consulta tardó demasiado. Probá actualizar." : err instanceof Error
                            ? err.message
                            : "Error al consultar los tickets."
                    );
                }
            } finally {
                window.clearTimeout(plazo);
                if (consultaActual.current === controller) consultaPendiente.current = false;
                if (!controller.signal.aborted || vencioPlazo) {
                    setCargando(false);
                }
            }
        }

        void cargarTickets();

        return () => {
            window.clearTimeout(plazo);
            controller.abort();
            if (consultaActual.current === controller) consultaPendiente.current = false;
        };
    }, [recarga, pagina]);

    // ========================================
    // FILTRAR LOS RESULTADOS RECIBIDOS
    // ========================================

    const ticketsFiltrados = useMemo(() => {
        const texto = busqueda.toLocaleLowerCase().trim();

        return tickets.filter((ticket) => {
            // Para cuentas con multiples roles,
            // aplicar el filtro de vista cuando
            // la API entrega los identificadores.
            if (modo === "asignados") {
                if (typeof ticket.asignado_a_id === "number") {
                    if (ticket.asignado_a_id !== usuario.id) {
                        return false;
                    }
                } else if (usuario.roles.includes("ADMIN")) {
                    // No mostrar todos los tickets bajo
                    // el titulo "Mis asignados".
                    return false;
                }
            }

            if (modo === "mis-tickets") {
                if (typeof ticket.creado_por_id === "number") {
                    if (ticket.creado_por_id !== usuario.id) {
                        return false;
                    }
                } else if (
                    usuario.roles.includes("ADMIN") ||
                    usuario.roles.includes("TECNICO")
                ) {
                    return false;
                }
            }

            const coincideBusqueda =
                !texto ||
                (ticket.numero ?? "")
                    .toLocaleLowerCase()
                    .includes(texto) ||
                (ticket.titulo ?? "")
                    .toLocaleLowerCase()
                    .includes(texto);

            const coincideEstado =
                !filtroEstado || ticket.estado === filtroEstado;

            const coincidePrioridad =
                !filtroPrioridad ||
                ticket.prioridad === filtroPrioridad;

            return (
                coincideBusqueda &&
                coincideEstado &&
                coincidePrioridad
            );
        });
    }, [
        tickets,
        busqueda,
        filtroEstado,
        filtroPrioridad,
        modo,
        usuario.id,
        usuario.roles,
    ]);

    // ========================================
    // INTERFAZ
    // ========================================

    return (
        <section className="tk-contenedor">
            <header className="tk-encabezado">
                <div>
                    <span className="tk-etiqueta">
                        GESTIÓN DE SOPORTE
                    </span>

                    <h2>{titulo}</h2>

                    <p>
                        {modo === "asignaciones"
                            ? "Seleccioná un ticket para establecer su prioridad, asignar un técnico o resolver una solicitud de reasignación."
                            : "Consultá y filtrá los tickets disponibles para tu cuenta."}
                    </p>
                </div>

                <button
                    type="button"
                    className="tk-actualizar"
                    onClick={() => setRecarga((n) => n + 1)}
                    disabled={cargando}
                >
                    <RefreshCw size={17} />
                    Actualizar
                </button>
            </header>

            <div className="tk-filtros">
                <label className="tk-busqueda">
                    <Search size={18} />

                    <input
                        aria-label="Buscar tickets"
                        type="search"
                        placeholder="Buscar por número o título..."
                        value={busqueda}
                        onChange={(e) => setBusqueda(e.target.value)}
                    />
                </label>

                <select
                    aria-label="Filtrar por estado"
                    value={filtroEstado}
                    onChange={(e) => setFiltroEstado(e.target.value)}
                >
                    <option value="">Todos los estados</option>

                    {Object.entries(estados).map(
                        ([valor, nombre]) => (
                            <option value={valor} key={valor}>
                                {nombre}
                            </option>
                        )
                    )}
                </select>

                <select
                    aria-label="Filtrar por prioridad"
                    value={filtroPrioridad}
                    onChange={(e) => setFiltroPrioridad(e.target.value)}
                >
                    <option value="">Todas las prioridades</option>
                    <option value="BAJA">Baja</option>
                    <option value="MEDIA">Media</option>
                    <option value="ALTA">Alta</option>
                    <option value="URGENTE">Urgente</option>
                </select>
            </div>

            {error && (
                <div className="tk-error" role="alert">
                    <AlertCircle size={19} />
                    {error}
                </div>
            )}

            {cargando ? (
                <div className="tk-vacio">
                    <RefreshCw size={28} />
                    <p>Cargando tickets desde FastAPI...</p>
                </div>
            ) : !error && ticketsFiltrados.length === 0 ? (
                <div className="tk-vacio">
                    <Inbox size={34} />
                    <h3>No se encontraron tickets</h3>
                    <p>
                        No hay registros que coincidan con los filtros en esta página.
                    </p>
                    {total > 20 && <div className="tk-paginacion">
                        <button type="button" className="tk-actualizar" onClick={() => setPagina((n) => n - 1)} disabled={pagina <= 1}>Anterior</button>
                        <span>Página {pagina}</span>
                        <button type="button" className="tk-actualizar" onClick={() => setPagina((n) => n + 1)} disabled={pagina * 20 >= total}>Siguiente</button>
                    </div>}
                </div>
            ) : !error ? (
                <>
                    <div className="tk-tabla-scroll">
                        <table className="tk-tabla">
                            <thead>
                                <tr>
                                    <th>Ticket</th>
                                    <th>Estado</th>
                                    <th>Prioridad</th>
                                    {modo === "asignaciones" && <th>Técnico actual</th>}
                                    <th>Impacto</th>
                                    <th>Creado</th>
                                </tr>
                            </thead>

                            <tbody>
                                {ticketsFiltrados.map((ticket) => (
                                    <tr key={ticket.id} data-impacto={ticket.impacto} data-estado={ticket.estado}>
                                        <td>
                                            <div className="tk-ticket-info">
                                                <div className="tk-icono">
                                                    <TicketIcon size={19} />
                                                </div>

                                                <div>
                                                    <button
                                                        type="button"
                                                        className="tk-abrir-ticket"
                                                        onClick={() => onAbrirTicket(ticket.id)}
                                                        aria-label={`Abrir ticket ${ticket.numero}`}
                                                    >
                                                        {ticket.numero ?? `#${ticket.id}`}
                                                    </button>

                                                    <span>{ticket.titulo}</span>
                                                </div>
                                            </div>
                                        </td>

                                        <td>
                                            <span
                                                className="tk-estado"
                                                data-estado={ticket.estado}
                                            >
                                                {nombreEstado(ticket.estado)}
                                            </span>
                                        </td>

                                        <td>
                                            <span className="tk-prioridad">
                                                {mostrarValor(ticket.prioridad)}
                                            </span>
                                        </td>

                                        {modo === "asignaciones" && <td>
                                            {ticket.asignado_a_id == null ? "Sin asignar" : ticket.tecnico_nombre || "Nombre no disponible"}
                                        </td>}

                                        <td>
                                            <span className="tk-impacto">{mostrarValor(ticket.impacto)}</span>
                                        </td>

                                        <td>
                                            {mostrarFecha(ticket.creado_en)}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>

                    <footer className="tk-pie">
                        <span>
                            Página {pagina} · {ticketsFiltrados.length} visibles de {tickets.length} recibidos · {total} tickets en total
                        </span>

                        <div className="tk-paginacion">
                            <button type="button" className="tk-actualizar" onClick={() => setPagina((n) => n - 1)} disabled={pagina <= 1 || cargando}>Anterior</button>
                            <button type="button" className="tk-actualizar" onClick={() => setPagina((n) => n + 1)} disabled={pagina * 20 >= total || cargando}>Siguiente</button>
                        </div>

                        <span className="tk-api">
                            <ArrowUpRight size={14} />
                            Datos de FastAPI
                        </span>
                    </footer>
                </>
            ) : null}
        </section>
    );
}
