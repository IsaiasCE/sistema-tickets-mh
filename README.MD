# Sistema de Tickets — Martínez Hnos.

Sistema web de gestión de incidencias y solicitudes de soporte técnico, desarrollado para organizar, asignar, atender y auditar tickets de soporte.

## Tecnologías

- Python y FastAPI
- PostgreSQL
- SQLAlchemy y Psycopg
- Alembic para migraciones
- pytest para pruebas automatizadas
- React y TypeScript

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

Crear una base de datos vacía llamada `ticketflow`. **Atención:** `database_setup/schema.sql` es en realidad un archivo binario de `pg_dump` con datos; usar `pg_restore` solo si se pretende restaurar ese respaldo completo. Para una instalación nueva, preparar el esquema original y los roles según el entorno antes de marcar el baseline de Alembic. No restaurar ese respaldo sobre una base con datos propios.

Registrar el baseline existente de Alembic:

```powershell
python -m alembic stamp 7d41bd1cd569
python -m alembic upgrade head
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

Antes de ejecutar las pruebas, aplicar la migración en `ticketflow_test`. `conftest.py` fuerza ese nombre y verifica la base conectada; no inserta datos de prueba en la base principal.

## Verificación de correo y restablecimiento

- `POST /api/usuarios`: ADMIN crea una cuenta. El usuario recibe un enlace de verificación y establece su propia contraseña. No se devuelve contraseña ni token a ADMIN.
- `POST /api/usuarios/{id}/reset-password`: ADMIN solicita un enlace para el correo asociado. La contraseña anterior sigue vigente hasta que el usuario confirma el enlace. La acción queda auditada. Para cuentas sin verificar, se envía un enlace de verificación.
- `POST /api/auth/request-access-link`: solicitud pública para recuperar acceso o reenviar verificación; la respuesta no revela si existe la cuenta. Tiene límites por correo e IP.
- `POST /api/auth/complete-access-link`: confirma el token de un solo uso, establece la contraseña y revoca todas las sesiones de la cuenta. El enlace vence a los 30 minutos por defecto.
- Al cambiar el correo desde administración, la cuenta requiere verificar la nueva dirección antes de ingresar. La migración conserva el acceso de cuentas existentes marcando sus correos como verificados. El administrador inicial creado por el script local también se marca como verificado.

Aplicar la migración en la base de la aplicación desde `backend` con `python -m alembic upgrade head`. Si la base existente aún no tiene registro en `alembic_version`, marcar **solo** el baseline con `python -m alembic stamp 7d41bd1cd569` y luego ejecutar `upgrade head`. No usar `stamp head` para saltar la migración.

### Correo local y SMTP

Copiar las variables de `backend/.env.example` a `backend/.env`. En desarrollo, `EMAIL_MODE=file` guarda cada mensaje en `backend/storage/private/mail_outbox/` como `.eml`; **no envía correo real**. La carpeta está excluida de Git. Para probar: crear un usuario en la interfaz, abrir el `.eml` más reciente, copiar el enlace al navegador, verificar y definir contraseña, y luego iniciar sesión. También se puede usar la acción «Restablecer contraseña» en la lista de usuarios y repetir con su nuevo enlace. No compartir los archivos `.eml` porque contienen enlaces de acceso.

Para envío real, configurar `EMAIL_MODE=smtp`, `EMAIL_FROM`, `FRONTEND_BASE_URL` público con HTTPS, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` y `SMTP_SSL` según el proveedor. El modo habitual usa STARTTLS en el puerto 587 (`SMTP_SSL=false`); algunos proveedores usan TLS directo en 465 (`SMTP_SSL=true`). Configurar `ALLOWED_EMAIL_DOMAINS` con los dominios de destinatarios permitidos y `TRUSTED_ORIGINS` con la URL real del frontend. Microsoft 365, Gmail y otros proveedores pueden requerir contraseña de aplicación, relay o autorización específica; obtener esos datos del administrador del proveedor y guardarlos únicamente en `.env` o en secretos del despliegue. Los enlaces de acceso siguen enviándose de forma síncrona; la cola descrita abajo corresponde únicamente a avisos de tickets.

### Activar Gmail en esta instalación

El modo predeterminado `file` **no envía mensajes**. Para Gmail se incluye un asistente local. Primero activá la verificación en dos pasos de la cuenta remitente y creá una contraseña de aplicación en Google. Después, desde `backend`:

```powershell
.\.venv\Scripts\python.exe -m app.scripts.configurar_gmail
```

El asistente pide la cuenta remitente y la contraseña de aplicación sin mostrarla en pantalla, prueba la conexión con `smtp.gmail.com:587` mediante STARTTLS, envía un correo de prueba a la misma cuenta y **solo si Gmail acepta el envío** guarda la configuración en `backend/.env` y cambia `EMAIL_MODE` a `smtp`. Reiniciar la API después. Si la cuenta de Google no permite contraseñas de aplicación (por política de Workspace u otra restricción), pedir al administrador un método SMTP autorizado; no usar la contraseña normal de la cuenta. Para que otra persona abra el enlace desde otro dispositivo, `FRONTEND_BASE_URL` debe apuntar a un sitio HTTPS accesible para ella, no a `127.0.0.1`.

## Etapa 7.12: reportes de administración

La opción **Reportes** del menú ADMIN consulta `GET /api/reportes/resumen`. La ruta requiere una sesión vigente con rol `ADMIN` y contraseña actualizada. Es de solo lectura y agrega todos los registros de PostgreSQL, sin depender de la paginación de `/api/tickets`.

Filtros opcionales: `desde` y `hasta` (`AAAA-MM-DD`, inclusive) sobre la **fecha de creación**, `categoria_id` y `tecnico_id`. La respuesta incluye indicadores (`total`, `activos`, `sin_asignar`, `sin_prioridad`), distribuciones por estado y prioridad, tickets por categoría, carga actual por técnico, tendencia mensual de creación y cierre, y opciones para los filtros. «Activos» incluye todos los estados salvo `CERRADO` y `CANCELADO`. La tendencia de cierres usa `soluciones_ticket.respondido_en` para soluciones aceptadas cuyo ticket está actualmente cerrado; corresponde al mismo conjunto de tickets seleccionados por fecha de creación.

Archivos de esta etapa: `backend/app/routers/reportes.py`, registro en `backend/app/main.py`, `backend/tests/test_reportes.py`, `frontend/src/components/AdminReports.tsx`, `frontend/src/components/AdminReports.css` y conexión en `frontend/src/components/Dashboard.tsx`.

Para probar: iniciar API y frontend, ingresar con ADMIN y abrir **Reportes**. Probar filtros, actualizar y limpiar. Con TECNICO o USUARIO la opción no aparece y la API responde 403. En `backend`, ejecutar `python -m pytest tests`; en `frontend`, `npm run build` y `npm run lint`. Las pruebas de backend usan exclusivamente `ticketflow_test` y revierten sus datos temporales.

Límites: no se calcula tiempo medio de resolución porque la fecha `cerrado_en` no se actualiza en el flujo actual. La tendencia muestra hasta los últimos doce meses con actividad; los totales y las distribuciones sí incluyen todo el período elegido. Las fechas se interpretan en la zona horaria de la sesión PostgreSQL.

## Etapa 7.13: centro de notificaciones

Aplicar `python -m alembic upgrade head` desde `backend` en cada base que ya tenga la migración de enlaces de acceso. La migración crea una tabla y un trigger sobre `historial_ticket`; no modifica ni genera avisos para eventos anteriores. El respaldo `backend/database_setup/schema.sql` es un `pg_dump` binario: después de restaurarlo en una base nueva, aplicar las migraciones Alembic pendientes. Nunca restaurarlo sobre una base con datos propios.

La campana del encabezado muestra avisos privados, contador de no leídas, fecha, enlace al ticket y acciones para marcar uno o todos como leídos. Se actualiza cada 30 segundos mientras la pestaña está visible y al volver a ella. El servidor comprueba la sesión, los roles y el acceso **actual** al ticket; la interfaz vuelve a comprobarlo antes de abrirlo. Los textos de los avisos no contienen mensajes, notas internas, motivos ni respuestas. Las notas internas solo se muestran a quienes conservan permiso interno.

Eventos nuevos que generan avisos: ticket creado → administradores; asignación o reasignación aprobada → técnico nuevo; cambio de estado operativo → solicitante; mensaje público → solicitante o técnico asignado que no lo escribió; nota interna → administradores; solución propuesta → solicitante; solución aceptada o rechazada → técnico; solicitud de reasignación → administradores; rechazo de reasignación → técnico; aprobación de reasignación → técnico anterior. Se omite al actor del evento y los cambios de estado secundarios de asignaciones y soluciones para evitar avisos duplicados. Si una reasignación aprobada quita acceso al técnico anterior, este ve el resultado de su solicitud pero no puede abrir el ticket; los demás avisos del ticket dejan de mostrarse. Los enlaces de verificación y restablecimiento siguen enviándose solo por correo, sin aviso dentro de la app ni envío de credenciales.

Para verificar: con **USUARIO**, crear un ticket y comprobar que **ADMIN** recibe el aviso; ADMIN fija prioridad y asigna un **TECNICO**, que recibe su aviso; TECNICO cambia el estado, envía un mensaje público, escribe una nota interna y propone una solución. USUARIO recibe estado, mensaje y propuesta, pero nunca la nota; ADMIN sí recibe la nota. Al responder la solución, TECNICO recibe la decisión. Probar también marcar leída, marcar todas y retirar una asignación: el técnico anterior deja de ver los avisos del ticket. Las pruebas automáticas usan exclusivamente `ticketflow_test`.

## Alertas de tickets por Gmail

Aplicar desde `backend` la migración `python -m alembic upgrade head` antes de iniciar la API y el procesador de correo. La migración agrega la preferencia de cada usuario (activada de forma predeterminada) y una cola durable en PostgreSQL. Cada aviso nuevo se encola en la misma transacción del ticket; no se envía SMTP durante la operación del ticket. Los avisos anteriores a la migración no se envían retroactivamente. En **Perfil**, cada usuario puede desactivar o activar los correos de tickets; esto no afecta los avisos de la campana ni los correos de verificación y recuperación.

Iniciar **una sola instancia** del procesador en otro terminal desde `backend`:

```powershell
.\.venv\Scripts\python.exe -m app.scripts.enviar_correos_tickets
```

Para procesar como máximo un aviso y salir, usar `--once`. En `EMAIL_MODE=file`, se guardan mensajes `.eml` privados sin enviar correo real. En `EMAIL_MODE=smtp`, se usa la misma cuenta Gmail configurada para enlaces de acceso. Los enlaces a tickets requieren `FRONTEND_BASE_URL` HTTPS y el frontend debe compartir sesión con la API. HTTP local se acepta en modo `file`; para una prueba SMTP **solo en desarrollo con cuentas propias**, configurar `TICKET_EMAIL_ALLOW_LOCAL_URL=true`. Nunca usar esa opción en un despliegue. El enlace abre el ticket tras iniciar sesión y vuelve a verificar el acceso. El mensaje solo incluye el número del ticket, un título de evento genérico y el enlace; nunca incluye el texto del ticket, mensajes, notas, motivos, respuestas ni adjuntos.

El procesador revalida cuenta activa, correo verificado, preferencia, rol y acceso actual antes de enviar. Omite al actor; las notas internas solo se envían a ADMIN que no sea el solicitante. Cubre creación, asignación, cambio de técnico, estado operativo, mensaje público, nota interna, propuesta y decisión de solución, solicitud de reasignación y rechazo. El aviso de **aprobación al técnico anterior** permanece solo dentro de la aplicación, porque este ya no puede abrir el ticket. Los cambios de estado secundarios siguen suprimidos por el centro de notificaciones.

`TICKET_EMAIL_MAX_PER_MINUTE` limita el ritmo de una instancia (20 por defecto). Gmail puede imponer límites propios; revisar sus condiciones de envío para la cuenta utilizada. El procesador hace hasta tres intentos solo si el fallo ocurrió antes de transmitir el mensaje; un resultado ambiguo queda `INCIERTO` y no se reintenta automáticamente para evitar duplicados. Si el proceso termina durante `ENVIANDO`, el registro queda para revisión manual. Se puede consultar la cola por `estado`, `intentos` y `ultimo_error`; no contiene credenciales ni contenido de mensajes.

Prueba real controlada: configurar `EMAIL_MODE=smtp` y `FRONTEND_BASE_URL` HTTPS accesible con la cuenta Gmail ya autorizada (o activar explícitamente la excepción local de desarrollo); crear **solo cuentas propias de prueba** (un solicitante, un ADMIN y un TECNICO) con correos propios verificados; iniciar el procesador; crear un ticket con el solicitante y comprobar que llega al ADMIN; asignarlo al técnico y comprobar su correo; enviar un mensaje público desde el técnico y comprobar el correo del solicitante. Revisar la campana y desactivar la preferencia del solicitante para confirmar que un nuevo mensaje no genera otro correo. No usar empleados reales para esta prueba. Las pruebas automáticas fuerzan `EMAIL_MODE=file` y simulan la entrega.

## Seguridad

El repositorio no debe incluir credenciales reales, archivos `.env`, respaldos de bases de datos, sesiones ni archivos privados de los tickets.

## Estado del proyecto

Backend y frontend React funcionales en desarrollo y validación. Pendientes: endurecimiento de seguridad para producción y documentación de despliegue.
