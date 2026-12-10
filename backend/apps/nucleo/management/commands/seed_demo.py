"""Datos de demostración (NO usar en producción). Es idempotente: si ya existen usuarios demo, no hace nada."""
import datetime
import io
import os
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.contratos import servicios as srv_contratos
from apps.inventario import servicios as srv_inventario
from apps.movimientos import servicios as srv_mov
from apps.nucleo.models import (AdministradorExterno, Categoria, Estado, Inquilino, ModalidadRenta, Persona, Propiedad,
                                Rol, TelefonoUsuarioExterno, TipoInmueble, Usuario, UsuarioExterno)
from apps.propiedades import servicios as srv_prop


def pdf_minimo(texto):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 780, texto)
    c.save()
    return buf.getvalue()


class Command(BaseCommand):
    help = 'Carga usuarios, propiedades, contratos, movimientos e inventario de ejemplo.'

    @transaction.atomic
    def handle(self, *args, **opciones):
        clave = os.environ.get('SEED_PASSWORD', 'Swgi2026!')
        if Persona.objects.filter(email='propietario@swgi.test').exists():
            self.stdout.write('Los datos de demostración ya existen.')
            return
        hoy = datetime.date.today()
        rol = lambda n: Rol.objects.get(nombre_roles=n)  # noqa: E731
        prop_u = Usuario.objects.create_user('propietario@swgi.test', clave, nombre_usuario='laura.mendoza', nombre='Laura', apellido='Mendoza', rol=rol('Propietario'))
        Usuario.objects.create_user('contador@swgi.test', clave, nombre_usuario='carlos.vera', nombre='Carlos', apellido='Vera', rol=rol('Contador/Asistente'))
        Usuario.objects.create_user('admin@swgi.test', clave, nombre_usuario='admin', nombre='Administrador', apellido='del sistema', rol=rol('Administrador del sistema'))
        activa = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Activa')
        tip = lambda n: TipoInmueble.objects.get(nombre_tipo=n)  # noqa: E731
        mod = lambda n: ModalidadRenta.objects.get(nombre_modalidad=n)  # noqa: E731
        inicio = hoy.replace(day=1) - datetime.timedelta(days=120)
        depto = Propiedad.objects.create(estado=activa, tipo_inmueble=tip('Departamento'), usuario=prop_u,
                                         nombre_propiedad='Departamento Centro', ciudad='Quito', provincia='Pichincha',
                                         parroquia='Iñaquito', calle_principal='Av. Amazonas', calle_secundaria='Naciones Unidas',
                                         identificador='PREDIO:123456')
        casa = Propiedad.objects.create(estado=activa, tipo_inmueble=tip('Casa'), usuario=prop_u,
                                        nombre_propiedad='Casa de Playa', ciudad='Salinas', provincia='Santa Elena',
                                        identificador='CATASTRAL:24-01-03-005')
        local = Propiedad.objects.create(estado=activa, tipo_inmueble=tip('Local comercial'), usuario=prop_u,
                                         nombre_propiedad='Local Plaza Norte', ciudad='Guayaquil', provincia='Guayas')
        srv_prop.registrar_inicial(depto, mod('Tradicional'), inicio)
        srv_prop.registrar_inicial(casa, mod('Temporal'), inicio)
        srv_prop.registrar_inicial(local, mod('Tradicional'), inicio)

        p1 = Persona.objects.create(ci_ruc='1712345678', nombre_persona='Marta', apellido='Ortiz', email='marta@correo.test')
        e1 = UsuarioExterno.objects.create(persona=p1)
        TelefonoUsuarioExterno.objects.create(persona=p1, telefono='0991112233')
        inquilino = Inquilino.objects.create(usuario_externo=e1)
        p2 = Persona.objects.create(ci_ruc='0912345678', nombre_persona='Inmobiliaria', apellido='Costa Azul', email='info@costaazul.test')
        e2 = UsuarioExterno.objects.create(persona=p2)
        admin_ext = AdministradorExterno.objects.create(usuario_externo=e2)

        c_arr = srv_contratos.registrar_contrato('arrendamiento', depto, SimpleUploadedFile('contrato_arrendamiento.pdf', pdf_minimo('Contrato de arrendamiento (demo)')), {
            'fecha_firma': inicio, 'fecha_inicio': inicio, 'fecha_fin': hoy + datetime.timedelta(days=20), 'dias_alerta': 30,
            'inquilino': inquilino, 'garantia': Decimal('450'), 'pago_mensual': Decimal('450'), 'dia_pago': 5})
        srv_contratos.registrar_contrato('administracion', casa, SimpleUploadedFile('contrato_administracion.pdf', pdf_minimo('Contrato de administración (demo)')), {
            'fecha_firma': inicio, 'fecha_inicio': inicio, 'fecha_fin': hoy + datetime.timedelta(days=330), 'dias_alerta': 60,
            'administrador': admin_ext, 'porcentaje_comision': 25, 'penalizacion': Decimal('500')})
        from apps.nucleo.models import ContratoArrendamiento
        ca = ContratoArrendamiento.objects.get(contrato=c_arr)

        dia = hoy.replace(day=min(hoy.day, 5)) if hoy.day >= 1 else hoy
        srv_mov.registrar_pago_canon(prop_u, ca, dia, Decimal('200'))                      # pago parcial
        srv_mov.registrar_pago_canon(prop_u, ca, hoy, Decimal('300'), aplicar_excedente=True)  # completa y deja 50 a favor
        egr = lambda n: Categoria.objects.get(entidad_categoria='EGRESO', nombre_categoria=n)  # noqa: E731
        srv_mov.registrar_movimiento(prop_u, depto, 'EGRESO', egr('Alícuota condominial'), hoy, Decimal('45.50'), 'Alícuota del mes')
        srv_mov.registrar_movimiento(prop_u, depto, 'EGRESO', egr('Reparación o mantenimiento'), hoy, Decimal('80'), 'Cambio de cerradura')
        srv_mov.registrar_movimiento(prop_u, local, 'EGRESO', egr('Luz'), hoy, Decimal('30'), 'Planilla de luz')

        cat = lambda n: Categoria.objects.get(entidad_categoria='INVENTARIO', nombre_categoria=n)  # noqa: E731
        est = lambda n: Estado.objects.get(entidad_estados='ITEM', nombre_estado=n)  # noqa: E731
        for desc, c, cant, val, e in [('Cama queen', 'Mobiliario', 2, '320', 'Bueno'), ('Refrigeradora', 'Equipamiento', 1, '650', 'Nuevo'),
                                      ('Televisor 42"', 'Equipamiento', 1, '280', 'Regular')]:
            srv_inventario.registrar_item(prop_u, casa, {'descripcion': desc, 'categoria': cat(c), 'cantidad': cant,
                                                         'valor_unitario': Decimal(val), 'estado': est(e), 'fecha_registro': hoy,
                                                         'fecha_adquisicion': inicio})
        self.stdout.write(self.style.SUCCESS(
            f'Datos de demostración creados. Usuarios: propietario@swgi.test, contador@swgi.test, admin@swgi.test — contraseña: {clave}'))
