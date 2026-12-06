from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils.timezone import localdate

from apps.inventario import servicios as inventario
from apps.nucleo.models import MovimientoFinanciero
from .base import BaseSWGI


class TestFlujoContextual(BaseSWGI):
    def setUp(self):
        super().setUp()
        self.entrar(self.prop)
        self.flujo = f'?desde_propiedad={self.depto.pk}'

    def test_baja_parcial_conserva_unidades_fecha_e_historial(self):
        hoy = localdate()
        datos = {
            'descripcion': 'Camas ficticias', 'cantidad': 5, 'valor_unitario': Decimal('40'),
            'categoria': self.cat('INVENTARIO', 'Mobiliario'), 'estado': inventario.estado('Nuevo'),
            'fecha_incorporacion': hoy - timedelta(days=3),
        }
        with self.assertRaises(inventario.ReglaInventario):
            inventario.registrar_item(self.prop, self.depto, dict(datos, fecha_incorporacion=hoy + timedelta(days=1)))
        bien = inventario.registrar_item(self.prop, self.depto, datos)
        baja = inventario.estado(inventario.BAJA)
        with self.assertRaises(inventario.ReglaInventario):
            inventario.cambiar_estado(self.prop, bien, baja, cantidad_baja=6)
        retirada = inventario.cambiar_estado(self.prop, bien, baja, 'Daño de prueba', cantidad_baja=2)
        bien.refresh_from_db()
        self.assertEqual((bien.cantidad, retirada.cantidad), (3, 2))
        self.assertEqual(retirada.item_origen_id, bien.pk)
        self.assertEqual(bien.fecha_registro, hoy)
        self.assertEqual(retirada.fecha_incorporacion, datos['fecha_incorporacion'])
        self.assertEqual(inventario.valor_total_activo(self.depto), Decimal('120'))

    def test_documento_y_movimiento_conservan_propiedad(self):
        url = reverse('movimientos:nuevo') + self.flujo
        respuesta = self.client.post(url, {'archivo': SimpleUploadedFile('prueba.pdf', b'%PDF-1.4 prueba')})
        registro = reverse('movimientos:registrar') + self.flujo
        self.assertRedirects(respuesta, registro, fetch_redirect_response=False)
        respuesta = self.client.get(registro)
        self.assertTrue(respuesta.context['form'].fields['propiedad'].disabled)
        vista = self.client.get(reverse('movimientos:documento_vista_previa') + self.flujo)
        self.assertEqual(vista.status_code, 200)
        b''.join(vista.streaming_content)
        self.assertEqual(self.client.get(reverse('movimientos:documento_vista_previa')).status_code, 404)
        datos = {'propiedad': self.casa.pk, 'tipo': 'EGRESO', 'categoria': self.cat('EGRESO', 'Luz').pk,
                 'monto': '20', 'fecha_efectiva': localdate() + timedelta(days=1)}
        respuesta = self.client.post(registro, datos)
        self.assertContains(respuesta, 'no puede ser posterior a hoy')
        self.assertFalse(MovimientoFinanciero.objects.exists())
        datos['fecha_efectiva'] = localdate() - timedelta(days=1)
        respuesta = self.client.post(registro, datos)
        fecha = datos['fecha_efectiva']
        lista = reverse('movimientos:lista') + f'?anio={fecha.year}&mes={fecha.month}&desde_propiedad={self.depto.pk}'
        self.assertRedirects(respuesta, lista, fetch_redirect_response=False)
        self.assertEqual(MovimientoFinanciero.objects.get().propiedad_id, self.depto.pk)
        global_form = self.client.get(reverse('movimientos:registrar')).context['form']
        self.assertFalse(global_form.fields['propiedad'].disabled)
        self.assertIsNone(global_form['propiedad'].value())

    def test_regreso_y_modalidad_renderizan(self):
        ficha = reverse('propiedades:ficha', args=[self.depto.pk])
        inventario_url = reverse('inventario:propiedad', args=[self.depto.pk])
        self.assertContains(self.client.get(inventario_url), f'href="{ficha}">Regresar a la ficha')
        pagina = self.client.get(ficha)
        self.assertContains(pagina, reverse('movimientos:lista') + self.flujo)
        self.assertNotContains(pagina, reverse('movimientos:nuevo') + self.flujo)
        self.assertNotContains(pagina, reverse('inventario:nuevo_item', args=[self.depto.pk]))
        self.assertContains(self.client.get(reverse('movimientos:nuevo') + self.flujo), 'dialogo-lectura')
        self.assertContains(self.client.get(reverse('propiedades:modalidad', args=[self.depto.pk])), 'swgi-opciones')

    def test_regreso_de_contraparte_al_contrato_contextual(self):
        contrato = reverse('contratos:crear', args=['arrendamiento']) + f'?propiedad={self.depto.pk}'
        nueva = reverse('personas:nueva') + f'?contrato=arrendamiento&propiedad={self.depto.pk}'
        self.assertContains(self.client.get(contrato), 'Registrar inquilino')
        self.assertContains(self.client.get(nueva), f'href="{contrato}">Regresar')

    def test_pestanas_y_categorias_conservan_la_propiedad(self):
        """Al ir de Movimientos a Categorías y volver, se sigue viendo solo la propiedad con la que se trabajaba."""
        from apps.movimientos import servicios as srv_mov
        from apps.nucleo.models import Categoria
        categoria, _ = Categoria.objects.get_or_create(entidad_categoria='EGRESO', nombre_categoria='Prueba de pestañas')
        srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', categoria, localdate(), Decimal('10'), 'del depto')
        srv_mov.registrar_movimiento(self.prop, self.casa, 'EGRESO', categoria, localdate(), Decimal('20'), 'de la casa')
        lista, cats = reverse('movimientos:lista'), reverse('movimientos:categorias')

        pagina = self.client.get(lista + self.flujo)
        self.assertEqual([m.propiedad_id for m in pagina.context['movs']], [self.depto.pk])
        self.assertContains(pagina, f'href="{cats}{self.flujo}"')           # la pestaña Categorías lleva la propiedad

        pagina = self.client.get(cats + self.flujo)
        self.assertEqual(pagina.context['propiedad_flujo'], self.depto)
        self.assertContains(pagina, f'href="{lista}{self.flujo}"')          # la pestaña Movimientos la devuelve
        self.assertContains(pagina, f'{reverse("movimientos:categoria_editar", args=[categoria.pk])}{self.flujo}')

        # crear, editar y eliminar categorías no hacen perder la propiedad
        r = self.client.post(cats + self.flujo, {'entidad': 'EGRESO', 'nombre': 'Jardinería', 'descripcion': ''})
        self.assertRedirects(r, cats + self.flujo, fetch_redirect_response=False)
        nueva = Categoria.objects.get(entidad_categoria='EGRESO', nombre_categoria='Jardinería')
        r = self.client.post(reverse('movimientos:categoria_editar', args=[nueva.pk]) + self.flujo,
                             {'nombre': 'Jardín', 'descripcion': ''})
        self.assertRedirects(r, cats + self.flujo, fetch_redirect_response=False)
        r = self.client.post(reverse('movimientos:categoria_eliminar', args=[nueva.pk]) + self.flujo)
        self.assertRedirects(r, cats + self.flujo, fetch_redirect_response=False)

        # sin contexto de propiedad, las pestañas no agregan nada
        self.assertContains(self.client.get(cats), f'href="{lista}"')
        self.assertEqual(len(self.client.get(lista).context['movs']), 2)



    def test_guardar_extraccion_de_otro_mes_y_mostrar_el_registro(self):
        fecha = localdate().replace(day=1) - timedelta(days=1)
        sugerencia = {'origen': 'gemini', 'importe': Decimal('22.50'), 'fecha': fecha,
                      'descripcion': 'Comprobante ficticio', 'sentido': 'EGRESO',
                      'tipo_documento': 'FACTURA', 'categoria': 'Luz'}
        carga = reverse('movimientos:nuevo') + self.flujo
        with patch('apps.movimientos.views.ia.extraer_datos', return_value=sugerencia):
            respuesta = self.client.post(carga, {'archivo': SimpleUploadedFile('ia.pdf', b'%PDF-1.4 ficcion')})
        revision = reverse('movimientos:registrar') + self.flujo
        self.assertRedirects(respuesta, revision, fetch_redirect_response=False)
        pagina = self.client.get(revision)
        token = pagina.context['pend']['token']
        self.assertContains(pagina, f'name="documento_pendiente" value="{token}"')
        self.assertEqual(MovimientoFinanciero.objects.count(), 0)

        form = pagina.context['form']
        datos = {campo: form[campo].value() for campo in ('tipo', 'categoria', 'fecha_efectiva', 'monto', 'descripcion', 'tipo_documento')}
        datos['documento_pendiente'] = token
        sin_categoria = self.client.post(revision, dict(datos, categoria=''))
        self.assertContains(sin_categoria, 'El movimiento todavía no se ha guardado.')
        self.assertFalse(MovimientoFinanciero.objects.exists())
        self.assertEqual(self.client.get(revision).context['pend']['token'], token)

        respuesta = self.client.post(revision, datos, follow=True)
        esperado = reverse('movimientos:lista') + f'?anio={fecha.year}&mes={fecha.month}&desde_propiedad={self.depto.pk}'
        self.assertEqual(respuesta.redirect_chain, [(esperado, 302)])
        self.assertContains(respuesta, 'Movimiento registrado con su documento')
        movimiento = MovimientoFinanciero.objects.get()
        self.assertIn(movimiento, respuesta.context['movs'])
        self.assertEqual(movimiento.propiedad_id, self.depto.pk)
        self.assertEqual(movimiento.fecha_efectiva, fecha)
        self.assertIsNotNone(movimiento.documento_id)
        self.assertNotIn('doc_pendiente', self.client.session)

        repetido = self.client.post(revision, dict(datos, permitir_duplicado='on'))
        self.assertContains(repetido, 'El documento de esta revisión ya no está disponible')
        self.assertEqual(MovimientoFinanciero.objects.count(), 1)
