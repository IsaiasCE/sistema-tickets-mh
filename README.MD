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

Para ejecutar también las pruebas de desarrollo, instalar `python -m pip install -r requirements-dev.txt`.

Copiar `.env.example` a `.env` y configurar las credenciales locales de PostgreSQL.

Crear una base de datos vacía llamada `ticketflow`. **Atención:** las copias locales antiguas de `database_setup/schema.sql` son respaldos binarios con datos privados, sin las definiciones del esquema. No permiten crear las tablas en una base vacía y no se incluyen en esta rama. Para una instalación nueva se necesita obtener el esquema original por separado y preparar los roles antes de marcar el baseline de Alembic. No restaurar datos sobre una base con datos propios.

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

## Acceso temporal desde Internet con Cloudflare

Para pruebas se puede publicar la aplicación mediante un Quick Tunnel gratuito. Se necesita PostgreSQL en ejecución, el backend configurado en `backend/.env`, las dependencias de Python y Node ya instaladas y `cloudflared.exe` en `backend/storage/tools/`. Descarga el ejecutable de 64 bits desde la [página oficial de Cloudflare](https://developers.cloudflare.com/tunnel/downloads/) y guárdalo con ese nombre. La carpeta `storage` está excluida de Git.

Desde la raíz del proyecto, ejecutar:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\iniciar-tunel-pruebas.ps1
```

El script compila el frontend y muestra una dirección HTTPS temporal. Mantener la ventana abierta; `Ctrl+C` detiene los procesos del túnel. La dirección cambia cada vez que se inicia. Se usan los puertos locales 8001 y 4180 y la base configurada en `backend/.env`; las modificaciones realizadas desde Internet afectan esa base. El acceso a la aplicación sigue requiriendo sus credenciales. El correo se configura temporalmente en modo `file` y se guarda en el buzón local de pruebas.

El túnel usa cookies seguras y autoriza únicamente el origen público generado. Cualquier persona con la dirección puede llegar a la pantalla de acceso. Cloudflare destina Quick Tunnels a desarrollo y pruebas, sin garantía de disponibilidad; para una dirección estable y uso productivo se requiere otra configuración. El equipo y PostgreSQL deben permanecer encendidos.

Para habilitar Gmail, configurar primero el remitente desde `backend` con `python -m app.scripts.configurar_gmail --sin-envio`. El asistente verifica la autenticación y no envía un mensaje de prueba. Después, detener el túnel anterior y ejecutar desde la raíz:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\iniciar-tunel-pruebas.ps1 -CorreoReal
```

Esta opción inicia el procesador de correos y entrega los trabajos pendientes elegibles; revisarlos con `python -m app.scripts.enviar_correos_tickets --status` antes de usarla. La dirección HTTPS temporal se usa para los enlaces de esa sesión. Detener el túnel también detiene el procesador.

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

La sección **Descargar reporte** ofrece dos CSV UTF-8 con BOM para Excel: `GET /api/reportes/exportar/resumen.csv` (indicadores, distribuciones y tendencia) y `GET /api/reportes/exportar/detalle.csv` (una fila por ticket, sin correo ni descripción del solicitante). Ambos usan los filtros aplicados `desde`, `hasta`, `categoria_id`, `tecnico_id` y `estado`; exigen ADMIN, se descargan con cookie de sesión y neutralizan fórmulas CSV. El detalle permite hasta 50.000 tickets por exportación; si se supera, hay que acotar filtros. Las exportaciones registran en el log el ID del administrador y, para detalle, la cantidad de filas, sin contenido ni direcciones.

Filtros opcionales: `desde` y `hasta` (`AAAA-MM-DD`, inclusive) sobre la **fecha de creación**, `categoria_id` y `tecnico_id`. La respuesta incluye indicadores (`total`, `activos`, `sin_asignar`, `sin_prioridad`), distribuciones por estado y prioridad, tickets por categoría, carga actual por técnico, tendencia mensual de creación y cierre, y opciones para los filtros. «Activos» incluye todos los estados salvo `CERRADO` y `CANCELADO`. La tendencia de cierres usa `soluciones_ticket.respondido_en` para soluciones aceptadas cuyo ticket está actualmente cerrado; corresponde al mismo conjunto de tickets seleccionados por fecha de creación.

Archivos de esta etapa: `backend/app/routers/reportes.py`, registro en `backend/app/main.py`, `backend/tests/test_reportes.py`, `frontend/src/components/AdminReports.tsx`, `frontend/src/components/AdminReports.css` y conexión en `frontend/src/components/Dashboard.tsx`.

Para probar: iniciar API y frontend, ingresar con ADMIN y abrir **Reportes**. Probar filtros, actualizar y limpiar. Con TECNICO o USUARIO la opción no aparece y la API responde 403. En `backend`, ejecutar `python -m pytest tests`; en `frontend`, `npm run build` y `npm run lint`. Las pruebas de backend usan exclusivamente `ticketflow_test` y revierten sus datos temporales.

Límites: no se calcula tiempo medio de resolución porque la fecha `cerrado_en` no se actualiza en el flujo actual. La tendencia muestra hasta los últimos doce meses con actividad; los totales y las distribuciones sí incluyen todo el período elegido. Las fechas se interpretan en la zona horaria de la sesión PostgreSQL.

## Etapa 7.13: centro de notificaciones

Aplicar `python -m alembic upgrade head` desde `backend` en cada base que ya tenga la migración de enlaces de acceso. La migración crea una tabla y un trigger sobre `historial_ticket`; no modifica ni genera avisos para eventos anteriores. El antiguo respaldo local `backend/database_setup/schema.sql` contiene solo datos y no crea el esquema en una base nueva; se necesita el esquema original por separado. Nunca restaurar esos datos sobre una base con datos propios.

La campana del encabezado muestra avisos privados, contador de no leídas, fecha, enlace al ticket y acciones para marcar uno o todos como leídos. Se actualiza cada 5 segundos mientras la pestaña está visible y al volver a ella. El servidor comprueba la sesión, los roles y el acceso **actual** al ticket; la interfaz vuelve a comprobarlo antes de abrirlo. Los textos de los avisos no contienen mensajes, notas internas, motivos ni respuestas. Las notas internas solo se muestran a quienes conservan permiso interno.

Eventos nuevos que generan avisos: ticket creado → administradores; asignación o reasignación aprobada → técnico nuevo; cambio de estado operativo → solicitante; mensaje público → solicitante o técnico asignado que no lo escribió; nota interna → administradores; solución propuesta → solicitante; solución aceptada o rechazada → técnico; solicitud de reasignación → administradores; rechazo de reasignación → técnico; aprobación de reasignación → técnico anterior. Se omite al actor del evento y los cambios de estado secundarios de asignaciones y soluciones para evitar avisos duplicados. Si una reasignación aprobada quita acceso al técnico anterior, este ve el resultado de su solicitud pero no puede abrir el ticket; los demás avisos del ticket dejan de mostrarse. Los enlaces de verificación y restablecimiento siguen enviándose solo por correo, sin aviso dentro de la app ni envío de credenciales.

Para verificar: con **USUARIO**, crear un ticket y comprobar que **ADMIN** recibe el aviso; ADMIN fija prioridad y asigna un **TECNICO**, que recibe su aviso; TECNICO cambia el estado, envía un mensaje público, escribe una nota interna y propone una solución. USUARIO recibe estado, mensaje y propuesta, pero nunca la nota; ADMIN sí recibe la nota. Al responder la solución, TECNICO recibe la decisión. Probar también marcar leída, marcar todas y retirar una asignación: el técnico anterior deja de ver los avisos del ticket. Las pruebas automáticas usan exclusivamente `ticketflow_test`.

## Alertas de tickets por Gmail

Después de respaldar la base operativa, aplicar desde `backend` las migraciones pendientes con `python -m alembic upgrade head`. La cola durable se escribe en la misma transacción del ticket: un fallo de Gmail no revierte el mensaje. La migración más reciente limita los trabajos nuevos a `MENSAJE_PUBLICO`; el worker también omite los trabajos antiguos de otros eventos. En **Perfil**, cada usuario puede desactivar los correos de tickets sin afectar la campana ni los enlaces de acceso.

Antes de activar SMTP, revisar los conteos de la cola sin enviar nada:

```powershell
cd C:\Users\Admin\Documents\SistemaTicketsMH\backend
.\.venv\Scripts\python.exe -m app.scripts.enviar_correos_tickets --status
.\.venv\Scripts\python.exe -m app.scripts.enviar_correos_tickets --check-smtp
```

`--status` muestra conteos por estado y evento, incluidos trabajos listos y con intentos previos, sin direcciones ni contenido. `--check-smtp` comprueba conexión TLS y autenticación sin enviar mensajes ni alterar la cola. Antes de activar el procesador, comprobar que la migración `f3c8a17d502e` (o una posterior que mantenga el filtro público) esté aplicada. El procesador rechaza el arranque si el trigger de base todavía encola otros eventos. **No aplicar migraciones en la base operativa sin respaldo y autorización.** Revisar en particular cualquier trabajo público que ya estuviera pendiente: al iniciar el procesador se entregaría si su destinatario aún conserva el permiso.
`--status` también indica si una instancia del worker mantiene el bloqueo de PostgreSQL. Usarlo para monitorear el proceso; si marca `sin instancia activa`, iniciar el worker en un terminal persistente o con un supervisor de Windows. Revisar periódicamente `FALLIDO` e `INCIERTO`; estos últimos requieren verificación manual antes de cualquier reenvío.

Después de revisar la cola y con la migración aplicada, iniciar **una sola instancia** en otro terminal de PowerShell desde `backend`:

```powershell
.\.venv\Scripts\python.exe -m app.scripts.enviar_correos_tickets --live
```

Mantener esa terminal abierta o registrar el mismo comando en un supervisor de procesos de Windows que lo reinicie ante fallos. El worker debe correr continuamente; arrancar la API no lo inicia. Detenerlo con Ctrl+C. `--once --live` procesa como máximo un trabajo y sirve solo para una comprobación controlada con destinatario propio; no usarlo sobre la cola operativa sin revisar primero el siguiente trabajo. En `EMAIL_MODE=file` se guardan `.eml` privados sin enviar correo real y no hace falta `--live`. El arranque SMTP sin `--live` se rechaza. No iniciar con destinatarios operativos en la cola durante una prueba: los trabajos públicos pendientes se enviarían. Los enlaces a tickets requieren `FRONTEND_BASE_URL` HTTPS accesible y una sesión válida. HTTP local se acepta en modo `file`; para una prueba SMTP solo con cuentas propias puede habilitarse `TICKET_EMAIL_ALLOW_LOCAL_URL=true` en desarrollo. Nunca usar esa excepción en producción.

El procesador solo envía mensajes públicos con referencia válida a un mensaje público del ticket. Revalida cuenta activa, correo verificado, preferencia, rol y acceso actual; omite al autor. Nunca incluye notas internas ni adjuntos. La respuesta al email no se importa al chat: se responde desde el ticket. Los demás eventos permanecen únicamente en la campana.

`TICKET_EMAIL_MAX_PER_MINUTE` limita el ritmo de la única instancia activa (5 por defecto); un bloqueo en PostgreSQL impide iniciar otra a la vez. Gmail también impone límites diarios según el tipo de cuenta: revisar la [ayuda oficial](https://support.google.com/mail/answer/22839) y ajustar el volumen total de esta cuenta, incluidos los enlaces de acceso. El procesador hace hasta tres intentos solo si el fallo ocurrió antes de transmitir el mensaje; un resultado ambiguo queda `INCIERTO` y no se reintenta automáticamente para evitar duplicados. Si el proceso termina durante `ENVIANDO`, el trabajo pasa a `INCIERTO` al reiniciar después de cinco minutos; requiere revisión manual, nunca reenvío automático. Los registros muestran solo identificador, estado y causa resumida, sin destinatarios ni contenido. Para una prueba sin entrega real, usar `ticketflow_test`, `EMAIL_MODE=file` y los tests `tests/test_correos_tickets.py`.

Prueba real controlada: después de revisar y resolver cualquier trabajo pendiente de destinatarios ajenos, usar exclusivamente cuentas propias verificadas de solicitante y técnico. Enviar una respuesta pública y comprobar que solo el otro participante recibe correo; enviar una nota interna y confirmar que no se crea trabajo de email. Revisar `--status` y la carpeta de spam. Las pruebas automáticas usan `ticketflow_test` y simulan la entrega; nunca contactan a empleados.

La paleta de colores, las muestras para los dos temas y las combinaciones de contraste se pueden revisar en `docs/design-system.html`.

## Seguridad

El repositorio no debe incluir credenciales reales, archivos `.env`, respaldos de bases de datos, sesiones ni archivos privados de los tickets.

## Estado del proyecto

Backend y frontend React funcionales en desarrollo y validación. Pendientes: endurecimiento de seguridad para producción y documentación de despliegue.

## Bloqueo de acceso y vista del ticket

Después de cinco contraseñas incorrectas para un correo durante una hora, el servidor bloquea nuevos intentos para ese correo durante una hora desde el quinto fallo y responde HTTP 429 con `Retry-After`. El botón de inicio de sesión muestra el tiempo restante, pero la protección efectiva está en PostgreSQL. Aplicar `python -m alembic upgrade head` antes de iniciar la API. Un acceso correcto después del bloqueo limpia el contador.

El detalle tiene dos páginas: caso y conversación (con propuestas de solución en la secuencia de mensajes), y archivos y resumen. PDF, PNG y JPG pueden abrirse en otra pestaña con la sesión y los permisos actuales; la descarga sigue disponible. Los nombres de solicitante y técnico provienen del ticket; el administrador puede abrir su perfil desde allí. Los mensajes públicos generan una notificación por correo al otro participante si su cuenta está activa, verificada y tiene habilitadas las alertas; para entregar el correo debe ejecutarse el procesador de la cola descrito arriba.
