from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.urls import reverse
from django.utils.timezone import localdate

from apps.nucleo.models import Contrato, Documento
from .base import BaseSWGI, CLAVE, pdf


class TestRevisionContrato(BaseSWGI):
    def test_exige_confirmar_y_conserva_inmutable_el_contrato(self):
        self.entrar(self.prop)
        url = reverse('contratos:crear', args=['arrendamiento'])
        self.assertContains(self.client.get(url), 'pdf-revision')
        self.assertContains(self.client.get(url), 'la información de este contrato no se podrá modificar')
        hoy = localdate()
        datos = {'propiedad': self.depto.pk, 'fecha_firma': hoy, 'fecha_inicio': hoy,
                 'fecha_fin': hoy + timedelta(days=90), 'inquilino': self.inquilino.pk,
                 'garantia': 100, 'pago_mensual': 350, 'dia_pago': 5}
        r = self.client.post(url, dict(datos, archivo=pdf()))
        self.assertContains(r, 'Revisa y confirma el resumen', count=1)       # INC-12: el aviso sale una sola vez
        self.assertFalse(Documento.objects.exists())
        r = self.client.post(url, dict(datos, confirmar_resumen='true', archivo=pdf()))
        contrato = Contrato.objects.get()
        detalle = reverse('contratos:detalle', args=[contrato.pk])
        self.assertRedirects(r, detalle)
        self.assertNotContains(self.client.get(detalle), 'Corregir datos')
        self.assertEqual(self.client.post(f'/contratos/{contrato.pk}/corregir/').status_code, 404)
        self.assertContains(self.client.get(detalle), 'Renovar o modificar condiciones')

    def test_rechaza_firma_futura_y_modalidad_inicial_futura(self):
        self.entrar(self.prop)
        hoy = localdate()
        manana = hoy + timedelta(days=1)
        datos = {'propiedad': self.depto.pk, 'fecha_firma': manana, 'fecha_inicio': manana,
                 'fecha_fin': hoy + timedelta(days=90), 'inquilino': self.inquilino.pk,
                 'garantia': 100, 'pago_mensual': 350, 'dia_pago': 5,
                 'confirmar_resumen': 'true', 'archivo': pdf()}
        self.assertContains(self.client.post(reverse('contratos:crear', args=['arrendamiento']), datos),
                            'La fecha de firma no puede ser futura.')

    def test_admin_no_cambia_rol_propio_y_recuperacion_por_consola(self):
        self.entrar(self.admin)
        url = reverse('usuario_editar', args=[self.admin.pk])
        self.assertContains(self.client.get(url), 'No puedes cambiar tu propio rol.')
        # El formulario exige nombre, apellido y nombre de usuario; el rol enviado se ignora para la propia cuenta.
        self.assertRedirects(self.client.post(url, {'nombre': 'Admin', 'apellido': 'Sistema', 'usuario': self.admin.nombre_usuario,
                             'email': self.admin.email_usuario, 'rol': self.cont.rol_id}), reverse('usuarios_lista'))
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol.nombre_roles, 'Administrador del sistema')
        self.admin.rol = self.cont.rol
        self.admin.save(update_fields=['rol'])
        salida = StringIO()
        call_command('recuperar_admin', self.admin.email_usuario, stdout=salida)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol.nombre_roles, 'Administrador del sistema')
        self.assertTrue(self.admin.check_password(CLAVE))
