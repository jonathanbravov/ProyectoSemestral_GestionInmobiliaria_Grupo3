"""Avisos por correo del plazo de alerta de los contratos.

Uso manual:        python manage.py enviar_alertas_contratos
Uso permanente:    python manage.py enviar_alertas_contratos --cada 360   (revisa cada 6 horas; lo inicia el contenedor)
"""
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from apps.contratos import alertas
from apps.nucleo.servicios import correo


class Command(BaseCommand):
    help = 'Envía al propietario un correo cuando el plazo de alerta de un contrato se acerca a cero.'

    def add_arguments(self, parser):
        parser.add_argument('--cada', type=int, default=0, metavar='MINUTOS',
                            help='Repite la revisión cada tantos minutos (por defecto, una sola vez).')

    def _una_vez(self):
        enviados, errores, sin_correo = alertas.revisar()
        self.stdout.write(f'Avisos enviados: {enviados} · con error: {errores} · propietarios sin correo o inactivos: {sin_correo}')
        return errores

    def handle(self, *args, cada=0, **options):
        if not settings.SWGI_CORREO_ACTIVO:
            if cada:
                self.stdout.write('Correo sin configurar (SMTP_USUARIO / SMTP_CLAVE): los avisos automáticos están en pausa.')
                return
            raise CommandError('Configura SMTP_USUARIO y SMTP_CLAVE en el archivo .env antes de enviar.')
        if not cada:
            if self._una_vez():
                raise CommandError(f'No se pudieron enviar algunos avisos: {correo.ultimo_error()}')
            return
        self.stdout.write(f'Revisión automática de contratos cada {cada} minutos.')
        while True:
            try:
                self._una_vez()
            except Exception as exc:  # el ciclo no debe morir por un fallo puntual
                self.stderr.write(f'Revisión fallida: {exc}')
            close_old_connections()
            time.sleep(max(cada, 1) * 60)
