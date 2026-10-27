import json
import secrets
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status
)

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    field_validator
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import validar_origen
from app.core.config import settings
from app.core.permissions import requerir_admin
from app.core.security import generar_hash
from app.database.connection import get_db


router = APIRouter(
    prefix="/api/usuarios",
    tags=["Administracion de usuarios"]
)


# ==========================================
# ESQUEMAS DE DATOS
# ==========================================

class UsuarioCrear(BaseModel):
    ci: str = Field(min_length=1, max_length=20)
    nombre_completo: str = Field(
        min_length=1,
        max_length=150
    )
    correo_electronico: EmailStr
    telefono: str | None = Field(
        default=None,
        max_length=30
    )
    puesto_id: int | None = Field(
        default=None,
        gt=0
    )

    # No se permite crear administradores
    # mediante este endpoint inicial.
    rol: Literal["USUARIO", "TECNICO"] = "USUARIO"

    @field_validator("ci", "nombre_completo")
    @classmethod
    def limpiar_texto(cls, valor: str):
        valor = valor.strip()

        if not valor:
            raise ValueError("El campo no puede estar vacio")

        return valor


class EstadoUsuario(BaseModel):
    activo: bool


# ==========================================
# DATOS QUE EL ADMIN PUEDE MODIFICAR
# ==========================================

class UsuarioActualizar(BaseModel):

    ci: str | None = Field(
        default=None,
        min_length=1,
        max_length=20
    )

    nombre_completo: str | None = Field(
        default=None,
        min_length=1,
        max_length=150
    )

    correo_electronico: EmailStr | None = None

    telefono: str | None = Field(
        default=None,
        max_length=30
    )

    puesto_id: int | None = Field(
        default=None,
        gt=0
    )

    @field_validator("ci", "nombre_completo")
    @classmethod
    def limpiar_campos(cls, valor):
        if valor is None:
            return None

        valor = valor.strip()

        if not valor:
            raise ValueError(
                "El campo no puede estar vacio"
            )

        return valor

    @field_validator("telefono")
    @classmethod
    def limpiar_telefono(cls, valor):
        if valor is None:
            return None

        return valor.strip() or None


# ==========================================
# 1. CONSULTAR USUARIOS
# ==========================================

@router.get("")
def listar_usuarios(
    limite: int = Query(default=20, ge=1, le=100),
    pagina: int = Query(default=1, ge=1),
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Devuelve una lista paginada de usuarios.

    Solo disponible para administradores.
    Nunca devuelve contrasenas ni hashes.
    """

    desplazamiento = (pagina - 1) * limite

    total = db.scalar(
        text("SELECT COUNT(*) FROM usuarios")
    )

    filas = db.execute(
        text("""
            SELECT
                u.id,
                u.ci,
                u.nombre_completo,
                u.correo_electronico,
                u.telefono,
                u.puesto_id,
                u.activo,
                u.debe_cambiar_password,

                COALESCE(
                    ARRAY_AGG(r.codigo ORDER BY r.codigo)
                    FILTER (WHERE r.codigo IS NOT NULL),
                    ARRAY[]::varchar[]
                ) AS roles

            FROM usuarios u

            LEFT JOIN usuarios_roles ur
                ON ur.usuario_id = u.id

            LEFT JOIN roles r
                ON r.id = ur.rol_id

            GROUP BY u.id

            ORDER BY u.id

            LIMIT :limite
            OFFSET :desplazamiento
        """),
        {
            "limite": limite,
            "desplazamiento": desplazamiento
        }
    ).mappings().all()

    return {
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "usuarios": [dict(fila) for fila in filas]
    }


# ==========================================
# 2. CREAR USUARIO
# ==========================================

@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(validar_origen)]
)
def crear_usuario(
    datos: UsuarioCrear,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Permite registrar usuarios y tecnicos.

    Genera una contrasena temporal segura.
    La contrasena debe cambiarse al iniciar.
    """

    correo = str(datos.correo_electronico).lower()

    # Dominios configurados en el archivo .env.
    dominios = {
        d.strip().lower().lstrip("@")
        for d in settings.allowed_email_domains.split(",")
        if d.strip()
    }

    dominio_correo = correo.rsplit("@", 1)[-1]

    if dominio_correo not in dominios:
        raise HTTPException(
            status_code=422,
            detail="Dominio de correo no permitido"
        )

    if len(correo) > 150:
        raise HTTPException(
            status_code=422,
            detail="Correo demasiado largo"
        )

    # Comprobar que el rol exista.
    rol_id = db.scalar(
        text("""
            SELECT id
            FROM roles
            WHERE codigo = :codigo
        """),
        {"codigo": datos.rol}
    )

    if rol_id is None:
        raise HTTPException(
            status_code=500,
            detail="Rol no configurado en la base de datos"
        )

    # Si se indica un puesto, debe existir y estar activo.
    if datos.puesto_id is not None:
        puesto = db.scalar(
            text("""
                SELECT p.id
                FROM puestos p
                JOIN areas a ON a.id = p.area_id
                WHERE p.id = :id
                AND p.activo = TRUE
                AND a.activo = TRUE
                FOR SHARE OF p, a
            """),
            {"id": datos.puesto_id}
        )

        if puesto is None:
            raise HTTPException(
                status_code=422,
                detail="El puesto indicado no existe o esta inactivo"
            )

    # Generar contrasena aleatoria.
    password_temporal = secrets.token_urlsafe(24)

    # Almacenar solamente el hash.
    hash_seguro = generar_hash(password_temporal)

    try:
        # Registrar usuario.
        resultado = db.execute(
            text("""
                INSERT INTO usuarios (
                    ci,
                    nombre_completo,
                    correo_electronico,
                    password_hash,
                    telefono,
                    puesto_id,
                    activo,
                    debe_cambiar_password
                )
                VALUES (
                    :ci,
                    :nombre,
                    :correo,
                    :hash,
                    :telefono,
                    :puesto,
                    TRUE,
                    TRUE
                )
                RETURNING id
            """),
            {
                "ci": datos.ci,
                "nombre": datos.nombre_completo,
                "correo": correo,
                "hash": hash_seguro,
                "telefono": datos.telefono,
                "puesto": datos.puesto_id
            }
        )

        nuevo_id = resultado.scalar_one()

        # Asignar rol.
        db.execute(
            text("""
                INSERT INTO usuarios_roles (
                    usuario_id,
                    rol_id
                )
                VALUES (
                    :usuario_id,
                    :rol_id
                )
            """),
            {
                "usuario_id": nuevo_id,
                "rol_id": rol_id
            }
        )

        # Registrar auditoria.
        db.execute(
            text("""
                INSERT INTO auditoria_usuarios (
                    actor_id,
                    usuario_id,
                    accion,
                    detalle
                )
                VALUES (
                    :actor,
                    :usuario,
                    'CREACION',
                    :detalle
                )
            """),
            {
                "actor": admin["id"],
                "usuario": nuevo_id,
                "detalle": f"Usuario creado con rol {datos.rol}"
            }
        )

        # Confirmar las tres operaciones juntas.
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="La cedula o el correo ya estan registrados"
        )

    return {
        "mensaje": "Usuario creado correctamente",
        "id": nuevo_id,
        "correo_electronico": correo,
        "rol": datos.rol,

        # Mostrar una unica vez al administrador.
        "contrasena_temporal": password_temporal,

        "debe_cambiar_password": True
    }


# ==========================================
# 3. ACTIVAR O DESACTIVAR USUARIO
# ==========================================

@router.patch(
    "/{usuario_id}/estado",
    dependencies=[Depends(validar_origen)]
)
def cambiar_estado_usuario(
    usuario_id: int,
    datos: EstadoUsuario,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Activa o desactiva una cuenta sin borrarla.

    Al desactivar, invalida todas sus sesiones.
    """

    # Bloquear el registro durante la modificacion.
    usuario = db.execute(
        text("""
            SELECT id, activo
            FROM usuarios
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": usuario_id}
    ).mappings().first()

    if usuario is None:
        raise HTTPException(
            status_code=404,
            detail="Usuario no encontrado"
        )

    # Proteccion contra modificaciones de
    # cuentas administradoras en esta etapa.
    es_admin = db.scalar(
        text("""
            SELECT EXISTS (
                SELECT 1
                FROM usuarios_roles ur
                JOIN roles r ON r.id = ur.rol_id
                WHERE ur.usuario_id = :id
                  AND r.codigo = 'ADMIN'
            )
        """),
        {"id": usuario_id}
    )

    if es_admin:
        raise HTTPException(
            status_code=409,
            detail="Las cuentas administradoras requieren un procedimiento especial"
        )

    # Si ya tiene el estado solicitado, no modificar.
    if usuario["activo"] == datos.activo:
        return {
            "mensaje": "El usuario ya tiene ese estado",
            "id": usuario_id,
            "activo": datos.activo
        }

    # Modificar estado. En una reactivacion se
    # solicita nuevamente cambiar la contrasena.
    db.execute(
        text("""
            UPDATE usuarios
            SET activo = :activo,
                debe_cambiar_password =
                    CASE
                        WHEN :activo = TRUE THEN TRUE
                        ELSE debe_cambiar_password
                    END,
                actualizado_en = NOW()
            WHERE id = :id
        """),
        {
            "activo": datos.activo,
            "id": usuario_id
        }
    )

    # Si se desactiva, revocar todas sus sesiones.
    if not datos.activo:
        db.execute(
            text("""
                UPDATE sesiones_usuario
                SET revocado_en = NOW()
                WHERE usuario_id = :id
                  AND revocado_en IS NULL
            """),
            {"id": usuario_id}
        )

    accion = (
        "ACTIVACION" if datos.activo
        else "DESACTIVACION"
    )

    # Registrar quien realizo el cambio.
    db.execute(
        text("""
            INSERT INTO auditoria_usuarios (
                actor_id,
                usuario_id,
                accion,
                detalle
            )
            VALUES (
                :actor,
                :usuario,
                :accion,
                :detalle
            )
        """),
        {
            "actor": admin["id"],
            "usuario": usuario_id,
            "accion": accion,
            "detalle": f"Estado activo = {datos.activo}"
        }
    )

    db.commit()

    return {
        "mensaje": "Estado actualizado correctamente",
        "id": usuario_id,
        "activo": datos.activo
    }


# ==========================================
# 4. ACTUALIZAR DATOS DE USUARIO
# ==========================================

@router.patch(
    "/{usuario_id}",
    dependencies=[Depends(validar_origen)]
)
def actualizar_usuario(
    usuario_id: int,
    datos: UsuarioActualizar,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Permite al administrador modificar los datos
    de una cuenta existente.

    No modifica roles, contrasenas ni estado.
    """

    # Solo trabajar con los campos enviados.
    cambios = datos.model_dump(exclude_unset=True)

    if not cambios:
        raise HTTPException(
            status_code=422,
            detail="No se enviaron campos para modificar"
        )

    # Estos campos no pueden quedar en NULL.
    obligatorios = (
        "ci",
        "nombre_completo",
        "correo_electronico"
    )

    for campo in obligatorios:
        if campo in cambios and cambios[campo] is None:
            raise HTTPException(
                status_code=422,
                detail=f"{campo} no puede ser nulo"
            )

    # Bloquear el registro durante su modificacion.
    fila = db.execute(
        text("""
            SELECT
                id,
                ci,
                nombre_completo,
                correo_electronico,
                telefono,
                puesto_id
            FROM usuarios
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": usuario_id}
    ).mappings().first()

    if fila is None:
        raise HTTPException(
            status_code=404,
            detail="Usuario no encontrado"
        )

    anterior = dict(fila)

    # Validar correo si fue enviado.
    if "correo_electronico" in cambios:

        correo = str(
            cambios["correo_electronico"]
        ).strip().lower()

        dominios = {
            d.strip().lower().lstrip("@")
            for d in settings.allowed_email_domains.split(",")
            if d.strip()
        }

        dominio = correo.rsplit("@", 1)[-1]

        if dominio not in dominios:
            raise HTTPException(
                status_code=422,
                detail="Dominio de correo no permitido"
            )

        if len(correo) > 150:
            raise HTTPException(
                status_code=422,
                detail="Correo demasiado largo"
            )

        cambios["correo_electronico"] = correo

    # Validar el puesto y su area.
    if (
        "puesto_id" in cambios
        and cambios["puesto_id"] is not None
    ):
        puesto = db.scalar(
            text("""
                SELECT p.id
                FROM puestos p
                JOIN areas a ON a.id = p.area_id
                WHERE p.id = :id
                  AND p.activo = TRUE
                  AND a.activo = TRUE
                FOR SHARE OF p, a
            """),
            {"id": cambios["puesto_id"]}
        )

        if puesto is None:
            raise HTTPException(
                status_code=422,
                detail="Puesto o area inexistente o inactiva"
            )

    # Unir los datos originales con los cambios.
    nuevo = {**anterior, **cambios}

    # Detectar solamente modificaciones reales.
    modificados = [
        campo for campo in cambios
        if anterior[campo] != nuevo[campo]
    ]

    if not modificados:
        return {
            "mensaje": "No hubo cambios",
            "usuario": anterior
        }

    # Guardar valores anteriores y nuevos
    # para la auditoria administrativa.
    detalle_cambios = {
        "anteriores": {
            campo: anterior[campo]
            for campo in modificados
        },
        "nuevos": {
            campo: nuevo[campo]
            for campo in modificados
        }
    }

    try:
        db.execute(
            text("""
                UPDATE usuarios
                SET
                    ci = :ci,
                    nombre_completo = :nombre,
                    correo_electronico = :correo,
                    telefono = :telefono,
                    puesto_id = :puesto,
                    actualizado_en = NOW()
                WHERE id = :id
            """),
            {
                "ci": nuevo["ci"],
                "nombre": nuevo["nombre_completo"],
                "correo": nuevo["correo_electronico"],
                "telefono": nuevo["telefono"],
                "puesto": nuevo["puesto_id"],
                "id": usuario_id
            }
        )

        # Si cambia el correo de acceso,
        # cerrar todas sus sesiones.
        if "correo_electronico" in modificados:
            db.execute(
                text("""
                    UPDATE sesiones_usuario
                    SET revocado_en = NOW()
                    WHERE usuario_id = :id
                      AND revocado_en IS NULL
                """),
                {"id": usuario_id}
            )

        # Registrar cambios en la auditoria.
        db.execute(
            text("""
                INSERT INTO auditoria_usuarios (
                    actor_id,
                    usuario_id,
                    accion,
                    detalle
                )
                VALUES (
                    :actor,
                    :usuario,
                    'ACTUALIZACION',
                    :detalle
                )
            """),
            {
                "actor": admin["id"],
                "usuario": usuario_id,
                "detalle": json.dumps(
                    detalle_cambios,
                    ensure_ascii=False
                )
            }
        )

        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="La cedula o el correo ya estan registrados"
        )

    return {
        "mensaje": "Usuario actualizado correctamente",
        "campos_modificados": modificados,
        "usuario": nuevo
    }


# ==========================================
# 5. RESTABLECER CONTRASENA
# ==========================================


@router.post(
    "/{usuario_id}/reset-password",
    dependencies=[Depends(validar_origen)]
)
def restablecer_password(
    usuario_id: int,
    response: Response,
    admin: dict = Depends(requerir_admin),
    db: Session = Depends(get_db)
):
    """
    Genera una nueva contrasena temporal.

    Solo ADMIN puede ejecutar esta operacion.
    Revoca las sesiones del usuario afectado.
    """

    # Para cambiar la propia contrasena, el admin
    # debe utilizar /api/auth/change-password.
    if usuario_id == admin["id"]:
        raise HTTPException(
            status_code=409,
            detail="Para tu propia cuenta utiliza change-password"
        )

    # Comprobar que el usuario exista.
    usuario = db.execute(
        text("""
            SELECT id, correo_electronico
            FROM usuarios
            WHERE id = :id
            FOR UPDATE
        """),
        {"id": usuario_id}
    ).mappings().first()

    if usuario is None:
        raise HTTPException(
            status_code=404,
            detail="Usuario no encontrado"
        )

    # Generar nueva contrasena temporal.
    nueva_password = secrets.token_urlsafe(24)

    # Guardar solamente el hash.
    nuevo_hash = generar_hash(nueva_password)

    db.execute(
        text("""
            UPDATE usuarios
            SET
                password_hash = :hash,
                debe_cambiar_password = TRUE,
                actualizado_en = NOW()
            WHERE id = :id
        """),
        {
            "hash": nuevo_hash,
            "id": usuario_id
        }
    )

    # Invalidar todas las sesiones anteriores.
    db.execute(
        text("""
            UPDATE sesiones_usuario
            SET revocado_en = NOW()
            WHERE usuario_id = :id
              AND revocado_en IS NULL
        """),
        {"id": usuario_id}
    )

    # Registrar la operacion sin guardar
    # la contrasena ni su hash en auditoria.
    db.execute(
        text("""
            INSERT INTO auditoria_usuarios (
                actor_id,
                usuario_id,
                accion,
                detalle
            )
            VALUES (
                :actor,
                :usuario,
                'RESET_PASSWORD',
                'Restablecimiento administrativo'
            )
        """),
        {
            "actor": admin["id"],
            "usuario": usuario_id
        }
    )

    db.commit()

    # Evitar almacenamiento de la respuesta en cache.
    response.headers["Cache-Control"] = "no-store"

    return {
        "mensaje": "Contrasena restablecida correctamente",
        "correo_electronico": usuario["correo_electronico"],
        "contrasena_temporal": nueva_password,
        "debe_cambiar_password": True
    }
