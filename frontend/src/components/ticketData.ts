/** Validate API rows before they reach JSX or date sorting. */
export type Mensaje = {
    id: number;
    autor?: string;
    autor_id?: number;
    contenido: string;
    visibilidad: "PUBLICO" | "INTERNO";
    creado_en?: string | null;
};

export type Solucion = {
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

export type Adjunto = {
    id: number;
    mensaje_id?: number | null;
    nombre_original: string;
    tipo_mime?: string;
    tamano_bytes?: number;
    visibilidad?: string;
    creado_en?: string | null;
};

function objeto(valor: unknown): Record<string, unknown> {
    return valor && typeof valor === "object" && !Array.isArray(valor)
        ? valor as Record<string, unknown> : {};
}

const idValido = (valor: unknown): valor is number =>
    typeof valor === "number" && Number.isSafeInteger(valor) && valor > 0;
const textoOpcional = (valor: unknown) => valor == null || typeof valor === "string";
const idOpcional = (valor: unknown) => valor == null || idValido(valor);

export function esMensaje(valor: unknown): valor is Mensaje {
    const dato = objeto(valor);
    return idValido(dato.id) && typeof dato.contenido === "string" &&
        (dato.visibilidad === "PUBLICO" || dato.visibilidad === "INTERNO") &&
        textoOpcional(dato.autor) && idOpcional(dato.autor_id) && textoOpcional(dato.creado_en);
}

export function esSolucion(valor: unknown): valor is Solucion {
    const dato = objeto(valor);
    return idValido(dato.id) && typeof dato.descripcion === "string" &&
        (dato.estado === "PENDIENTE" || dato.estado === "ACEPTADA" || dato.estado === "RECHAZADA") &&
        idValido(dato.propuesto_por_id) && textoOpcional(dato.tecnico) &&
        idOpcional(dato.respondido_por_id) && textoOpcional(dato.propuesto_en) &&
        textoOpcional(dato.comentario_respuesta) && textoOpcional(dato.respondido_en);
}

export function esAdjunto(valor: unknown): valor is Adjunto {
    const dato = objeto(valor);
    return idValido(dato.id) && typeof dato.nombre_original === "string" &&
        idOpcional(dato.mensaje_id) && textoOpcional(dato.tipo_mime) &&
        (dato.tamano_bytes == null || typeof dato.tamano_bytes === "number" && Number.isFinite(dato.tamano_bytes) && dato.tamano_bytes >= 0) &&
        textoOpcional(dato.visibilidad) && textoOpcional(dato.creado_en);
}

export function extraerLista<T>(datos: unknown, nombre: string, esValido: (item: unknown) => item is T): T[] {
    const lista = Array.isArray(datos) ? datos : objeto(datos)[nombre];
    if (!Array.isArray(lista) || !lista.every(esValido)) {
        throw new Error(`La respuesta de ${nombre} no tiene el formato esperado.`);
    }
    return lista;
}
