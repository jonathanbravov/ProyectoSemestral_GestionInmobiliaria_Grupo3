from django.core.management.base import BaseCommand

from apps.contratos import servicios


class Command(BaseCommand):
    help = 'Marca como Vencido los contratos Vigentes cuya fecha de fin ya pasó (se puede programar a diario).'

    def handle(self, *args, **opciones):
        self.stdout.write(f'Contratos actualizados: {servicios.actualizar_estados()}')
