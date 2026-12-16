from decimal import Decimal

from apps.nucleo.models import Devolucion

from django.urls import reverse
from django.utils.timezone import localdate

from apps.movimientos import servicios
from apps.nucleo.models import Usuario
from apps.nucleo.templatetags.swgi_extras import descripcion_visible

from .base import BaseSWGI, CLAVE


class TestRecibosLista(BaseSWGI):
    def setUp(self):
        super().setUp()
        hoy = localdate()
        self.hoy = hoy
        self.pago, _ = servicios.registrar_pago_canon(
            self.prop, self.contrato_arr(), hoy, Decimal('500'), tratamiento='DEVOLUCION')
        self.recibo = reverse('movimientos:recibo', args=[self.pago.pk])
        self.lista = reverse('movimientos:lista')
        self.consulta = f'?desde_propiedad={self.depto.pk}'
        self.entrar(self.prop)

    def test_canon_y_devolucion_enlazan_al_recibo_original_incluso_anulados(self):
        inicial = self.client.get(self.lista + self.consulta)
        self.assertContains(inicial, 'Excedente por devolver:')
        self.assertContains(inicial, '50,00')
        dev = servicios.registrar_devolucion(self.prop, self.pago, self.hoy)
        for anulados in (False, True):
            if anulados:
                servicios.anular_movimiento(self.prop, dev, 'Prueba devolución')
                servicios.anular_movimiento(self.prop, self.pago.movimiento, 'Prueba cobro')
            respuesta = self.client.get(self.lista + self.consulta)
            self.assertContains(respuesta, f'href="{self.recibo}{self.consulta}">', count=2)
            self.assertContains(respuesta, 'Ver recibo</a>', count=2)
            self.assertNotContains(respuesta, 'Excedente por devolver:')
            if anulados:
                self.assertContains(respuesta, '>Anulado</span>', count=2)
            self.assertNotContains(respuesta, '[devolucion_pago=')
            self.assertNotContains(respuesta, '[reembolso_pendiente=')
            recibo = self.client.get(self.recibo + self.consulta)
            self.assertContains(recibo, f'Recibo {self.pago.numero_recibo}')
            self.assertContains(recibo, self.lista + self.consulta + '&amp;anio=')
        dev.refresh_from_db()
        self.pago.movimiento.refresh_from_db()
        self.pago.refresh_from_db()
        self.assertEqual(Devolucion.objects.get(movimiento=dev).pago_arrendamiento_id, self.pago.pk)
        self.assertEqual(self.pago.reembolso, Decimal('50.00'))
        self.assertNotIn('[devolucion_pago=', dev.descripcion_movimiento)

    def test_sin_pago_y_con_referencias_invalidas(self):
        categoria = self.cat('EGRESO', servicios.CAT_DEVOLUCION)
        for monto, descripcion in enumerate(('Sin referencia', 'Inválida [devolucion_pago=no]',
                                             'Fuera de rango [devolucion_pago=9999999999]',
                                             'Pago inexistente [devolucion_pago=2147483647]',
                                             f'Otra propiedad [devolucion_pago={self.pago.pk}]'), 1):
            propiedad = self.casa if monto == 5 else self.depto
            servicios.registrar_movimiento(self.prop, propiedad, 'EGRESO', categoria, self.hoy, Decimal(monto), descripcion)
        respuesta = self.client.get(self.lista)
        self.assertContains(respuesta, 'Ver recibo', count=1)
        self.assertContains(respuesta, 'Sin referencia')
        self.assertNotContains(respuesta, '[devolucion_pago=')

    def test_permiso_y_propiedad(self):
        ajeno = Usuario.objects.create_user('ajeno@t.test', CLAVE, rol=self.prop.rol)
        self.entrar(ajeno)
        self.assertNotContains(self.client.get(self.lista), 'Ver recibo')
        self.assertEqual(self.client.get(self.recibo + self.consulta).status_code, 404)
        self.entrar(self.admin)
        self.assertNotContains(self.client.get(self.lista), 'Ver recibo', status_code=403)
        self.assertEqual(self.client.get(self.recibo).status_code, 403)

    def test_filtro_marcas(self):
        for valor in (None, ''):
            self.assertEqual(descripcion_visible(valor), '')
        self.assertEqual(descripcion_visible(
            ' Canon  [devolucion_pago=9] de [saldo_aplicado=20] diciembre [reembolso_pendiente=50.00]  '),
            'Canon de diciembre')
