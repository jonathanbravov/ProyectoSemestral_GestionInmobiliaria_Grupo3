"""Importes de la IA y generación de PDF. Requieren pypdf y reportlab, no Django."""
import datetime as dt
import io
from decimal import Decimal as D

from pypdf import PdfReader

from apps.nucleo.servicios import ia, pdfs


def test_normalizar_importes():
    assert ia.normalizar_importe('1.234,50') == D('1234.50')
    assert ia.normalizar_importe('1,234.50') == D('1234.50')
    assert ia.normalizar_importe('1234.5') == D('1234.50')
    assert ia.normalizar_importe('450') == D('450.00')
    assert ia.normalizar_importe('abc') is None
    assert ia.normalizar_importe('53,00') == D('53.00') and ia.normalizar_importe('0.36') == D('0.36')
    assert ia.normalizar_importe('1.234') == D('1234.00') and ia.normalizar_importe('1.234.567,89') == D('1234567.89')
    assert ia.normalizar_importe('$ 12,5') == D('12.50')


def _texto_pdf(contenido):
    return '\n'.join(p.extract_text() for p in PdfReader(io.BytesIO(contenido)).pages)


def test_recibo_pdf_contiene_los_datos():
    pdf = pdfs.recibo_pdf({'numero_recibo': 'R-2026-000042', 'fecha_pago': dt.date(2026, 12, 3), 'propiedad': 'Departamento Centro',
                           'inquilino': 'Marta Ortiz', 'periodo': '2026-12', 'canon': D('450'), 'importe_pagado': D('200'),
                           'saldo_aplicado': D('0'), 'excedente_a_favor': D('0'), 'pendiente': D('250'), 'emitido_por': 'Laura'})
    assert pdf.startswith(b'%PDF')
    t = _texto_pdf(pdf)
    assert 'R-2026-000042' in t and 'Marta Ortiz' in t and '250,00' in t


def test_acta_pdf_con_total():
    pdf = pdfs.acta_pdf({'propiedad': 'Casa de Playa', 'direccion': 'Salinas', 'fecha': dt.date(2026, 12, 3), 'total': D('1270'),
                         'items': [('Cama queen', 'Mobiliario', 2, D('320'), D('640'), 'Bueno'),
                                   ('Refrigeradora', 'Equipamiento', 1, D('630'), D('630'), 'Nuevo')]})
    t = _texto_pdf(pdf)
    assert 'Cama queen' in t and '1.270,00' in t


def test_reporte_pdf_con_grafico():
    pdf = pdfs.reporte_pdf('Reporte consolidado', 'Período 2026-12', ['Propiedad', 'Ingresos', 'Utilidad'],
                           [['A', '$ 100.00', '$ 80.00'], ['B', '$ 50.00', '$ 20.00']], ['TOTAL', '$ 150.00', '$ 100.00'],
                           (['A', 'B'], {'Ingresos': [D('100'), D('50')], 'Utilidad': [D('80'), D('20')]}))
    assert 'TOTAL' in _texto_pdf(pdf)
