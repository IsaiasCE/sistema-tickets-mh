import hashlib
import uuid
from email import policy
from email.parser import Parser

from sqlalchemy import text

from app.core import account_links
from app.core.security import generar_hash

ORIGEN = {"Origin": "http://127.0.0.1:8000"}
PASSWORD = "NuevaClaveDePrueba123!"


def autenticar(cliente, usuario):
    cliente.cookies.clear()
    cliente.cookies.set("mh_session", usuario["token"])


def capturar_correos(monkeypatch):
    enviados = []
    monkeypatch.setattr(account_links, "enviar_enlace", lambda correo, tipo, token: enviados.append((correo, tipo, token)))
    return enviados


def test_creacion_verificacion_y_login(entorno_ticket, monkeypatch):
    e = entorno_ticket
    enviados = capturar_correos(monkeypatch)
    autenticar(e["cliente"], e["admin"])
    correo = f"nuevo_{uuid.uuid4().hex[:12]}@gmail.com"
    creado = e["cliente"].post("/api/usuarios", headers=ORIGEN, json={
        "ci": uuid.uuid4().hex[:12], "nombre_completo": "Cuenta nueva",
        "correo_electronico": correo, "rol": "USUARIO",
    })
    assert creado.status_code == 201, creado.text
    assert "contrasena_temporal" not in creado.json()
    assert enviados[0][:2] == (correo, "VERIFICACION")
    token = enviados[0][2]
    assert token not in creado.text
    fila = e["conexion"].execute(text("SELECT token_hash FROM enlaces_acceso WHERE usuario_id = :id"), {"id": creado.json()["id"]}).scalar_one()
    assert fila == hashlib.sha256(token.encode()).hexdigest()
    e["conexion"].execute(text("UPDATE usuarios SET password_hash = :hash WHERE id = :id"),
                          {"hash": generar_hash(PASSWORD), "id": creado.json()["id"]})
    e["cliente"].cookies.clear()
    login_prematuro = e["cliente"].post("/api/auth/login", headers=ORIGEN,
        json={"correo_electronico": correo, "contrasena": PASSWORD})
    assert login_prematuro.status_code == 401
    autenticar(e["cliente"], e["solicitante"])
    sin_permiso = e["cliente"].post(f"/api/usuarios/{creado.json()['id']}/reset-password", headers=ORIGEN, json={})
    assert sin_permiso.status_code == 403
    confirmado = e["cliente"].post("/api/auth/complete-access-link", headers=ORIGEN, json={"token": token, "tipo": "VERIFICACION", "nueva": PASSWORD})
    assert confirmado.status_code == 200, confirmado.text
    repetido = e["cliente"].post("/api/auth/complete-access-link", headers=ORIGEN, json={"token": token, "tipo": "VERIFICACION", "nueva": PASSWORD})
    assert repetido.status_code == 400
    e["cliente"].cookies.clear()
    login = e["cliente"].post("/api/auth/login", headers=ORIGEN, json={"correo_electronico": correo, "contrasena": PASSWORD})
    assert login.status_code == 200, login.text


def test_reset_revoca_sesiones_y_audita(entorno_ticket, monkeypatch):
    e = entorno_ticket
    enviados = capturar_correos(monkeypatch)
    autenticar(e["cliente"], e["admin"])
    target = e["tecnico"]["id"]
    resultado = e["cliente"].post(f"/api/usuarios/{target}/reset-password", headers=ORIGEN, json={})
    assert resultado.status_code == 200, resultado.text
    assert "contrasena_temporal" not in resultado.json()
    assert enviados[0][1] == "RESET"
    assert e["conexion"].execute(text("SELECT debe_cambiar_password FROM usuarios WHERE id = :id"), {"id": target}).scalar_one() is False
    autenticar(e["cliente"], e["tecnico"])
    assert e["cliente"].get("/api/auth/me").status_code == 200
    confirmado = e["cliente"].post("/api/auth/complete-access-link", headers=ORIGEN, json={"token": enviados[0][2], "tipo": "RESET", "nueva": PASSWORD})
    assert confirmado.status_code == 200, confirmado.text
    assert e["cliente"].get("/api/auth/me").status_code == 401
    acciones = e["conexion"].execute(text("SELECT accion FROM auditoria_usuarios WHERE usuario_id = :id ORDER BY id"), {"id": target}).scalars().all()
    assert "RESET_PASSWORD" in acciones and "PASSWORD_ACTUALIZADA" in acciones


def test_enlace_invalido_vencido_inactivo_y_fallo_entrega(entorno_ticket, monkeypatch):
    e = entorno_ticket
    cliente = e["cliente"]
    enviados = capturar_correos(monkeypatch)
    autenticar(cliente, e["admin"])
    target = e["ajeno"]["id"]
    assert cliente.post(f"/api/usuarios/{target}/reset-password", headers=ORIGEN, json={}).status_code == 200
    token = enviados[0][2]
    endpoint = "/api/auth/complete-access-link"
    assert cliente.post(endpoint, headers=ORIGEN, json={"token": "x" * 43, "tipo": "RESET", "nueva": PASSWORD}).status_code == 400
    e["conexion"].execute(text("UPDATE enlaces_acceso SET expira_en = NOW() - INTERVAL '1 second' WHERE token_hash = :hash"), {"hash": hashlib.sha256(token.encode()).hexdigest()})
    assert cliente.post(endpoint, headers=ORIGEN, json={"token": token, "tipo": "RESET", "nueva": PASSWORD}).status_code == 400
    assert cliente.patch(f"/api/usuarios/{e['solicitante']['id']}/estado", headers=ORIGEN, json={"activo": False}).status_code == 200
    assert cliente.post(f"/api/usuarios/{e['solicitante']['id']}/reset-password", headers=ORIGEN, json={}).status_code == 409
    monkeypatch.setattr(account_links, "enviar_enlace", lambda *_: (_ for _ in ()).throw(RuntimeError("smtp caido")))
    respuesta = cliente.post(f"/api/usuarios/{e['tecnico']['id']}/reset-password", headers=ORIGEN, json={})
    assert respuesta.status_code == 503
    assert "smtp caido" not in respuesta.text


def test_no_permite_reset_sin_correo_verificado(entorno_ticket, monkeypatch):
    e = entorno_ticket
    enviados = capturar_correos(monkeypatch)
    autenticar(e["cliente"], e["admin"])
    target = e["tecnico"]["id"]
    assert e["cliente"].post(f"/api/usuarios/{target}/reset-password", headers=ORIGEN, json={}).status_code == 200
    e["conexion"].execute(text("UPDATE usuarios SET correo_verificado_en = NULL WHERE id = :id"), {"id": target})
    respuesta = e["cliente"].post("/api/auth/complete-access-link", headers=ORIGEN,
        json={"token": enviados[0][2], "tipo": "RESET", "nueva": PASSWORD})
    assert respuesta.status_code == 400


def test_enlace_no_activa_usuario_inactivo(entorno_ticket, monkeypatch):
    e = entorno_ticket
    enviados = capturar_correos(monkeypatch)
    autenticar(e["cliente"], e["admin"])
    target = e["tecnico"]["id"]
    assert e["cliente"].post(f"/api/usuarios/{target}/reset-password", headers=ORIGEN, json={}).status_code == 200
    e["conexion"].execute(text("UPDATE usuarios SET activo = FALSE WHERE id = :id"), {"id": target})
    respuesta = e["cliente"].post("/api/auth/complete-access-link", headers=ORIGEN,
        json={"token": enviados[0][2], "tipo": "RESET", "nueva": PASSWORD})
    assert respuesta.status_code == 400


def test_validacion_no_devuelve_secretos(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    secreto = "ClaveQueNoDebeAparecer123!"
    respuesta = cliente.post("/api/auth/complete-access-link", headers=ORIGEN,
        json={"tipo": "RESET", "nueva": secreto})
    assert respuesta.status_code == 422
    assert secreto not in respuesta.text
    token = "token-super-secreto-no-valido-123456789"
    respuesta = cliente.post("/api/auth/complete-access-link", headers=ORIGEN,
        json={"tipo": "RESET", "token": token, "nueva": "corta"})
    assert respuesta.status_code == 422
    assert token not in respuesta.text and "corta" not in respuesta.text


def test_buzon_local_no_usa_smtp(tmp_path, monkeypatch):
    monkeypatch.setattr(account_links.settings, "email_mode", "file")
    monkeypatch.setattr(account_links.settings, "email_outbox_dir", str(tmp_path))
    token = "token-local-de-prueba-123456789012345678901234"
    account_links.enviar_enlace("prueba@gmail.com", "VERIFICACION", token)
    mensajes = list(tmp_path.glob("*.eml"))
    assert len(mensajes) == 1
    contenido = mensajes[0].read_text(encoding="utf-8")
    mensaje = Parser(policy=policy.default).parsestr(contenido)
    assert token in mensaje.get_content()
    assert any("#/acceso?tipo=verificacion&token=" + token in linea for linea in contenido.splitlines())
    assert mensaje["To"] == "prueba@gmail.com"


def test_recuperacion_publica_no_enumera(entorno_ticket, monkeypatch):
    e = entorno_ticket
    enviados = capturar_correos(monkeypatch)
    e["cliente"].cookies.clear()
    conocido = e["conexion"].execute(text("SELECT correo_electronico FROM usuarios WHERE id = :id"), {"id": e["tecnico"]["id"]}).scalar_one()
    respuestas = []
    for correo in (conocido, f"inexistente_{uuid.uuid4().hex}@gmail.com"):
        respuestas.append(e["cliente"].post("/api/auth/request-access-link", headers=ORIGEN, json={"correo_electronico": correo}))
    assert respuestas[0].status_code == respuestas[1].status_code == 200
    assert respuestas[0].json() == respuestas[1].json()
    assert len(enviados) == 1


def test_cambio_correo_exige_verificacion(entorno_ticket, monkeypatch):
    e = entorno_ticket
    enviados = capturar_correos(monkeypatch)
    autenticar(e["cliente"], e["admin"])
    correo = f"cambio_{uuid.uuid4().hex[:12]}@gmail.com"
    target = e["tecnico"]["id"]
    respuesta = e["cliente"].patch(f"/api/usuarios/{target}", headers=ORIGEN,
        json={"correo_electronico": correo})
    assert respuesta.status_code == 200, respuesta.text
    assert enviados[0][:2] == (correo, "VERIFICACION")
    autenticar(e["cliente"], e["tecnico"])
    assert e["cliente"].get("/api/auth/me").status_code == 401
    confirmado = e["cliente"].post("/api/auth/complete-access-link", headers=ORIGEN,
        json={"token": enviados[0][2], "tipo": "VERIFICACION", "nueva": PASSWORD})
    assert confirmado.status_code == 200, confirmado.text
    e["cliente"].cookies.clear()
    assert e["cliente"].post("/api/auth/login", headers=ORIGEN,
        json={"correo_electronico": correo, "contrasena": PASSWORD}).status_code == 200
