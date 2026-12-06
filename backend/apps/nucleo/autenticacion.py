"""Autenticación por correo electrónico.

Desde el modelo lógico con la tabla `personas`, el correo ya no está en `usuarios` sino en `personas.email`
(relación 1:1 con `usuarios.id_persona`). Este backend busca al usuario por ese correo y valida la contraseña.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class CorreoBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        Usuario = get_user_model()
        usuario = (Usuario.objects.select_related('persona', 'rol')
                   .filter(persona__email__iexact=username.strip()).first())
        if usuario is None:
            Usuario().set_password(password)  # mismo costo de tiempo que un usuario real (evita enumerar correos)
            return None
        if usuario.check_password(password) and self.user_can_authenticate(usuario):
            return usuario
        return None
