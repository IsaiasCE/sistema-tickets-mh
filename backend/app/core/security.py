
from pwdlib import PasswordHash

# Configuracion recomendada con Argon2.
password_hash = PasswordHash.recommended()


def generar_hash(contrasena: str) -> str:
    """
    Convierte la contrasena en un hash seguro.

    Nunca guardaremos la contrasena original
    en PostgreSQL.
    """
    return password_hash.hash(contrasena)


def verificar_password(
    contrasena: str,
    hash_guardado: str
) -> bool:
    """
    Comprueba si la contrasena recibida
    coincide con el hash almacenado.
    """
    return password_hash.verify(
        contrasena,
        hash_guardado
    )
