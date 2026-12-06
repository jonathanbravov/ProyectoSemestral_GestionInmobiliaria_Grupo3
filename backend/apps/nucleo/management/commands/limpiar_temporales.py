from django.core.management.base import BaseCommand

from apps.nucleo.servicios import documentos


class Command(BaseCommand):
    help = 'Borra los documentos temporales (cargados pero nunca confirmados) con más de N horas.'

    def add_arguments(self, parser):
        parser.add_argument('--horas', type=int, default=24)

    def handle(self, *args, **opciones):
        n = documentos.limpiar_temporales(opciones['horas'])
        self.stdout.write(f'Temporales eliminados: {n}')
