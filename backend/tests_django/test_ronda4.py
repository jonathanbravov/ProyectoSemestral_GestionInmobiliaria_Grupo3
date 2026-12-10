from decimal import Decimal
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils.timezone import localdate

from apps.movimientos import servicios
from apps.nucleo.models import PagoArrendamiento
from apps.nucleo.servicios.ia import CAMPOS_VACIOS

from .base import BaseSWGI


class TestPagoMensual(BaseSWGI):
    def setUp(self):
        super().setUp()
        self.entrar(self.prop)
        self.contrato = self.contrato_arr()
        self.hoy = localdate()

    def pagar_canon(self, importe):
        return servicios.registrar_pago_canon(self.prop, self.contrato, self.hoy, Decimal(importe))

    def test_pago_total_se_detecta_sin_importe_y_rechaza_otro_cobro(self):
        self.pagar_canon('450')
        seleccion = {'contrato': self.contrato.pk, 'fecha': self.hoy}
        previa = self.client.get(reverse('movimientos:resumen_canon'), seleccion)
        self.assertEqual(previa.status_code, 400)
        self.assertIn('ya está pagado', previa.json()['error'])
        datos = {'contrato': self.contrato.pk, 'fecha_pago': self.hoy,
                 'importe_pagado': '900', 'tratamiento': 'SALDO'}
        url = reverse('movimientos:pago_canon')
        self.assertContains(self.client.post(url, datos), 'ya está pagado')
        sugerencia = dict(CAMPOS_VACIOS, fecha=self.hoy, importe=Decimal('900'),
                          sentido='INGRESO', tipo_documento='COMPROBANTE_PAGO', origen='gemini')
        with patch('apps.movimientos.views.ia.extraer_datos', return_value=sugerencia):
            self.client.post(reverse('movimientos:nuevo'), {'archivo': SimpleUploadedFile('pago.pdf', b'%PDF-1.7 prueba')})
        token = self.client.session['doc_pendiente']['token']
        self.assertContains(self.client.post(url, {**datos, 'documento_pendiente': token}), 'ya está pagado')
        self.assertEqual(PagoArrendamiento.objects.count(), 1)
        self.assertEqual(self.client.session['doc_pendiente']['token'], token)

    def test_pago_parcial_muestra_saldo_y_se_puede_completar(self):
        self.pagar_canon('200')
        previa = self.client.get(reverse('movimientos:resumen_canon'),
                                 {'contrato': self.contrato.pk, 'fecha': self.hoy})
        self.assertEqual(previa.status_code, 200)
        self.assertEqual(Decimal(previa.json()['pendiente_antes']), Decimal('250.00'))
        self.pagar_canon('250')
        self.assertEqual(PagoArrendamiento.objects.count(), 2)

    def test_contrasena_se_guarda_con_hash(self):
        from django.contrib.auth.hashers import identify_hasher
        from .base import CLAVE

        self.assertNotEqual(self.prop.password, CLAVE)
        self.assertTrue(identify_hasher(self.prop.password).algorithm)
        self.assertTrue(self.prop.check_password(CLAVE))
