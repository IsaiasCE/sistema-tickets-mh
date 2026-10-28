
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.routers import (
    health, 
    auth, 
    usuarios, 
    categorias, 
    areas, 
    puestos, 
    tickets,
    mensajes,
    soluciones,
    reasignaciones,
    adjuntos,
    reportes,
    notificaciones
)



# Aplicacion principal del sistema.
app = FastAPI(
    title="Sistema de Tickets - Martinez Hnos.",
    description="API del sistema de gestion de tickets",
    version="0.2.0"
)


@app.exception_handler(RequestValidationError)
async def error_validacion_sin_datos_sensibles(request, exc):
    # FastAPI incluye el valor de entrada en errores 422 por defecto.
    errores = [
        {clave: valor for clave, valor in error.items() if clave not in {"input", "ctx", "url"}}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errores})


# Registrar modulos.
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(usuarios.router)
app.include_router(categorias.router)
app.include_router(areas.router)
app.include_router(puestos.router)
app.include_router(tickets.router)
app.include_router(mensajes.router)
app.include_router(soluciones.router)
app.include_router(reasignaciones.router)
app.include_router(adjuntos.router)
app.include_router(reportes.router)
app.include_router(notificaciones.router)

@app.get("/")
def inicio():
    return {
        "mensaje": "API del Sistema de Tickets",
        "empresa": "Martinez Hnos.",
        "version": "0.2.0"
    }
