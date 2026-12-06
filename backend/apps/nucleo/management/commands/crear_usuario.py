from django.core.management.base import BaseCommand, CommandError

from apps.nucleo.models import Persona, Rol, Usuario


class Command(BaseCommand):
    help = 'Crea un usuario del sistema. Ejemplo: crear_usuario admin@correo.com "Nombre" "Administrador del sistema" --password ...'

    def add_arguments(self, parser):
        parser.add_argument('email')
        parser.add_argument('nombre')
        parser.add_argument('rol', help='Propietario | Contador/Asistente | Administrador del sistema')
        parser.add_argument('--password', required=True)

    def handle(self, *args, **o):
        try:
            rol = Rol.objects.get(nombre_roles=o['rol'])
        except Rol.DoesNotExist as exc:
            raise CommandError(f'Rol no válido: {o["rol"]}') from exc
        if Persona.objects.filter(email__iexact=o['email']).exists():
            raise CommandError('Ya existe una persona o usuario con ese correo.')
        Usuario.objects.create_user(o['email'].lower(), o['password'], nombre_usuario=o['nombre'], rol=rol)
        self.stdout.write(self.style.SUCCESS(f'Usuario creado: {o["email"]} ({o["rol"]})'))
