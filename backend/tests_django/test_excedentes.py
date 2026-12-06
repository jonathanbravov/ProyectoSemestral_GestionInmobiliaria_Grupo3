from decimal import Decimal
from unittest.mock import patch

from django.urls import reverse
from django.utils.timezone import localdate

from apps.movimientos import servicios
from apps.nucleo.models import MovimientoFinanciero
from .base import BaseSWGI


class TestExcedentes(BaseSWGI):
    def test_prohibe_excedente_sin_decision_y_devolucion_es_exacta(self):
        self.entrar(self.prop)
        contrato = self.contrato_arr('450')
        hoy = localdate()
        datos = {'contrato': contrato.pk, 'fecha_pago': hoy, 'importe_pagado': '500'}
        url = reverse('movimientos:pago_canon')
        previa = self.client.get(reverse('movimientos:resumen_canon'), {
            'contrato': contrato.pk, 'fecha': hoy, 'importe': '500',
        })
        self.assertEqual(previa.json()['excedente'], '50.00')
        self.assertContains(self.client.post(url, datos), 'Elige saldo a favor o devolución')
        self.assertFalse(MovimientoFinanciero.objects.exists())
        r = self.client.post(url, dict(datos, tratamiento='DEVOLUCION'), follow=True)
        self.assertContains(r, 'Excedente asignado a devolución')
        from apps.nucleo.models import PagoArrendamiento
        pago = PagoArrendamiento.objects.get()
        self.assertEqual(servicios.pendiente_devolucion(pago), Decimal('50'))
        devolucion = reverse('movimientos:devolucion')
        self.assertContains(self.client.get(devolucion), 'Excedente pendiente a devolver')
        self.client.post(devolucion, {'pago': pago.pk, 'fecha': hoy, 'monto': '999'})
        egreso = MovimientoFinanciero.objects.get(tipo_movimiento='EGRESO')
        self.assertEqual(egreso.monto, Decimal('50'))
        self.assertEqual(servicios.pendiente_devolucion(pago), Decimal('0'))
        self.client.post(devolucion, {'pago': pago.pk, 'fecha': hoy})
        self.assertEqual(MovimientoFinanciero.objects.filter(tipo_movimiento='EGRESO').count(), 1)

    def test_saldo_del_mes_anterior_reduce_el_efectivo(self):
        contrato = self.contrato_arr('450')
        hoy = localdate()
        de = hoy.replace(day=1)
        from datetime import timedelta
        siguiente = (de + timedelta(days=32)).replace(day=1)
        pago, _ = servicios.registrar_pago_canon(self.prop, contrato, hoy, Decimal('500'), tratamiento='SALDO')
        self.assertEqual(servicios.pendiente_devolucion(pago), 0)
        with patch('apps.movimientos.servicios.localdate', return_value=siguiente):
            pre = servicios.resumen_canon(contrato, siguiente, Decimal('400'))
            self.assertEqual(pre['pendiente_en_efectivo'], Decimal('400'))
            otro, reparto = servicios.registrar_pago_canon(self.prop, contrato, siguiente, Decimal('400'), aplicar_saldo=True)
        self.assertEqual(reparto['saldo_aplicado'], Decimal('50'))
        self.assertEqual(otro.movimiento.monto, Decimal('400'))
