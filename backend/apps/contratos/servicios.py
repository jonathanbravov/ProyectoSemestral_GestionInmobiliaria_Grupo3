"""Lógica de contratos (RF-08 a RF-15)."""
import datetime

from django.db import transaction

from apps.nucleo.models import (Contrato, ContratoAdministracion, ContratoArrendamiento, Estado)
from apps.nucleo.servicios import documentos as srv_documentos
from apps.nucleo.servicios import fechas
from apps.propiedades import servicios as srv_prop


def estado(nombre):
    return Estado.objects.get(entidad_estados='CONTRATO', nombre_estado=nombre)


def actualizar_estados(hoy=None):
    """RF-12: los contratos Vigentes cuya fecha de fin ya pasó pasan a Vencido (los Terminados no cambian)."""
    hoy = hoy or datetime.date.today()
    return Contrato.objects.filter(estado__nombre_estado='Vigente', fecha_fin__lt=hoy).update(estado=estado('Vencido'))


def tipo_de(contrato):
    if ContratoArrendamiento.objects.filter(contrato=contrato).exists():
        return 'arrendamiento'
    if ContratoAdministracion.objects.filter(contrato=contrato).exists():
        return 'administracion'
    return None


def modalidad_actual(propiedad, hoy=None):
    fila = srv_prop.fila_vigente(propiedad, hoy or datetime.date.today())
    return fila.modalidad.nombre_modalidad if fila else None


@transaction.atomic
def registrar_contrato(tipo, propiedad, archivo, d, anterior=None):
    """Crea documento + contrato + subtipo. Si `anterior` existe es una renovación/modificación (RF-14, RF-15):
    el contrato anterior queda Terminado y conserva su PDF y sus datos."""
    hoy = datetime.date.today()
    doc = srv_documentos.guardar_documento(propiedad, archivo, 'contratos')
    nombre_estado = fechas.estado_por_vigencia(d['fecha_fin'], hoy)
    c = Contrato.objects.create(
        estado=estado(nombre_estado), documento=doc, contrato_renueva=anterior,
        fecha_firma=d['fecha_firma'], fecha_inicio=d['fecha_inicio'], fecha_fin=d['fecha_fin'],
        dias_alerta=d.get('dias_alerta') or None)
    if tipo == 'arrendamiento':
        ContratoArrendamiento.objects.create(contrato=c, inquilino=d['inquilino'], garantia=d['garantia'],
                                             pago_mensual=d['pago_mensual'], dia_pago=d['dia_pago'])
    else:
        ContratoAdministracion.objects.create(contrato=c, administrador_externo=d['administrador'],
                                              porcentaje_comision=d['porcentaje_comision'],
                                              penalizacion=d.get('penalizacion'))
    if anterior is not None:
        anterior.estado = estado('Terminado')
        anterior.save(update_fields=['estado'])
    return c


def cadena(contrato):
    """Versiones anterior(es) y posterior(es) del contrato, para consultar el historial."""
    anteriores, actual = [], contrato
    while actual.contrato_renueva_id:
        actual = Contrato.objects.select_related('estado').get(pk=actual.contrato_renueva_id)
        anteriores.append(actual)
    posteriores = list(Contrato.objects.select_related('estado').filter(contrato_renueva=contrato))
    return anteriores, posteriores

