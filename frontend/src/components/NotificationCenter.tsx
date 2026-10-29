import { useEffect, useRef, useState } from "react";
import { Bell, Check, CheckCheck, X } from "lucide-react";
import "./NotificationCenter.css";

type Notificacion = {
  id: number;
  ticket_id: number;
  tipo: string;
  titulo: string;
  numero_ticket: string;
  creado_en: string;
  leido_en: string | null;
  accesible: boolean;
};

type Datos = { no_leidas: number; notificaciones: Notificacion[] };

function fechaNotificacion(valor: string): string {
  const fecha = new Date(valor);
  return Number.isNaN(fecha.getTime()) ? "Fecha no disponible"
    : new Intl.DateTimeFormat("es-PY", { dateStyle: "medium", timeStyle: "short" }).format(fecha);
}

export default function NotificationCenter({ onAbrirTicket }: { onAbrirTicket: (id: number) => void }) {
  const [abierto, setAbierto] = useState(false);
  const [datos, setDatos] = useState<Datos | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [procesando, setProcesando] = useState<number | "todas" | null>(null);
  const contenedor = useRef<HTMLDivElement>(null);
  const boton = useRef<HTMLButtonElement>(null);
  const consultaPendiente = useRef(false);

  async function cargar(signal?: AbortSignal) {
    if (consultaPendiente.current) return;
    consultaPendiente.current = true;
    try {
      const respuesta = await fetch("/api/notificaciones", { credentials: "same-origin", signal });
      if (!respuesta.ok) throw new Error("No se pudieron cargar las notificaciones.");
      const nuevas: Datos = await respuesta.json();
      if (!signal?.aborted) { setDatos(nuevas); setError(""); }
    } catch {
      if (!signal?.aborted) setError("No se pudieron cargar las notificaciones.");
    } finally {
      consultaPendiente.current = false;
      if (!signal?.aborted) setCargando(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    void cargar(controller.signal);
    const intervalo = window.setInterval(() => {
      if (document.visibilityState === "visible") void cargar(controller.signal);
    }, 5000);
    const alVolver = () => { if (document.visibilityState === "visible") void cargar(controller.signal); };
    document.addEventListener("visibilitychange", alVolver);
    return () => {
      controller.abort();
      window.clearInterval(intervalo);
      document.removeEventListener("visibilitychange", alVolver);
    };
  }, []);

  useEffect(() => {
    if (!abierto) return;
    function cerrar(evento: MouseEvent) {
      if (!contenedor.current?.contains(evento.target as Node)) setAbierto(false);
    }
    function teclado(evento: KeyboardEvent) {
      if (evento.key === "Escape") { setAbierto(false); boton.current?.focus(); }
    }
    document.addEventListener("mousedown", cerrar);
    document.addEventListener("keydown", teclado);
    return () => { document.removeEventListener("mousedown", cerrar); document.removeEventListener("keydown", teclado); };
  }, [abierto]);

  async function marcar(id?: number) {
    setProcesando(id ?? "todas");
    setError("");
    try {
      const ruta = id ? `/api/notificaciones/${id}/leer` : "/api/notificaciones/leer-todas";
      const respuesta = await fetch(ruta, { method: "PATCH", credentials: "same-origin" });
      if (!respuesta.ok) throw new Error("No se pudo actualizar la lectura.");
      await cargar();
    } catch {
      setError("No se pudo actualizar la lectura.");
    } finally { setProcesando(null); }
  }

  async function abrirTicket(notificacion: Notificacion) {
    setProcesando(notificacion.id);
    setError("");
    try {
      // El permiso puede haber cambiado desde el último sondeo.
      const respuesta = await fetch(`/api/tickets/${notificacion.ticket_id}`, { credentials: "same-origin" });
      if (!respuesta.ok) {
        setError("Este ticket ya no está disponible para tu cuenta.");
        await cargar();
        return;
      }
      if (!notificacion.leido_en) await marcar(notificacion.id);
      setAbierto(false);
      onAbrirTicket(notificacion.ticket_id);
    } catch {
      setError("No se pudo abrir el ticket. Intenta de nuevo.");
    } finally { setProcesando(null); }
  }

  return <div className="mh-notificaciones" ref={contenedor}>
    <button ref={boton} type="button" className="mh-campana" aria-label={`Notificaciones, ${datos?.no_leidas ?? 0} sin leer`}
      aria-expanded={abierto} aria-controls="mh-panel-notificaciones"
      onClick={() => { setAbierto(!abierto); if (!abierto) void cargar(); }}>
      <Bell size={21} aria-hidden="true" />
      {!!datos?.no_leidas && <span className="mh-campana-contador" aria-hidden="true">{datos.no_leidas > 99 ? "99+" : datos.no_leidas}</span>}
    </button>
    {abierto && <section id="mh-panel-notificaciones" className="mh-notificaciones-panel" aria-label="Centro de notificaciones">
      <div className="mh-notificaciones-cabecera">
        <div><strong>Notificaciones</strong><span>{datos?.no_leidas ?? 0} sin leer</span></div>
        <button type="button" aria-label="Cerrar notificaciones" onClick={() => { setAbierto(false); boton.current?.focus(); }}><X size={18} /></button>
      </div>
      <div className="mh-notificaciones-acciones">
        <button type="button" onClick={() => void marcar()} disabled={!datos?.no_leidas || procesando !== null}>
          <CheckCheck size={16} /> Marcar todas como leídas
        </button>
      </div>
      {error && <div className="mh-notificaciones-error" role="alert">{error} <button type="button" onClick={() => void cargar()}>Reintentar</button></div>}
      {cargando && !datos && <p className="mh-notificaciones-estado" role="status">Cargando notificaciones…</p>}
      {!cargando && datos?.notificaciones.length === 0 && <p className="mh-notificaciones-estado">No hay notificaciones por ahora.</p>}
      <ul className="mh-notificaciones-lista">
        {datos?.notificaciones.map(n => <li key={n.id} className={n.leido_en ? "" : "sin-leer"}>
          <button type="button" className="mh-notificacion-enlace" onClick={() => void abrirTicket(n)} disabled={!n.accesible || procesando !== null}>
            <strong>{n.titulo}</strong>
            <span>Ticket {n.numero_ticket}</span>
            <time dateTime={n.creado_en}>{fechaNotificacion(n.creado_en)}</time>
            {!n.accesible && <span>Ya no tienes acceso a este ticket</span>}
          </button>
          {!n.leido_en && <button type="button" className="mh-notificacion-leer" aria-label={`Marcar como leída: ${n.titulo}, ticket ${n.numero_ticket}`}
            title="Marcar como leída" disabled={procesando !== null} onClick={() => void marcar(n.id)}><Check size={17} /></button>}
        </li>)}
      </ul>
    </section>}
  </div>;
}
