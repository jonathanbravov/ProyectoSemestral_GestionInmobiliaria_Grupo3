from decimal import Decimal

from django.urls import reverse
from django.utils.timezone import localdate

from apps.inventario import servicios
from apps.nucleo.models import AccionAuditoria, MovimientoFinanciero
from .base import BaseSWGI


class TestReposicionModeloOriginal(BaseSWGI):
    def registrar_baja(self, propiedad):
        self.entrar(self.prop)
        bien = servicios.registrar_item(self.prop, propiedad, {
            'descripcion': 'Cama', 'categoria': self.cat('INVENTARIO', 'Mobiliario'),
            'cantidad': 2, 'valor_unitario': Decimal('40'), 'estado': servicios.estado('Nuevo'),
            'fecha_incorporacion': localdate(),
        })
        servicios.cambiar_estado(self.prop, bien, servicios.estado(servicios.BAJA), 'Dañada')
        return bien

    def datos(self, bien):
        return {'descripcion': 'Cama de reemplazo', 'categoria': bien.categoria_id,
                'cantidad': '2', 'valor_unitario': '37.50', 'fecha_incorporacion': localdate()}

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
