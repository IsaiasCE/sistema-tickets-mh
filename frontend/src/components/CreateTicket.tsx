import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, TicketPlus } from "lucide-react";

import "./CreateTicket.css";
import { extraerTicketCreado } from "./ticketResponse";

type Categoria = { id: number; nombre: string; descripcion: string | null };

function normalizarCategoria(nombre: string) {
    return nombre.trim().replace(/\s+/g, " ").toLowerCase()
        .normalize("NFC").replace(/[áéíóúü]/g, (letra) => "aeiouu"["áéíóúü".indexOf(letra)]);
}
type Props = {
    onCreado: (ticketId: number, numero: string | null) => void;
    onVerTickets: () => void;
    usuarioId: number;
};

function recuperarBorrador(clave: string): Record<string, string> {
    try {
        const datos = JSON.parse(sessionStorage.getItem(clave) ?? "{}");
        return datos && typeof datos === "object" ? datos : {};
    } catch { return {}; }
}

async function mensajeError(respuesta: Response): Promise<string> {
    const datos: unknown = await respuesta.json().catch(() => null);
    if (datos && typeof datos === "object" && "detail" in datos) {
        const detalle = datos.detail;
        if (typeof detalle === "string") return detalle;
        if (Array.isArray(detalle)) {
            const mensajes = detalle
                .map((item: unknown) => item && typeof item === "object" && "msg" in item ? String(item.msg) : "")
                .filter(Boolean);
            if (mensajes.length) return mensajes.join(". ");
        }
    }
    return `No se pudo completar la solicitud (HTTP ${respuesta.status}).`;
}

export default function CreateTicket({ onCreado, onVerTickets, usuarioId }: Props) {
    const claveBorrador = `mh-ticket-draft-${usuarioId}`;
    const [borrador] = useState(() => recuperarBorrador(claveBorrador));
    const [titulo, setTitulo] = useState(borrador.titulo ?? "");
    const [descripcion, setDescripcion] = useState(borrador.descripcion ?? "");
    const [categoriaId, setCategoriaId] = useState(borrador.categoriaId ?? "");
    const [impacto, setImpacto] = useState(borrador.impacto ?? "");
    const [categorias, setCategorias] = useState<Categoria[]>([]);
    const [mostrarNuevaCategoria, setMostrarNuevaCategoria] = useState(false);
    const [nuevaCategoria, setNuevaCategoria] = useState("");
    const [guardandoCategoria, setGuardandoCategoria] = useState(false);
    const [cargando, setCargando] = useState(true);
    const [enviando, setEnviando] = useState(false);
    const [error, setError] = useState("");
    const [errorCategorias, setErrorCategorias] = useState("");
    const [recarga, setRecarga] = useState(0);
    const [creado, setCreado] = useState<{ id: number; numero: string | null } | null>(null);
    const [resultadoIncierto, setResultadoIncierto] = useState(false);
    const [avisoCreacion, setAvisoCreacion] = useState("");
    const [sesionCaducada, setSesionCaducada] = useState(false);
    const envioEnCurso = useRef(false);
    const nombreBuscado = normalizarCategoria(nuevaCategoria);
    const categoriaEquivalente = categorias.find((categoria) => normalizarCategoria(categoria.nombre) === nombreBuscado);
    const sugerencias = nombreBuscado.length >= 2 ? categorias.filter((categoria) =>
        normalizarCategoria(categoria.nombre).includes(nombreBuscado)
    ).slice(0, 5) : [];

    function seleccionarCategoria(categoria: Categoria) {
        setCategoriaId(String(categoria.id));
        setNuevaCategoria("");
        setMostrarNuevaCategoria(false);
        setError("");
    }

    useEffect(() => {
        if (creado) return;
        try { sessionStorage.setItem(claveBorrador, JSON.stringify({ titulo, descripcion, categoriaId, impacto })); }
        catch { /* El formulario sigue disponible aunque el almacenamiento esté deshabilitado. */ }
    }, [claveBorrador, titulo, descripcion, categoriaId, impacto, creado]);

    useEffect(() => {
        const controller = new AbortController();
        async function cargarCategorias() {
            setCargando(true);
            setErrorCategorias("");
            try {
                const respuesta = await fetch("/api/categorias", {
                    credentials: "same-origin",
                    signal: controller.signal,
                });
                if (!respuesta.ok) throw new Error(await mensajeError(respuesta));
                const datos: unknown = await respuesta.json();
                if (!datos || typeof datos !== "object" || !("categorias" in datos) || !Array.isArray(datos.categorias)) {
                    throw new Error("La respuesta de categorías no tiene el formato esperado.");
                }
                const lista = datos.categorias.filter((item: unknown): item is Categoria =>
                    !!item && typeof item === "object" && "id" in item &&
                    typeof item.id === "number" && "nombre" in item && typeof item.nombre === "string"
                );
                if (!controller.signal.aborted) setCategorias(lista);
            } catch (err) {
                if (!controller.signal.aborted) {
                    setErrorCategorias(err instanceof Error ? err.message : "No se pudieron cargar las categorías.");
                }
            } finally {
                if (!controller.signal.aborted) setCargando(false);
            }
        }
        void cargarCategorias();
        return () => controller.abort();
    }, [recarga]);

    async function crearCategoria() {
        const nombre = nuevaCategoria.trim();
        if (!nombre || guardandoCategoria || enviando) return;
        if (categoriaEquivalente) {
            seleccionarCategoria(categoriaEquivalente);
            return;
        }
        setGuardandoCategoria(true);
        setError("");
        try {
            const respuesta = await fetch("/api/categorias/desde-ticket", {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ nombre }),
            });
            if (!respuesta.ok) throw new Error(await mensajeError(respuesta));
            const { categoria } = await respuesta.json() as { categoria: Categoria };
            setCategorias((lista) => [...lista.filter((item) => item.id !== categoria.id), categoria]
                .sort((a, b) => a.nombre.localeCompare(b.nombre)));
            seleccionarCategoria(categoria);
        } catch (err) {
            setError(err instanceof Error ? err.message : "No se pudo crear la categoría.");
        } finally {
            setGuardandoCategoria(false);
        }
    }

    async function crearTicket(evento: FormEvent<HTMLFormElement>) {
        evento.preventDefault();
        if (envioEnCurso.current || enviando || guardandoCategoria || creado || resultadoIncierto || avisoCreacion || sesionCaducada) return;
        setError("");

        const tituloLimpio = titulo.trim();
        const descripcionLimpia = descripcion.trim();
        const id = Number(categoriaId);
        if (tituloLimpio.length < 5 || tituloLimpio.length > 200) {
            setError("El título debe tener entre 5 y 200 caracteres.");
            return;
        }
        if (descripcionLimpia.length < 10 || descripcionLimpia.length > 10000) {
            setError("La descripción debe tener entre 10 y 10000 caracteres.");
            return;
        }
        if (!Number.isInteger(id) || id <= 0 || !categorias.some((categoria) => categoria.id === id)) {
            setError("Seleccioná una categoría disponible.");
            return;
        }
        if (!["BAJO", "MEDIO", "ALTO", "CRITICO"].includes(impacto)) {
            setError("Seleccioná el impacto de la solicitud.");
            return;
        }

        envioEnCurso.current = true;
        setEnviando(true);
        let respuesta: Response;
        try {
            respuesta = await fetch("/api/tickets", {
                method: "POST",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    titulo: tituloLimpio,
                    descripcion: descripcionLimpia,
                    categoria_id: id,
                    impacto,
                }),
            });
        } catch {
            setResultadoIncierto(true);
            setError("No pudimos confirmar si el ticket se creó porque se perdió la conexión. Revisá Mis tickets antes de volver a enviarlo.");
            setEnviando(false);
            envioEnCurso.current = false;
            return;
        }
        try {
            if (!respuesta.ok) {
                if (respuesta.status >= 500) {
                    setResultadoIncierto(true);
                    setError("El servidor no confirmó el resultado. Revisá Mis tickets antes de volver a enviarlo.");
                } else if (respuesta.status === 401) {
                    setSesionCaducada(true);
                    setError("Tu sesión caducó. Volvé a iniciar sesión para continuar.");
                } else {
                    setError(await mensajeError(respuesta));
                }
                return;
            }
            const datos: unknown = await respuesta.json().catch(() => null);
            const ticket = extraerTicketCreado(datos);
            if (!ticket) {
                setAvisoCreacion("El servidor confirmó la creación, pero no devolvió un ID válido. Revisá Mis tickets; evitá enviarlo de nuevo.");
                return;
            }
            setCreado(ticket);
            try { sessionStorage.removeItem(claveBorrador); } catch { /* sin almacenamiento */ }
            onCreado(ticket.id, ticket.numero);
        } catch {
            setAvisoCreacion("El ticket se creó, pero no pudimos abrirlo automáticamente. Podés abrirlo con el enlace o volver a Mis tickets.");
        } finally {
            setEnviando(false);
            envioEnCurso.current = false;
        }
    }

    return (
        <section className="ct-contenedor">
            <div className="ct-encabezado">
                <div className="ct-icono"><TicketPlus size={24} /></div>
                <div>
                    <h2>Crear ticket</h2>
                    <p>Contanos qué necesitás para que el equipo de soporte pueda ayudarte.</p>
                </div>
            </div>

            {errorCategorias && (
                <div className="ct-aviso ct-error" role="alert">
                    <AlertCircle size={18} /> {errorCategorias}
                    <button type="button" onClick={() => setRecarga((valor) => valor + 1)}>Reintentar</button>
                </div>
            )}
            {error && <div className="ct-aviso ct-error" role="alert"><AlertCircle size={18} /> {error}</div>}
            {sesionCaducada && <button className="ct-recuperar" type="button" onClick={() => window.location.reload()}>Volver a iniciar sesión</button>}
            {(creado || avisoCreacion || resultadoIncierto) && (
                <div className="ct-aviso ct-exito" role="status">
                    <CheckCircle2 size={18} /> {avisoCreacion || (creado ? `Ticket ${creado.numero ?? `#${creado.id}`} creado correctamente.` : "Comprobá el listado antes de intentar otra vez.")}
                    {creado && <a href={`?ticket=${creado.id}`}>Abrir ticket #{creado.id}</a>}
                    <button type="button" onClick={onVerTickets}>Ver Mis tickets</button>
                </div>
            )}

            <form className="ct-formulario" onSubmit={(evento) => void crearTicket(evento)}>
                <label htmlFor="ct-titulo">Título</label>
                <input id="ct-titulo" value={titulo} onChange={(evento) => setTitulo(evento.target.value)}
                    minLength={5} maxLength={200} required disabled={enviando} placeholder="Resumen breve del problema" />

                <label htmlFor="ct-descripcion">Descripción</label>
                <textarea id="ct-descripcion" value={descripcion} onChange={(evento) => setDescripcion(evento.target.value)}
                    minLength={10} maxLength={10000} required disabled={enviando} rows={6}
                    placeholder="Describí el problema y cuándo comenzó" />

                <div className="ct-fila">
                    <div>
                        <label htmlFor="ct-categoria">Categoría</label>
                        <select id="ct-categoria" value={categoriaId} onChange={(evento) => setCategoriaId(evento.target.value)}
                            required disabled={cargando || !!errorCategorias || enviando || categorias.length === 0}>
                            <option value="">{cargando ? "Cargando categorías..." : "Seleccioná una categoría"}</option>
                            {categorias.map((categoria) => <option key={categoria.id} value={categoria.id}>{categoria.nombre}</option>)}
                        </select>
                        <button type="button" className="ct-recuperar" aria-expanded={mostrarNuevaCategoria}
                            aria-controls="ct-nueva-categoria" disabled={cargando || !!errorCategorias || enviando || guardandoCategoria || !!creado}
                            onClick={() => setMostrarNuevaCategoria((visible) => !visible)}>
                            {mostrarNuevaCategoria ? "Cancelar nueva categoría" : "Crear otra categoría"}
                        </button>
                        {mostrarNuevaCategoria && <div id="ct-nueva-categoria" className="ct-nueva-categoria">
                            <label htmlFor="ct-nombre-categoria">Nombre de la nueva categoría</label>
                            <input id="ct-nombre-categoria" value={nuevaCategoria} maxLength={120}
                                disabled={guardandoCategoria || enviando || !!creado}
                                onChange={(evento) => setNuevaCategoria(evento.target.value)}
                                onKeyDown={(evento) => {
                                    if (evento.key === "Enter") {
                                        evento.preventDefault();
                                        void crearCategoria();
                                    }
                                }} />
                            {sugerencias.length > 0 && <div className="ct-sugerencias">
                                <small>Categorías existentes</small>
                                {sugerencias.map((categoria) => <button type="button" className="ct-recuperar"
                                    key={categoria.id} disabled={guardandoCategoria || enviando || !!creado}
                                    onClick={() => seleccionarCategoria(categoria)}>Usar {categoria.nombre}</button>)}
                            </div>}
                            <button type="button" className="ct-recuperar" disabled={!nombreBuscado || guardandoCategoria || enviando || !!creado}
                                onClick={() => void crearCategoria()}>{guardandoCategoria ? "Guardando…" : categoriaEquivalente ? "Usar categoría existente" : "Guardar y seleccionar"}</button>
                        </div>}
                    </div>
                    <div>
                        <label htmlFor="ct-impacto">Impacto</label>
                        <select id="ct-impacto" value={impacto} onChange={(evento) => setImpacto(evento.target.value)} required disabled={enviando}>
                            <option value="">Seleccioná el impacto</option>
                            <option value="BAJO">Bajo</option>
                            <option value="MEDIO">Medio</option>
                            <option value="ALTO">Alto</option>
                            <option value="CRITICO">Crítico</option>
                        </select>
                    </div>
                </div>
                {!cargando && !errorCategorias && categorias.length === 0 &&
                    <p className="ct-sin-categorias" role="status">No hay categorías disponibles para crear un ticket.</p>}
                <button className="ct-enviar" type="submit" disabled={cargando || !!errorCategorias || categorias.length === 0 || enviando || guardandoCategoria || !!creado || resultadoIncierto || !!avisoCreacion || sesionCaducada}>
                    {enviando ? <RefreshCw size={18} className="ct-girando" /> : <CheckCircle2 size={18} />}
                    {enviando ? "Creando ticket..." : "Crear ticket"}
                </button>
            </form>
        </section>
    );
}
