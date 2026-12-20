import { useCallback, useState } from "react";

function Miniatura({ archivo }: { archivo: File }) {
    const [fallo, setFallo] = useState(false);
    const cargarImagen = useCallback((imagen: HTMLImageElement | null) => {
        if (!imagen) return;
        const temporal = URL.createObjectURL(archivo);
        imagen.src = temporal;
        return () => URL.revokeObjectURL(temporal);
    }, [archivo]);

    if (fallo) return <small>Vista previa no disponible</small>;
    return <img ref={cargarImagen} alt="" onError={() => setFallo(true)} />;
}

type Props = {
    archivos: File[];
    bloqueado: boolean;
    onQuitar: (indice: number) => void;
    formatearTamano: (bytes: number) => string;
};

export default function ArchivosSeleccionados({ archivos, bloqueado, onQuitar, formatearTamano }: Props) {
    if (!archivos.length) return null;

    return <ul className="td-archivos-seleccionados" aria-label="Archivos seleccionados">
        {archivos.map((archivo, indice) => (
            <li key={`${archivo.name}-${archivo.size}-${archivo.lastModified}-${indice}`}>
                <div>
                    {/\.(png|jpe?g)$/i.test(archivo.name) && <Miniatura archivo={archivo} />}
                    <span>{archivo.name}</span>
                    <small>{formatearTamano(archivo.size)}</small>
                </div>
                <button type="button" className="td-boton" aria-label={`Quitar ${archivo.name}`}
                    disabled={bloqueado} onClick={() => onQuitar(indice)}>Quitar</button>
            </li>
        ))}
    </ul>;
}
