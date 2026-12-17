from django.core.management.base import BaseCommand, CommandError

from apps.nucleo import autenticacion
from apps.nucleo.models import Persona, Rol, Usuario
from apps.nucleo.permisos import ROLES


class Command(BaseCommand):
    help = 'Crea un usuario del sistema. Ejemplo: crear_usuario admin@correo.com "Nombre" "Administrador del sistema" --password ...'

    def add_arguments(self, parser):
        parser.add_argument('email')
        parser.add_argument('nombre')
        parser.add_argument('rol', help='Propietario | Contador/Asistente | Administrador del sistema')
        parser.add_argument('--apellido', default='', help='Apellido de la persona (el «nombre» es solo el nombre de pila).')
        parser.add_argument('--usuario', default='', help='Nombre de usuario para iniciar sesión (por defecto, el nombre).')
        parser.add_argument('--password', required=True)

    def handle(self, *args, **o):
        # CR-07 retirado (RF-42): solo los tres roles internos tienen cuenta. Una base antigua puede conservar la fila
        # del rol «Administrador externo»; aun así no se crean cuentas con él.
        if o['rol'] not in ROLES:
            raise CommandError(f'Rol no válido: {o["rol"]}. Use uno de: {" | ".join(ROLES)}.')
        try:
            rol = Rol.objects.get(nombre_roles=o['rol'])
        except Rol.DoesNotExist as exc:
            raise CommandError(f'Rol no válido: {o["rol"]}') from exc
        if Persona.objects.filter(email__iexact=o['email']).exists():
            raise CommandError('Ya existe una persona o usuario con ese correo.')
        usuario = ' '.join((o['usuario'] or o['nombre']).split())
        if '@' in usuario or autenticacion.nombre_usuario_ocupado(usuario):
            raise CommandError('El nombre de usuario ya está en uso o lleva «@». Indica otro con --usuario.')
        Usuario.objects.create_user(o['email'].lower(), o['password'], nombre_usuario=usuario, nombre=o['nombre'],
                                    apellido=o['apellido'] or None, rol=rol)
        self.stdout.write(self.style.SUCCESS(f'Usuario creado: {o["email"]} ({o["rol"]})'))
