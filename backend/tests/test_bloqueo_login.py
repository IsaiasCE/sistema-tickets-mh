"""El servidor aplica el bloqueo aunque se ignore el estado del botón."""
from sqlalchemy import text

ORIGEN = {"Origin": "http://127.0.0.1:8000"}


def test_bloqueo_por_cinco_errores_y_recuperacion(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    conexion = entorno_ticket["conexion"]
    correo = conexion.scalar(text("SELECT correo_electronico FROM usuarios WHERE id=:id"),
                            {"id": entorno_ticket["solicitante"]["id"]})
    cliente.cookies.clear()
    for _ in range(4):
        respuesta = cliente.post("/api/auth/login", headers=ORIGEN,
                                json={"correo_electronico": correo, "contrasena": "Incorrecta123!"})
        assert respuesta.status_code == 401
    bloqueada = cliente.post("/api/auth/login", headers=ORIGEN,
                             json={"correo_electronico": correo, "contrasena": "Incorrecta123!"})
    assert bloqueada.status_code == 429
    assert int(bloqueada.headers["Retry-After"]) == 3600
    correcta = {"correo_electronico": correo, "contrasena": "SoloParaPruebas123!"}
    assert cliente.post("/api/auth/login", headers=ORIGEN, json=correcta).status_code == 429
    conexion.execute(text("UPDATE bloqueos_login SET bloqueado_hasta = NOW() - INTERVAL '1 second'"))
    assert cliente.post("/api/auth/login", headers=ORIGEN, json=correcta).status_code == 200


def test_error_de_otra_cuenta_no_bloquea_al_solicitante(entorno_ticket):
    cliente = entorno_ticket["cliente"]
    conexion = entorno_ticket["conexion"]
    correo = conexion.scalar(text("SELECT correo_electronico FROM usuarios WHERE id=:id"),
                            {"id": entorno_ticket["solicitante"]["id"]})
    cliente.cookies.clear()
    for _ in range(5):
        cliente.post("/api/auth/login", headers=ORIGEN,
                     json={"correo_electronico": "desconocido@example.com", "contrasena": "Mal123!"})
    assert cliente.post("/api/auth/login", headers=ORIGEN,
                        json={"correo_electronico": correo, "contrasena": "SoloParaPruebas123!"}).status_code == 200
