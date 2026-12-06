import datetime
import tempfile
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from apps.nucleo.models import (AdministradorExterno, Categoria, Estado, Inquilino, ModalidadRenta, Persona, Propiedad,
                                Rol, TipoInmueble, Usuario, UsuarioExterno)
from apps.nucleo.registros import registrar_autorizacion, registrar_titular_externo
from apps.propiedades import servicios as srv_prop

CLAVE = 'Clave-de-prueba-123'
PDF = b'%PDF-1.7\n%prueba\n' + b'0' * 50


def pdf(nombre='contrato.pdf'):
    return SimpleUploadedFile(nombre, PDF, content_type='application/pdf')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix='swgi_test_'), IA_PROVEEDOR='ninguno')   # las pruebas nunca llaman a la IA real
class BaseSWGI(TestCase):
    """Datos mínimos: tres usuarios (uno por rol), una propiedad tradicional y otra temporal."""

    def setUp(self):
        mk = lambda email, rol: Usuario.objects.create_user(email, CLAVE, nombre_usuario=email.split('@')[0], rol=Rol.objects.get(nombre_roles=rol))  # noqa: E731
        self.prop = mk('prop@t.test', 'Propietario')
        self.cont = mk('cont@t.test', 'Contador/Asistente')
        registrar_autorizacion(self.prop, self.cont.pk, True)
        self.admin = mk('admin@t.test', 'Administrador del sistema')
        activa = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Activa')
        self.hoy = datetime.date.today()
        inicio = self.hoy.replace(day=1) - datetime.timedelta(days=60)
        self.depto = Propiedad.objects.create(estado=activa, tipo_inmueble=TipoInmueble.objects.get(nombre_tipo='Departamento'),
                                              usuario=self.prop, nombre_propiedad='Depto Test')
        self.casa = Propiedad.objects.create(estado=activa, tipo_inmueble=TipoInmueble.objects.get(nombre_tipo='Casa'),
                                             usuario=self.prop, nombre_propiedad='Casa Test')
        srv_prop.registrar_inicial(self.depto, ModalidadRenta.objects.get(nombre_modalidad='Tradicional'), inicio)
        srv_prop.registrar_inicial(self.casa, ModalidadRenta.objects.get(nombre_modalidad='Temporal'), inicio)
        e1 = UsuarioExterno.objects.create(persona=Persona.objects.create(ci_ruc='1111111111', nombre_persona='Inquilino', apellido='Test'))
        registrar_titular_externo(self.prop, e1.pk, self.prop.pk)
        self.inquilino = Inquilino.objects.create(usuario_externo=e1)
        e2 = UsuarioExterno.objects.create(persona=Persona.objects.create(ci_ruc='2222222222', nombre_persona='Admin', apellido='Externo'))
        registrar_titular_externo(self.prop, e2.pk, self.prop.pk)
        self.adm_ext = AdministradorExterno.objects.create(usuario_externo=e2)

    def entrar(self, usuario):
        self.client.logout()
        assert self.client.login(username=usuario.email_usuario, password=CLAVE)
        if usuario == self.cont:
            sesion = self.client.session
            sesion['propietario_contable_id'] = self.prop.pk
            sesion.save()

    def contrato_arr(self, canon='450'):
        from apps.contratos import servicios as sc
        from apps.nucleo.models import ContratoArrendamiento
        c = sc.registrar_contrato('arrendamiento', self.depto, pdf(), {
            'fecha_firma': self.hoy - datetime.timedelta(days=30), 'fecha_inicio': self.hoy - datetime.timedelta(days=30),
            'fecha_fin': self.hoy + datetime.timedelta(days=335), 'dias_alerta': 30, 'inquilino': self.inquilino,
            'garantia': Decimal(canon), 'pago_mensual': Decimal(canon), 'dia_pago': 5})
        return ContratoArrendamiento.objects.get(contrato=c)

    def contrato_adm(self, pct=25, penalizacion='500'):
        from apps.contratos import servicios as sc
        from apps.nucleo.models import ContratoAdministracion
        c = sc.registrar_contrato('administracion', self.casa, pdf(), {
            'fecha_firma': self.hoy - datetime.timedelta(days=400), 'fecha_inicio': self.hoy - datetime.timedelta(days=400),
            'fecha_fin': self.hoy + datetime.timedelta(days=300), 'dias_alerta': 60, 'administrador': self.adm_ext,
            'porcentaje_comision': pct, 'penalizacion': Decimal(penalizacion)})
        return ContratoAdministracion.objects.get(contrato=c)

    @staticmethod
    def cat(entidad, nombre):
        return Categoria.objects.get(entidad_categoria=entidad, nombre_categoria=nombre)
