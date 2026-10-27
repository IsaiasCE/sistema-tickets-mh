# Sistema de Tickets — Martínez Hnos.

Sistema web de gestión de incidencias y solicitudes de soporte técnico, desarrollado para organizar, asignar, atender y auditar tickets de soporte.

## Tecnologías

- Python y FastAPI
- PostgreSQL
- SQLAlchemy y Psycopg
- Alembic para migraciones
- pytest para pruebas automatizadas
- React y TypeScript (frontend planificado)

## Funcionalidades implementadas

- Autenticación mediante sesiones.
- Administración de usuarios, roles, áreas y puestos.
- Gestión de categorías.
- Creación y consulta de tickets.
- Asignación de técnicos y prioridades.
- Transiciones de estado.
- Mensajes públicos y notas internas.
- Propuestas de solución, aceptación y rechazo.
- Cancelación de tickets.
- Reasignaciones y escalamientos.
- Archivos adjuntos con controles de acceso.
- Auditoría de operaciones.

## Estructura

- `backend/app/`: API y lógica del sistema.
- `backend/database_setup/`: esquema SQL y datos iniciales.
- `backend/migrations/`: control de versiones de la base de datos.
- `backend/tests/`: pruebas automatizadas.

## Instalación del backend

Requisitos: Python, PostgreSQL y Git.

Desde la carpeta `backend`, crear y activar el entorno virtual:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Instalar las dependencias:

```powershell
python -m pip install -r requirements.txt
```

Copiar `.env.example` a `.env` y configurar las credenciales locales de PostgreSQL.

Crear una base de datos vacía llamada `ticketflow`. Restaurar la estructura mediante `database_setup/schema.sql` y ejecutar `database_setup/seed_roles.sql`.

Registrar el baseline existente de Alembic:

```powershell
python -m alembic stamp head
```

Crear la cuenta administradora inicial:

```powershell
python -m app.scripts.crear_admin
```

Iniciar la API:

```powershell
python -m uvicorn app.main:app --reload
```

Documentación interactiva: `http://127.0.0.1:8000/docs`.

## Pruebas

Las pruebas utilizan una base independiente llamada `ticketflow_test`. Esta base debe crearse y recibir el esquema SQL antes de ejecutar pytest.

```powershell
python -m pytest -v
```

**Estado actual:** 16 pruebas automatizadas aprobadas.

## Seguridad

El repositorio no debe incluir credenciales reales, archivos `.env`, respaldos de bases de datos, sesiones ni archivos privados de los tickets.

## Estado del proyecto

Backend funcional en desarrollo y validación. Pendientes: pruebas adicionales, endurecimiento de seguridad para producción, documentación de despliegue e implementación del frontend React.