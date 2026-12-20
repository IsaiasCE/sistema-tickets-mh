import { useAvisoTemporal } from "../useAvisoTemporal";
import ArchivosSeleccionados from "./ArchivosSeleccionados";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
    ArrowLeft,
    RefreshCw,
    Ticket as TicketIcon,
    CalendarDays,
    UserRound,
    Tags,
    Flag,
    AlertCircle,
    MessageCircle,
    LockKeyhole,
    Paperclip,
    Download,
    CheckCircle2,
    Send,
    Eye,
} from "lucide-react";

import "./TicketDetail.css";
import useAutoRefresh from "../useAutoRefresh";
import { esAdjunto, esMensaje, esSolucion, extraerLista } from "./ticketData";
import type { Adjunto, Mensaje, Solucion } from "./ticketData";

// ==========================================
// TIPOS DE DATOS
// ==========================================

type TicketDetalle = Record<string, unknown>;


type Props = {
    ticketId: number;
    onVolver: () => void;
    onAbrirPerfil?: (id: number) => void;

    usuario: {
        id: number;
        roles: string[];
    };
};


// ==========================================
// FUNCIONES AUXILIARES
// ==========================================

function objeto(valor: unknown): Record<string, unknown> {
    if (
        valor !== null &&
        typeof valor === "object" &&
        !Array.isArray(valor)
    ) {
        return valor as Record<string, unknown>;
    }

    return {};
}

function valorTexto(
    datos: Record<string, unknown>,
    ...campos: string[]
): string | null {
    for (const campo of campos) {
        const valor = datos[campo];

        if (typeof valor === "string" && valor.trim()) {
            return valor;
        }

        if (typeof valor === "number") {
            return String(valor);
        }
    }

    return null;
}

async function errorDeRespuesta(respuesta: Response): Promise<string> {
    const datos: unknown = await respuesta.json().catch(() => null);
    const detalle = objeto(datos)["detail"];

    if (typeof detalle === "string") return detalle;
    if (Array.isArray(detalle)) {
        const mensajes = detalle
            .map((item) => objeto(item)["msg"])
            .filter((mensaje): mensaje is string => typeof mensaje === "string");
        if (mensajes.length > 0) return mensajes.join(". ");
    }

    return `No se pudo completar la operación (HTTP ${respuesta.status}).`;
}

function mostrarEstado(estado: string): string {
    const nombres: Record<string, string> = {
        NUEVO: "Nuevo",
        ASIGNADO: "Asignado",
        EN_PROGRESO: "En progreso",
        EN_ESPERA_USUARIO: "En espera de usuario",
        SOLUCION_PROPUESTA: "Solución propuesta",
        REABIERTO: "Reabierto",
        CERRADO: "Cerrado",
        CANCELADO: "Cancelado",
    };

    return nombres[estado] ?? estado;
}

function formatearFecha(valor?: string | null): string {
    if (!valor) return "No disponible";

    const fecha = new Date(valor);

    if (Number.isNaN(fecha.getTime())) {
        return "No disponible";
    }

    return new Intl.DateTimeFormat("es-PY", {
        dateStyle: "medium",
        timeStyle: "short",
    }).format(fecha);
}

function formatearTamano(bytes?: number): string {
    if (bytes === undefined || bytes === null) {
        return "Tamaño desconocido";
    }

    if (bytes < 1024) {
        return `${bytes} B`;
    }

    if (bytes < 1024 * 1024) {
        return `${(bytes / 1024).toFixed(1)} KB`;
    }

    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}


// ==========================================
// COMPONENTE PRINCIPAL
// ==========================================

export default function TicketDetail({
    ticketId,
    onVolver,
    onAbrirPerfil,
    usuario,
}: Props) {
    const [vista, setVista] = useState<"caso" | "archivos">("caso");
    const [ticket, setTicket] =
        useState<TicketDetalle | null>(null);

    const [mensajes, setMensajes] = useState<Mensaje[]>([]);
    const [soluciones, setSoluciones] = useState<Solucion[]>([]);
    const [solucionesCargadas, setSolucionesCargadas] = useState(false);
    const [adjuntos, setAdjuntos] = useState<Adjunto[]>([]);
    const [archivosMensaje, setArchivosMensaje] = useState<File[]>([]);
    const [mensajePendienteId, setMensajePendienteId] = useState<number | null>(null);
    const [archivosTicket, setArchivosTicket] = useState<File[]>([]);
    const [subiendoArchivos, setSubiendoArchivos] = useState(false);
    const [progresoArchivo, setProgresoArchivo] = useState(0);
    const [errorArchivo, setErrorArchivo] = useState("");
    const [avisoArchivo, setAvisoArchivo] = useAvisoTemporal();

    const [cargando, setCargando] = useState(true);
    const [error, setError] = useState("");
    const [advertencias, setAdvertencias] = useState<string[]>([]);
    const [recarga, setRecarga] = useState(0);
    const ticketCargado = useRef<TicketDetalle | null>(null);
    const consultaPendiente = useRef(false);
    const consultaActual = useRef<AbortController | null>(null);
    const chatRef = useRef<HTMLDivElement>(null);
    const seguirMensajes = useRef(true);
    useAutoRefresh(setRecarga, 5000, consultaPendiente);

    useEffect(() => {
        setTicket(null);
        ticketCargado.current = null;
        setCargando(true);
        setSolucionesCargadas(false);
    }, [ticketId]);

    useEffect(() => {
        if (seguirMensajes.current && chatRef.current) {
            chatRef.current.scrollTop = chatRef.current.scrollHeight;
        }
    }, [mensajes.length, soluciones.length]);


    const [descripcionSolucion, setDescripcionSolucion] = useState("");
    const [comentarioDecision, setComentarioDecision] = useState("");
    const [guardandoSolucion, setGuardandoSolucion] = useState(false);
    const [errorSolucion, setErrorSolucion] = useState("");
    const [avisoSolucion, setAvisoSolucion] = useAvisoTemporal();



    // ==========================================
    // ESTADOS DEL FORMULARIO DE MENSAJES
    // ==========================================

    // Contenido que escribe el usuario.
    const [nuevoMensaje, setNuevoMensaje] = useState("");

    // Tipo de mensaje seleccionado.
    const [visibilidadMensaje, setVisibilidadMensaje] =
        useState<"PUBLICO" | "INTERNO" | "SOLUCION">("PUBLICO");

    // Evita enviar dos veces el mismo mensaje.
    const [enviandoMensaje, setEnviandoMensaje] =
        useState(false);

    // Notificaciones del formulario.
    const [errorMensaje, setErrorMensaje] = useState("");
    const [avisoMensaje, setAvisoMensaje] = useAvisoTemporal();

    function validarArchivos(archivos: File[]): string | null {
        for (const archivo of archivos) {
            if (!/\.(pdf|png|jpe?g)$/i.test(archivo.name)) return `Formato no permitido: ${archivo.name}. Usá PDF, PNG o JPG.`;
            if (archivo.size === 0 || archivo.size > 10 * 1024 * 1024) return `${archivo.name} debe tener entre 1 byte y 10 MB.`;
        }
        return null;
    }

    function subirArchivo(archivo: File, mensajeId?: number): Promise<void> {
        return new Promise((resolve, reject) => {
            const datos = new FormData();
            datos.append("archivo", archivo);
            if (mensajeId !== undefined) datos.append("mensaje_id", String(mensajeId));
            const solicitud = new XMLHttpRequest();
            solicitud.open("POST", `/api/tickets/${ticketId}/adjuntos`);
            solicitud.withCredentials = true;
            solicitud.upload.onprogress = (evento) => {
                if (evento.lengthComputable) setProgresoArchivo(Math.round(evento.loaded * 100 / evento.total));
            };
            solicitud.onerror = () => reject(new Error(`No se pudo subir ${archivo.name}. Revisá la conexión.`));
            solicitud.onload = () => {
                if (solicitud.status >= 200 && solicitud.status < 300) return resolve();
                let detalle = `Error HTTP ${solicitud.status}`;
                try { detalle = JSON.parse(solicitud.responseText).detail || detalle; } catch { /* Respuesta sin JSON */ }
                reject(new Error(`${archivo.name}: ${detalle}`));
            };
            solicitud.send(datos);
        });
    }

    async function subirSeleccionados(archivos: File[], mensajeId?: number) {
        setSubiendoArchivos(true);
        setErrorArchivo("");
        setAvisoArchivo("");
        const pendientes = [...archivos];
        let completados = 0;
        try {
            for (const archivo of archivos) {
                setProgresoArchivo(0);
                await subirArchivo(archivo, mensajeId);
                pendientes.shift();
                completados++;
            }
            setAvisoArchivo(`${completados} archivo${completados === 1 ? "" : "s"} adjuntado${completados === 1 ? "" : "s"}.`);
        } catch (err) {
            setErrorArchivo(err instanceof Error ? err.message : "No se pudieron subir los archivos.");
            if (mensajeId !== undefined) setMensajePendienteId(mensajeId);
        } finally {
            if (mensajeId === undefined) setArchivosTicket(pendientes);
            else {
                setArchivosMensaje(pendientes);
                if (pendientes.length === 0) setMensajePendienteId(null);
            }
            setSubiendoArchivos(false);
            setRecarga((anterior) => anterior + 1);
        }
    }

    async function adjuntarAlTicket(evento: FormEvent<HTMLFormElement>) {
        evento.preventDefault();
        const error = validarArchivos(archivosTicket);
        if (error) { setErrorArchivo(error); return; }
        if (archivosTicket.length) await subirSeleccionados(archivosTicket);
    }


    // ========================================
    // CONSULTAS A FASTAPI
    // ========================================

    useEffect(() => {
        const controller = new AbortController();
        consultaActual.current = controller;
        let vencioPlazo = false;
        const plazo = window.setTimeout(() => {
            vencioPlazo = true;
            controller.abort();
        }, 15000);

        async function cargarDetalle() {
            consultaPendiente.current = true;
            try {
                const opciones: RequestInit = {
                    credentials: "same-origin",
                    signal: controller.signal,
                    headers: {
                        Accept: "application/json",
                    },
                };

                // Ejecutar las cuatro consultas en paralelo.
                const [
                    resultadoTicket,
                    resultadoMensajes,
                    resultadoSoluciones,
                    resultadoAdjuntos,
                ] = await Promise.allSettled([
                    fetch(`/api/tickets/${ticketId}`, opciones),
                    fetch(`/api/tickets/${ticketId}/mensajes?limite=100`, opciones),
                    fetch(`/api/tickets/${ticketId}/soluciones`, opciones),
                    fetch(`/api/tickets/${ticketId}/adjuntos`, opciones),
                ]);
                if (resultadoTicket.status === "rejected") throw resultadoTicket.reason;
                const respuestaTicket = resultadoTicket.value;
                const respuestaMensajes = resultadoMensajes.status === "fulfilled" ? resultadoMensajes.value : null;
                const respuestaSoluciones = resultadoSoluciones.status === "fulfilled" ? resultadoSoluciones.value : null;
                const respuestaAdjuntos = resultadoAdjuntos.status === "fulfilled" ? resultadoAdjuntos.value : null;

                // El detalle principal es obligatorio.
                if (!respuestaTicket.ok) {
                    if ([401, 403, 404].includes(respuestaTicket.status)) setTicket(null);
                    throw new Error(
                        respuestaTicket.status === 404
                            ? "Ticket no encontrado o sin permisos de acceso."
                            : respuestaTicket.status === 401
                            ? "Tu sesión caducó. Volvé a iniciar sesión para consultar el ticket."
                            : `No se pudo cargar el ticket (HTTP ${respuestaTicket.status}).`
                    );
                }

                const datosTicket: unknown =
                    await respuestaTicket.json();

                // Compatible con:
                // {ticket: {...}} o un objeto directo.
                const envoltorio = objeto(datosTicket);

                const datosPrincipales =
                    envoltorio["ticket"] ??
                    envoltorio["datos"] ??
                    datosTicket;

                const ticketObtenido = objeto(datosPrincipales);

                if (ticketObtenido.id !== ticketId || typeof ticketObtenido.titulo !== "string" || typeof ticketObtenido.estado !== "string") {
                    throw new Error(
                        "La API devolvió un detalle inesperado. El ticket existe, pero no se puede mostrar todavía."
                    );
                }

                const avisos: string[] = [];

                // Los apartados secundarios se tratan
                // por separado: uno no debe impedir
                // mostrar el detalle principal.
                let nuevosMensajes: Mensaje[] = [];
                let nuevasSoluciones: Solucion[] = [];
                let solucionesValidas = false;
                let nuevosAdjuntos: Adjunto[] = [];

                if (respuestaMensajes?.ok) {
                    try {
                        const primeraPagina = await respuestaMensajes.json();
                        nuevosMensajes = extraerLista<Mensaje>(primeraPagina, "mensajes", esMensaje);
                        const totalMensajes = Number(objeto(primeraPagina)["total"] ?? nuevosMensajes.length);
                        for (let pagina = 2; nuevosMensajes.length < totalMensajes; pagina++) {
                            const siguiente = await fetch(`/api/tickets/${ticketId}/mensajes?limite=100&pagina=${pagina}`, opciones);
                            if (!siguiente.ok) { avisos.push(`No se pudo cargar toda la conversación (${siguiente.status}).`); break; }
                            const masMensajes = extraerLista<Mensaje>(await siguiente.json(), "mensajes", esMensaje);
                            if (masMensajes.length === 0) break;
                            nuevosMensajes.push(...masMensajes);
                        }
                    } catch { avisos.push("La conversación no está disponible por el momento."); }
                } else {
                    avisos.push(
                        `No se pudo cargar la conversación (${respuestaMensajes?.status ?? "conexión"}).`
                    );
                }

                if (respuestaSoluciones?.ok) {
                    try {
                        nuevasSoluciones = extraerLista<Solucion>(await respuestaSoluciones.json(), "soluciones", esSolucion);
                        solucionesValidas = true;
                    } catch { avisos.push("Las soluciones no están disponibles por el momento."); }
                } else {
                    avisos.push(
                        `No se pudieron cargar las soluciones (${respuestaSoluciones?.status ?? "conexión"}).`
                    );
                }

                if (respuestaAdjuntos?.ok) {
                    try {
                        nuevosAdjuntos = extraerLista<Adjunto>(await respuestaAdjuntos.json(), "adjuntos", esAdjunto);
                    } catch { avisos.push("Los adjuntos no están disponibles por el momento."); }
                } else {
                    avisos.push(
                        `No se pudieron cargar los adjuntos (${respuestaAdjuntos?.status ?? "conexión"}).`
                    );
                }

                if (!controller.signal.aborted) {
                    setTicket(ticketObtenido);
                    ticketCargado.current = ticketObtenido;
                    setMensajes(nuevosMensajes);
                    setSoluciones(nuevasSoluciones);
                    setSolucionesCargadas(solucionesValidas);
                    setAdjuntos(nuevosAdjuntos);
                    setAdvertencias(avisos);
                    setError("");
                }
            } catch (err) {
                if (!controller.signal.aborted || vencioPlazo) {
                    const mensaje = vencioPlazo ? "La consulta tardó demasiado. Probá actualizar." :
                        err instanceof Error ? err.message : "Ocurrió un error al cargar el ticket.";
                    if (ticketCargado.current) setAdvertencias([`No se pudo sincronizar el ticket: ${mensaje}`]);
                    else setError(mensaje);
                }
            } finally {
                window.clearTimeout(plazo);
                if (consultaActual.current === controller) consultaPendiente.current = false;
                if (!controller.signal.aborted || vencioPlazo) {
                    setCargando(false);
                }
            }
        }

        void cargarDetalle();

        return () => {
            window.clearTimeout(plazo);
            controller.abort();
            if (consultaActual.current === controller) consultaPendiente.current = false;
        };
    }, [ticketId, recarga]);


    // ==========================================
    // ENVIAR MENSAJE A FASTAPI
    // ==========================================

    async function enviarMensaje(
        evento: FormEvent<HTMLFormElement>
    ) {
        evento.preventDefault();

        // Limpiar espacios innecesarios.
        const contenido = nuevoMensaje.trim();

        setErrorMensaje("");
        setAvisoMensaje("");

        if (!contenido) {
            setErrorMensaje(
                "Debes escribir un mensaje antes de enviarlo."
            );
            return;
        }

        if (contenido.length > 5000) {
            setErrorMensaje(
                "El mensaje no puede superar 5000 caracteres."
            );
            return;
        }

        const errorAdjuntos = validarArchivos(archivosMensaje);
        if (errorAdjuntos) { setErrorMensaje(errorAdjuntos); return; }
        if (mensajePendienteId !== null) {
            setErrorMensaje("Reintentá o quitá los archivos pendientes del mensaje anterior antes de enviar otro.");
            return;
        }

        setEnviandoMensaje(true);

        try {
            const respuesta = await fetch(
                `/api/tickets/${ticketId}/mensajes`,
                {
                    method: "POST",

                    // Reutilizar la cookie de sesion
                    // gestionada por FastAPI.
                    credentials: "same-origin",

                    headers: {
                        "Content-Type": "application/json",
                    },

                    body: JSON.stringify({
                        contenido,
                        visibilidad: visibilidadMensaje,
                    }),
                }
            );

            if (!respuesta.ok) {
                const datos: unknown = await respuesta
                    .json()
                    .catch(() => null);

                let mensajeError =
                    `No se pudo enviar el mensaje. HTTP ${respuesta.status}`;

                if (datos && typeof datos === "object") {
                    const detalle = (
                        datos as { detail?: unknown }
                    ).detail;

                    if (typeof detalle === "string") {
                        mensajeError = detalle;
                    }
                }

                throw new Error(mensajeError);
            }

            const mensajeCreado = objeto(await respuesta.json());
            const mensajeId = Number(objeto(mensajeCreado["datos"])["id"]);
            // El mensaje ya está guardado; si falla un adjunto, se conserva para reintentar.
            // Limpiar el formulario.
            setNuevoMensaje("");
            setVisibilidadMensaje("PUBLICO");

            setAvisoMensaje(
                visibilidadMensaje === "INTERNO"
                    ? "Nota interna registrada correctamente."
                    : "Mensaje enviado correctamente."
            );

            if (archivosMensaje.length > 0) {
                if (!Number.isInteger(mensajeId) || mensajeId <= 0) {
                    setErrorArchivo("El mensaje se guardó, pero la API no devolvió su identificador para adjuntar archivos.");
                } else {
                    await subirSeleccionados(archivosMensaje, mensajeId);
                }
            }

            // Volver a consultar el ticket, mensajes,
            // soluciones y adjuntos.
            setRecarga((anterior) => anterior + 1);

        } catch (err) {
            setErrorMensaje(
                err instanceof Error
                    ? err.message
                    : "Ocurrio un error al enviar el mensaje."
            );

        } finally {
            setEnviandoMensaje(false);
        }
    }


    async function proponerSolucion(evento: FormEvent<HTMLFormElement>) {
        evento.preventDefault();
        if (guardandoSolucion) return;

        setErrorSolucion("");
        setAvisoSolucion("");
        const descripcion = descripcionSolucion.trim();

        if (descripcion.length < 10 || descripcion.length > 4000) {
            setErrorSolucion("La solución debe tener entre 10 y 4000 caracteres.");
            return;
        }
        if (
            !ticket ||
            !["ASIGNADO", "EN_PROGRESO", "EN_ESPERA_USUARIO", "REABIERTO"].includes(valorTexto(ticket, "estado") ?? "") ||
            !usuario.roles.includes("TECNICO") ||
            Number(ticket["asignado_a_id"]) !== usuario.id ||
            !solucionesCargadas ||
            soluciones.some((solucion) => solucion.estado === "PENDIENTE")
        ) {
            setErrorSolucion("No podés proponer una solución en el estado actual del ticket.");
            return;
        }

        setGuardandoSolucion(true);
        try {
            const respuesta = await fetch(`/api/tickets/${ticketId}/soluciones`, {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json", Accept: "application/json" },
                body: JSON.stringify({ descripcion }),
            });
            if (!respuesta.ok) throw new Error(await errorDeRespuesta(respuesta));

            setDescripcionSolucion("");
            setVisibilidadMensaje("PUBLICO");
            setAvisoSolucion("Solución propuesta. El ticket espera la respuesta del solicitante.");
            setRecarga((anterior) => anterior + 1);
        } catch (err) {
            setErrorSolucion(err instanceof Error ? err.message : "No se pudo proponer la solución.");
        } finally {
            setGuardandoSolucion(false);
        }
    }

    async function decidirSolucion(
        solucionId: number,
        decision: "ACEPTADA" | "RECHAZADA"
    ) {
        if (guardandoSolucion) return;

        setErrorSolucion("");
        setAvisoSolucion("");
        const comentario = comentarioDecision.trim();

        if (decision === "RECHAZADA" && !comentario) {
            setErrorSolucion("Explicá por qué rechazás la solución.");
            return;
        }
        if (comentario.length > 2000) {
            setErrorSolucion("El comentario no puede superar 2000 caracteres.");
            return;
        }
        if (
            !ticket ||
            valorTexto(ticket, "estado") !== "SOLUCION_PROPUESTA" ||
            Number(ticket["creado_por_id"]) !== usuario.id ||
            !solucionesCargadas ||
            !soluciones.some((solucion) => solucion.id === solucionId && solucion.estado === "PENDIENTE")
        ) {
            setErrorSolucion("Esta solución ya no está disponible para responder.");
            return;
        }

        setGuardandoSolucion(true);
        try {
            const respuesta = await fetch(
                `/api/tickets/${ticketId}/soluciones/${solucionId}/decision`,
                {
                    method: "POST",
                    credentials: "same-origin",
                    headers: { "Content-Type": "application/json", Accept: "application/json" },
                    body: JSON.stringify({
                        decision,
                        comentario: comentario || null,
                    }),
                }
            );
            if (!respuesta.ok) throw new Error(await errorDeRespuesta(respuesta));

            setComentarioDecision("");
            setAvisoSolucion(
                decision === "ACEPTADA"
                    ? "Solución aceptada. El ticket quedó cerrado."
                    : "Solución rechazada. El ticket quedó reabierto."
            );
            setRecarga((anterior) => anterior + 1);
        } catch (err) {
            setErrorSolucion(err instanceof Error ? err.message : "No se pudo registrar la decisión.");
        } finally {
            setGuardandoSolucion(false);
        }
    }



    // ========================================
    // ESTADOS DE CARGA
    // ========================================

    if (cargando) {
        return (
            <div className="td-panel td-centrado">
                <RefreshCw size={30} />
                <p>Cargando información del ticket...</p>
            </div>
        );
    }

    if (error || !ticket) {
        return (
            <div className="td-panel td-centrado">
                <AlertCircle size={30} />
                <p>{error || "No se encontró el ticket."}</p>

                <button
                    className="td-boton"
                    onClick={onVolver}
                    type="button"
                >
                    Volver al listado
                </button>
                <button className="td-boton" onClick={() => { setCargando(true); setRecarga((valor) => valor + 1); }} type="button">
                    Reintentar carga
                </button>
            </div>
        );
    }

    // ========================================
    // DATOS DEL TICKET
    // ========================================

    const numero =
        valorTexto(ticket, "numero") ?? `#${ticketId}`;

    const titulo =
        valorTexto(ticket, "titulo") ?? "Ticket sin título";

    const descripcion =
        valorTexto(ticket, "descripcion") ??
        "Sin descripción disponible.";

    const estado =
        valorTexto(ticket, "estado") ?? "NUEVO";


    // ==========================================
    // PERMISOS DE MENSAJERIA
    // ==========================================

    // Comprobar si la cuenta actual creo el ticket.
    const esSolicitante =
        ticket["creado_por_id"] != null &&
        Number(ticket["creado_por_id"]) === usuario.id;

    // Comprobar si es el tecnico responsable.
    const esTecnicoAsignado =
        usuario.roles.includes("TECNICO") &&
        ticket["asignado_a_id"] != null &&
        Number(ticket["asignado_a_id"]) === usuario.id;

    // Solicitante y tecnico asignado pueden responder.
    const puedeResponder =
        esSolicitante || esTecnicoAsignado;

    // No permitir nuevos mensajes en tickets finalizados.
    const estaFinalizado =
        estado === "CERRADO" ||
        estado === "CANCELADO";


    const puedeProponerSolucion =
        esTecnicoAsignado &&
        ["ASIGNADO", "EN_PROGRESO", "EN_ESPERA_USUARIO", "REABIERTO"].includes(estado) &&
        solucionesCargadas &&
        !soluciones.some((solucion) => solucion.estado === "PENDIENTE");

    const puedeDecidirSolucion =
        esSolicitante &&
        estado === "SOLUCION_PROPUESTA" &&
        solucionesCargadas;



    const categoria =
        valorTexto(
            ticket,
            "categoria_nombre",
            "nombre_categoria",
            "categoria"
        ) ??
        (valorTexto(ticket, "categoria_id")
            ? `Categoría #${valorTexto(ticket, "categoria_id")}`
            : "Sin definir");

    const tecnico =
        valorTexto(
            ticket,
            "tecnico_nombre",
            "nombre_tecnico",
            "asignado_a_nombre"
        ) ??
        (valorTexto(ticket, "asignado_a_id") ? "Nombre no disponible" : "Sin asignar");

    const solicitante =
        valorTexto(
            ticket,
            "solicitante_nombre",
            "nombre_solicitante",
            "creador_nombre"
        ) ??
        "Nombre no disponible";

    const actividad = [
        ...mensajes.map((mensaje) => ({ tipo: "mensaje" as const, mensaje, fecha: mensaje.creado_en ?? "" })),
        ...soluciones.map((solucion) => ({ tipo: "solucion" as const, solucion, fecha: solucion.propuesto_en ?? "" })),
    ].sort((a, b) => a.fecha.localeCompare(b.fecha));

    function tarjetaSolucion(solucion: Solucion) {
        return <article className="td-mensaje td-solucion" key={`s-${solucion.id}`}>
            <div className="td-solucion-titulo"><strong><CheckCircle2 size={16} /> Solución propuesta · {solucion.tecnico || "Técnico responsable"}</strong>
                <span data-estado={solucion.estado}>{solucion.estado === "PENDIENTE" ? "Pendiente" : solucion.estado === "ACEPTADA" ? "Aceptada" : "Rechazada"}</span></div>
            <p>{solucion.descripcion}</p>
            {puedeDecidirSolucion && solucion.estado === "PENDIENTE" && <div className="td-decision-solucion">
                <label htmlFor={`comentario-solucion-${solucion.id}`}>Comentario (obligatorio si rechazás)</label>
                <textarea id={`comentario-solucion-${solucion.id}`} value={comentarioDecision}
                    onChange={(e) => setComentarioDecision(e.target.value)} maxLength={2000} rows={3}
                    disabled={guardandoSolucion} placeholder="Contanos qué falta resolver si rechazás la propuesta..." />
                <div className="td-acciones-solucion">
                    <button className="td-boton td-boton-rechazar" type="button" onClick={() => void decidirSolucion(solucion.id, "RECHAZADA")}
                        disabled={guardandoSolucion || !comentarioDecision.trim()}>Rechazar solución</button>
                    <button className="td-enviar" type="button" onClick={() => void decidirSolucion(solucion.id, "ACEPTADA")}
                        disabled={guardandoSolucion}><CheckCircle2 size={17} /> Aceptar y cerrar</button>
                </div>
            </div>}
            {solucion.comentario_respuesta && <div className="td-respuesta"><strong>Respuesta del solicitante</strong><p>{solucion.comentario_respuesta}</p></div>}
            <time>{formatearFecha(solucion.propuesto_en)}</time>
        </article>;
    }

    return (
        <div className="td-contenedor">
            {/* ====================================
          ENCABEZADO
          ==================================== */}
            <div className="td-superior">
                <button
                    className="td-volver"
                    type="button"
                    onClick={onVolver}
                >
                    <ArrowLeft size={18} />
                    Volver a tickets
                </button>

            </div>

            <nav className="td-vistas" aria-label="Páginas del ticket">
                <button type="button" aria-current={vista === "caso" ? "page" : undefined}
                    onClick={() => setVista("caso")}>Caso y conversación</button>
                <button type="button" aria-current={vista === "archivos" ? "page" : undefined}
                    onClick={() => setVista("archivos")}>Archivos y resumen <span>{adjuntos.length}</span></button>
            </nav>

            {vista === "archivos" && <div className="td-contexto-corto">
                <strong>{numero} · {titulo}</strong><span className="td-estado" data-estado={estado}>{mostrarEstado(estado)}</span>
            </div>}

            <section className="td-panel td-cabecera" hidden={vista !== "caso"}>
                <div className="td-identificador">
                    <TicketIcon size={20} />
                    {numero}
                </div>

                <div className="td-titulo-fila">
                    <h2>{titulo}</h2>

                    <span
                        className="td-estado"
                        data-estado={estado}
                    >
                        {mostrarEstado(estado)}
                    </span>
                </div>

                <p>{descripcion}</p>
                <div className="td-resumen-flujo" aria-label="Resumen de atención">
                    <span><UserRound size={15} /> Responsable: <strong>{tecnico}</strong></span>
                    <span><CheckCircle2 size={15} /> {estado === "SOLUCION_PROPUESTA" ? (esSolicitante ? "Esperando tu decisión sobre la solución" : "Esperando decisión del solicitante") : estado === "CERRADO" ? "Resolución cerrada" : estado === "CANCELADO" ? "Ticket cancelado" : "Seguimiento en curso"}</span>
                </div>
            </section>

            {advertencias.length > 0 && (
                <div className="td-advertencias" role="status">
                    <AlertCircle size={18} />
                    <div>
                        {advertencias.map((aviso) => (
                            <p key={aviso}>{aviso}</p>
                        ))}
                    </div>
                </div>
            )}

            <div className="td-workspace" data-vista={vista}>
                <aside className="td-sidebar" aria-label="Contexto del ticket">
            {/* ====================================
          INFORMACION DEL TICKET
          ==================================== */}
            <section className="td-panel td-informacion" hidden={vista !== "caso"}>
                <h3>Información del ticket</h3>

                <div className="td-datos">
                    <div>
                        <Tags size={18} />
                        <span>Categoría</span>
                        <strong>{categoria}</strong>
                    </div>

                    <div>
                        <Flag size={18} />
                        <span>Prioridad</span>
                        <strong>
                            {valorTexto(ticket, "prioridad") ?? "Sin asignar"}
                        </strong>
                    </div>

                    <div>
                        <AlertCircle size={18} />
                        <span>Impacto declarado</span>
                        <strong>
                            {valorTexto(ticket, "impacto") ?? "No disponible"}
                        </strong>
                    </div>

                    <div>
                        <UserRound size={18} />
                        <span>Técnico asignado</span>
                        <strong>{onAbrirPerfil && valorTexto(ticket, "asignado_a_id") ?
                            <button className="td-perfil-link" type="button" onClick={() => onAbrirPerfil(Number(ticket.asignado_a_id))}>{tecnico}</button> : tecnico}</strong>
                    </div>

                    <div>
                        <UserRound size={18} />
                        <span>Solicitante</span>
                        <strong>{onAbrirPerfil && valorTexto(ticket, "creado_por_id") ?
                            <button className="td-perfil-link" type="button" onClick={() => onAbrirPerfil(Number(ticket.creado_por_id))}>{solicitante}</button> : solicitante}</strong>
                    </div>

                    <div>
                        <CalendarDays size={18} />
                        <span>Creado el</span>
                        <strong>
                            {formatearFecha(
                                valorTexto(ticket, "creado_en")
                            )}
                        </strong>
                    </div>
                </div>
            </section>

            {/* ====================================
          ARCHIVOS ADJUNTOS
          ==================================== */}
            <section className="td-panel td-archivos-panel" hidden={vista !== "archivos"}>
                <div className="td-seccion-titulo">
                    <Paperclip size={20} />
                    <h3>Archivos adjuntos</h3>
                    <span>{adjuntos.length}</span>
                </div>

                {!estaFinalizado && puedeResponder && (
                    <form className="td-formulario-adjunto" onSubmit={adjuntarAlTicket}>
                        <label htmlFor="archivos-ticket">Adjuntar archivos públicos al ticket</label>
                        <input id="archivos-ticket" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                            onChange={(evento) => { setArchivosTicket(Array.from(evento.target.files ?? [])); evento.currentTarget.value = ""; }}
                            disabled={subiendoArchivos || enviandoMensaje} />
                        <small>PDF, PNG o JPG · hasta 10 MB por archivo. Para un archivo interno, adjuntalo a una nota interna.</small>
                        <ArchivosSeleccionados archivos={archivosTicket}
                            bloqueado={subiendoArchivos || enviandoMensaje}
                            formatearTamano={formatearTamano}
                            onQuitar={(indice) => setArchivosTicket((lista) => lista.filter((_, i) => i !== indice))} />
                        <button className="td-enviar" type="submit" disabled={subiendoArchivos || archivosTicket.length === 0}>Subir archivos</button>
                    </form>
                )}
                {subiendoArchivos && <div className="td-progreso" role="status">Subiendo archivo: {progresoArchivo}%<progress value={progresoArchivo} max="100" /></div>}
                {errorArchivo && <p className="td-error-mensaje" role="alert">{errorArchivo}</p>}
                {avisoArchivo && <p className="td-exito-mensaje" role="status">{avisoArchivo}</p>}

                {adjuntos.length === 0 ? (
                    <p className="td-vacio">
                        No hay archivos disponibles en este ticket.
                    </p>
                ) : (
                    <div className="td-archivos">
                        {adjuntos.map((archivo) => (
                            <div className="td-archivo" key={archivo.id}>
                                {archivo.tipo_mime?.startsWith("image/") &&
                                    <a className="td-miniatura-link" href={`/api/tickets/${ticketId}/adjuntos/${archivo.id}?visualizar=true`}
                                        target="_blank" rel="noopener noreferrer" aria-label={`Ampliar ${archivo.nombre_original}`}>
                                        <img className="td-miniatura" src={`/api/tickets/${ticketId}/adjuntos/${archivo.id}?visualizar=true`}
                                            alt={`Vista previa de ${archivo.nombre_original}`} loading="lazy" />
                                    </a>}
                                <div className="td-archivo-icono">
                                    <Paperclip size={20} />
                                </div>

                                <div className="td-archivo-info">
                                    <strong>{archivo.nombre_original}</strong>

                                    <span>
                                        {formatearTamano(archivo.tamano_bytes)}
                                        {archivo.visibilidad === "INTERNO" &&
                                            " · Nota interna"}
                                    </span>
                                </div>

                                {(["application/pdf", "image/png", "image/jpeg"].includes(archivo.tipo_mime ?? "")) &&
                                    <a className="td-descargar" href={`/api/tickets/${ticketId}/adjuntos/${archivo.id}?visualizar=true`}
                                        target="_blank" rel="noopener noreferrer" aria-label={`Abrir ${archivo.nombre_original} en otra pestaña`}>
                                        <Eye size={18} /> Abrir
                                    </a>}

                                <a
                                    className="td-descargar"
                                    href={
                                        `/api/tickets/${ticketId}/adjuntos/` +
                                        archivo.id
                                    }
                                    aria-label={
                                        `Descargar ${archivo.nombre_original}`
                                    }
                                >
                                    <Download size={18} />
                                    Descargar
                                </a>
                            </div>
                        ))}
                    </div>
                )}
            </section>

                </aside>

            <div className="td-columnas">
                {/* ==================================
            CONVERSACION
            ================================== */}
                <section className="td-panel td-panel-chat" hidden={vista !== "caso"}>
                    <div className="td-seccion-titulo">
                        <MessageCircle size={20} />
                        <h3>Conversación</h3>
                        <span>{actividad.length}</span>
                    </div>

                    {actividad.length === 0 ? (
                        <p className="td-vacio">
                            No hay mensajes visibles en este ticket.
                        </p>
                    ) : (
                        <div className="td-mensajes" ref={chatRef} onScroll={(evento) => {
                            const panel = evento.currentTarget;
                            seguirMensajes.current = panel.scrollHeight - panel.scrollTop - panel.clientHeight < 80;
                        }}>
                            {actividad.map((item) => {
                                if (item.tipo === "solucion") return tarjetaSolucion(item.solucion);
                                const mensaje = item.mensaje;
                                return (
                                <article
                                    key={`m-${mensaje.id}`}
                                    className={
                                        "td-mensaje " +
                                        (mensaje.visibilidad === "INTERNO"
                                            ? "interno"
                                            : mensaje.autor_id === usuario.id ? "propio"
                                            : usuario.roles.includes("ADMIN") && mensaje.autor_id === Number(ticket?.["asignado_a_id"])
                                                ? "ajeno tecnico-observado" : "ajeno")
                                    }
                                >
                                    <div className="td-mensaje-cabecera">
                                        <span className="td-mensaje-avatar" aria-hidden="true">{(mensaje.autor || "?").trim().charAt(0).toUpperCase()}</span>
                                        <strong>
                                            {mensaje.autor_id === usuario.id ? "Vos" : mensaje.autor || "Nombre no disponible"}
                                        </strong>

                                        {mensaje.visibilidad === "INTERNO" && (
                                            <span className="td-interno-tag">
                                                <LockKeyhole size={13} />
                                                Nota interna
                                            </span>
                                        )}
                                    </div>

                                    <p>{mensaje.contenido}</p>
                                    {adjuntos.filter((archivo) => archivo.mensaje_id === mensaje.id).map((archivo) => (
                                        <span key={archivo.id} className="td-adjunto-mensaje"><Paperclip size={14} />
                                            {(["application/pdf", "image/png", "image/jpeg"].includes(archivo.tipo_mime ?? "")) &&
                                                <a href={`/api/tickets/${ticketId}/adjuntos/${archivo.id}?visualizar=true`} target="_blank" rel="noopener noreferrer">Abrir {archivo.nombre_original}</a>}
                                            <a href={`/api/tickets/${ticketId}/adjuntos/${archivo.id}`}>Descargar · {formatearTamano(archivo.tamano_bytes)}</a>
                                        </span>
                                    ))}

                                    <time>
                                        {formatearFecha(mensaje.creado_en)}
                                    </time>
                                </article>
                                );
                            })}
                        </div>
                    )}


                    {/* ==================================
    FORMULARIO DE NUEVO MENSAJE
    ================================== */}

                    {!estaFinalizado && puedeResponder ? (
                        <form
                            className="td-formulario-mensaje"
                            data-tipo={visibilidadMensaje}
                            onSubmit={visibilidadMensaje === "SOLUCION" ? proponerSolucion : enviarMensaje}
                        >
                            <div className="td-formulario-titulo">
                                {visibilidadMensaje === "SOLUCION" ? <CheckCircle2 size={18} />
                                    : visibilidadMensaje === "INTERNO" ? <LockKeyhole size={18} /> : <MessageCircle size={18} />}
                                <strong>{visibilidadMensaje === "SOLUCION" ? "Proponer una solución"
                                    : visibilidadMensaje === "INTERNO" ? "Escribir nota interna" : "Escribir una respuesta"}</strong>
                            </div>
                            {visibilidadMensaje === "PUBLICO" && esTecnicoAsignado && ["ASIGNADO", "EN_PROGRESO", "REABIERTO"].includes(estado) && (
                                <p className="td-estado-automatico">Al enviar, el ticket quedará en espera de respuesta del solicitante.</p>
                            )}
                            {esSolicitante && estado === "EN_ESPERA_USUARIO" && (
                                <p className="td-estado-automatico">Tu respuesta devolverá el ticket a la atención del técnico.</p>
                            )}

                            {/* Solamente el tecnico responsable puede
        seleccionar una nota interna. */}
                            {esTecnicoAsignado && (
                                <div className="td-campo">
                                    <label htmlFor="tipo-mensaje">
                                        Tipo de mensaje
                                    </label>

                                    <select
                                        id="tipo-mensaje"
                                        value={visibilidadMensaje}
                                        onChange={(evento) =>
                                            setVisibilidadMensaje(
                                                evento.target.value as
                                                "PUBLICO" | "INTERNO" | "SOLUCION"
                                            )
                                        }
                                        disabled={enviandoMensaje}
                                    >
                                        <option value="PUBLICO">
                                            Mensaje público
                                        </option>

                                        <option value="INTERNO">
                                            Nota interna (solo soporte)
                                        </option>
                                        <option value="SOLUCION" disabled={!puedeProponerSolucion}>
                                            Solución propuesta
                                        </option>
                                    </select>
                                </div>
                            )}

                            {visibilidadMensaje === "INTERNO" &&
                                esTecnicoAsignado && (
                                    <div className="td-aviso-interno">
                                        <LockKeyhole size={17} />
                                        Esta nota solamente será visible
                                        para el personal autorizado de soporte.
                                    </div>
                                )}

                            <div className="td-campo">
                                <label htmlFor="contenido-mensaje">
                                    {visibilidadMensaje === "SOLUCION" ? "Solución" : "Mensaje"}
                                </label>

                                <textarea
                                    id="contenido-mensaje"
                                    rows={5}
                                    maxLength={visibilidadMensaje === "SOLUCION" ? 4000 : 5000}
                                    placeholder={
                                        visibilidadMensaje === "SOLUCION" ? "Describí el trabajo realizado y la solución..." : visibilidadMensaje === "INTERNO"
                                            ? "Escribí las observaciones técnicas..."
                                            : "Escribí tu respuesta..."
                                    }
                                    value={visibilidadMensaje === "SOLUCION" ? descripcionSolucion : nuevoMensaje}
                                    onChange={(evento) => visibilidadMensaje === "SOLUCION"
                                        ? setDescripcionSolucion(evento.target.value) : setNuevoMensaje(evento.target.value)}
                                    disabled={enviandoMensaje || guardandoSolucion}
                                    required
                                />

                                <span className="td-contador">
                                    {visibilidadMensaje === "SOLUCION" ? descripcionSolucion.length : nuevoMensaje.length} / {visibilidadMensaje === "SOLUCION" ? 4000 : 5000} caracteres
                                </span>
                            </div>

                            {visibilidadMensaje !== "SOLUCION" && <div className="td-campo">
                                <label htmlFor="archivos-mensaje">{visibilidadMensaje === "INTERNO" ? "Adjuntar a esta nota interna" : "Adjuntar a este mensaje"}</label>
                                <input id="archivos-mensaje" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                                    onChange={(evento) => { setArchivosMensaje(Array.from(evento.target.files ?? [])); evento.currentTarget.value = ""; }}
                                    disabled={enviandoMensaje || subiendoArchivos || mensajePendienteId !== null} />
                                <small>PDF, PNG o JPG · hasta 10 MB por archivo. {visibilidadMensaje === "INTERNO" ? "Solo el personal autorizado podrá verlos." : "El archivo será público en el ticket."}</small>
                                <ArchivosSeleccionados archivos={archivosMensaje}
                                    bloqueado={enviandoMensaje || subiendoArchivos}
                                    formatearTamano={formatearTamano}
                                    onQuitar={(indice) => {
                                        setArchivosMensaje((lista) => lista.filter((_, i) => i !== indice));
                                        if (archivosMensaje.length === 1 && mensajePendienteId !== null) {
                                            setMensajePendienteId(null);
                                            setErrorArchivo("");
                                        }
                                    }} />
                            </div>}
                            {errorArchivo && mensajePendienteId !== null && <p className="td-error-mensaje" role="alert">El mensaje se guardó. {errorArchivo}</p>}
                            {mensajePendienteId !== null && archivosMensaje.length > 0 && (
                                <div className="td-reintento">
                                    <button className="td-boton" type="button" disabled={subiendoArchivos} onClick={() => void subirSeleccionados(archivosMensaje, mensajePendienteId)}>Reintentar adjuntos</button>
                                    <button className="td-boton" type="button" disabled={subiendoArchivos} onClick={() => { setArchivosMensaje([]); setMensajePendienteId(null); setErrorArchivo(""); }}>Descartar archivos pendientes</button>
                                </div>
                            )}

                            {errorMensaje && (
                                <p className="td-error-mensaje" role="alert">
                                    <AlertCircle size={17} />
                                    {errorMensaje}
                                </p>
                            )}

                            {avisoMensaje && (
                                <p className="td-exito-mensaje" role="status">
                                    <CheckCircle2 size={17} />
                                    {avisoMensaje}
                                </p>
                            )}
                            {visibilidadMensaje === "SOLUCION" && errorSolucion && <p className="td-error-mensaje" role="alert">{errorSolucion}</p>}
                            {visibilidadMensaje === "SOLUCION" && avisoSolucion && <p className="td-exito-mensaje" role="status">{avisoSolucion}</p>}

                            <button
                                className="td-enviar"
                                type="submit"
                                disabled={
                                    enviandoMensaje || guardandoSolucion || subiendoArchivos || mensajePendienteId !== null ||
                                    (visibilidadMensaje === "SOLUCION" ? !puedeProponerSolucion || descripcionSolucion.trim().length < 10 : !nuevoMensaje.trim())
                                }
                            >
                                <Send size={17} />
                                {guardandoSolucion ? "Enviando propuesta..." : visibilidadMensaje === "SOLUCION" ? "Proponer solución" : enviandoMensaje
                                    ? "Enviando..."
                                    : visibilidadMensaje === "INTERNO"
                                        ? "Guardar nota interna"
                                        : "Enviar mensaje"}
                            </button>
                        </form>
                    ) : (
                        <div className="td-mensajeria-bloqueada">
                            {estaFinalizado
                                ? "Este ticket está finalizado y no admite nuevos mensajes."
                                : "Solamente el solicitante y el técnico asignado pueden responder."}
                        </div>
                    )}

                </section>

                <section className="td-panel td-resumen-conversacion" hidden={vista !== "archivos"}>
                    <div className="td-seccion-titulo"><MessageCircle size={20} /><h3>Resumen de la conversación</h3></div>
                    <p>{mensajes.length} mensajes visibles · {soluciones.length} soluciones propuestas</p>
                    <p>Estado actual: <strong>{mostrarEstado(estado)}</strong></p>
                    <div className="td-resumen-mensajes">
                        {mensajes.length === 0 ? <p>Aún no hay respuestas.</p> : mensajes.slice(-3).map((mensaje) =>
                            <article key={mensaje.id} className={mensaje.visibilidad === "INTERNO" ? "interno"
                                : mensaje.autor_id === usuario.id ? "propio"
                                : usuario.roles.includes("ADMIN") && mensaje.autor_id === Number(ticket?.["asignado_a_id"])
                                    ? "tecnico-observado" : "ajeno"}>
                                <strong>{mensaje.visibilidad === "INTERNO" && <LockKeyhole size={13} aria-label="Nota interna" />}{mensaje.autor || "Nombre no disponible"}</strong>
                                <span>{formatearFecha(mensaje.creado_en)}</span>
                                <p>{mensaje.visibilidad === "INTERNO" ? "Nota interna: " : ""}{mensaje.contenido}</p>
                            </article>)}
                    </div>
                    <button className="td-boton" type="button" onClick={() => setVista("caso")}>Ir a la conversación</button>
                </section>

            </div>

            </div>

        </div>
    );
}
