"""Autenticación por correo electrónico o por nombre de usuario.

El correo vive en `personas.email` y el nombre de usuario en `usuarios.nombre_usuario`. Como la tabla `usuarios` no tiene
restricción UNIQUE sobre el nombre (el modelo físico no se modifica), la unicidad se exige desde la aplicación, sin
distinguir mayúsculas, y una cuenta antigua con un nombre repetido solo puede entrar con su correo.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db import connection

CLAVE_BLOQUEO_NOMBRES = 727001   # candado de la aplicación para que dos altas simultáneas no tomen el mismo nombre de usuario


class NombreOcupado(Exception):
    """Otro registro simultáneo tomó el mismo nombre de usuario."""


def normalizar_usuario(texto):
    return ' '.join((texto or '').split())


def nombre_usuario_ocupado(nombre, excluir_pk=None):
    """¿Otra cuenta ya usa ese nombre de usuario? (sin distinguir mayúsculas ni espacios de más)"""
    qs = get_user_model().objects.filter(nombre_usuario__iexact=normalizar_usuario(nombre))
    if excluir_pk is not None:
        qs = qs.exclude(pk=excluir_pk)
    return qs.exists()


def bloquear_nombres_de_usuario():
    """Dentro de una transacción: serializa las altas y cambios de nombre de usuario hasta que termine."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_xact_lock(%s)', [CLAVE_BLOQUEO_NOMBRES])


def buscar_cuenta(identificador):
    """Cuenta que corresponde a un correo o a un nombre de usuario; None si no existe o el nombre es ambiguo."""
    Usuario = get_user_model()
    texto = normalizar_usuario(identificador)
    if not texto:
        return None
    base = Usuario.objects.select_related('persona', 'rol')
    if '@' in texto:
        usuario = base.filter(persona__email__iexact=texto).first()
        if usuario:
            return usuario
    coincidencias = list(base.filter(nombre_usuario__iexact=texto)[:2])
    return coincidencias[0] if len(coincidencias) == 1 else None


class CorreoBackend(ModelBackend):
    """Acepta el correo o el nombre de usuario (el parámetro se llama `username` por la interfaz de Django)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        usuario = buscar_cuenta(username)
        if usuario is None:
            get_user_model()().set_password(password)  # mismo costo de tiempo que un usuario real (evita enumerar cuentas)
            return None
        if usuario.check_password(password) and self.user_can_authenticate(usuario):
            return usuario
        return None


def cuenta_desactivada(identificador, password):
    """True si el correo (o usuario) y la contraseña son correctos pero el administrador desactivó la cuenta.

    Solo se usa para mostrar un mensaje claro: con una contraseña incorrecta se mantiene el mensaje genérico."""
    usuario = buscar_cuenta(identificador)
    return bool(usuario and usuario.check_password(password) and not usuario.is_active)
