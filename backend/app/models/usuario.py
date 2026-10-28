
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    String
)

from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Usuario(Base):
    """
    Modelo de la tabla usuarios.
    """

    __tablename__ = "usuarios"

    # Identificador principal.
    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True
    )

    # Datos personales.
    ci: Mapped[str] = mapped_column(String(20))

    nombre_completo: Mapped[str] = mapped_column(
        String(150)
    )

    correo_electronico: Mapped[str] = mapped_column(
        String(150)
    )

    telefono: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True
    )

    # Contrasena protegida.
    password_hash: Mapped[str] = mapped_column(
        String(255)
    )

    # Puesto del empleado.
    puesto_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("puestos.id"),
        nullable=True
    )

    # Estado de la cuenta.
    activo: Mapped[bool] = mapped_column(Boolean)

    debe_cambiar_password: Mapped[bool] = mapped_column(
        Boolean
    )

    correo_verificado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    email_alertas_tickets: Mapped[bool] = mapped_column(Boolean, default=True)

    # Fechas.
    ultimo_acceso: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )
