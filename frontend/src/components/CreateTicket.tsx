import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, TicketPlus } from "lucide-react";

import "./CreateTicket.css";

type Categoria = { id: number; nombre: string; descripcion: string | null };
type Props = { onCreado: (ticketId: number | null, numero: string | null) => void };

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

export default function CreateTicket({ onCreado }: Props) {
    const [titulo, setTitulo] = useState("");
    const [descripcion, setDescripcion] = useState("");
    const [categoriaId, setCategoriaId] = useState("");
    const [impacto, setImpacto] = useState("");
    const [categorias, setCategorias] = useState<Categoria[]>([]);
    const [cargando, setCargando] = useState(true);
    const [enviando, setEnviando] = useState(false);
    const [error, setError] = useState("");
    const [errorCategorias, setErrorCategorias] = useState("");
    const [recarga, setRecarga] = useState(0);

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

    async function crearTicket(evento: FormEvent<HTMLFormElement>) {
        evento.preventDefault();
        if (enviando) return;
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

        setEnviando(true);
        try {
            const respuesta = await fetch("/api/tickets", {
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
            if (!respuesta.ok) throw new Error(await mensajeError(respuesta));
            const datos: unknown = await respuesta.json();
            const ticket = datos && typeof datos === "object" && "ticket" in datos ? datos.ticket : null;
            const ticketId = ticket && typeof ticket === "object" && "id" in ticket &&
                typeof ticket.id === "number" && Number.isInteger(ticket.id) && ticket.id > 0 ? ticket.id : null;
            const numero = ticket && typeof ticket === "object" && "numero" in ticket &&
                typeof ticket.numero === "string" ? ticket.numero : null;
            onCreado(ticketId, numero);
        } catch (err) {
            setError(err instanceof Error ? err.message : "No se pudo crear el ticket.");
        } finally {
            setEnviando(false);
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
                <button className="ct-enviar" type="submit" disabled={cargando || !!errorCategorias || categorias.length === 0 || enviando}>
                    {enviando ? <RefreshCw size={18} className="ct-girando" /> : <CheckCircle2 size={18} />}
                    {enviando ? "Creando ticket..." : "Crear ticket"}
                </button>
            </form>
        </section>
    );
}
