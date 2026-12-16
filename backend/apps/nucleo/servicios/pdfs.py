"""Generación de PDF con ReportLab (RF-19 recibo, RF-35 acta, RF-38 reportes). Sin dependencias de Django."""
import io
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import calculos

AZUL = colors.HexColor('#1F3A5F')
GRIS = colors.HexColor('#EEF1F5')


def dinero(valor):
    return calculos.formato_dinero(valor)


def _estilos():
    base = getSampleStyleSheet()
    return {
        'titulo': ParagraphStyle('t', parent=base['Title'], textColor=AZUL, fontSize=18, spaceAfter=4),
        'sub': ParagraphStyle('s', parent=base['Normal'], textColor=colors.grey, fontSize=9, spaceAfter=10),
        'normal': ParagraphStyle('n', parent=base['Normal'], fontSize=10, leading=13),
        'h2': ParagraphStyle('h', parent=base['Heading2'], textColor=AZUL, fontSize=12, spaceBefore=10),
        'pie': ParagraphStyle('p', parent=base['Normal'], textColor=colors.grey, fontSize=8),
    }


def _documento(buffer, titulo):
    return SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                             topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=titulo, author='SWGI')


def _tabla(encabezados, filas, ancho_cols=None, alinear_der=()):
    data = [encabezados] + filas
    t = Table(data, colWidths=ancho_cols, repeatRows=1)
    estilo = [
        ('BACKGROUND', (0, 0), (-1, 0), AZUL), ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, GRIS]),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#C5CCD6')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]
    for c in alinear_der:
        estilo.append(('ALIGN', (c, 0), (c, -1), 'RIGHT'))
    t.setStyle(TableStyle(estilo))
    return t


def recibo_pdf(d):
    """d: numero_recibo, fecha_pago, propiedad, contrato, inquilino, periodo, canon, pendiente_antes, importe_pagado,
    saldo_aplicado, excedente_a_favor, pendiente, emitido_por (contrato y pendiente_antes son opcionales)."""
    e = _estilos()
    buf = io.BytesIO()
    doc = _documento(buf, f'Recibo {d["numero_recibo"]}')
    historia = [Paragraph('Recibo de pago de canon de arrendamiento', e['titulo']),
                Paragraph(f'Recibo N.º {d["numero_recibo"]}', e['sub'])]
    filas = [
        ['Fecha de pago', d['fecha_pago'].strftime('%d/%m/%Y') if hasattr(d['fecha_pago'], 'strftime') else str(d['fecha_pago'])],
        ['Propiedad', d['propiedad']],
        *([['Contrato de arrendamiento', d['contrato']]] if d.get('contrato') else []),
        ['Inquilino', d['inquilino']],
        ['Período', d['periodo']],
        ['Canon del período', dinero(d['canon'])],
        *([['Pendiente antes de este cobro', dinero(d['pendiente_antes'])]] if d.get('pendiente_antes') is not None else []),
        ['Importe recibido', dinero(d['importe_pagado'])],
        ['Saldo a favor aplicado', dinero(d['saldo_aplicado'])],
        ['Excedente registrado como saldo a favor', dinero(d['excedente_a_favor'])],
        ['Excedente asignado a devolución', dinero(d.get('importe_devolucion', 0))],
        ['Pendiente del canon después de este cobro', dinero(d['pendiente'])],
    ]
    t = Table(filas, colWidths=[7 * cm, 9 * cm])
    t.setStyle(TableStyle([('FONTSIZE', (0, 0), (-1, -1), 10), ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
                           ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.white, GRIS]),
                           ('GRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#C5CCD6')),
                           ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]))
    historia += [t, Spacer(1, 1.2 * cm),
                 Paragraph(f'Emitido por: {d["emitido_por"]}', e['normal']),
                 Spacer(1, 1.5 * cm),
                 Paragraph('_______________________________<br/>Firma del propietario o su delegado', e['normal'])]
    doc.build(historia)
    return buf.getvalue()


def acta_pdf(d):
    """d: propiedad, direccion, fecha, items=[(descripcion, categoria, cantidad, v_unit, v_total, estado)], total."""
    e = _estilos()
    buf = io.BytesIO()
    doc = _documento(buf, 'Acta de entrega valorizada')
    historia = [Paragraph('Acta de entrega valorizada', e['titulo']),
                Paragraph(f'{d["propiedad"]} — {d["direccion"] or "sin dirección registrada"} — {d["fecha"]}', e['sub'])]
    filas = [[i[0], i[1], str(i[2]), dinero(i[3]), dinero(i[4]), i[5]] for i in d['items']]
    if not filas:
        historia.append(Paragraph('La propiedad no tiene ítems activos de inventario.', e['normal']))
    else:
        historia.append(_tabla(['Descripción', 'Categoría', 'Cant.', 'V. unitario', 'V. total', 'Estado'], filas,
                               [5.2 * cm, 3 * cm, 1.3 * cm, 2.4 * cm, 2.4 * cm, 2.2 * cm], alinear_der=(2, 3, 4)))
    historia += [Spacer(1, 0.4 * cm), Paragraph(f'<b>Valor total del equipamiento activo: {dinero(d["total"])}</b>', e['normal']),
                 Spacer(1, 2 * cm),
                 Table([['_____________________', '_____________________'], ['Entrega', 'Recibe']],
                       colWidths=[8 * cm, 8 * cm])]
    doc.build(historia)
    return buf.getvalue()


def reporte_pdf(titulo, subtitulo, encabezados, filas, totales=None, grafico=None):
    """Tabla genérica para reportes mensuales. `grafico` = (etiquetas, series{nombre: [valores]}) opcional."""
    e = _estilos()
    buf = io.BytesIO()
    doc = _documento(buf, titulo)
    historia = [Paragraph(titulo, e['titulo']), Paragraph(subtitulo, e['sub'])]
    if filas:
        historia.append(_tabla(encabezados, filas, alinear_der=tuple(range(1, len(encabezados)))))
    else:
        historia.append(Paragraph('Sin datos para el período seleccionado.', e['normal']))
    if totales:
        historia += [Spacer(1, 0.3 * cm), _tabla(['Totales'] + [''] * (len(encabezados) - 1), [totales],
                                                  alinear_der=tuple(range(1, len(encabezados))))]
    if grafico and grafico[0]:
        historia += [Spacer(1, 0.6 * cm), Paragraph('Comparativo por propiedad', e['h2']), _grafico_barras(*grafico)]
    doc.build(historia)
    return buf.getvalue()


def _grafico_barras(etiquetas, series):
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing
    d = Drawing(16 * cm, 7 * cm)
    c = VerticalBarChart()
    c.x, c.y, c.width, c.height = 40, 30, 16 * cm - 60, 7 * cm - 50
    c.data = [[float(v) for v in vals] for vals in series.values()]
    c.categoryAxis.categoryNames = [str(x)[:14] for x in etiquetas]
    c.categoryAxis.labels.fontSize = 7
    c.valueAxis.labels.fontSize = 7
    paleta = [AZUL, colors.HexColor('#3B8EA5'), colors.HexColor('#E08E45')]
    for i in range(len(c.data)):
        c.bars[i].fillColor = paleta[i % len(paleta)]
    d.add(c)
    return d
