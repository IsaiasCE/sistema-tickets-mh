# Análisis y propuestas de evolución

## Situación actual

La aplicación utiliza React y TypeScript con Vite; la API usa FastAPI, SQLAlchemy y PostgreSQL. Los flujos incluyen permisos por rol, historial, adjuntos, reportes, notificaciones y una cola de correo. Existen pruebas para permisos y procesos de tickets. Las migraciones posteriores al esquema original usan Alembic.

La revisión es estática: no se ha inspeccionado una base operativa ni medido carga real. Las propuestas de índices y rendimiento requieren verificar el esquema y los planes de consulta en un entorno de prueba.

## Mapa de datos y arquitectura

El esquema disponible en `Query de la base de datos.txt` describe a `tickets` como entidad central: cada ticket referencia a su creador, categoría y, opcionalmente, técnico asignado. Mensajes, historial, soluciones, solicitudes de reasignación y adjuntos pertenecen al ticket. La clave compuesta de adjuntos vincula un mensaje al mismo ticket, lo que ayuda a evitar asociaciones inconsistentes. El archivo incluye índices de asignado, creador y categoría. Aunque hay índices llamados `uq_solucion_pendiente` y `uq_reasignacion_pendiente`, el SQL disponible los define como índices normales, sin unicidad ni condición; se debe contrastar con el esquema original antes de confiar en ellos para garantizar una sola solicitud o solución pendiente.

Usuarios se relacionan con puestos y áreas, y con roles mediante `usuarios_roles`; roles y permisos tienen una tabla de unión. Sesiones y auditorías completan el control de acceso y trazabilidad. Las migraciones posteriores agregan enlaces de acceso, notificaciones, cola de correo y bloqueo de inicio de sesión. La generación de notificaciones y correo depende de triggers: una reconstrucción debe incluir funciones y triggers, no solo tablas y claves foráneas.

En el backend, los routers concentran las operaciones y consultas SQL, mientras que `core` reúne configuración, autenticación y servicios comunes. El frontend organiza las pantallas por componentes, usa sesiones y consulta la API a través del proxy de Vite. Esta división es funcional, aunque los componentes y routers de tickets concentran bastante lógica; separar gradualmente reglas y presentación facilitaría cambios y pruebas sin alterar los contratos.

Para la validación local se recibió un SQL generado desde el diagrama de pgAdmin. Contiene las tablas y relaciones principales, pero no define la secuencia `ticketflow_numero_ticket_seq` ni la restricción `chk_auditoria_usuarios_accion` que requiere la primera migración. Se añadieron ambas únicamente en `ticketflow_test`, se aplicaron las migraciones y pasaron las 65 pruebas del backend. El resultado no demuestra que el SQL reproduzca todas las restricciones, índices y triggers originales; debe contrastarse con un volcado completo de estructura antes de usarlo como esquema operativo.

Posteriormente se recibió `ticketflow_estructura.backup`, un respaldo de estructura con tablas, secuencias, restricciones y trigger. Se restauró sin datos en `ticketflow_validacion_estructura` y las migraciones hasta `f3c8a17d502e` se aplicaron correctamente. Las 65 pruebas anteriores se ejecutaron con la estructura provisional del diagrama, no con esta restauración. Los otros respaldos incluyen datos y deben tratarse como privados.

## Prioridades propuestas

1. **Instalación reproducible de la base.** El antiguo archivo `backend/database_setup/schema.sql` es un respaldo binario solo de datos, sin definiciones del esquema; por privacidad se excluye de esta rama. La migración inicial de Alembic está vacía. A partir del respaldo de estructura recibido, crear una migración inicial versionada o un esquema SQL sin datos y automatizar la creación desde cero. Mantener separadas las copias con datos y definir una restauración ensayada. No aplicar cambios a bases existentes sin respaldo.
2. **Configuración y despliegue.** Documentar versiones admitidas y automatizar el arranque local y de pruebas. Sustituir el dominio temporal de `frontend_base_url` y el de Vite por configuración específica del entorno. Validar en producción HTTPS, cookies seguras, orígenes y secretos antes del arranque.
3. **Pruebas continuas.** Incorporar CI con PostgreSQL aislado, migraciones, pytest, compilación, lint y pruebas del frontend. Se añadió un archivo de dependencias de desarrollo para pytest, que faltaba en la instalación original. Añadir pruebas de navegador para acceso y flujos críticos por rol.
4. **Mantenibilidad del backend.** Extraer de los routers grandes las reglas de negocio y el acceso a datos en servicios probables de probar de manera independiente, conservando las transacciones y las comprobaciones de permisos existentes. Revisar de forma gradual los errores y registros para facilitar diagnóstico sin exponer datos sensibles.
5. **Integridad y rendimiento de datos.** Documentar entidades, relaciones, restricciones y triggers del esquema completo. Medir con `EXPLAIN (ANALYZE, BUFFERS)` las listas, reportes e historial con datos representativos antes de proponer índices. Definir retención de historial, notificaciones, sesiones y cola; monitorear trabajos fallidos o inciertos.
6. **Indicadores de soporte.** Registrar de manera confiable las fechas de cierre y reapertura antes de calcular tiempos de resolución o SLA. Definir reglas de horario, reapertura y responsables con los usuarios del sistema.
7. **Experiencia y accesibilidad.** Validar con usuarios y lectores de pantalla los formularios, tablas y diálogos en ambos temas y en móvil. Corregir las advertencias actuales de lint. Revisar el refresco periódico de cinco segundos de listas y notificaciones con mediciones de carga y necesidades de inmediatez.

## Cambios incluidos en esta rama

Se refinan navegación, acceso, bienvenida, tarjetas y superficies de trabajo con los tokens existentes para ambos temas. El menú móvil expone su estado y relación con la navegación a tecnologías de asistencia. No se modifican contratos de API, permisos ni esquema de base de datos.
