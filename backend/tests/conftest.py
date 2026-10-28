
import hashlib
import os
import secrets
import uuid

import pytest

# IMPORTANTE:
# Definir la base ANTES de importar la aplicacion.
os.environ["DB_NAME"] = "ticketflow_test"
os.environ["EMAIL_MODE"] = "file"  # Ninguna prueba puede enviar SMTP real.

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.main import app
from app.database.connection import engine, get_db
from app.core.security import generar_hash


# ==========================================
# PROTECCION DE LA BASE PRINCIPAL
# ==========================================

def pytest_sessionstart(session):
    if engine.url.database != "ticketflow_test":
        raise RuntimeError(
            "SEGURIDAD: pytest no puede usar "
            "la base de datos principal"
        )

    with engine.connect() as conexion:
        nombre = conexion.scalar(
            text("SELECT current_database()")
        )

    if nombre != "ticketflow_test":
        raise RuntimeError(
            f"Base incorrecta para pruebas: {nombre}"
        )


# ==========================================
# CREAR CUENTA TEMPORAL DE PRUEBA
# ==========================================

def crear_usuario_prueba(db, rol, password_hash):
    sufijo = uuid.uuid4().hex[:12]
    token = secrets.token_urlsafe(32)

    usuario_id = db.execute(
        text("""
            INSERT INTO usuarios (
                ci,
                nombre_completo,
                correo_electronico,
                password_hash,
                activo,
                debe_cambiar_password,
                correo_verificado_en
            )
            VALUES (
                :ci, :nombre, :correo,
                :password_hash, TRUE, FALSE, NOW()
            )
            RETURNING id
        """),
        {
            "ci": str(uuid.uuid4().int)[:12],
            "nombre": f"QA {rol} {sufijo}",
            "correo": f"qa_{sufijo}@gmail.com",
            "password_hash": password_hash
        }
    ).scalar_one()

    db.execute(
        text("""
            INSERT INTO usuarios_roles (
                usuario_id, rol_id
            )
            SELECT :usuario_id, id
            FROM roles
            WHERE codigo = :rol
        """),
        {
            "usuario_id": usuario_id,
            "rol": rol
        }
    )

    # Registrar una sesion de prueba valida.
    db.execute(
        text("""
            INSERT INTO sesiones_usuario (
                usuario_id, token_hash, expira_en
            )
            VALUES (
                :usuario_id, :token_hash,
                NOW() + INTERVAL '2 hours'
            )
        """),
        {
            "usuario_id": usuario_id,
            "token_hash": hashlib.sha256(
                token.encode("utf-8")
            ).hexdigest()
        }
    )

    return {
        "id": usuario_id,
        "token": token
    }


# ==========================================
# ENTORNO AISLADO PARA CADA PRUEBA
# ==========================================

@pytest.fixture
def entorno_ticket():
    """
    Cada prueba utiliza:
    - La base ticketflow_test.
    - Usuarios temporales con roles reales.
    - Tickets y mensajes de prueba.
    - Una transaccion reversible.

    Aunque la API ejecute commit(),
    los cambios se revierten al finalizar.
    """

    if engine.url.database != "ticketflow_test":
        raise RuntimeError("Base de pruebas incorrecta")

    conexion = engine.connect()
    transaccion = conexion.begin()

    overrides_anteriores = (
        app.dependency_overrides.copy()
    )

    def obtener_db_pruebas():
        with Session(
            bind=conexion,
            join_transaction_mode="create_savepoint"
        ) as db:
            yield db

    # Todos los endpoints que usan get_db
    # reciben esta conexion de prueba.
    app.dependency_overrides[get_db] = (
        obtener_db_pruebas
    )

    try:
        if conexion.scalar(
            text("SELECT current_database()")
        ) != "ticketflow_test":
            raise RuntimeError(
                "Conexion fuera de ticketflow_test"
            )

        with Session(
            bind=conexion,
            join_transaction_mode="create_savepoint"
        ) as db:

            # Garantizar los roles necesarios.
            db.execute(
                text("""
                    INSERT INTO roles (codigo, nombre)
                    VALUES
                        ('ADMIN', 'Administrador'),
                        ('TECNICO', 'Tecnico'),
                        ('USUARIO', 'Usuario')
                    ON CONFLICT (codigo) DO NOTHING
                """)
            )

            password_hash = generar_hash(
                "SoloParaPruebas123!"
            )

            solicitante = crear_usuario_prueba(
                db, "USUARIO", password_hash
            )

            tecnico = crear_usuario_prueba(
                db, "TECNICO", password_hash
            )

            ajeno = crear_usuario_prueba(
                db, "USUARIO", password_hash
            )

            admin = crear_usuario_prueba(
                db, "ADMIN", password_hash
            )

            categoria_id = db.execute(
                text("""
                    INSERT INTO categorias (
                        nombre, descripcion, activo
                    )
                    VALUES (
                        :nombre,
                        'Categoria temporal de pruebas',
                        TRUE
                    )
                    RETURNING id
                """),
                {
                    "nombre": (
                        "QA-" + uuid.uuid4().hex[:12]
                    )
                }
            ).scalar_one()

            # Ticket asignado al tecnico de prueba.
            ticket_id = db.execute(
                text("""
                    INSERT INTO tickets (
                        numero,
                        titulo,
                        descripcion,
                        creado_por_id,
                        asignado_a_id,
                        categoria_id,
                        impacto,
                        prioridad,
                        estado
                    )
                    VALUES (
                        :numero,
                        'Ticket QA',
                        'Ticket para pruebas de permisos',
                        :solicitante,
                        :tecnico,
                        :categoria,
                        'MEDIO',
                        'MEDIA',
                        'ASIGNADO'
                    )
                    RETURNING id
                """),
                {
                    "numero": (
                        "TF-QA-" + uuid.uuid4().hex[:8]
                    ),
                    "solicitante": solicitante["id"],
                    "tecnico": tecnico["id"],
                    "categoria": categoria_id
                }
            ).scalar_one()

            # Ticket distinto, sin asignar.
            ticket_ajeno_id = db.execute(
                text("""
                    INSERT INTO tickets (
                        numero,
                        titulo,
                        descripcion,
                        creado_por_id,
                        categoria_id,
                        impacto,
                        estado
                    )
                    VALUES (
                        :numero,
                        'Otro ticket QA',
                        'Ticket de otro solicitante',
                        :creado_por,
                        :categoria,
                        'BAJO',
                        'NUEVO'
                    )
                    RETURNING id
                """),
                {
                    "numero": (
                        "TF-QA-" + uuid.uuid4().hex[:8]
                    ),
                    "creado_por": ajeno["id"],
                    "categoria": categoria_id
                }
            ).scalar_one()

            # Mensaje visible al solicitante.
            mensaje_publico_id = db.execute(
                text("""
                    INSERT INTO mensajes_ticket (
                        ticket_id, autor_id,
                        contenido, visibilidad
                    )
                    VALUES (
                        :ticket, :autor,
                        'Respuesta publica de soporte',
                        'PUBLICO'
                    )
                    RETURNING id
                """),
                {
                    "ticket": ticket_id,
                    "autor": tecnico["id"]
                }
            ).scalar_one()

            # Nota que el solicitante no debe ver.
            nota_interna_id = db.execute(
                text("""
                    INSERT INTO mensajes_ticket (
                        ticket_id, autor_id,
                        contenido, visibilidad
                    )
                    VALUES (
                        :ticket, :autor,
                        'Diagnostico interno confidencial',
                        'INTERNO'
                    )
                    RETURNING id
                """),
                {
                    "ticket": ticket_id,
                    "autor": tecnico["id"]
                }
            ).scalar_one()

            db.commit()

        with TestClient(
            app,
            base_url="http://127.0.0.1:8000"
        ) as cliente:
            yield {
                "cliente": cliente,
                "conexion": conexion,
                "solicitante": solicitante,
                "tecnico": tecnico,
                "ajeno": ajeno,
                "admin": admin,
                "ticket_id": ticket_id,
                "ticket_ajeno_id": ticket_ajeno_id,
                "mensaje_publico_id": mensaje_publico_id,
                "nota_interna_id": nota_interna_id
            }

    finally:
        # Restaurar dependencias originales.
        app.dependency_overrides.clear()
        app.dependency_overrides.update(
            overrides_anteriores
        )

        # Descartar usuarios, tickets y mensajes
        # creados por esta prueba.
        if transaccion.is_active:
            transaccion.rollback()

        conexion.close()
