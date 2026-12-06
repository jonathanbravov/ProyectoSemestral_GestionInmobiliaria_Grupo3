from django.apps import AppConfig


class NucleoConfig(AppConfig):
    name = 'apps.nucleo'
    label = 'nucleo'
    verbose_name = 'Núcleo'

    def ready(self):
        # La tabla usuarios no tiene columna last_login: se desconecta la señal que intenta actualizarla.
        from django.contrib.auth import user_logged_in
        from django.contrib.auth.models import update_last_login
        user_logged_in.disconnect(update_last_login, dispatch_uid='update_last_login')
