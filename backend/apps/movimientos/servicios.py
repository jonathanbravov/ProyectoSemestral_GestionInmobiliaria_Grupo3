"""Movimientos financieros (RF-18 a RF-23).

Notas de diseño (huecos del modelo, ver README):
- El saldo a favor aplicado a un pago y la asociación de una devolución con su pago original no tienen columna
  propia; se guardan como marcas en `descripcion_movimiento` ([saldo_aplicado=..], [devolucion_pago=..]).
- La anulación registra fecha y motivo en el movimiento y el USUARIO en la tabla de auditoría.
"""
import re
from decimal import Decimal

from django.db import transaction
from django.utils.timezone import localdate
from django.db.models import Q, Sum
from django.utils import timezone

from apps.nucleo.auditoria import auditar
from apps.nucleo.models import (Categoria, Estado, InformeMensual, MovimientoFinanciero, PagoArrendamiento, PagoComision,
                                SaldoFavor)
from apps.nucleo.servicios import calculos
from apps.nucleo.servicios.periodos import exigir_periodo_abierto, obtener_periodo

RE_SALDO = re.compile(r'\[saldo_aplicado=([0-9]+(?:\.[0-9]{1,2})?)\]')
RE_DEVOLUCION = re.compile(r'\[devolucion_pago=(\d+)\]')
RE_REEMBOLSO = re.compile(r'\[reembolso_pendiente=([0-9]+\.[0-9]{2})\]')
CAT_CANON = 'Canon de arrendamiento'
CAT_DEVOLUCION = 'Devolución de pago en exceso'
CAT_COMISION = 'Comisión de administrador'
CAT_INGRESO_TEMPORAL = 'Ingreso de renta temporal'

# Categorías que el propio sistema usa en sus cálculos: se crean solas, no se renombran ni se eliminan, y NO se ofrecen en el
# formulario general de movimientos porque cada una tiene su flujo (canon, devolución, comisión de administrador, informes).
CATEGORIAS_SISTEMA = {
    ('INGRESO', CAT_CANON): 'Se registra desde «Cobro de canon», con su contrato y recibo.',
    ('INGRESO', CAT_INGRESO_TEMPORAL): 'Lo genera el informe mensual de la plataforma (Incremento 2).',
    ('EGRESO', CAT_DEVOLUCION): 'Se registra desde «Devolución de pago en exceso».',
    ('EGRESO', CAT_COMISION): 'Se registra al pagar la comisión del administrador (Incremento 2).',
}
CARPETAS_DOCUMENTO = {'FACTURA': 'movimientos/facturas', 'COMPROBANTE_PAGO': 'movimientos/comprobantes',
                      'RECIBO': 'movimientos/recibos', 'OTRO': 'movimientos/otros'}


def es_categoria_sistema(categoria):
    return (categoria.entidad_categoria, categoria.nombre_categoria) in CATEGORIAS_SISTEMA


CATEGORIAS_BASE = {'INGRESO': 'Otros ingresos', 'EGRESO': 'Otros gastos'}


def asegurar_categorias_sistema():
    """Crea las categorías del sistema si faltan y garantiza que haya al menos una categoría libre de ingreso y una de egreso
    (si no, no se podría registrar ningún movimiento general)."""
    for (entidad, nombre), uso in CATEGORIAS_SISTEMA.items():
        Categoria.objects.get_or_create(entidad_categoria=entidad, nombre_categoria=nombre, defaults={'descripcion_categoria': uso[:200]})
    reservadas = [n for (_, n) in CATEGORIAS_SISTEMA]
    for entidad, nombre in CATEGORIAS_BASE.items():
        hay_libres = Categoria.objects.filter(entidad_categoria=entidad).exclude(nombre_categoria__in=reservadas).exists()
        if not hay_libres:
            Categoria.objects.create(entidad_categoria=entidad, nombre_categoria=nombre)


def categorias_libres():
    """Categorías de ingreso/egreso que una persona puede elegir al registrar un movimiento general."""
    reservadas = [n for (_, n) in CATEGORIAS_SISTEMA]
    return (Categoria.objects.filter(entidad_categoria__in=['INGRESO', 'EGRESO']).exclude(nombre_categoria__in=reservadas)
            .order_by('entidad_categoria', 'nombre_categoria'))


class ReglaMovimiento(Exception):
    pass


class MovimientoDuplicado(ReglaMovimiento):
    pass


def estado(nombre):
    return Estado.objects.get(entidad_estados='MOVIMIENTO', nombre_estado=nombre)


def saldo_aplicado_de(movimiento):
    m = RE_SALDO.search(movimiento.descripcion_movimiento or '')
    return Decimal(m.group(1)) if m else calculos.CERO


def _saldos_previos(contrato_arr, fecha=None):
    saldos = SaldoFavor.objects.filter(
        pago_arrendamiento__contrato_arrendamiento=contrato_arr,
        pago_arrendamiento__movimiento__estado__nombre_estado='Activo')
    if fecha:
        saldos = saldos.filter(Q(pago_arrendamiento__movimiento__periodo__anio__lt=fecha.year) |
                              Q(pago_arrendamiento__movimiento__periodo__anio=fecha.year,
                                pago_arrendamiento__movimiento__periodo__mes__lt=fecha.month))
    return saldos


def saldo_disponible(contrato_arr, fecha=None):
    return sum((calculos.saldo_pendiente(s.importe_favor, s.importe_aplicado)
                for s in _saldos_previos(contrato_arr, fecha)), calculos.CERO)


def resumen_canon(contrato_arr, fecha, importe, aplicar_saldo=True):
    from apps.nucleo.models import PeriodoMensual

    if fecha > localdate():
        raise ReglaMovimiento('La fecha del pago no puede ser posterior a hoy.')
    contrato = contrato_arr.contrato
    if fecha < contrato.fecha_inicio or contrato.estado.nombre_estado == 'Terminado':
        raise ReglaMovimiento('La fecha debe corresponder a un contrato de arrendamiento aplicable.')
    periodo = PeriodoMensual.objects.filter(anio=fecha.year, mes=fecha.month).first()
    if periodo:
        exigir_periodo_abierto(periodo)
    disponible = saldo_disponible(contrato_arr, fecha)
    pendiente = canon_pendiente(contrato_arr, periodo) if periodo else contrato_arr.pago_mensual
    aplicado = min(disponible, pendiente) if aplicar_saldo else calculos.CERO
    efectivo_pendiente = pendiente - aplicado
    try:
        reparto = calculos.distribuir_pago_canon(efectivo_pendiente, importe)
    except ValueError as exc:
        raise ReglaMovimiento(str(exc)) from exc
    reparto.update(saldo_aplicado=aplicado, saldo_disponible=disponible, pendiente_antes=pendiente,
                   pendiente_en_efectivo=efectivo_pendiente, canon=contrato_arr.pago_mensual,
                   recibido=importe)
    return reparto


def importe_para_devolver(pago):
    marca = RE_REEMBOLSO.search(pago.movimiento.descripcion_movimiento or '')
    return Decimal(marca.group(1)) if marca else calculos.CERO


def pendiente_devolucion(pago):
    if pago.movimiento.estado.nombre_estado != 'Activo':
        return calculos.CERO
    ya_devuelto = MovimientoFinanciero.objects.filter(
        propiedad_id=pago.movimiento.propiedad_id, estado__nombre_estado='Activo',
        descripcion_movimiento__contains=f'[devolucion_pago={pago.pk}]',
    ).aggregate(total=Sum('monto'))['total'] or calculos.CERO
    return max(calculos.CERO, importe_para_devolver(pago) - ya_devuelto)


def id_pago_devolucion(descripcion):
    """RF-19: referencia al pago original en la descripción."""
    marca = RE_DEVOLUCION.search(descripcion or '')
    if marca:
        texto = marca.group(1)
        if len(texto) <= 10 and texto.isascii():
            pago_id = int(texto)
            if 0 < pago_id <= 2_147_483_647 and texto == str(pago_id):
                return pago_id
    return None


def pendientes_devolucion(pagos):
    """Calcula los importes visibles en la lista con una consulta agrupada por lote."""
    pendientes, propiedades = {}, {}
    for pago in pagos:
        importe = importe_para_devolver(pago)
        if importe and pago.movimiento.estado.nombre_estado == 'Activo':
            pendientes[pago.pk] = importe
            propiedades[pago.pk] = pago.movimiento.propiedad_id
    if pendientes:
        patron = r'\[devolucion_pago=(' + '|'.join(map(str, pendientes)) + r')\]'
        movimientos = MovimientoFinanciero.objects.filter(
            propiedad_id__in=set(propiedades.values()), estado__nombre_estado='Activo',
            descripcion_movimiento__regex=patron,
        ).values_list('propiedad_id', 'descripcion_movimiento', 'monto')
        for propiedad_id, descripcion, monto in movimientos:
            ids = {marca.group(1) for marca in RE_DEVOLUCION.finditer(descripcion)}
            for texto in ids:
                if len(texto) <= 10 and texto.isascii():
                    pago_id = int(texto)
                    if propiedades.get(pago_id) == propiedad_id and texto == str(pago_id):
                        pendientes[pago_id] -= monto
    return {pk: max(calculos.CERO, monto) for pk, monto in pendientes.items()}


def canon_pendiente(contrato_arr, periodo, hasta_pago_id=None):
    """Canon del período menos lo ya cubierto por pagos activos (importe + saldo aplicado) del mismo período."""
    pagos = PagoArrendamiento.objects.select_related('movimiento').filter(
        contrato_arrendamiento=contrato_arr, movimiento__periodo=periodo, movimiento__estado__nombre_estado='Activo')
    if hasta_pago_id:
        pagos = pagos.filter(pk__lte=hasta_pago_id)
    cubierto = calculos.CERO
    for p in pagos:
        cubierto += p.importe_pagado + saldo_aplicado_de(p.movimiento)
    return max(contrato_arr.pago_mensual - cubierto, calculos.CERO)


def _verificar_duplicado(propiedad, tipo, categoria, fecha, monto):
    return MovimientoFinanciero.objects.filter(
        propiedad=propiedad, tipo_movimiento=tipo, categoria=categoria, fecha_efectiva=fecha, monto=monto,
        estado__nombre_estado='Activo').exists()


@transaction.atomic
def registrar_movimiento(usuario, propiedad, tipo, categoria, fecha, monto, descripcion='', documento=None,
                         permitir_duplicado=False):
    """Ingreso o egreso genérico (RF-20, RF-21). Falla si el mes está cerrado o el movimiento parece duplicado."""
    monto = calculos.redondear(monto)
    if monto <= 0:
        raise ReglaMovimiento('El importe debe ser mayor que cero.')
    if fecha > localdate():
        raise ReglaMovimiento('La fecha del movimiento no puede ser posterior a hoy.')
    periodo = obtener_periodo(fecha)
    exigir_periodo_abierto(periodo)
    if not permitir_duplicado and _verificar_duplicado(propiedad, tipo, categoria, fecha, monto):
        raise MovimientoDuplicado('Ya existe un movimiento con la misma propiedad, categoría, fecha e importe.')
    mov = MovimientoFinanciero.objects.create(
        estado=estado('Activo'), periodo=periodo, propiedad=propiedad, categoria=categoria, documento=documento,
        tipo_movimiento=tipo, descripcion_movimiento=(descripcion or '')[:250] or None, fecha_efectiva=fecha, monto=monto)
    auditar(usuario, f'{tipo.capitalize()} {mov.pk} registrado: {categoria} {monto} ({propiedad})', 'CREAR')
    return mov


@transaction.atomic
def registrar_pago_canon(usuario, contrato_arr, fecha_pago, importe, aplicar_saldo=False, aplicar_excedente=False, documento=None, tratamiento=None):
    """RF-18: pago de canon con soporte para pagos parciales, superiores, saldo a favor y sin duplicar ingresos.

    Solo el dinero realmente recibido (`importe`) es ingreso. El saldo a favor aplicado ya fue ingreso cuando se pagó.
    """
    importe = calculos.redondear(importe)
    propiedad = contrato_arr.contrato.documento.propiedad
    contrato_arr = type(contrato_arr).objects.select_for_update().get(pk=contrato_arr.pk)
    sobrepago = resumen_canon(contrato_arr, fecha_pago, importe, aplicar_saldo)
    periodo = obtener_periodo(fecha_pago)
    exigir_periodo_abierto(periodo)
    tratamiento = tratamiento or ('SALDO' if aplicar_excedente else None)
    if sobrepago['excedente'] > 0 and tratamiento not in {'SALDO', 'DEVOLUCION'}:
        raise ReglaMovimiento('Elige saldo a favor o devolución para el excedente.')
    reparto = sobrepago
    if reparto['excedente'] > 0 and tratamiento == 'SALDO':
        reparto['saldo_nuevo'] = reparto['excedente']
    categoria = Categoria.objects.get(entidad_categoria='INGRESO', nombre_categoria=CAT_CANON)
    desc = f'Canon {periodo}'
    if reparto['excedente'] > 0 and tratamiento == 'DEVOLUCION':
        desc += f' [reembolso_pendiente={reparto["excedente"]:.2f}]'
    if reparto['saldo_aplicado'] > 0:
        desc += f' [saldo_aplicado={reparto["saldo_aplicado"]}]'
    mov = MovimientoFinanciero.objects.create(
        estado=estado('Activo'), periodo=periodo, propiedad=propiedad, categoria=categoria, tipo_movimiento='INGRESO',
        documento=documento, descripcion_movimiento=desc, fecha_efectiva=fecha_pago, monto=importe)
    pago = PagoArrendamiento.objects.create(
        movimiento=mov, contrato_arrendamiento=contrato_arr, numero_recibo=f'R-{fecha_pago.year}-{mov.pk:06d}',
        fecha_pago=fecha_pago, importe_pagado=importe)
    if reparto['saldo_aplicado'] > 0:
        restante = reparto['saldo_aplicado']
        for s in _saldos_previos(contrato_arr, fecha_pago).select_for_update(of=('self',)).order_by('pk'):
            libre = calculos.saldo_pendiente(s.importe_favor, s.importe_aplicado)
            if libre <= 0 or restante <= 0:
                continue
            usar = min(libre, restante)
            s.importe_aplicado += usar
            s.save(update_fields=['importe_aplicado'])
            restante -= usar
    if reparto['saldo_nuevo'] > 0:
        SaldoFavor.objects.create(pago_arrendamiento=pago, importe_favor=reparto['saldo_nuevo'])
    auditar(usuario, f'Pago de canon {pago.numero_recibo} por {importe} (contrato {contrato_arr.contrato_id})', 'CREAR')
    return pago, reparto


@transaction.atomic
def registrar_devolucion(usuario, pago, fecha, monto=None, observacion='', documento=None):
    """RF-20: devuelve exclusivamente el excedente elegido para devolución."""
    pago = PagoArrendamiento.objects.select_for_update().get(pk=pago.pk)
    mov_pago = pago.movimiento
    pendiente = pendiente_devolucion(pago)
    if fecha < pago.fecha_pago:
        raise ReglaMovimiento('La devolución no puede ser anterior al cobro original.')
    if pendiente <= 0 or (monto is not None and calculos.redondear(monto) != pendiente):
        raise ReglaMovimiento('Solo se puede devolver el excedente pendiente del cobro.')
    monto = pendiente
    categoria, _ = Categoria.objects.get_or_create(entidad_categoria='EGRESO', nombre_categoria=CAT_DEVOLUCION)
    inq = pago.contrato_arrendamiento.inquilino.usuario_externo
    desc = f'Devolución a {inq} del pago {pago.numero_recibo} [devolucion_pago={pago.pk}]'
    if observacion:
        desc += f' {observacion}'
    return registrar_movimiento(usuario, mov_pago.propiedad, 'EGRESO', categoria, fecha, monto, desc, documento, permitir_duplicado=True)


@transaction.atomic
def anular_movimiento(usuario, mov, motivo):
    """RF-23: anulación con fecha y motivo (el usuario queda en auditoría). Solo en meses abiertos."""
    mov = MovimientoFinanciero.objects.select_for_update().get(pk=mov.pk)
    motivo = (motivo or '').strip()
    if not motivo:
        raise ReglaMovimiento('Indique el motivo de la anulación.')
    if mov.estado.nombre_estado == 'Anulado':
        raise ReglaMovimiento('El movimiento ya está anulado.')
    exigir_periodo_abierto(type(mov.periodo).objects.get(pk=mov.periodo_id))
    if PagoComision.objects.filter(movimiento=mov).exists():
        raise ReglaMovimiento('Este egreso es el pago de una comisión de administrador y no se anula desde aquí.')
    if mov.documento_id and mov.tipo_movimiento == 'INGRESO' and InformeMensual.objects.filter(documento_id=mov.documento_id).exists():
        raise ReglaMovimiento('Este ingreso proviene de un informe mensual confirmado y no se anula desde aquí.')
    pago = PagoArrendamiento.objects.filter(movimiento=mov).first()
    if pago:
        if MovimientoFinanciero.objects.filter(estado__nombre_estado='Activo', propiedad=mov.propiedad,
                                               descripcion_movimiento__contains=f'[devolucion_pago={pago.pk}]').exists():
            raise ReglaMovimiento('Este pago tiene una devolución activa asociada.')
        if saldo_aplicado_de(mov) > 0:
            raise ReglaMovimiento('Este pago aplicó saldo a favor de otro pago; no se puede anular de forma aislada.')
        saldo = SaldoFavor.objects.filter(pago_arrendamiento=pago).first()
        if saldo and saldo.importe_aplicado > 0:
            raise ReglaMovimiento('El saldo a favor generado por este pago ya se aplicó a otro pago; no se puede anular.')
    mov.estado = estado('Anulado')
    mov.fecha_anulacion = timezone.now()
    mov.motivo_anulacion = motivo[:250]
    mov.save(update_fields=['estado', 'fecha_anulacion', 'motivo_anulacion'])
    auditar(usuario, f'Movimiento {mov.pk} anulado. Motivo: {motivo}', 'ANULAR')
    return mov


@transaction.atomic
def reactivar_movimiento(usuario, mov, motivo):
    mov = MovimientoFinanciero.objects.select_for_update().get(pk=mov.pk)
    periodo = type(mov.periodo).objects.select_for_update().get(pk=mov.periodo_id)
    exigir_periodo_abierto(periodo)
    if mov.estado.nombre_estado != 'Anulado':
        raise ReglaMovimiento('Solo se puede reactivar un movimiento anulado.')
    motivo = (motivo or '').strip()
    if not motivo:
        raise ReglaMovimiento('Indique el motivo de la reactivación.')
    pago = PagoArrendamiento.objects.filter(movimiento=mov).first()
    if pago:
        saldo = SaldoFavor.objects.filter(pago_arrendamiento=pago).first()
        aplicado = pago.importe_pagado - (saldo.importe_favor if saldo else calculos.CERO)
        if saldo_aplicado_de(mov) > 0 or aplicado > canon_pendiente(pago.contrato_arrendamiento, periodo):
            raise ReglaMovimiento('El canon o sus saldos cambiaron. La reactivación requiere revisión.')
    elif mov.categoria.nombre_categoria == CAT_DEVOLUCION:
        referencia = RE_DEVOLUCION.search(mov.descripcion_movimiento or '')
        origen = PagoArrendamiento.objects.filter(
            pk=referencia.group(1), movimiento__propiedad=mov.propiedad, movimiento__estado__nombre_estado='Activo',
        ).first() if referencia else None
        if not origen:
            raise ReglaMovimiento('El pago original ya no está activo.')
        total = MovimientoFinanciero.objects.filter(propiedad=mov.propiedad, estado__nombre_estado='Activo',
            descripcion_movimiento__contains=f'[devolucion_pago={origen.pk}]').aggregate(total=Sum('monto'))['total'] or calculos.CERO
        if total + mov.monto > importe_para_devolver(origen):
            raise ReglaMovimiento('El pago original ya tiene devoluciones que impiden reactivar este registro.')
    elif _verificar_duplicado(mov.propiedad, mov.tipo_movimiento, mov.categoria, mov.fecha_efectiva, mov.monto):
        raise ReglaMovimiento('Existe otro movimiento activo con los mismos datos.')
    auditar(usuario, f'Movimiento {mov.pk} reactivado. Motivo: {motivo}. Anulación anterior: {mov.motivo_anulacion}', 'REACTIVAR')
    mov.estado = estado('Activo')
    mov.fecha_anulacion = None
    mov.motivo_anulacion = None
    mov.save(update_fields=['estado', 'fecha_anulacion', 'motivo_anulacion'])
    return mov


def totales(movimientos):
    ing = sum((m.monto for m in movimientos if m.tipo_movimiento == 'INGRESO' and m.estado.nombre_estado == 'Activo'), calculos.CERO)
    egr = sum((m.monto for m in movimientos if m.tipo_movimiento == 'EGRESO' and m.estado.nombre_estado == 'Activo'), calculos.CERO)
    return ing, egr
