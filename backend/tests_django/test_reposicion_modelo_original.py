from io import BytesIO
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils.timezone import localdate
from reportlab.pdfgen.canvas import Canvas

from apps.inventario import servicios
from apps.nucleo.servicios import documentos
from apps.nucleo.models import AccionAuditoria, MovimientoFinanciero
from .base import BaseSWGI


class TestReposicionModeloOriginal(BaseSWGI):
    def registrar_baja(self, propiedad):
        self.entrar(self.prop)
        bien = servicios.registrar_item(self.prop, propiedad, {
            'descripcion': 'Cama', 'categoria': self.cat('INVENTARIO', 'Mobiliario'),
            'cantidad': 2, 'valor_unitario': Decimal('40'), 'estado': servicios.estado('Nuevo'),
            'fecha_incorporacion': localdate(), 'fecha_adquisicion': localdate(),
        })
        servicios.cambiar_estado(self.prop, bien, servicios.estado(servicios.BAJA), 'Dañada')
        return bien

    def datos(self, bien):
        return {'descripcion': 'Cama de reemplazo', 'categoria': bien.categoria_id,
                'cantidad': '2', 'valor_unitario': '37.50', 'fecha_incorporacion': localdate(),
                'fecha_adquisicion': localdate()}

    def test_renta_fija_precarga_egreso_editable_y_conserva_enlace(self):
        bien = self.registrar_baja(self.depto)
        url = reverse('inventario:reponer', args=[bien.pk])
        respuesta = self.client.post(url, self.datos(bien), follow=True)
        bien.refresh_from_db()
        self.assertIsNone(bien.item_remplazo_id)
        self.assertFalse(AccionAuditoria.objects.filter(accion='REPOSICION').exists())
        self.assertFalse(MovimientoFinanciero.objects.exists())
        redireccion, estado = respuesta.redirect_chain[0]
        self.assertEqual(estado, 302)
        self.assertTrue(redireccion.startswith(reverse('movimientos:registrar') +
                                               f'?desde_propiedad={self.depto.pk}&reposicion_borrador='))
        self.assertContains(respuesta, 'Registrar y volver al inventario')
        self.assertNotContains(respuesta, f'href="{reverse("movimientos:nuevo")}?desde_propiedad={self.depto.pk}"')
        form = respuesta.context['form']
        self.assertEqual(form.initial['monto'], Decimal('75.00'))
        self.assertEqual(form.initial['categoria'].nombre_categoria, 'Reposición de inventario')
        self.assertFalse(form.fields['monto'].disabled)
        self.assertFalse(form.fields['categoria'].disabled)
        datos = {'tipo': 'INGRESO', 'propiedad': self.casa.pk, 'categoria': form.initial['categoria'].pk,
                 'monto': '', 'fecha_efectiva': localdate(), 'descripcion': 'Precio final'}
        incompleta = self.client.post(redireccion, datos)
        self.assertFormError(incompleta.context['form'], 'monto', 'Este campo es obligatorio.')
        bien.refresh_from_db()
        self.assertIsNone(bien.item_remplazo_id)
        self.assertFalse(MovimientoFinanciero.objects.exists())

        respuesta = self.client.post(redireccion, {**datos, 'monto': '70'})
        self.assertRedirects(respuesta, reverse('inventario:propiedad', args=[self.depto.pk]))
        bien.refresh_from_db()
        self.assertIsNotNone(bien.item_remplazo_id)
        self.assertTrue(AccionAuditoria.objects.filter(accion='REPOSICION').exists())
        self.assertEqual(self.client.post(redireccion, {**datos, 'monto': '70'}).status_code, 404)
        movimiento = MovimientoFinanciero.objects.get()
        self.assertEqual((movimiento.propiedad_id, movimiento.monto), (self.depto.pk, Decimal('70')))
        self.assertEqual(movimiento.tipo_movimiento, 'EGRESO')
        self.assertEqual(movimiento.categoria.nombre_categoria, 'Reposición de inventario')

    def test_renta_temporal_oculta_y_rechaza_reposicion(self):
        bien = self.registrar_baja(self.casa)
        url = reverse('inventario:reponer', args=[bien.pk])
        inventario = reverse('inventario:propiedad', args=[self.casa.pk])
        self.assertNotContains(self.client.get(inventario), url)
        respuesta = self.client.post(url, self.datos(bien), follow=True)
        self.assertContains(respuesta, servicios.REPOSICION_TEMPORAL)
        bien.refresh_from_db()
        self.assertIsNone(bien.item_remplazo_id)
        self.assertFalse(MovimientoFinanciero.objects.exists())
        with self.assertRaisesMessage(servicios.ReglaInventario, servicios.REPOSICION_TEMPORAL):
            servicios.reponer(self.prop, bien, self.datos(bien))

    def test_titulo_de_reposicion_solo_dice_egreso_y_el_numero_es_obligatorio(self):
        bien = self.registrar_baja(self.depto)
        respuesta = self.client.post(reverse('inventario:reponer', args=[bien.pk]), self.datos(bien), follow=True)
        url = respuesta.redirect_chain[0][0]
        self.assertContains(respuesta, '<h1 class="h3 mb-1">Registrar egreso</h1>')
        self.assertNotContains(respuesta, 'Registrar gasto o ingreso')
        self.assertTrue(respuesta.context['form'].fields['numero_documento'].required)      # el tipo inicial es «Factura»
        base = {'tipo': 'EGRESO', 'propiedad': self.depto.pk, 'categoria': respuesta.context['form'].initial['categoria'].pk,
                'monto': '75', 'fecha_efectiva': localdate(), 'descripcion': 'Cama', 'tipo_documento': 'FACTURA'}
        sin_numero = self.client.post(url, base)
        self.assertContains(sin_numero, 'Escribe el número de la factura o del recibo')
        bien.refresh_from_db()
        self.assertIsNone(bien.item_remplazo_id)               # sin número no se repone ni se registra el egreso
        self.assertFalse(MovimientoFinanciero.objects.exists())
        con_numero = self.client.post(url, {**base, 'numero_documento': '001-001-000321'})
        self.assertRedirects(con_numero, reverse('inventario:propiedad', args=[self.depto.pk]))
        self.assertIn('N.º 001-001-000321', MovimientoFinanciero.objects.get().descripcion_movimiento)


    def egreso_parcial(self, bien):
        r = self.client.post(reverse('inventario:reponer', args=[bien.pk]),
                             {**self.datos(bien), 'cantidad': '1'}, follow=True)
        self.assertContains(r, 'name="archivo"')
        categoria = r.context['form'].initial['categoria'].pk
        return r.redirect_chain[0][0], {'categoria': categoria, 'monto': '37.50',
                                       'fecha_efectiva': localdate(), 'tipo_documento': 'FACTURA'}

    def factura(self, texto):
        buffer = BytesIO()
        pdf = Canvas(buffer, invariant=True)
        pdf.drawString(70, 740, texto.decode())
        pdf.save()
        return SimpleUploadedFile('factura.pdf', buffer.getvalue(), content_type='application/pdf')

    def test_dos_reposiciones_distintas_con_mismo_importe_descontadas_y_con_facturas(self):
        bien = self.registrar_baja(self.depto)
        inventario = reverse('inventario:propiedad', args=[self.depto.pk])
        for indice in (1, 2):
            url, datos = self.egreso_parcial(bien)
            r = self.client.post(url, {**datos, 'numero_documento': f'001-000{indice}',
                                       'archivo': self.factura(bytes([48 + indice]))})
            self.assertRedirects(r, inventario)
            bien.refresh_from_db()
            self.assertEqual(servicios.unidades_faltantes(bien), 2 - indice)
            self.assertEqual(bien.item_remplazo.cantidad, indice)
        egresos = list(MovimientoFinanciero.objects.order_by('pk'))
        self.assertEqual([m.monto for m in egresos], [Decimal('37.50')] * 2)
        self.assertEqual(len({m.documento_id for m in egresos if m.documento_id}), 2)
        self.assertNotContains(self.client.get(inventario), reverse('inventario:reponer', args=[bien.pk]))
        self.assertRedirects(self.client.post(reverse('inventario:reponer', args=[bien.pk]), self.datos(bien)), inventario)

    def test_factura_repetida_no_consume_unidades_y_deja_adjunto_disponible(self):
        bien = self.registrar_baja(self.depto)
        url, datos = self.egreso_parcial(bien)
        self.assertEqual(self.client.post(url, {**datos, 'numero_documento': '001-001-000000001',
                                              'archivo': self.factura(b'A')}).status_code, 302)
        url, datos = self.egreso_parcial(bien)
        r = self.client.post(url, {**datos, 'numero_documento': '001-001-000000001', 'archivo': self.factura(b'B')})
        self.assertContains(r, 'ya está registrada')
        self.assertNotContains(r, 'Posible duplicado')
        self.assertContains(r, 'name="archivo"')
        bien.refresh_from_db()
        self.assertEqual(servicios.unidades_faltantes(bien), 1)
        self.assertEqual(MovimientoFinanciero.objects.count(), 1)
        r = self.client.post(url, {**datos, 'numero_documento': '001-001-000000002', 'archivo': self.factura(b'A')})
        self.assertContains(r, 'Este mismo archivo')
        bien.refresh_from_db()
        self.assertEqual(servicios.unidades_faltantes(bien), 1)
        self.assertEqual(MovimientoFinanciero.objects.count(), 1)

    def test_repetir_el_mismo_borrador_no_repone_otra_unidad(self):
        bien = self.registrar_baja(self.depto)
        url, datos = self.egreso_parcial(bien)
        borrador = self.client.session[servicios.SESION_REPOSICION]
        self.assertEqual(self.client.post(url, {**datos, 'numero_documento': '001-001-000000001'}).status_code, 302)
        sesion = self.client.session
        sesion[servicios.SESION_REPOSICION] = borrador
        sesion.save()
        self.assertContains(self.client.post(url, {**datos, 'numero_documento': '001-001-000000002'}),
                            'Esta reposición ya fue confirmada.')
        bien.refresh_from_db()
        self.assertEqual(servicios.unidades_faltantes(bien), 1)
        self.assertEqual(MovimientoFinanciero.objects.count(), 1)

    def test_adjunto_de_egreso_manual_sigue_visible_ante_coincidencia(self):
        from apps.movimientos import servicios as servicios_mov
        self.entrar(self.prop)
        categoria = self.cat('EGRESO', 'Luz')
        hoy = localdate()
        servicios_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', categoria, hoy, Decimal('30'))
        url = reverse('movimientos:registrar')
        datos = {'tipo': 'EGRESO', 'propiedad': self.depto.pk, 'categoria': categoria.pk,
                 'monto': '30', 'fecha_efectiva': hoy, 'tipo_documento': 'FACTURA', 'numero_documento': '001-001-000000003'}
        r = self.client.post(url, {**datos, 'archivo': self.factura(b'original')})
        self.assertContains(r, 'Posible duplicado')
        self.assertContains(r, 'name="archivo"')
        self.assertEqual(MovimientoFinanciero.objects.count(), 1)
        r = self.client.post(url, {**datos, 'confirmacion_duplicado': r.context['confirmacion_duplicado'],
                                  'documento_pendiente': r.context['pend']['token'],
                                  'archivo': self.factura(b'reemplazo')})
        self.assertContains(r, 'Posible duplicado')
        self.assertContains(r, 'name="archivo"')
        r = self.client.post(url, {**datos, 'confirmacion_duplicado': r.context['confirmacion_duplicado'],
                                  'documento_pendiente': r.context['pend']['token']})
        self.assertEqual(r.status_code, 302)
        movimiento = MovimientoFinanciero.objects.latest('pk')
        self.assertEqual(documentos.ruta_absoluta(movimiento.documento).read_bytes(), self.factura(b'reemplazo').read())
