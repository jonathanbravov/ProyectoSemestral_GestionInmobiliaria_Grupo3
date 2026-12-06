from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.nucleo.auditoria import auditar
from apps.nucleo.models import Rol, Usuario
from apps.nucleo.permisos import ADMIN


class Command(BaseCommand):
    help = 'Restablece el rol de una cuenta existente cuando ningún administrador puede ingresar por pérdida del rol.'

    def add_arguments(self, parser):
        parser.add_argument('correo')

    @transaction.atomic
    def handle(self, correo, **options):
        rol = Rol.objects.select_for_update().get(nombre_roles=ADMIN)
        usuario = Usuario.objects.select_for_update().filter(persona__email__iexact=correo.strip()).first()
        if usuario is None:
            raise CommandError('No existe una cuenta con ese correo.')
        if usuario.rol_id == rol.pk:
            self.stdout.write('La cuenta ya es administradora.')
            return
        if Usuario.objects.filter(rol=rol).exists():
            raise CommandError('Ya existe otra cuenta administradora. Asígnale el rol desde Usuarios y roles.')
        usuario.rol = rol
        usuario.save(update_fields=['rol'])
        auditar(usuario, f'Cuenta {usuario.pk} recuperada como administrador desde la consola', 'RECUPERAR_ADMIN')
        self.stdout.write(self.style.SUCCESS('Rol de administrador restablecido. La contraseña se conserva.'))
