"""Reglas de modalidad de renta (RF-04, RF-05, RF-06, RN-05).

Una propiedad tiene UNA modalidad por mes calendario. El cambio ordinario se programa para el primer día del
mes siguiente: la fila vigente se cierra el último día del mes actual y se abre una nueva. La base de datos
refuerza la regla con un índice único parcial (una sola fila abierta) y un CHECK de fin de mes.
"""
from django.db import transaction
from django.db.models import Q

from apps.nucleo.models import (Contrato, ModalidadRenta, MovimientoFinanciero, PropiedadModalidadRenta)
from apps.nucleo.servicios import fechas


class ReglaModalidad(Exception):
    pass


def estado_bloqueado(propiedad):
    """Lee el estado bajo bloqueo para serializarlo con los registros y cambios de estado."""
    fila = type(propiedad).objects.select_for_update(no_key=True, of=('self',)).select_related('estado').get(pk=propiedad.pk)
    return fila.estado.nombre_estado


def sigue_activa(propiedad):
    return estado_bloqueado(propiedad) == 'Activa'


def fila_vigente(propiedad, dia):
    """Fila de modalidad que rige en la fecha `dia` (o None)."""
    return (PropiedadModalidadRenta.objects.select_related('modalidad')
            .filter(propiedad=propiedad, fecha_inicio__lte=dia)
            .filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=dia))
            .order_by('-fecha_inicio').first())


def cambio_programado(propiedad, hoy):
    return (PropiedadModalidadRenta.objects.select_related('modalidad')
            .filter(propiedad=propiedad, fecha_inicio__gt=hoy).first())


def historial(propiedad):
    return PropiedadModalidadRenta.objects.select_related('modalidad').filter(propiedad=propiedad).order_by('-fecha_inicio')


def registrar_inicial(propiedad, modalidad, desde):
    """RF-01: la primera modalidad rige desde la fecha indicada."""
    return PropiedadModalidadRenta.objects.create(propiedad=propiedad, modalidad=modalidad, fecha_inicio=desde)


@transaction.atomic
def programar_cambio(propiedad, nueva, hoy):
    """RF-05 / RF-06: cambio efectivo desde el primer día del mes siguiente, conservando el historial."""
    if estado_bloqueado(propiedad) == 'Inactiva':
        raise ReglaModalidad('Activa la propiedad para cambiar su modalidad de renta.')
    if cambio_programado(propiedad, hoy):
        raise ReglaModalidad('Ya existe un cambio de modalidad programado. Cancélelo antes de programar otro.')
    actual = fila_vigente(propiedad, hoy)
    if actual is None:
        raise ReglaModalidad('La propiedad no tiene una modalidad vigente.')
    if actual.modalidad_id == nueva.pk:
        raise ReglaModalidad('Esa ya es la modalidad vigente de la propiedad.')
    inicio = fechas.primer_dia_mes_siguiente(hoy)
    actual.fecha_fin = fechas.ultimo_dia_mes(hoy)
    actual.save(update_fields=['fecha_fin'])
    return PropiedadModalidadRenta.objects.create(propiedad=propiedad, modalidad=nueva, fecha_inicio=inicio)


@transaction.atomic
def cancelar_cambio(propiedad, hoy):
    if estado_bloqueado(propiedad) == 'Inactiva':
        raise ReglaModalidad('Activa la propiedad para cambiar su modalidad de renta.')
    pendiente = cambio_programado(propiedad, hoy)
    if pendiente is None:
        raise ReglaModalidad('No hay un cambio de modalidad programado.')
    anterior = (PropiedadModalidadRenta.objects.filter(propiedad=propiedad, fecha_inicio__lt=pendiente.fecha_inicio)
                .order_by('-fecha_inicio').first())
    pendiente.delete()
    if anterior is not None:
        anterior.fecha_fin = None
        anterior.save(update_fields=['fecha_fin'])


def tiene_dependencias(propiedad):
    """True si la propiedad ya tiene contratos o movimientos financieros."""
    return (Contrato.objects.filter(documento__propiedad=propiedad).exists()
            or MovimientoFinanciero.objects.filter(propiedad=propiedad).exists())


@transaction.atomic
def corregir_modalidad(propiedad, nueva, hoy):
    """RF-04: corrección inmediata de una modalidad elegida por error, solo si no afecta contratos ni movimientos."""
    if estado_bloqueado(propiedad) == 'Inactiva':
        raise ReglaModalidad('Activa la propiedad para cambiar su modalidad de renta.')
    if cambio_programado(propiedad, hoy):
        raise ReglaModalidad('Hay un cambio programado: cancélelo antes de corregir la modalidad.')
    if tiene_dependencias(propiedad):
        raise ReglaModalidad('No se puede corregir: la propiedad ya tiene contratos o movimientos financieros. '
                             'Use el cambio programado para el mes siguiente.')
    actual = fila_vigente(propiedad, hoy)
    if actual is None:
        raise ReglaModalidad('La propiedad no tiene una modalidad vigente.')
    actual.modalidad = nueva
    actual.save(update_fields=['modalidad'])
    return actual
