
from fastapi import FastAPI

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
    adjuntos
)



# Aplicacion principal del sistema.
app = FastAPI(
    title="Sistema de Tickets - Martinez Hnos.",
    description="API del sistema de gestion de tickets",
    version="0.2.0"
)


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

@app.get("/")
def inicio():
    return {
        "mensaje": "API del Sistema de Tickets",
        "empresa": "Martinez Hnos.",
        "version": "0.2.0"
    }
