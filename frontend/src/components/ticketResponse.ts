/** El POST actual devuelve {ticket: {...}}; se admiten formas directas sin inventar un ID. */
export function extraerTicketCreado(datos: unknown): { id: number; numero: string | null } | null {
    if (!datos || typeof datos !== "object") return null;
    const respuesta = datos as Record<string, unknown>;
    const ticket = respuesta.ticket && typeof respuesta.ticket === "object" && !Array.isArray(respuesta.ticket)
        ? respuesta.ticket as Record<string, unknown> : respuesta;
    const id = ticket.id ?? respuesta.ticket_id;
    if (typeof id !== "number" || !Number.isSafeInteger(id) || id < 1) return null;
    return { id, numero: typeof ticket.numero === "string" ? ticket.numero : null };
}
