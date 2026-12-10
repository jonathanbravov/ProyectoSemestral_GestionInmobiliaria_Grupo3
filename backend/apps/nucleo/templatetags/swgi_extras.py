import re
from decimal import Decimal, InvalidOperation

from django import template
from django.utils.safestring import mark_safe

from apps.nucleo import escenas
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
def nota_opcion(campo, valor):
    """Texto auxiliar de una opción de radio (atributo `notas` del campo), por ejemplo la condición de una acción."""
    return getattr(campo.field, 'notas', {}).get(str(valor), '')


@register.filter
def tipo_documento(ruta):
    """'movimientos/facturas/3/abc_luz.pdf' -> 'Factura'."""
    return archivos.etiqueta_tipo(ruta)


# Iconos de trazo (estilo de línea, 16 px) para los accesos de las fichas. Se dibujan en línea para no depender
# de una fuente de iconos externa.
_ICONOS = {
    # Cuadro abierto con lápiz (ícono de «editar»).
    'editar': '<path d="M7.2 2.6H4.1a1.6 1.6 0 0 0-1.6 1.6v7.7a1.6 1.6 0 0 0 1.6 1.6h7.7a1.6 1.6 0 0 0 1.6-1.6V8.8"/>'
              '<path d="M12.3 1.9l1.8 1.8-5.9 5.9-2.6.8.8-2.6z"/><path d="M11.1 3.1l1.8 1.8"/>',
    'info': '<circle cx="8" cy="8" r="6"/><path d="M8 7.2v3.6"/><path d="M8 5.1v.01"/>',
    # Clip (ícono de «adjuntar documento»).
    'adjuntar': '<path d="M10.8 4.6 5.6 9.8a1.3 1.3 0 0 0 1.8 1.8l5.6-5.6a2.6 2.6 0 0 0-3.7-3.7L3.6 7.9a3.9 3.9 0 0 0 5.5 5.5l4.3-4.3"/>',
    'agregar': '<circle cx="8" cy="8" r="6"/><path d="M8 5v6M5 8h6"/>',
    'modalidad': '<path d="M13 6.5A5 5 0 0 0 4 4.2L3 5.5"/><path d="M3 2.5v3h3"/><path d="M3 9.5a5 5 0 0 0 9 2.3l1-1.3"/><path d="M13 13.5v-3h-3"/>',
    'inventario': '<path d="M8 1.8l5.5 3v6.4L8 14.2l-5.5-3V4.8z"/><path d="M2.5 4.8L8 7.8l5.5-3M8 7.8v6.4"/>',
    'movimientos': '<rect x="1.8" y="4" width="12.4" height="8" rx="1.2"/><circle cx="8" cy="8" r="1.8"/><path d="M4 6v.01M12 10v.01"/>',
    'contrato': '<path d="M4 1.8h5.5L12.5 5v9.2H4z"/><path d="M9.5 1.8V5h3"/><path d="M8.2 8v4M6.2 10h4"/>',
    'estado': '<path d="M2.5 8.5l3 3 8-8"/>',
    'reponer': '<path d="M13 8a5 5 0 1 1-1.5-3.5"/><path d="M12 1.8v3h-3"/>',
    'inicio': '<path d="M2.5 7.5L8 2.8l5.5 4.7"/><path d="M4 6.8v6.7h8V6.8"/><path d="M6.8 13.5v-3.4h2.4v3.4"/>',
    'rentabilidad': '<path d="M2.5 13.5h11"/><path d="M4.5 13.5V8.5M8 13.5V3.5M11.5 13.5V6.5"/>',
    'propiedades': '<rect x="3" y="2" width="7" height="12" rx="1"/><path d="M10 6.5h3v7.5h-3"/><path d="M5.5 5h2M5.5 8h2M5.5 11h2"/>',
    'usuarios': '<circle cx="6" cy="5.5" r="2.3"/><path d="M1.8 13.3c.3-2.4 2-3.7 4.2-3.7s3.9 1.3 4.2 3.7"/><path d="M10.6 3.6a2.2 2.2 0 0 1 0 3.8M12 9.7c1.3.5 2.1 1.6 2.3 3.2"/>',
    'catalogos': '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><path d="M2.5 4v.01M2.5 8v.01M2.5 12v.01"/>',
    'soporte': '<circle cx="8" cy="8" r="6"/><path d="M6.2 6.3a1.9 1.9 0 1 1 2.6 1.8c-.5.3-.8.7-.8 1.3"/><path d="M8 11.6v.01"/>',
    'correo': '<rect x="1.8" y="3.5" width="12.4" height="9" rx="1.3"/><path d="M2.3 4.6L8 9l5.7-4.4"/>',
    'perfil': '<circle cx="8" cy="5.5" r="2.7"/><path d="M2.8 13.8c.4-2.6 2.4-4 5.2-4s4.8 1.4 5.2 4"/>',
    'salir': '<path d="M6.5 2.5h-3a1 1 0 0 0-1 1v9a1 1 0 0 0 1 1h3"/><path d="M10 5l3 3-3 3M13 8H6"/>',
    'ver': '<path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8z"/><circle cx="8" cy="8" r="2"/>',
    'recibo': '<path d="M3.5 1.8h9v12.4l-1.8-1.1-1.7 1.1-1.5-1.1-1.5 1.1-1.7-1.1-.8.5z"/><path d="M6 5.5h4M6 8h4"/>',
    'anular': '<circle cx="8" cy="8" r="6"/><path d="M5.8 5.8l4.4 4.4M10.2 5.8l-4.4 4.4"/>',
    'activar': '<circle cx="8" cy="8" r="6"/><path d="M5.2 8.2l2 2 3.6-4"/>',
    'desactivar': '<circle cx="8" cy="8" r="6"/><path d="M3.8 12.2l8.4-8.4"/>',
    'buscar': '<circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/>',
    'alerta': '<path d="M4 11V7a4 4 0 0 1 8 0v4l1.2 1.5H2.8z"/><path d="M6.6 14h2.8"/>',
    'reloj': '<circle cx="8" cy="8" r="6"/><path d="M8 4.5V8l2.3 1.5"/>',
    'volver': '<path d="M13 8H3M7 4L3 8l4 4"/>',
    'dinero': '<circle cx="8" cy="8" r="6"/><path d="M9.7 6.3C9.3 5.6 8.7 5.3 8 5.3c-1 0-1.7.5-1.7 1.3 0 1.9 3.4.9 3.4 2.9 0 .8-.7 1.4-1.7 1.4-.7 0-1.4-.3-1.8-1M8 4v1.3M8 10.9V12"/>',
    'baja': '<path d="M2.5 4.5h11M6 4.5V3h4v1.5M4 4.5l.7 8.5h6.6l.7-8.5"/>',
    'escudo': '<path d="M8 1.8l5 1.8v4.2c0 3-2.2 5-5 6.4C5.2 12.8 3 10.8 3 7.8V3.6z"/><path d="M5.8 8l1.7 1.7 3-3.2"/>',
    'filtro': '<path d="M2 3.5h12L9.5 9v4l-3-1.5V9z"/>',
    'enviar': '<path d="M14 2L7 9M14 2l-4.5 12-2.5-5.5L1.5 6z"/>',
    'advertencia': '<path d="M8 2l6.2 11H1.8z"/><path d="M8 6.5v3M8 11.5v.01"/>',
    'candado': '<rect x="3.5" y="7" width="9" height="6.5" rx="1.2"/><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2"/>',
    'documento': '<path d="M4 1.8h5.5L12.5 5v9.2H4z"/><path d="M9.5 1.8V5h3M6.3 8h4M6.3 10.5h4"/>',
    'cuenta': '<circle cx="8" cy="8" r="6"/><circle cx="8" cy="6.6" r="1.8"/><path d="M4.6 12.2c.6-1.5 1.8-2.3 3.4-2.3s2.8.8 3.4 2.3"/>',
    'limpiar': '<path d="M3.5 3.5l9 9M12.5 3.5l-9 9"/>',
}


@register.simple_tag
def icono(nombre, tam=16):
    from django.utils.safestring import mark_safe
    trazo = _ICONOS.get(nombre, '')
    return mark_safe(
        f'<svg class="swgi-icono" width="{int(tam)}" height="{int(tam)}" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
        f'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{trazo}</svg>')


@register.filter
def porcentaje(valor):
    """Decimal('25.00') -> '25'; Decimal('22.50') -> '22.5' (sin redondear a enteros)."""
    try:
        return format(Decimal(valor).normalize(), 'f')
    except (InvalidOperation, TypeError, ValueError):
        return '—'


@register.simple_tag
def ayuda(texto):
    """Ícono «i» con un mensaje breve que aparece al pasar el cursor (o al tocarlo / enfocarlo con el teclado)."""
    from django.utils.html import format_html
    return format_html('<span class="swgi-ayuda" tabindex="0" role="note" data-bs-toggle="tooltip" title="{}" aria-label="{}">{}</span>',
                       texto, texto, icono('info', 15))


@register.simple_tag
def boton_editar(url, texto='Editar'):
    """Botón de solo ícono para editar, con el texto como mensaje al pasar el cursor."""
    from django.utils.html import format_html
    return format_html('<a class="swgi-boton-icono" href="{}" title="{}" aria-label="{}" data-bs-toggle="tooltip">{}</a>',
                       url, texto, texto, icono('editar', 22))


@register.simple_tag
def unidades(repuestas, total):
    """Reposición de un bien dado de baja, dibujada con un círculo por unidad (lleno = repuesta, vacío = pendiente).
    Con más de 12 unidades se usa una barra de avance."""
    from django.utils.html import format_html
    from django.utils.safestring import mark_safe
    total = max(int(total or 0), 0)
    repuestas = max(min(int(repuestas or 0), total), 0)
    texto = f'{repuestas} de {total} unidades repuestas'
    if total > 12:
        porcentaje = round(repuestas * 100 / total) if total else 0
        return format_html('<span class="swgi-unidades-barra" role="img" aria-label="{}" title="{}"><span style="width:{}%"></span></span>',
                           texto, texto, porcentaje)
    circulos = '<i class="swgi-unidad on"></i>' * repuestas + '<i class="swgi-unidad"></i>' * (total - repuestas)
    return mark_safe(f'<span class="swgi-unidades" role="img" aria-label="{texto}" title="{texto}">{circulos}</span>')


@register.simple_tag
def escena(nombre):
    """Franja decorativa que se desliza, según el módulo (propiedades, inventario, movimientos, contratos, liquidaciones, contable)."""
    return mark_safe(escenas.franja(nombre))


@register.simple_tag
def fondo_acceso():
    """Fondo de casitas nocturno del panel azul del acceso y del registro."""
    return mark_safe(escenas.fondo_acceso())
