"""Utilidades de fechas y períodos mensuales (sin dependencias de Django)."""
import calendar
import datetime


MESES_ES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre',
            'Noviembre', 'Diciembre']


def nombre_periodo(anio, mes):
    """(2026, 11) -> 'Noviembre 2026'"""
    return f'{MESES_ES[mes - 1]} {anio}'


def primer_dia_mes(d):
    return d.replace(day=1)


def ultimo_dia_mes(d):
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def primer_dia_mes_siguiente(d):
    """RF-05: el cambio de modalidad rige desde el primer día del mes siguiente."""
    return ultimo_dia_mes(d) + datetime.timedelta(days=1)


def periodo_de(d):
    return d.year, d.month


def rango_periodo(anio, mes):
    """(primer día, último día) del mes."""
    primero = datetime.date(anio, mes, 1)
    return primero, ultimo_dia_mes(primero)


def dias_para_vencer(fecha_fin, hoy):
    return (fecha_fin - hoy).days


def alerta_vencimiento(fecha_fin, dias_alerta, hoy):
    """RF-13: hay alerta si faltan `dias_alerta` días o menos y el contrato aún no vence.

    Si el contrato no define anticipación (dias_alerta vacío), no se genera alerta.
    """
    if not dias_alerta:
        return False
    faltan = dias_para_vencer(fecha_fin, hoy)
    return 0 <= faltan <= dias_alerta


def estado_por_vigencia(fecha_fin, hoy, terminado=False):
    """RF-12: Terminado / Vencido / Vigente."""
    if terminado:
        return 'Terminado'
    return 'Vencido' if fecha_fin < hoy else 'Vigente'


def meses_entre(anio1, mes1, anio2, mes2):
    return (anio2 - anio1) * 12 + (mes2 - mes1)
