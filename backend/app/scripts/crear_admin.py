
import sys
from pathlib import Path
from getpass import getpass

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

# Obtener la ruta principal del backend.
# El archivo esta ubicado en backend/app/scripts/
# Por eso subimos tres niveles hasta backend.

BASE_DIR = Path(__file__).resolve().parents[2]

# Permitir importar los modulos de app.
sys.path.insert(0, str(BASE_DIR))
from app.core.config import settings
from app.core.security import generar_hash
from app.database.connection import engine


def crear_administrador():
    print("\n=== CREAR ADMINISTRADOR INICIAL ===\n")


    # Obtener dominios permitidos desde .env
    dominios_permitidos = {
        dominio.strip().lower().lstrip("@")
        for dominio in settings.allowed_email_domains.split(",")
        if dominio.strip()
    }

    nombre = input("Nombre completo: ").strip()
    ci = input("Cedula de identidad: ").strip()
    correo = input("Correo electronico: ").strip().lower()

    # Validaciones iniciales
    if not (1 <= len(nombre) <= 150):
        print("Nombre invalido.")
        return

    if not (1 <= len(ci) <= 20):
        print("Cedula invalida.")
        return

    if (
        len(correo) > 150
        or correo.count("@") != 1
        or " " in correo
        or correo.split("@")[1] not in dominios_permitidos
    ):
        print("Correo no permitido.")
        return

    # getpass evita mostrar las contrasenas.
    contrasena = getpass("Contrasena: ")
    confirmar = getpass("Confirmar contrasena: ")

    if contrasena != confirmar:
        print("Las contrasenas no coinciden.")
        return

    if not 12 <= len(contrasena) <= 128:
        print("La contrasena debe tener entre 12 y 128 caracteres.")
        return

    # Crear hash, nunca almacenar texto plano.
    hash_seguro = generar_hash(contrasena)

    try:
        # Una transaccion guarda usuario y roles juntos.
        with engine.begin() as conexion:

            # Obtener los roles ya registrados.
            filas = conexion.execute(
                text("""
                    SELECT id, codigo
                    FROM roles
                    WHERE codigo IN ('ADMIN', 'TECNICO')
                """)
            ).mappings().all()

            roles = {
                fila["codigo"]: fila["id"]
                for fila in filas
            }

            if "ADMIN" not in roles or "TECNICO" not in roles:
                raise RuntimeError(
                    "Faltan los roles ADMIN o TECNICO."
                )

           
            # Insertar el usuario administrador.
            resultado = conexion.execute(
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
                        :ci,
                        :nombre,
                        :correo,
                        :password_hash,
                        TRUE,
                        TRUE,
                        NOW()
                    )
                    RETURNING id
                """),
                {
                    "ci": ci,
                    "nombre": nombre,
                    "correo": correo,
                    "password_hash": hash_seguro
                }
            )

            usuario_id = resultado.scalar_one()

            # El administrador tambien puede ser tecnico.
            for codigo in ("ADMIN", "TECNICO"):
                conexion.execute(
                    text("""
                        INSERT INTO usuarios_roles (
                            usuario_id, rol_id
                        )
                        VALUES (:usuario_id, :rol_id)
                    """),
                    {
                        "usuario_id": usuario_id,
                        "rol_id": roles[codigo]
                    }
                )

        print("\nAdministrador creado correctamente.")
        print("ID:", usuario_id)
        print("Correo:", correo)
        print("Roles: ADMIN, TECNICO")

    except IntegrityError:
        print("El correo o la cedula ya estan registrados.")


if __name__ == "__main__":
    crear_administrador()
