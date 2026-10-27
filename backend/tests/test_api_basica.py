
import pytest

from fastapi.testclient import TestClient
from app.main import app


# ==========================================
# CLIENTE DE PRUEBAS
# ==========================================

@pytest.fixture
def cliente():
    """
    Crea un cliente HTTP temporal.

    No necesita iniciar Uvicorn.
    """

    with TestClient(app) as test_client:
        yield test_client


# ==========================================
# PRUEBA 1: DOCUMENTACION DE LA API
# ==========================================

def test_openapi_funciona(cliente):
    """
    Verifica que FastAPI puede generar
    su documentacion correctamente.
    """

    respuesta = cliente.get("/openapi.json")

    assert respuesta.status_code == 200

    datos = respuesta.json()

    assert "openapi" in datos
    assert "paths" in datos


# ==========================================
# PRUEBA 2: ENDPOINTS PROTEGIDOS
# ==========================================

@pytest.mark.parametrize(
    "ruta",
    [
        "/api/auth/me",
        "/api/tickets",
        "/api/reasignaciones/pendientes",
        "/api/tickets/3/adjuntos"
    ]
)
def test_rutas_protegidas_sin_sesion(
    cliente,
    ruta
):
    """
    Comprueba que un visitante sin sesion
    no puede acceder a informacion privada.

    Ninguna solicitud incluye cookies
    de autenticacion.
    """

    respuesta = cliente.get(ruta)

    assert respuesta.status_code == 401
