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


DIAS_URGENTE = 3
ORDEN_ETAPAS = ('inicio', 'urgente', 'vence_hoy')


def etapas_de_aviso(fecha_fin, dias_alerta, hoy):
    """Etapas del aviso por correo al propietario que ya corresponden hoy, de la más leve a la más urgente.

    inicio: faltan `dias_alerta` días o menos. urgente: faltan 3 días o menos (solo si la alerta es mayor a 3 días,
    para que el propietario reciba un segundo aviso cuando el contador esté por llegar a cero). vence_hoy: el contrato
    vence hoy. Sin anticipación definida o ya vencido no hay avisos."""
    if not dias_alerta:
        return []
    faltan = dias_para_vencer(fecha_fin, hoy)
    if faltan < 0 or faltan > dias_alerta:
        return []
    etapas = ['inicio']
    if dias_alerta > DIAS_URGENTE and faltan <= DIAS_URGENTE:
        etapas.append('urgente')
    if faltan == 0:
        etapas.append('vence_hoy')
    return etapas


def estado_por_vigencia(fecha_fin, hoy, terminado=False):
    """RF-12: Terminado / Vencido / Vigente."""
    if terminado:
        return 'Terminado'
    return 'Vencido' if fecha_fin < hoy else 'Vigente'


def meses_entre(anio1, mes1, anio2, mes2):
    return (anio2 - anio1) * 12 + (mes2 - mes1)
