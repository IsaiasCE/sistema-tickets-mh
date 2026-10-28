
import { useEffect, useState } from "react";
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
    Clock3,
    Send,
} from "lucide-react";

import "./TicketDetail.css";

// ==========================================
// TIPOS DE DATOS
// ==========================================

type TicketDetalle = Record<string, unknown>;

type Mensaje = {
    id: number;
    autor?: string;
    autor_id?: number;
    contenido: string;
    visibilidad: "PUBLICO" | "INTERNO";
    creado_en?: string | null;
};

type Solucion = {
    id: number;
    descripcion: string;
    estado: "PENDIENTE" | "ACEPTADA" | "RECHAZADA";
    propuesto_por_id: number;
    tecnico?: string;
    respondido_por_id?: number | null;
    propuesto_en?: string | null;
    comentario_respuesta?: string | null;
    respondido_en?: string | null;
};

type Adjunto = {
    id: number;
    nombre_original: string;
    tipo_mime?: string;
    tamano_bytes?: number;
    visibilidad?: string;
    creado_en?: string | null;
};


type Props = {
    ticketId: number;
    onVolver: () => void;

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

function extraerLista<T>(
    datos: unknown,
    nombre: string
): T[] {
    if (Array.isArray(datos)) {
        return datos as T[];
    }

    const contenido = objeto(datos);

    if (Array.isArray(contenido[nombre])) {
        return contenido[nombre] as T[];
    }

    return [];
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


// Cambios de estado que mostraremos inicialmente.
//
// Esta lista controla la interfaz, no los permisos.
// FastAPI siempre decide si la transicion es valida.
const opcionesCambioEstado: Record<string, string[]> = {
  ASIGNADO: ["EN_PROGRESO"],
  EN_PROGRESO: ["EN_ESPERA_USUARIO"],
  EN_ESPERA_USUARIO: ["EN_PROGRESO"],
  REABIERTO: ["EN_PROGRESO"],
};


// ==========================================
// COMPONENTE PRINCIPAL
// ==========================================

export default function TicketDetail({
    ticketId,
    onVolver,
    usuario,
}: Props) {
    const [ticket, setTicket] =
        useState<TicketDetalle | null>(null);

    const [mensajes, setMensajes] = useState<Mensaje[]>([]);
    const [soluciones, setSoluciones] = useState<Solucion[]>([]);
    const [solucionesCargadas, setSolucionesCargadas] = useState(false);
    const [adjuntos, setAdjuntos] = useState<Adjunto[]>([]);

    const [cargando, setCargando] = useState(true);
    const [error, setError] = useState("");
    const [advertencias, setAdvertencias] = useState<string[]>([]);
    const [recarga, setRecarga] = useState(0);


    // ==========================================
    // CAMBIO DE ESTADO DEL TICKET
    // ==========================================

    // Estado que el tecnico desea establecer.
    const [nuevoEstado, setNuevoEstado] = useState("");

    // Justificacion que quedara registrada.
    const [motivoCambio, setMotivoCambio] = useState("");

    // Control de envio y notificaciones.
    const [guardandoEstado, setGuardandoEstado] = useState(false);
    const [errorEstado, setErrorEstado] = useState("");
    const [avisoEstado, setAvisoEstado] = useState("");

    const [descripcionSolucion, setDescripcionSolucion] = useState("");
    const [comentarioDecision, setComentarioDecision] = useState("");
    const [guardandoSolucion, setGuardandoSolucion] = useState(false);
    const [errorSolucion, setErrorSolucion] = useState("");
    const [avisoSolucion, setAvisoSolucion] = useState("");



    // ==========================================
    // ESTADOS DEL FORMULARIO DE MENSAJES
    // ==========================================

    // Contenido que escribe el usuario.
    const [nuevoMensaje, setNuevoMensaje] = useState("");

    // Tipo de mensaje seleccionado.
    const [visibilidadMensaje, setVisibilidadMensaje] =
        useState<"PUBLICO" | "INTERNO">("PUBLICO");

    // Evita enviar dos veces el mismo mensaje.
    const [enviandoMensaje, setEnviandoMensaje] =
        useState(false);

    // Notificaciones del formulario.
    const [errorMensaje, setErrorMensaje] = useState("");
    const [avisoMensaje, setAvisoMensaje] = useState("");


    // ========================================
    // CONSULTAS A FASTAPI
    // ========================================

    useEffect(() => {
        const controller = new AbortController();

        async function cargarDetalle() {
            setCargando(true);
            setError("");
            setAdvertencias([]);
            setSolucionesCargadas(false);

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
                    respuestaTicket,
                    respuestaMensajes,
                    respuestaSoluciones,
                    respuestaAdjuntos,
                ] = await Promise.all([
                    fetch(`/api/tickets/${ticketId}`, opciones),
                    fetch(`/api/tickets/${ticketId}/mensajes`, opciones),
                    fetch(`/api/tickets/${ticketId}/soluciones`, opciones),
                    fetch(`/api/tickets/${ticketId}/adjuntos`, opciones),
                ]);

                // El detalle principal es obligatorio.
                if (!respuestaTicket.ok) {
                    throw new Error(
                        respuestaTicket.status === 404
                            ? "Ticket no encontrado o sin permisos de acceso."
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

                if (Object.keys(ticketObtenido).length === 0) {
                    throw new Error(
                        "La API no devolvió información válida del ticket."
                    );
                }

                const avisos: string[] = [];

                // Los apartados secundarios se tratan
                // por separado: uno no debe impedir
                // mostrar el detalle principal.
                let nuevosMensajes: Mensaje[] = [];
                let nuevasSoluciones: Solucion[] = [];
                let nuevosAdjuntos: Adjunto[] = [];

                if (respuestaMensajes.ok) {
                    nuevosMensajes = extraerLista<Mensaje>(
                        await respuestaMensajes.json(),
                        "mensajes"
                    );
                } else {
                    avisos.push(
                        `No se pudo cargar la conversación (${respuestaMensajes.status}).`
                    );
                }

                if (respuestaSoluciones.ok) {
                    nuevasSoluciones = extraerLista<Solucion>(
                        await respuestaSoluciones.json(),
                        "soluciones"
                    );
                } else {
                    avisos.push(
                        `No se pudieron cargar las soluciones (${respuestaSoluciones.status}).`
                    );
                }

                if (respuestaAdjuntos.ok) {
                    nuevosAdjuntos = extraerLista<Adjunto>(
                        await respuestaAdjuntos.json(),
                        "adjuntos"
                    );
                } else {
                    avisos.push(
                        `No se pudieron cargar los adjuntos (${respuestaAdjuntos.status}).`
                    );
                }

                if (!controller.signal.aborted) {
                    setTicket(ticketObtenido);
                    setMensajes(nuevosMensajes);
                    setSoluciones(nuevasSoluciones);
                    setSolucionesCargadas(respuestaSoluciones.ok);
                    setAdjuntos(nuevosAdjuntos);
                    setAdvertencias(avisos);
                }
            } catch (err) {
                if (!controller.signal.aborted) {
                    setError(
                        err instanceof Error
                            ? err.message
                            : "Ocurrió un error al cargar el ticket."
                    );
                }
            } finally {
                if (!controller.signal.aborted) {
                    setCargando(false);
                }
            }
        }

        void cargarDetalle();

        return () => controller.abort();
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

            // El servidor ya guardo el mensaje.
            // Limpiar el formulario.
            setNuevoMensaje("");
            setVisibilidadMensaje("PUBLICO");

            setAvisoMensaje(
                visibilidadMensaje === "INTERNO"
                    ? "Nota interna registrada correctamente."
                    : "Mensaje enviado correctamente."
            );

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


  // ==========================================
  // GUARDAR CAMBIO DE ESTADO EN FASTAPI
  // ==========================================

  async function guardarCambioEstado(
    evento: FormEvent<HTMLFormElement>
  ) {
    evento.preventDefault();

    setErrorEstado("");
    setAvisoEstado("");

    const motivo = motivoCambio.trim();

    // Verificamos que los campos tengan valores.
    if (!nuevoEstado) {
      setErrorEstado("Seleccioná un nuevo estado.");
      return;
    }

    if (!motivo) {
      setErrorEstado("Debés indicar el motivo del cambio.");
      return;
    }

    // Verificacion de la interfaz.
    // El servidor volvera a comprobar los permisos.
    const estadoActual = ticket
      ? valorTexto(ticket, "estado")
      : null;

    const tecnicoAsignado = Boolean(
      ticket &&
      usuario.roles.includes("TECNICO") &&
      ticket["asignado_a_id"] != null &&
      Number(ticket["asignado_a_id"]) === usuario.id
    );

    const transiciones =
      opcionesCambioEstado[estadoActual ?? ""] ?? [];

    if (
      !tecnicoAsignado ||
      !transiciones.includes(nuevoEstado)
    ) {
      setErrorEstado(
        "No tenés disponible este cambio de estado."
      );
      return;
    }

    setGuardandoEstado(true);

    try {
      const respuesta = await fetch(
        `/api/tickets/${ticketId}/estado`,
        {
          method: "PATCH",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify({
            estado: nuevoEstado,
            motivo: motivo,
          }),
        }
      );

      if (!respuesta.ok) {
        const datos: unknown = await respuesta
          .json()
          .catch(() => null);

        // Intentamos mostrar el mensaje real de FastAPI.
        let mensajeError =
          `No se pudo actualizar el estado (HTTP ${respuesta.status}).`;

        if (
          datos !== null &&
          typeof datos === "object" &&
          "detail" in datos
        ) {
          const detalle = datos.detail;

          if (typeof detalle === "string") {
            mensajeError = detalle;
          } else if (Array.isArray(detalle)) {
            const errores = detalle
              .map((elemento: unknown) => {
                if (
                  elemento !== null &&
                  typeof elemento === "object" &&
                  "msg" in elemento &&
                  typeof elemento.msg === "string"
                ) {
                  return elemento.msg;
                }
                return null;
              })
              .filter((texto): texto is string => texto !== null);

            if (errores.length > 0) {
              mensajeError = errores.join(". ");
            }
          }
        }

        throw new Error(mensajeError);
      }

      // Se recibio una respuesta correcta.
      setNuevoEstado("");
      setMotivoCambio("");

      setAvisoEstado(
        "El estado del ticket se actualizó correctamente."
      );

      // Actualizar todos los datos del detalle.
      setRecarga((anterior) => anterior + 1);

    } catch (err) {
      setErrorEstado(
        err instanceof Error
          ? err.message
          : "Error al actualizar el estado."
      );
    } finally {
      setGuardandoEstado(false);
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
            valorTexto(ticket, "estado") !== "EN_PROGRESO" ||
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


  // Opciones visibles para el tecnico asignado.
  // No habilitamos cambios en tickets finalizados.
  const estadosDisponibles =
    esTecnicoAsignado && !estaFinalizado
      ? opcionesCambioEstado[estado] ?? []
      : [];

    const puedeProponerSolucion =
        esTecnicoAsignado &&
        estado === "EN_PROGRESO" &&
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
        (valorTexto(ticket, "asignado_a_id")
            ? `Usuario #${valorTexto(ticket, "asignado_a_id")}`
            : "Sin asignar");

    const solicitante =
        valorTexto(
            ticket,
            "solicitante_nombre",
            "nombre_solicitante",
            "creador_nombre"
        ) ??
        (valorTexto(ticket, "creado_por_id")
            ? `Usuario #${valorTexto(ticket, "creado_por_id")}`
            : "No disponible");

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

                <button
                    className="td-boton"
                    type="button"
                    onClick={() => setRecarga((n) => n + 1)}
                >
                    <RefreshCw size={17} />
                    Actualizar
                </button>
            </div>

            <section className="td-panel td-cabecera">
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
            </section>

{/* ====================================
    CAMBIAR ESTADO DEL TICKET
    ==================================== */}

{estadosDisponibles.length > 0 && (
  <section className="td-panel td-panel-estado">
    <div className="td-formulario-titulo">
      <RefreshCw size={19} />
      <strong>Actualizar estado del ticket</strong>
    </div>

    <p className="td-descripcion-estado">
      Registrá el avance de la atención y explicá
      brevemente el motivo del cambio.
    </p>

    <form
      className="td-form-cambio-estado"
      onSubmit={guardarCambioEstado}
    >
      <div className="td-campo">
        <label htmlFor="nuevo-estado">
          Nuevo estado
        </label>

        <select
          id="nuevo-estado"
          value={nuevoEstado}
          onChange={(evento) =>
            setNuevoEstado(evento.target.value)
          }
          disabled={guardandoEstado}
          required
        >
          <option value="">
            Seleccioná un estado
          </option>

          {estadosDisponibles.map((opcion) => (
            <option value={opcion} key={opcion}>
              {mostrarEstado(opcion)}
            </option>
          ))}
        </select>
      </div>

      <div className="td-campo">
        <label htmlFor="motivo-cambio">
          Motivo del cambio
        </label>

        <textarea
          id="motivo-cambio"
          rows={3}
          placeholder="Ej.: Se inició el diagnóstico del equipo..."
          value={motivoCambio}
          onChange={(evento) =>
            setMotivoCambio(evento.target.value)
          }
          disabled={guardandoEstado}
          required
        />
      </div>

      {errorEstado && (
        <p className="td-error-mensaje" role="alert">
          <AlertCircle size={17} />
          {errorEstado}
        </p>
      )}

      {avisoEstado && (
        <p className="td-exito-mensaje" role="status">
          <CheckCircle2 size={17} />
          {avisoEstado}
        </p>
      )}

      <button
        type="submit"
        className="td-enviar"
        disabled={
          guardandoEstado ||
          !nuevoEstado ||
          !motivoCambio.trim()
        }
      >
        <CheckCircle2 size={17} />
        {guardandoEstado
          ? "Guardando..."
          : "Guardar cambio de estado"}
      </button>
    </form>
  </section>
)}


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

            {/* ====================================
          INFORMACION DEL TICKET
          ==================================== */}
            <section className="td-panel">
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
                        <strong>{tecnico}</strong>
                    </div>

                    <div>
                        <UserRound size={18} />
                        <span>Solicitante</span>
                        <strong>{solicitante}</strong>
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

            <div className="td-columnas">
                {/* ==================================
            CONVERSACION
            ================================== */}
                <section className="td-panel">
                    <div className="td-seccion-titulo">
                        <MessageCircle size={20} />
                        <h3>Conversación</h3>
                        <span>{mensajes.length}</span>
                    </div>

                    {mensajes.length === 0 ? (
                        <p className="td-vacio">
                            No hay mensajes visibles en este ticket.
                        </p>
                    ) : (
                        <div className="td-mensajes">
                            {mensajes.map((mensaje) => (
                                <article
                                    key={mensaje.id}
                                    className={
                                        "td-mensaje " +
                                        (mensaje.visibilidad === "INTERNO"
                                            ? "interno"
                                            : "")
                                    }
                                >
                                    <div className="td-mensaje-cabecera">
                                        <strong>
                                            {mensaje.autor ??
                                                `Usuario #${mensaje.autor_id}`}
                                        </strong>

                                        {mensaje.visibilidad === "INTERNO" && (
                                            <span className="td-interno-tag">
                                                <LockKeyhole size={13} />
                                                Nota interna
                                            </span>
                                        )}
                                    </div>

                                    <p>{mensaje.contenido}</p>

                                    <time>
                                        {formatearFecha(mensaje.creado_en)}
                                    </time>
                                </article>
                            ))}
                        </div>
                    )}


                    {/* ==================================
    FORMULARIO DE NUEVO MENSAJE
    ================================== */}

                    {!estaFinalizado && puedeResponder ? (
                        <form
                            className="td-formulario-mensaje"
                            onSubmit={enviarMensaje}
                        >
                            <div className="td-formulario-titulo">
                                <MessageCircle size={18} />
                                <strong>Escribir una respuesta</strong>
                            </div>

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
                                                "PUBLICO" | "INTERNO"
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
                                    Mensaje
                                </label>

                                <textarea
                                    id="contenido-mensaje"
                                    rows={5}
                                    maxLength={5000}
                                    placeholder={
                                        visibilidadMensaje === "INTERNO"
                                            ? "Escribí las observaciones técnicas..."
                                            : "Escribí tu respuesta..."
                                    }
                                    value={nuevoMensaje}
                                    onChange={(evento) =>
                                        setNuevoMensaje(evento.target.value)
                                    }
                                    disabled={enviandoMensaje}
                                    required
                                />

                                <span className="td-contador">
                                    {nuevoMensaje.length} / 5000 caracteres
                                </span>
                            </div>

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

                            <button
                                className="td-enviar"
                                type="submit"
                                disabled={
                                    enviandoMensaje ||
                                    !nuevoMensaje.trim()
                                }
                            >
                                <Send size={17} />
                                {enviandoMensaje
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

                {/* ==================================
            SOLUCIONES
            ================================== */}
                <section className="td-panel">
                    <div className="td-seccion-titulo">
                        <CheckCircle2 size={20} />
                        <h3>Soluciones</h3>
                        <span>{soluciones.length}</span>
                    </div>

                    {puedeProponerSolucion && (
                        <form className="td-formulario-solucion" onSubmit={proponerSolucion}>
                            <div className="td-campo">
                                <label htmlFor="descripcion-solucion">Proponer una solución</label>
                                <textarea
                                    id="descripcion-solucion"
                                    value={descripcionSolucion}
                                    onChange={(evento) => setDescripcionSolucion(evento.target.value)}
                                    minLength={10}
                                    maxLength={4000}
                                    rows={5}
                                    placeholder="Describí el trabajo realizado y la solución para el solicitante..."
                                    disabled={guardandoSolucion}
                                    required
                                />
                                <small className="td-contador">{descripcionSolucion.length}/4000</small>
                            </div>
                            <button
                                className="td-enviar"
                                type="submit"
                                disabled={guardandoSolucion || descripcionSolucion.trim().length < 10}
                            >
                                <Send size={17} />
                                {guardandoSolucion ? "Enviando..." : "Enviar propuesta"}
                            </button>
                        </form>
                    )}

                    {esTecnicoAsignado && estado === "SOLUCION_PROPUESTA" && (
                        <p className="td-nota-solucion" role="status">
                            La propuesta está pendiente de respuesta del solicitante.
                        </p>
                    )}

                    {errorSolucion && (
                        <p className="td-error-mensaje" role="alert">
                            <AlertCircle size={17} />
                            {errorSolucion}
                        </p>
                    )}
                    {avisoSolucion && (
                        <p className="td-exito-mensaje" role="status">
                            <CheckCircle2 size={17} />
                            {avisoSolucion}
                        </p>
                    )}

                    {!solucionesCargadas ? (
                        <p className="td-vacio">No se pudo consultar las soluciones.</p>
                    ) : soluciones.length === 0 ? (
                        <p className="td-vacio">
                            Todavía no existen soluciones propuestas.
                        </p>
                    ) : (
                        <div className="td-soluciones">
                            {soluciones.map((solucion) => (
                                <article
                                    className="td-solucion"
                                    key={solucion.id}
                                >
                                    <div className="td-solucion-titulo">
                                        <strong>
                                            Propuesta #{solucion.id}
                                        </strong>

                                        <span data-estado={solucion.estado}>
                                            {solucion.estado === "PENDIENTE"
                                                ? "Pendiente"
                                                : solucion.estado === "ACEPTADA"
                                                    ? "Aceptada"
                                                    : "Rechazada"}
                                        </span>
                                    </div>

                                    <p>{solucion.descripcion}</p>

                                    {solucion.tecnico && (
                                        <small>Propuesta por {solucion.tecnico}</small>
                                    )}

                                    {puedeDecidirSolucion && solucion.estado === "PENDIENTE" && (
                                        <div className="td-decision-solucion">
                                            <div className="td-campo">
                                                <label htmlFor={`comentario-solucion-${solucion.id}`}>
                                                    Comentario (obligatorio si rechazás)
                                                </label>
                                                <textarea
                                                    id={`comentario-solucion-${solucion.id}`}
                                                    value={comentarioDecision}
                                                    onChange={(evento) => setComentarioDecision(evento.target.value)}
                                                    maxLength={2000}
                                                    rows={3}
                                                    disabled={guardandoSolucion}
                                                    placeholder="Contanos qué falta resolver si rechazás la propuesta..."
                                                />
                                                <small className="td-contador">{comentarioDecision.length}/2000</small>
                                            </div>
                                            <div className="td-acciones-solucion">
                                                <button
                                                    className="td-boton td-boton-rechazar"
                                                    type="button"
                                                    onClick={() => void decidirSolucion(solucion.id, "RECHAZADA")}
                                                    disabled={guardandoSolucion || !comentarioDecision.trim()}
                                                >
                                                    Rechazar solución
                                                </button>
                                                <button
                                                    className="td-enviar"
                                                    type="button"
                                                    onClick={() => void decidirSolucion(solucion.id, "ACEPTADA")}
                                                    disabled={guardandoSolucion}
                                                >
                                                    <CheckCircle2 size={17} />
                                                    Aceptar y cerrar
                                                </button>
                                            </div>
                                        </div>
                                    )}

                                    {solucion.comentario_respuesta && (
                                        <div className="td-respuesta">
                                            <strong>Respuesta del solicitante</strong>
                                            <p>{solucion.comentario_respuesta}</p>
                                        </div>
                                    )}

                                    <small>
                                        {formatearFecha(solucion.propuesto_en)}
                                    </small>
                                </article>
                            ))}
                        </div>
                    )}
                </section>
            </div>

            {/* ====================================
          ARCHIVOS ADJUNTOS
          ==================================== */}
            <section className="td-panel">
                <div className="td-seccion-titulo">
                    <Paperclip size={20} />
                    <h3>Archivos adjuntos</h3>
                    <span>{adjuntos.length}</span>
                </div>

                {adjuntos.length === 0 ? (
                    <p className="td-vacio">
                        No hay archivos disponibles en este ticket.
                    </p>
                ) : (
                    <div className="td-archivos">
                        {adjuntos.map((archivo) => (
                            <div className="td-archivo" key={archivo.id}>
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

            <div className="td-nota-final">
                <Clock3 size={17} />
                Los datos se consultan directamente en FastAPI.
                La visibilidad de notas y archivos internos se
                controla desde el backend.
            </div>
        </div>
    );
}
