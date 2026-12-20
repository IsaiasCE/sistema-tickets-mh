
import os
import re
import secrets

from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status
)
from fastapi.responses import FileResponse
from PIL import Image
from starlette.concurrency import run_in_threadpool
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import (
    requerir_password_actualizado,
    validar_origen
)
from app.core.config import BASE_DIR, settings
from app.database.connection import get_db
from app.routers.mensajes import verificar_acceso_ticket


router = APIRouter(
    prefix="/api/tickets",
    tags=["Archivos adjuntos"]
)

MAX_BYTES = 10 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024
MAX_PIXELES = 24_000_000
MAX_LADO = 8192

CARPETA = (
    BASE_DIR / settings.attachment_storage_dir
).resolve()

EXTENSIONES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg"
}


def identificar_tipo(datos: bytes):
    """Identifica el formato por su cabecera."""
    if datos.startswith(b"%PDF-"):
        return "application/pdf"

    if datos.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"

    if datos.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"

    return None


def validar_imagen(ruta: Path, tipo: str):
    formato = "PNG" if tipo == "image/png" else "JPEG"
    try:
        with Image.open(ruta, formats=[formato]) as imagen:
            ancho, alto = imagen.size
            if max(ancho, alto) > MAX_LADO or ancho * alto > MAX_PIXELES:
                raise HTTPException(status_code=413, detail="La imagen supera 8192 píxeles por lado o 24 megapíxeles")
            if getattr(imagen, "is_animated", False):
                raise HTTPException(status_code=415, detail="Solo se permiten imágenes estáticas")
            imagen.verify()
        with Image.open(ruta, formats=[formato]) as imagen:
            imagen.load()
    except Image.DecompressionBombError as exc:
        raise HTTPException(status_code=413, detail="La imagen supera el tamaño permitido") from exc
    except (OSError, SyntaxError, ValueError) as exc:
        raise HTTPException(status_code=415, detail="La imagen no es válida o está dañada") from exc


def obtener_ruta_segura(clave: str) -> Path:
    """
    Acepta solamente nombres generados
    internamente por nuestro servidor.
    """
    if not re.fullmatch(
        r"[a-f0-9]{40}\.(pdf|png|jpg)", clave
    ):
        raise HTTPException(
            status_code=404,
            detail="Archivo no encontrado"
        )

    return CARPETA / clave


def puede_escribir(acceso: dict) -> bool:
    return (
        acceso["es_solicitante"]
        or acceso["es_tecnico_asignado"]
    )


def puede_ver_internos(acceso: dict) -> bool:
    return (
        acceso["es_admin"]
        or acceso["es_tecnico_asignado"]
    )


# ==========================================
# 1. SUBIR ARCHIVO
# ==========================================

@router.post(
    "/{ticket_id}/adjuntos",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
async def subir_adjunto(
    ticket_id: int,
    archivo: UploadFile = File(...),
    mensaje_id: int | None = Form(default=None),
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    acceso = verificar_acceso_ticket(
        db, ticket_id, usuario, bloquear=False
    )

    if not puede_escribir(acceso):
        raise HTTPException(
            status_code=403,
            detail="No puedes adjuntar archivos a este ticket"
        )

    if acceso["ticket"]["estado"] in (
        "CERRADO", "CANCELADO"
    ):
        raise HTTPException(
            status_code=409,
            detail="El ticket esta finalizado"
        )

    # Si el archivo pertenece a un mensaje,
    # verificar que sea del mismo ticket,
    # del mismo autor y con visibilidad permitida.
    if mensaje_id is not None:
        mensaje = db.execute(
            text("""
                SELECT autor_id, visibilidad
                FROM mensajes_ticket
                WHERE id = :mensaje
                  AND ticket_id = :ticket
            """),
            {
                "mensaje": mensaje_id,
                "ticket": ticket_id
            }
        ).mappings().first()

        if mensaje is None:
            raise HTTPException(
                status_code=404,
                detail="Mensaje no encontrado"
            )

        if mensaje["autor_id"] != usuario["id"]:
            raise HTTPException(
                status_code=403,
                detail="Solo puedes adjuntar a tus mensajes"
            )

        if (
            mensaje["visibilidad"] == "INTERNO"
            and not acceso["es_tecnico_asignado"]
        ):
            raise HTTPException(
                status_code=403,
                detail="No puedes adjuntar a notas internas"
            )

    # El nombre original es solo informativo.
    nombre = (
        (archivo.filename or "")
        .replace("\\", "/")
        .split("/")[-1]
        .strip()
    )

    nombre = "".join(
        c for c in nombre if ord(c) >= 32
    )

    if not nombre or len(nombre) > 255:
        raise HTTPException(
            status_code=422,
            detail="Nombre de archivo invalido"
        )

    extension = Path(nombre).suffix.lower()

    if extension not in EXTENSIONES:
        raise HTTPException(
            status_code=415,
            detail="Solo se permiten PDF, JPG y PNG"
        )

    temporal = None
    destino = None
    archivo_guardado = False

    try:
        # Leer solo el inicio para identificar
        # el formato real antes de almacenarlo.
        cabecera = await archivo.read(16)

        tipo = identificar_tipo(cabecera)

        if tipo != EXTENSIONES[extension]:
            raise HTTPException(
                status_code=415,
                detail="El contenido no coincide con el formato"
            )

        CARPETA.mkdir(parents=True, exist_ok=True)

        extension_final = (
            ".jpg" if tipo == "image/jpeg"
            else extension
        )

        clave = (
            secrets.token_hex(20) + extension_final
        )

        destino = CARPETA / clave
        temporal = CARPETA / (
            "." + secrets.token_hex(20) + ".part"
        )

        tamano = len(cabecera)

        # Escribir progresivamente para no cargar
        # el archivo completo en memoria.
        with open(temporal, "xb") as salida:
            salida.write(cabecera)

            while True:
                bloque = await archivo.read(CHUNK_SIZE)

                if not bloque:
                    break

                tamano += len(bloque)

                if tamano > MAX_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="El archivo supera los 10 MB"
                    )

                salida.write(bloque)

        if tamano == 0:
            raise HTTPException(
                status_code=422,
                detail="Archivo vacio"
            )

        if tipo.startswith("image/"):
            await run_in_threadpool(validar_imagen, temporal, tipo)

        # Volver a comprobar permisos justo antes
        # de guardar el archivo definitivamente.
        acceso = verificar_acceso_ticket(
            db, ticket_id, usuario, bloquear=True
        )

        if not puede_escribir(acceso):
            raise HTTPException(
                status_code=403,
                detail="Ya no tienes permiso sobre este ticket"
            )

        if acceso["ticket"]["estado"] in ("CERRADO", "CANCELADO"):
            raise HTTPException(
                status_code=409,
                detail="El ticket fue finalizado durante la subida"
        )


        # El archivo se mueve a su nombre definitivo.
        os.replace(temporal, destino)
        archivo_guardado = True

        resultado = db.execute(
            text("""
                INSERT INTO adjuntos (
                    ticket_id,
                    mensaje_id,
                    subido_por_id,
                    nombre_original,
                    clave_almacenamiento,
                    tipo_mime,
                    tamano_bytes
                )
                VALUES (
                    :ticket,
                    :mensaje,
                    :autor,
                    :nombre,
                    :clave,
                    :tipo,
                    :tamano
                )
                RETURNING id
            """),
            {
                "ticket": ticket_id,
                "mensaje": mensaje_id,
                "autor": usuario["id"],
                "nombre": nombre,
                "clave": clave,
                "tipo": tipo,
                "tamano": tamano
            }
        )

        adjunto_id = resultado.scalar_one()

        db.execute(
            text("""
                INSERT INTO historial_ticket (
                    ticket_id,
                    actor_id,
                    accion,
                    detalle
                )
                VALUES (
                    :ticket, :autor,
                    'ARCHIVO_ADJUNTO', :detalle
                )
            """),
            {
                "ticket": ticket_id,
                "autor": usuario["id"],
                "detalle": f"Archivo registrado con ID {adjunto_id}"
            }
        )

        db.commit()

        return {
            "mensaje": "Archivo adjuntado correctamente",
            "adjunto_id": adjunto_id,
            "nombre": nombre,
            "tamano_bytes": tamano,
            "mensaje_id": mensaje_id
        }

    except Exception:
        db.rollback()

        if temporal and temporal.exists():
            temporal.unlink()

        if archivo_guardado and destino and destino.exists():
            destino.unlink()

        raise

    finally:
        await archivo.close()


# ==========================================
# 2. LISTAR ARCHIVOS
# ==========================================

@router.get("/{ticket_id}/adjuntos")
def listar_adjuntos(
    ticket_id: int,
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    acceso = verificar_acceso_ticket(
        db, ticket_id, usuario
    )

    internos = puede_ver_internos(acceso)

    filas = db.execute(
        text("""
            SELECT
                a.id,
                a.mensaje_id,
                a.nombre_original,
                a.tipo_mime,
                a.tamano_bytes,
                a.creado_en,
                u.nombre_completo AS subido_por,
                COALESCE(
                    m.visibilidad, 'PUBLICO'
                ) AS visibilidad
            FROM adjuntos a
            LEFT JOIN mensajes_ticket m
                ON m.id = a.mensaje_id
            JOIN usuarios u
                ON u.id = a.subido_por_id
            WHERE a.ticket_id = :ticket
              AND (
                  m.visibilidad IS NULL
                  OR m.visibilidad = 'PUBLICO'
                  OR :internos = TRUE
              )
            ORDER BY a.id
        """),
        {
            "ticket": ticket_id,
            "internos": internos
        }
    ).mappings().all()

    return {
        "total": len(filas),
        "adjuntos": [dict(f) for f in filas]
    }


# ==========================================
# 3. DESCARGAR ARCHIVO
# ==========================================

@router.get(
    "/{ticket_id}/adjuntos/{adjunto_id}"
)
def descargar_adjunto(
    ticket_id: int,
    adjunto_id: int,
    visualizar: bool = False,
    usuario: dict = Depends(
        requerir_password_actualizado
    ),
    db: Session = Depends(get_db)
):
    acceso = verificar_acceso_ticket(
        db, ticket_id, usuario
    )

    archivo = db.execute(
        text("""
            SELECT
                a.nombre_original,
                a.clave_almacenamiento,
                a.tipo_mime,
                m.visibilidad
            FROM adjuntos a
            LEFT JOIN mensajes_ticket m
                ON m.id = a.mensaje_id
            WHERE a.id = :adjunto
              AND a.ticket_id = :ticket
        """),
        {
            "adjunto": adjunto_id,
            "ticket": ticket_id
        }
    ).mappings().first()

    if archivo is None:
        raise HTTPException(
            status_code=404,
            detail="Archivo no encontrado"
        )

    if (
        archivo["visibilidad"] == "INTERNO"
        and not puede_ver_internos(acceso)
    ):
        raise HTTPException(
            status_code=404,
            detail="Archivo no encontrado"
        )

    ruta = obtener_ruta_segura(
        archivo["clave_almacenamiento"]
    )

    if not ruta.is_file():
        raise HTTPException(
            status_code=404,
            detail="Archivo no disponible"
        )

    puede_previsualizar = visualizar and archivo["tipo_mime"] in {
        "application/pdf", "image/png", "image/jpeg"
    }
    return FileResponse(
        path=ruta,
        filename=archivo["nombre_original"],
        media_type=archivo["tipo_mime"] if puede_previsualizar else "application/octet-stream",
        content_disposition_type="inline" if puede_previsualizar else "attachment",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store"
        }
    )
