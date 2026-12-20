
import hashlib
from io import BytesIO
from uuid import uuid4

from PIL import Image
from sqlalchemy import text

from app.routers import adjuntos


ORIGEN = {
    "Origin": "http://127.0.0.1:8000"
}


def iniciar_sesion(cliente, usuario):
    """
    Utiliza una sesion real de prueba,
    registrada previamente en PostgreSQL.
    """
    cliente.cookies.clear()
    cliente.cookies.set(
        "mh_session",
        usuario["token"]
    )


# ==========================================
# PRUEBA 1: NOTAS INTERNAS
# ==========================================

def test_usuario_no_crea_nota_interna(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]

    iniciar_sesion(
        cliente,
        entorno_ticket["solicitante"]
    )

    respuesta = cliente.post(
        f"/api/tickets/{entorno_ticket['ticket_id']}/mensajes",
        headers=ORIGEN,
        json={
            "contenido": "Nota interna no autorizada",
            "visibilidad": "INTERNO"
        }
    )

    assert respuesta.status_code == 403


# ==========================================
# PRUEBA 2: ADJUNTOS DE TICKETS AJENOS
# ==========================================

def test_usuario_no_consulta_adjuntos_ajenos(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]

    iniciar_sesion(
        cliente,
        entorno_ticket["ajeno"]
    )

    respuesta = cliente.get(
        f"/api/tickets/{entorno_ticket['ticket_id']}/adjuntos"
    )

    assert respuesta.status_code == 404


# ==========================================
# PRUEBA 3: DESCARGA DE ADJUNTOS INTERNOS
# ==========================================

def test_adjunto_interno_protegido(
    entorno_ticket,
    monkeypatch,
    tmp_path
):
    """
    Usa una carpeta temporal de pytest,
    sin escribir en storage/private.

    Verifica que el tecnico pueda descargar
    un PDF interno y el solicitante no.
    """

    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]

    # Cambiar almacenamiento SOLO para
    # esta prueba automatizada.
    monkeypatch.setattr(
        adjuntos,
        "CARPETA",
        tmp_path
    )

    # Ingresar como tecnico.
    iniciar_sesion(
        cliente,
        entorno_ticket["tecnico"]
    )

    # Crear una nota interna real.
    respuesta_nota = cliente.post(
        f"/api/tickets/{ticket_id}/mensajes",
        headers=ORIGEN,
        json={
            "contenido": "Diagnostico interno de prueba",
            "visibilidad": "INTERNO"
        }
    )

    assert respuesta_nota.status_code == 201

    mensaje_id = respuesta_nota.json()["datos"]["id"]

    # PDF minimo para probar almacenamiento.
    contenido_pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj\n"
        b"<< /Type /Catalog >>\n"
        b"endobj\n"
        b"%%EOF\n"
    )

    # Adjuntar al mensaje interno.
    respuesta_adjunto = cliente.post(
        f"/api/tickets/{ticket_id}/adjuntos",
        headers=ORIGEN,
        data={
            "mensaje_id": str(mensaje_id)
        },
        files={
            "archivo": (
                "diagnostico_qa.pdf",
                contenido_pdf,
                "application/pdf"
            )
        }
    )

    assert respuesta_adjunto.status_code == 201

    adjunto_id = respuesta_adjunto.json()[
        "adjunto_id"
    ]

    ruta_descarga = (
        f"/api/tickets/{ticket_id}/adjuntos/{adjunto_id}"
    )

    # El tecnico si debe poder descargarlo.
    respuesta_tecnico = cliente.get(ruta_descarga)

    assert respuesta_tecnico.status_code == 200
    assert respuesta_tecnico.content == contenido_pdf
    vista_tecnico = cliente.get(ruta_descarga + "?visualizar=true")
    assert vista_tecnico.status_code == 200
    assert vista_tecnico.headers["content-type"].startswith("application/pdf")
    assert "inline" in vista_tecnico.headers["content-disposition"]

    # Cambiar a la cuenta del solicitante.
    iniciar_sesion(
        cliente,
        entorno_ticket["solicitante"]
    )

    # El archivo tampoco debe aparecer
    # en el listado de adjuntos.
    respuesta_lista = cliente.get(
        f"/api/tickets/{ticket_id}/adjuntos"
    )

    assert respuesta_lista.status_code == 200

    ids_visibles = {
        archivo["id"]
        for archivo in respuesta_lista.json()["adjuntos"]
    }

    assert adjunto_id not in ids_visibles

    # Ni puede descargarse conociendo su ID.
    respuesta_usuario = cliente.get(ruta_descarga)

    assert respuesta_usuario.status_code == 404
    assert cliente.get(ruta_descarga + "?visualizar=true").status_code == 404


def test_subida_publica_y_validaciones_de_archivo(entorno_ticket, monkeypatch, tmp_path):
    cliente = entorno_ticket["cliente"]
    ticket_id = entorno_ticket["ticket_id"]
    monkeypatch.setattr(adjuntos, "CARPETA", tmp_path)
    iniciar_sesion(cliente, entorno_ticket["solicitante"])

    ruta = f"/api/tickets/{ticket_id}/adjuntos"
    falsificada = cliente.post(
        ruta, headers=ORIGEN,
        files={"archivo": ("falsa.png", b"\x89PNG\r\n\x1a\ntexto", "image/png")},
    )
    assert falsificada.status_code == 415
    imagen = BytesIO()
    Image.new("RGB", (16, 16)).save(imagen, format="PNG")
    contenido = imagen.getvalue()
    subida = cliente.post(
        ruta, headers=ORIGEN,
        files={"archivo": ("captura.png", contenido, "image/png")},
    )
    assert subida.status_code == 201
    adjunto_id = subida.json()["adjunto_id"]
    listado = cliente.get(ruta).json()["adjuntos"]
    assert any(a["id"] == adjunto_id and a["visibilidad"] == "PUBLICO" for a in listado)
    assert cliente.get(f"{ruta}/{adjunto_id}").content == contenido
    vista = cliente.get(f"{ruta}/{adjunto_id}?visualizar=true")
    assert vista.headers["content-type"].startswith("image/png")
    assert "inline" in vista.headers["content-disposition"]

    tipo_invalido = cliente.post(
        ruta, headers=ORIGEN,
        files={"archivo": ("datos.txt", b"texto", "text/plain")},
    )
    assert tipo_invalido.status_code == 415

    demasiado_grande = cliente.post(
        ruta, headers=ORIGEN,
        files={"archivo": ("grande.png", b"\x89PNG\r\n\x1a\n" + b"x" * (adjuntos.MAX_BYTES + 1), "image/png")},
    )
    assert demasiado_grande.status_code == 413


def test_puesto_editado_se_refleja_en_mi_cuenta(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    conexion = entorno_ticket["conexion"]
    solicitante = entorno_ticket["solicitante"]
    area = f"Soporte {uuid4().hex}"
    area_id = conexion.scalar(text("INSERT INTO areas (nombre) VALUES (:nombre) RETURNING id"), {"nombre": area})
    puestos = {
        nombre: conexion.scalar(
            text("INSERT INTO puestos (nombre, area_id) VALUES (:nombre, :area) RETURNING id"),
            {"nombre": nombre, "area": area_id},
        )
        for nombre in ("Asistente", "Coordinador")
    }
    ruta = f"/api/usuarios/{solicitante['id']}"

    for nombre, puesto_id in puestos.items():
        iniciar_sesion(cliente, entorno_ticket["admin"])
        respuesta = cliente.patch(ruta, headers=ORIGEN, json={"puesto_id": puesto_id})
        assert respuesta.status_code == 200, respuesta.text
        assert respuesta.json()["campos_modificados"] == ["puesto_id"]
        assert cliente.get(ruta).json()["puesto_id"] == puesto_id

        iniciar_sesion(cliente, solicitante)
        perfil = cliente.get("/api/auth/me")
        assert perfil.status_code == 200
        assert perfil.headers["cache-control"] == "no-store"
        assert perfil.json()["puesto_id"] == puesto_id
        assert perfil.json()["puesto_nombre"] == nombre
        assert perfil.json()["area_nombre"] == area

    iniciar_sesion(cliente, entorno_ticket["admin"])
    assert cliente.patch(ruta, headers=ORIGEN, json={"puesto_id": None}).status_code == 200
    iniciar_sesion(cliente, solicitante)
    perfil = cliente.get("/api/auth/me").json()
    assert perfil["puesto_id"] is None and perfil["puesto_nombre"] is None and perfil["area_nombre"] is None


def test_admin_no_puede_editar_ci(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    usuario_id = entorno_ticket["solicitante"]["id"]
    iniciar_sesion(cliente, entorno_ticket["admin"])
    ruta = f"/api/usuarios/{usuario_id}"
    antes = cliente.get(ruta).json()
    respuesta = cliente.patch(ruta, headers=ORIGEN, json={"ci": "99999999"})
    assert respuesta.status_code == 422
    assert cliente.get(ruta).json() == antes


def test_perfil_directo_solo_para_admin(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    usuario_id = entorno_ticket["solicitante"]["id"]
    iniciar_sesion(cliente, entorno_ticket["solicitante"])
    assert cliente.get(f"/api/usuarios/{usuario_id}").status_code == 403
    iniciar_sesion(cliente, entorno_ticket["admin"])
    perfil = cliente.get(f"/api/usuarios/{usuario_id}")
    assert perfil.status_code == 200
    assert perfil.json()["nombre_completo"].startswith("QA USUARIO")
    assert "password_hash" not in perfil.json()


# ==========================================
# PRUEBA 4: SESIONES REVOCADAS
# ==========================================

def test_sesion_revocada_no_accede(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]
    conexion = entorno_ticket["conexion"]
    usuario = entorno_ticket["tecnico"]

    iniciar_sesion(cliente, usuario)

    # Antes de revocar, la sesion funciona.
    respuesta_inicial = cliente.get(
        "/api/auth/me"
    )

    assert respuesta_inicial.status_code == 200

    # Revocar la sesion dentro de la
    # transaccion temporal de pytest.
    token_hash = hashlib.sha256(
        usuario["token"].encode("utf-8")
    ).hexdigest()

    resultado = conexion.execute(
        text("""
            UPDATE sesiones_usuario
            SET revocado_en = NOW()
            WHERE token_hash = :token_hash
        """),
        {"token_hash": token_hash}
    )

    assert resultado.rowcount == 1

    # La cookie sigue existiendo,
    # pero su token ya esta revocado.
    respuesta_final = cliente.get(
        "/api/auth/me"
    )

    assert respuesta_final.status_code == 401


# ==========================================
# PRUEBA 5: TICKETS CERRADOS
# ==========================================

def test_ticket_cerrado_no_admite_cambios(
    entorno_ticket
):
    cliente = entorno_ticket["cliente"]
    conexion = entorno_ticket["conexion"]
    ticket_id = entorno_ticket["ticket_id"]

    # Cerrar temporalmente el ticket.
    conexion.execute(
        text("""
            UPDATE tickets
            SET estado = 'CERRADO'
            WHERE id = :ticket_id
        """),
        {"ticket_id": ticket_id}
    )

    iniciar_sesion(
        cliente,
        entorno_ticket["tecnico"]
    )

    # No debe aceptar nuevos mensajes.
    respuesta_mensaje = cliente.post(
        f"/api/tickets/{ticket_id}/mensajes",
        headers=ORIGEN,
        json={
            "contenido": "Intento posterior al cierre",
            "visibilidad": "PUBLICO"
        }
    )

    assert respuesta_mensaje.status_code == 409

    # Tampoco debe permitir regresar
    # directamente a EN_PROGRESO.
    respuesta_estado = cliente.patch(
        f"/api/tickets/{ticket_id}/estado",
        headers=ORIGEN,
        json={
            "estado": "EN_PROGRESO",
            "motivo": "Intento de reabrir ticket cerrado"
        }
    )

    assert respuesta_estado.status_code == 409
