from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils.timezone import localdate

from apps.inventario import servicios as inv
from apps.movimientos import servicios as mov
from apps.nucleo.models import AdministradorExterno, Inquilino, MovimientoFinanciero, Propiedad
from apps.nucleo.servicios.ia import IAError
from apps.propiedades.territorio import ECUADOR

from .base import BaseSWGI


class TestValidacionesCR04(BaseSWGI):
    def setUp(self):
        super().setUp()
        self.entrar(self.prop)

    def test_territorio_y_duplicado_normalizado(self):
        self.assertEqual(len(ECUADOR), 24)
        url = reverse('propiedades:crear')
        datos = {'nombre_propiedad': 'Nueva casa', 'tipo_inmueble': self.depto.tipo_inmueble_id,
                 'modalidad': 1, 'provincia': 'Pichincha', 'ciudad': 'Distrito Metropolitano De Quito',
                 'parroquia': 'Cumbayá', 'tipo_identificador': 'predio', 'identificador': '1234567'}
        r = self.client.post(url, {**datos, 'parroquia': 'Chicán'})
        self.assertContains(r, 'Selecciona una parroquia de este cantón.')
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        self.assertEqual(Propiedad.objects.get(nombre_propiedad='Nueva casa').identificador, 'PREDIO:1234567')
        self.assertContains(self.client.post(url, {**datos, 'nombre_propiedad': 'Otra con el mismo predio'}), 'Ya hay una propiedad')
        # La misma clave como clave catastral no choca con un número de predio.
        self.assertEqual(self.client.post(url, {**datos, 'nombre_propiedad': 'Nueva casa 2', 'tipo_identificador': 'clave_catastral'}).status_code, 302)
        # El mismo propietario no puede repetir el nombre (sin importar mayúsculas ni espacios).
        r = self.client.post(url, {**datos, 'nombre_propiedad': '  NUEVA   casa ', 'identificador': '7654321'})
        self.assertContains(r, 'Ya tienes una propiedad llamada')

    def test_identificador_pide_elegir_el_tipo_primero(self):
        url = reverse('propiedades:crear')
        datos = {'nombre_propiedad': 'Casa sin tipo', 'tipo_inmueble': self.depto.tipo_inmueble_id,
                 'modalidad': 1, 'provincia': 'Pichincha', 'ciudad': 'Distrito Metropolitano De Quito',
                 'parroquia': 'Cumbayá', 'identificador': '777'}
        r = self.client.post(url, datos)
        self.assertFormError(r.context['form'], 'tipo_identificador', 'Este campo es obligatorio.')
        r = self.client.post(url, {**datos, 'tipo_identificador': 'clave_catastral', 'identificador': ''})
        self.assertFormError(r.context['form'], 'identificador', 'Este campo es obligatorio.')

    def test_calles_y_referencia_no_se_repiten_sin_importar_mayusculas(self):
        url = reverse('propiedades:crear')
        datos = {'nombre_propiedad': 'Casa calles', 'tipo_inmueble': self.depto.tipo_inmueble_id,
                 'modalidad': 1, 'provincia': 'Pichincha', 'ciudad': 'Distrito Metropolitano De Quito',
                 'parroquia': 'Cumbayá', 'tipo_identificador': 'predio', 'identificador': '9999991',
                 'calle_principal': 'Av. Amazonas', 'calle_secundaria': 'av.  AMAZONAS', 'direccion': 'Junto al parque'}
        r = self.client.post(url, datos)
        self.assertFormError(r.context['form'], 'calle_secundaria', 'No puede ser igual a la calle principal.')
        r = self.client.post(url, {**datos, 'calle_secundaria': 'Naciones Unidas', 'direccion': 'NACIONES unidas'})
        self.assertFormError(r.context['form'], 'direccion', 'No puede ser igual a la calle secundaria.')
        self.assertEqual(self.client.post(url, {**datos, 'calle_secundaria': 'Naciones Unidas'}).status_code, 302)

    def test_compra_posterior_rechazada_y_fecha_conservada(self):
        url = reverse('inventario:nuevo_item', args=[self.depto.pk])
        hoy = localdate()
        datos = {'descripcion': 'Mesa', 'categoria': self.cat('INVENTARIO', 'Mobiliario').pk,
                 'cantidad': 1, 'valor_unitario': '12.50', 'estado': inv.estado('Nuevo').pk,
                 'fecha_incorporacion': hoy - timedelta(days=2)}
        r = self.client.post(url, datos)
        self.assertFormError(r.context['form'], 'fecha_adquisicion', 'La fecha de adquisición es obligatoria.')
        r = self.client.post(url, {**datos, 'fecha_adquisicion': hoy})
        self.assertFormError(r.context['form'], 'fecha_adquisicion', 'La adquisición debe ser hoy o antes de la incorporación.')
        compra = hoy - timedelta(days=3)
        self.assertEqual(self.client.post(url, {**datos, 'fecha_adquisicion': compra}).status_code, 302)
        item = inv.items_activos(self.depto).get()
        self.assertEqual(item.fecha_adquisicion, compra)
        item.refresh_from_db()
        self.assertEqual(item.fecha_incorporacion, hoy - timedelta(days=2))   # columna items_inventario.fecha_incorporacion
        ficha = self.client.get(reverse('inventario:item', args=[item.pk]))
        self.assertContains(ficha, 'Características')
        self.assertContains(self.client.get(reverse('inventario:propiedad', args=[self.depto.pk])), reverse('inventario:item', args=[item.pk]))

    def test_administrador_contextual_precargado_sin_crear_inquilino(self):
        consulta = f'?contrato=administracion&propiedad={self.casa.pk}'
        url = reverse('personas:nueva') + consulta
        self.assertNotContains(self.client.get(url), 'name="es_inquilino"')
        r = self.client.post(url, {'nombre': 'Pedro', 'apellido': 'Paz', 'ci_ruc': '1234567890123'})
        self.assertContains(r, 'RUC de 13 que termine en 001')
        r = self.client.post(url, {'nombre': 'Pedro', 'apellido': 'Paz', 'ci_ruc': '1234567890001',
                                   'es_inquilino': 'on'}, follow=True)
        nuevo = AdministradorExterno.objects.get(usuario_externo__persona__ci_ruc='1234567890001')
        self.assertEqual(r.context['form']['administrador'].value(), nuevo.pk)
        self.assertFalse(Inquilino.objects.filter(usuario_externo=nuevo.usuario_externo).exists())
        self.assertIsNone(r.context['form']['porcentaje_comision'].value())

    def test_duplicado_requiere_una_confirmacion_del_servidor(self):
        cat = self.cat('EGRESO', 'Luz')
        hoy = localdate()
        mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', cat, hoy, Decimal('20'), 'Prueba')
        url = reverse('movimientos:registrar')
        datos = {'tipo': 'EGRESO', 'propiedad': self.depto.pk, 'categoria': cat.pk,
                 'fecha_efectiva': hoy, 'monto': '20', 'descripcion': 'Prueba'}
        r = self.client.post(url, {**datos, 'permitir_duplicado': 'on'})
        self.assertContains(r, 'Posible duplicado')
        self.assertEqual(MovimientoFinanciero.objects.count(), 1)
        token = r.context['confirmacion_duplicado']
        self.assertEqual(self.client.post(url, {**datos, 'confirmacion_duplicado': token}).status_code, 302)
        self.assertEqual(MovimientoFinanciero.objects.count(), 2)

    def test_ia_conserva_documento_y_limita_a_tres_intentos(self):
        nuevo = reverse('movimientos:nuevo')
        retry = reverse('movimientos:documento_reintentar')
        with patch('apps.movimientos.views.ia.extraer_datos', side_effect=IAError('simulado')) as lector:
            self.client.post(nuevo, {'archivo': SimpleUploadedFile('prueba.pdf', b'%PDF-1.4 prueba')})
            for _ in range(3):
                token = self.client.session['doc_pendiente']['token']
                r = self.client.post(retry, {'documento_pendiente': token}, follow=True)
        self.assertEqual(lector.call_count, 3)
        self.assertContains(r, 'Se agotaron los tres intentos')
        self.assertNotContains(r, 'Intentarlo nuevamente')

    @override_settings(SWGI_CORREO_ACTIVO=True, SWGI_SOPORTE_CORREO='soporte@example.com',
                       EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', DEFAULT_FROM_EMAIL='swgi@example.com')
    def test_soporte_y_recordatorio_sin_reenvio(self):
        r = self.client.post(reverse('soporte'), {'modulo': 'inventario', 'catalogo': 'estado_item', 'opcion': 'En reparación'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(mail.outbox[0].to, ['soporte@example.com'])
        self.assertIn('Inventario → Nuevo ítem y Cambiar estado', mail.outbox[0].body)
        self.assertIn('/catalogos/?catalogo=estado_item&nombre=En+reparaci', mail.outbox[0].body)
        r = self.client.post(reverse('soporte'), {'modulo': 'inventario', 'catalogo': 'estado_item', 'opcion': 'bueno'})
        self.assertContains(r, 'Esa opción ya está disponible')
        r = self.client.post(reverse('soporte'), {'modulo': 'propiedades', 'catalogo': 'estado_item', 'opcion': 'Otro'})
        self.assertContains(r, 'Ese campo no pertenece al módulo elegido')
        self.assertEqual(len(mail.outbox), 1)
        contrato = self.contrato_arr().contrato
        contrato.fecha_fin = localdate() + timedelta(days=7)
        contrato.save(update_fields=['fecha_fin'])
        call_command('enviar_alertas_contratos')
        call_command('enviar_alertas_contratos')
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[1].to, [self.prop.email_usuario])
