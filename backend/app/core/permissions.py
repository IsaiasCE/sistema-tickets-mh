
from fastapi import Depends, HTTPException, status

from app.core.auth import requerir_password_actualizado


def requerir_admin(
    usuario: dict = Depends(requerir_password_actualizado)
):
    """
    Comprueba que el usuario autenticado tenga
    el rol ADMIN.

    Tambien exige que haya cambiado su
    contrasena temporal.

    Los roles se obtienen desde PostgreSQL
    en cada solicitud autenticada.
    """

    if "ADMIN" not in usuario["roles"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permisos de administrador"
        )

    return usuario
