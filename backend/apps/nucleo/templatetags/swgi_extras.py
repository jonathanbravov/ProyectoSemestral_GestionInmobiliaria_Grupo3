import re
from decimal import Decimal, InvalidOperation

from django import template

from apps.nucleo.servicios import archivos, calculos

register = template.Library()
MARCAS_MOVIMIENTO = re.compile(r'\[(?:devolucion_pago|reembolso_pendiente|saldo_aplicado)=[^\]\r\n]*\]')


@register.filter
def descripcion_visible(valor):
    """Oculta las marcas internas al mostrar un movimiento."""
    return ' '.join(MARCAS_MOVIMIENTO.sub(' ', valor or '').split())


@register.filter
def dinero(valor):
    """1234.5 -> $ 1.234,50"""
    try:
        return calculos.formato_dinero(Decimal(valor))
    except (InvalidOperation, TypeError, ValueError):
        return '—'


@register.filter
def clase_estado(nombre):
    return {
        'Vigente': 'success', 'Activa': 'success', 'Activo': 'success', 'Confirmado': 'success', 'Pagada': 'success',
        'Nuevo': 'success', 'Bueno': 'success',
        'Vencido': 'warning', 'Pendiente de revisión': 'warning', 'Regular': 'warning', 'Calculada': 'info',
        'Terminado': 'secondary', 'Inactiva': 'secondary', 'Dado de baja': 'secondary',
        'Anulado': 'danger', 'Dañado': 'danger',
    }.get(nombre, 'secondary')


@register.filter
def campo_css(campo):
    """Agrega la clase de Bootstrap a un campo de formulario."""
    w = campo.field.widget
    nombre = w.__class__.__name__
    if nombre in ('Select', 'SelectMultiple'):
        clase = 'form-select'
    elif nombre in ('CheckboxInput', 'RadioSelect'):
        clase = 'form-check-input'
    else:
        clase = 'form-control'
    if campo.errors:
        clase += ' is-invalid'
    return campo.as_widget(attrs={'class': clase})


@register.filter
def tipo_documento(ruta):
    """'movimientos/facturas/3/abc_luz.pdf' -> 'Factura'."""
    return archivos.etiqueta_tipo(ruta)
