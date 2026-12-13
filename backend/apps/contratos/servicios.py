"""Lógica de contratos (RF-08 a RF-15)."""
import datetime

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.propiedades.servicios import sigue_activa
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


MENSAJE_SUPERPOSICION = ('No se puede registrar el contrato porque la propiedad ya tiene otro contrato de arrendamiento '
                         'con una vigencia superpuesta.')
UN_DIA = datetime.timedelta(days=1)


def fin_efectivo(contrato, inicio_reemplazo=None):
    """Último día en que el contrato rige.

    Un contrato Terminado por renovación o modificación (RF-14, RF-15) rige hasta el día anterior al inicio del contrato
    que lo reemplazó, si ese inicio es anterior a su fecha de fin. Vigentes, Vencidos y Terminados sin reemplazo conservan
    su fecha de fin: el modelo no guarda otra fecha de terminación."""
    if inicio_reemplazo is not None and contrato.estado.nombre_estado == 'Terminado':
        return min(contrato.fecha_fin, inicio_reemplazo - UN_DIA)
    return contrato.fecha_fin


def rangos_arrendamiento(propiedades, excluir=None):
    """{id_propiedad: [(inicio, fin_efectivo, contrato), ...]} de los contratos de arrendamiento registrados.

    `excluir` es el contrato que se está renovando o modificando: el nuevo lo reemplaza, por eso no cuenta como cruce."""
    contratos = (Contrato.objects.select_related('estado', 'documento')
                 .filter(documento__propiedad__in=propiedades,
                         pk__in=ContratoArrendamiento.objects.values('contrato_id')))
    if excluir is not None:
        contratos = contratos.exclude(pk=excluir.pk)
    contratos = list(contratos.order_by('fecha_inicio', 'pk'))
    reemplazos = {}
    for c_id, inicio in Contrato.objects.filter(contrato_renueva__in=[c.pk for c in contratos]).values_list(
            'contrato_renueva_id', 'fecha_inicio'):
        reemplazos[c_id] = min(inicio, reemplazos.get(c_id, inicio))
    rangos = {}
    for c in contratos:
        fin = fin_efectivo(c, reemplazos.get(c.pk))
        if fin >= c.fecha_inicio:
            rangos.setdefault(c.documento.propiedad_id, []).append((c.fecha_inicio, fin, c))
    return rangos


def arrendamiento_superpuesto(propiedad, inicio, fin, excluir=None):
    """Contrato de arrendamiento de la misma propiedad cuya vigencia se cruza con [inicio, fin], o None.

    Cuentan los Vigentes y Vencidos, y los Terminados mientras su vigencia efectiva todavía se cruce."""
    for ini, fin_c, contrato in rangos_arrendamiento([propiedad.pk], excluir).get(propiedad.pk, []):
        if ini <= fin and inicio <= fin_c:
            return contrato
    return None


def exigir_sin_superposicion(propiedad, inicio, fin, excluir=None):
    contrato = arrendamiento_superpuesto(propiedad, inicio, fin, excluir)
    if contrato is not None:
        raise ValidationError(
            f'{MENSAJE_SUPERPOSICION} Contrato {contrato.pk} ({contrato.estado.nombre_estado}): '
            f'{contrato.fecha_inicio:%d/%m/%Y} al {contrato.fecha_fin:%d/%m/%Y}.', code='contrato_superpuesto')


@transaction.atomic
def registrar_contrato(tipo, propiedad, archivo, d, anterior=None):
    """Crea documento + contrato + subtipo. Si `anterior` existe es una renovación/modificación (RF-14, RF-15):
    el contrato anterior queda Terminado y conserva su PDF y sus datos.

    Un contrato de arrendamiento no puede cruzar su vigencia con otro de la misma propiedad: se comprueba aquí,
    con la propiedad bloqueada, para que dos registros simultáneos no pasen ambos."""
    hoy = datetime.date.today()
    if not sigue_activa(propiedad):
        raise ValidationError('Activa la propiedad antes de registrar contratos.')
    if tipo == 'arrendamiento':
        exigir_sin_superposicion(propiedad, d['fecha_inicio'], d['fecha_fin'], excluir=anterior)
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

