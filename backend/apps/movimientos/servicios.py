"""Movimientos financieros (RF-18 a RF-23).

Notas de diseño (huecos del modelo, ver README):
- El saldo a favor aplicado a un pago y la asociación de una devolución con su pago original no tienen columna
  propia; el lector de marcas conserva la compatibilidad con movimientos anteriores.
- La anulación registra fecha y motivo en el movimiento y el USUARIO en la tabla de auditoría.
"""
import hashlib
import re
from decimal import Decimal

from django.db import transaction
from django.utils.timezone import localdate
from django.db.models import Q, Sum
from django.utils import timezone

from apps.propiedades.servicios import estado_bloqueado, sigue_activa
from apps.nucleo.auditoria import auditar
from apps.nucleo.models import (AplicacionSaldo, Devolucion, Categoria, Estado, InformeMensual, MovimientoFinanciero, PagoArrendamiento, PagoComision,
                                SaldoFavor, Usuario)
from apps.nucleo.servicios import calculos, documentos as srv_documentos
from apps.nucleo.servicios.archivos import firma_numero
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
    ('INGRESO', CAT_INGRESO_TEMPORAL): 'Lo genera el informe mensual de la plataforma de reservas.',
    ('EGRESO', CAT_DEVOLUCION): 'Se registra desde «Devolución de pago en exceso».',
    ('EGRESO', CAT_COMISION): 'Se registra al pagar la comisión del administrador externo.',
}
CARPETAS_DOCUMENTO = {'FACTURA': 'movimientos/facturas', 'COMPROBANTE_PAGO': 'movimientos/comprobantes',
                      'RECIBO': 'movimientos/recibos', 'OTRO': 'movimientos/otros'}


def es_categoria_sistema(categoria):
    return (categoria.entidad_categoria, categoria.nombre_categoria) in CATEGORIAS_SISTEMA


CATEGORIAS_BASE = {'INGRESO': 'Otros ingresos', 'EGRESO': 'Otros gastos'}


def categoria_sistema(entidad, nombre):
    """La categoría que el sistema usa por su nombre; si el administrador la eliminó (porque no tenía uso) se vuelve a crear sola
    en el momento de usarla, así ninguna función se pierde."""
    categoria, _ = Categoria.objects.get_or_create(entidad_categoria=entidad, nombre_categoria=nombre,
                                                   defaults={'descripcion_categoria': CATEGORIAS_SISTEMA.get((entidad, nombre), '')[:200] or None})
    return categoria


def asegurar_categorias_sistema():
    """Garantiza que haya al menos una categoría libre de ingreso y una de egreso (si no, no se podría registrar ningún movimiento
    general). Las categorías del sistema ya no se recrean aquí: se crean al usarlas (`categoria_sistema`), para que una que el
    administrador eliminó por no tener uso no reaparezca sola al abrir una pantalla."""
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
    valor = PagoArrendamiento.objects.filter(movimiento=movimiento).values_list('saldo_aplicado', flat=True).first()
    if valor:
        return valor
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


def resumen_canon(contrato_arr, fecha, importe=None, aplicar_saldo=True):
    from apps.nucleo.models import PeriodoMensual

    if fecha > localdate():
        raise ReglaMovimiento('La fecha del pago no puede ser posterior a hoy.')
    contrato = contrato_arr.contrato
    if fecha < contrato.fecha_inicio or contrato.estado.nombre_estado == 'Terminado':
        raise ReglaMovimiento('La fecha debe corresponder a un contrato de arrendamiento aplicable.')
    periodo = PeriodoMensual.objects.filter(anio=fecha.year, mes=fecha.month).first()
    if periodo:
        exigir_periodo_abierto(periodo, contrato.documento.propiedad.usuario_id)
    pendiente = canon_pendiente(contrato_arr, periodo) if periodo else contrato_arr.pago_mensual
    if pendiente <= 0:
        raise ReglaMovimiento(f'El canon de este mes ya está pagado ({fecha:%m/%Y}).')
    if importe is None:
        return {'canon': contrato_arr.pago_mensual, 'pendiente_antes': pendiente, 'contrato_id': contrato_arr.contrato_id}
    disponible = saldo_disponible(contrato_arr, fecha)
    aplicado = min(disponible, pendiente) if aplicar_saldo else calculos.CERO
    efectivo_pendiente = pendiente - aplicado
    try:
        reparto = calculos.distribuir_pago_canon(efectivo_pendiente, importe)
    except ValueError as exc:
        raise ReglaMovimiento(str(exc)) from exc
    reparto.update(saldo_aplicado=aplicado, saldo_disponible=disponible, pendiente_antes=pendiente,
                   pendiente_en_efectivo=efectivo_pendiente, canon=contrato_arr.pago_mensual,
                   recibido=importe, contrato_id=contrato_arr.contrato_id)
    return reparto


def importe_para_devolver(pago):
    if pago.reembolso:
        return pago.reembolso
    marca = RE_REEMBOLSO.search(pago.movimiento.descripcion_movimiento or '')
    return Decimal(marca.group(1)) if marca else calculos.CERO


def pendiente_devolucion(pago):
    if pago.movimiento.estado.nombre_estado != 'Activo':
        return calculos.CERO
    return pendientes_devolucion([pago]).get(pago.pk, calculos.CERO)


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
        vinculadas = Devolucion.objects.filter(pago_arrendamiento_id__in=pendientes,
                                               movimiento__estado__nombre_estado='Activo')
        for pk, monto in vinculadas.values_list('pago_arrendamiento_id', 'importe_devuelto'):
            pendientes[pk] -= monto
        patron = r'\[devolucion_pago=(' + '|'.join(map(str, pendientes)) + r')\]'
        movimientos = MovimientoFinanciero.objects.filter(
            propiedad_id__in=set(propiedades.values()), estado__nombre_estado='Activo',
            descripcion_movimiento__regex=patron,
        ).exclude(pk__in=Devolucion.objects.values('movimiento_id')).values_list('propiedad_id', 'descripcion_movimiento', 'monto')
        for propiedad_id, descripcion, monto in movimientos:
            ids = {marca.group(1) for marca in RE_DEVOLUCION.finditer(descripcion)}
            for texto in ids:
                if len(texto) <= 10 and texto.isascii():
                    pago_id = int(texto)
                    if propiedades.get(pago_id) == propiedad_id and texto == str(pago_id):
                        pendientes[pago_id] -= monto
    return {pk: max(calculos.CERO, monto) for pk, monto in pendientes.items()}


def canon_pendiente(contrato_arr, periodo, hasta_pago_id=None, *, antes_de_pago_id=None):
    """Canon del período menos lo ya cubierto (importe + saldo aplicado) por los pagos activos de ESTE contrato.

    El cobro se calcula por contrato de arrendamiento, no por propiedad ni por inquilino: los pagos de otro contrato
    de la misma propiedad (por ejemplo, el contrato anterior a una renovación) no reducen ni aumentan este saldo.
    `hasta_pago_id` incluye los pagos registrados hasta ese pago; `antes_de_pago_id`, solo los anteriores a él."""
    pagos = PagoArrendamiento.objects.select_related('movimiento').filter(
        contrato_arrendamiento=contrato_arr, movimiento__periodo=periodo, movimiento__estado__nombre_estado='Activo')
    if hasta_pago_id:
        pagos = pagos.filter(pk__lte=hasta_pago_id)
    if antes_de_pago_id:
        pagos = pagos.filter(pk__lt=antes_de_pago_id)
    cubierto = calculos.CERO
    for p in pagos:
        cubierto += p.importe_pagado + (p.saldo_aplicado or saldo_aplicado_de(p.movimiento))
    return max(contrato_arr.pago_mensual - cubierto, calculos.CERO)


def detalle_recibo(pago):
    """Valores del recibo (pantalla y PDF) a partir de los pagos del MISMO contrato registrados hasta este pago.

    Coinciden con el resumen que se mostró al registrar el cobro: pendiente antes = canon − pagos anteriores del contrato
    en el período; pendiente después = pendiente antes − saldo aplicado − importe recibido (nunca negativo)."""
    ca = pago.contrato_arrendamiento
    periodo = pago.movimiento.periodo
    saldo = SaldoFavor.objects.filter(pago_arrendamiento=pago).first()
    return {
        'contrato_id': ca.contrato_id, 'canon': ca.pago_mensual,
        'pendiente_antes': canon_pendiente(ca, periodo, antes_de_pago_id=pago.pk),
        'importe_pagado': pago.importe_pagado, 'saldo_aplicado': saldo_aplicado_de(pago.movimiento),
        'excedente_a_favor': saldo.importe_favor if saldo else calculos.CERO, 'saldo': saldo,
        'importe_devolucion': importe_para_devolver(pago),
        'pendiente': canon_pendiente(ca, periodo, hasta_pago_id=pago.pk),
    }


PATRON_NUMERO = re.compile(r'N\.º\s*([\w./-]+)', re.IGNORECASE)
# Documentos cuyo número identifica el registro: factura, recibo, comprobante de pago (número de transacción) y otros.
TIPOS_CON_NUMERO = {'FACTURA': ('La factura', 'registrada'), 'RECIBO': ('El recibo', 'registrado'),
                    'COMPROBANTE_PAGO': ('El comprobante de pago', 'registrado'), 'OTRO': ('El documento', 'registrado')}
CARPETAS_EQUIVALENTES = {'COMPROBANTE_PAGO': ('movimientos/comprobantes', 'comprobantes')}
NUMERO_MINIMO = 3      # un número de uno o dos caracteres no identifica un documento: no se usa para comparar


def numero_de(descripcion):
    """'Luz de marzo · N.º 001-001-000000123' -> '001-001-000000123'"""
    m = PATRON_NUMERO.search(descripcion or '')
    return m.group(1).strip('.') if m else ''


def _del_propietario(propiedad):
    """Movimientos activos de TODAS las propiedades del mismo propietario: un documento no se registra dos veces aunque
    se cargue en otra propiedad."""
    return (MovimientoFinanciero.objects.select_related('propiedad', 'documento')
            .filter(propiedad__usuario_id=propiedad.usuario_id, estado__nombre_estado='Activo'))


def _carpetas(tipo_documento):
    base = CARPETAS_EQUIVALENTES.get(tipo_documento) or ((CARPETAS_DOCUMENTO[tipo_documento],) if tipo_documento in CARPETAS_DOCUMENTO else ())
    return tuple(f'{c}/' for c in base)


def documento_repetido(propiedad, tipo_documento, numero, excluir_documento=None):
    """Movimiento activo del mismo propietario que ya registró ese número de factura, recibo, comprobante o documento."""
    firma = firma_numero(numero)
    if len(firma) < NUMERO_MINIMO:
        return None
    carpetas = _carpetas(tipo_documento)
    for mov in _del_propietario(propiedad).filter(descripcion_movimiento__icontains='N.º').order_by('-fecha_efectiva', '-pk'):
        if firma_numero((mov.documento.numero_documento if mov.documento_id else None) or numero_de(mov.descripcion_movimiento)) != firma:
            continue
        # Un número igual en un documento de otro tipo (por ejemplo, una factura y un comprobante) no es el mismo documento.
        if mov.documento_id and carpetas and not mov.documento.ruta.startswith(carpetas):
            continue
        if excluir_documento is not None and mov.documento_id == excluir_documento.pk:
            continue
        return mov
    return None


def _huella(origen):
    """SHA-256 de un archivo en disco o de un contenido en memoria."""
    h = hashlib.sha256()
    if isinstance(origen, (bytes, bytearray)):
        h.update(origen)
    else:
        with open(origen, 'rb') as f:
            for trozo in iter(lambda: f.read(1024 * 1024), b''):
                h.update(trozo)
    return h.hexdigest()


def archivo_repetido(propiedad, contenido=None, documento=None):
    """Movimiento activo del mismo propietario cuyo documento es EXACTAMENTE el mismo archivo (aunque el número no se haya leído).
    Solo se leen los archivos del mismo tamaño que el nuevo."""
    if documento is not None:
        tamano, huella = documento.tamano, _huella(srv_documentos.ruta_absoluta(documento))
    elif contenido is not None:
        tamano, huella = len(contenido), _huella(contenido)
    else:
        return None
    candidatos = _del_propietario(propiedad).filter(documento__tamano=tamano)
    if documento is not None:
        candidatos = candidatos.exclude(documento_id=documento.pk)
    for mov in candidatos.order_by('-fecha_efectiva', '-pk'):
        try:
            if _huella(srv_documentos.ruta_absoluta(mov.documento)) == huella:
                return mov
        except (OSError, PermissionError):
            continue      # archivo ausente en disco: no se puede comparar
    return None


def _donde(mov):
    return f'movimiento del {mov.fecha_efectiva:%d/%m/%Y} en {mov.propiedad} por $ {mov.monto}'


def motivo_duplicado(propiedad, tipo_documento=None, numero='', contenido=None, documento=None, excluir_documento=None):
    """Texto que explica por qué el documento ya está registrado, o None si es nuevo.

    Compara (1) el número de factura, recibo, comprobante o transacción y (2) el archivo mismo."""
    numero = (numero or '').strip()
    if numero:
        mov = documento_repetido(propiedad, tipo_documento, numero, excluir_documento or documento)
        if mov:
            articulo, participio = TIPOS_CON_NUMERO.get(tipo_documento, ('El documento', 'registrado'))
            return (f'{articulo} N.º {numero} ya está {participio}: {_donde(mov)}. '
                    'No se registra dos veces; si fue un error, anula ese movimiento y vuelve a registrarlo.')
    mov = archivo_repetido(propiedad, contenido, documento)
    if mov:
        return (f'Este mismo archivo ya está cargado en el {_donde(mov)}. No se registra dos veces; '
                'si fue un error, anula ese movimiento y vuelve a registrarlo.')
    return None


def exigir_documento_nuevo(propiedad, tipo_documento=None, numero='', documento=None):
    motivo = motivo_duplicado(propiedad, tipo_documento, numero, documento=documento)
    if motivo:
        raise ReglaMovimiento(motivo)


def _bloquear_propietario(propiedad):
    """Serializa los registros de un mismo propietario para que dos cargas simultáneas del mismo documento no pasen ambas."""
    Usuario.objects.select_for_update(no_key=True).only('pk').get(pk=propiedad.usuario_id)


def _con_numero(descripcion, numero):
    """Agrega «· N.º …» al final sin que el recorte a 250 caracteres lo corte."""
    sufijo = f'N.º {numero}'
    if not descripcion:
        return sufijo
    unido = f'{descripcion} · {sufijo}'
    return unido if len(unido) <= 250 else f'{descripcion[:250 - len(sufijo) - 3].rstrip()} · {sufijo}'


def _verificar_duplicado(propiedad, tipo, categoria, fecha, monto):
    return MovimientoFinanciero.objects.filter(
        propiedad=propiedad, tipo_movimiento=tipo, categoria=categoria, fecha_efectiva=fecha, monto=monto,
        estado__nombre_estado='Activo').exists()


@transaction.atomic
def registrar_movimiento(usuario, propiedad, tipo, categoria, fecha, monto, descripcion='', documento=None,
                         permitir_duplicado=False, tipo_documento=None, numero_documento=''):
    """Ingreso o egreso genérico (RF-20, RF-21). Falla si el mes está cerrado o el movimiento parece duplicado."""
    monto = calculos.redondear(monto)
    if monto <= 0:
        raise ReglaMovimiento('El importe debe ser mayor que cero.')
    if fecha > localdate():
        raise ReglaMovimiento('La fecha del movimiento no puede ser posterior a hoy.')
    periodo = obtener_periodo(fecha)
    exigir_periodo_abierto(periodo, propiedad.usuario_id)
    estado_propiedad = estado_bloqueado(propiedad)
    if estado_propiedad != 'Activa' and not (estado_propiedad == 'Inactiva' and tipo == 'EGRESO'):
        raise ReglaMovimiento('Una propiedad inactiva solo admite gastos.')
    _bloquear_propietario(propiedad)
    numero_documento = (numero_documento or '').strip() or numero_de(descripcion)
    # Una factura, un recibo o un comprobante con el mismo número (o el mismo archivo) no se registra dos veces,
    # en esta propiedad ni en otra del mismo propietario.
    exigir_documento_nuevo(propiedad, tipo_documento, numero_documento, documento)
    if documento and numero_documento:
        documento.numero_documento = numero_documento
        documento.save(update_fields=['numero_documento'])
    if numero_documento and not numero_de(descripcion):
        descripcion = _con_numero(descripcion, numero_documento)
    if not permitir_duplicado and _verificar_duplicado(propiedad, tipo, categoria, fecha, monto):
        raise MovimientoDuplicado('Ya existe un movimiento con la misma propiedad, categoría, fecha e importe.')
    mov = MovimientoFinanciero.objects.create(
        estado=estado('Activo'), periodo=periodo, propiedad=propiedad, categoria=categoria, documento=documento,
        tipo_movimiento=tipo, descripcion_movimiento=(descripcion or '')[:250] or None, fecha_efectiva=fecha, monto=monto)
    auditar(usuario, f'{tipo.capitalize()} {mov.pk} registrado: {categoria} {monto} ({propiedad})', 'CREAR')
    return mov


@transaction.atomic
def registrar_pago_canon(usuario, contrato_arr, fecha_pago, importe, aplicar_saldo=False, aplicar_excedente=False, documento=None, tratamiento=None,
                         tipo_documento=None, numero_documento=''):
    """RF-18: pago de canon con soporte para pagos parciales, superiores, saldo a favor y sin duplicar ingresos.

    Solo el dinero realmente recibido (`importe`) es ingreso. El saldo a favor aplicado ya fue ingreso cuando se pagó.
    """
    importe = calculos.redondear(importe)
    propiedad = contrato_arr.contrato.documento.propiedad
    if not sigue_activa(propiedad):
        raise ReglaMovimiento('Activa la propiedad antes de registrar movimientos.')
    _bloquear_propietario(propiedad)
    numero_documento = (numero_documento or '').strip()
    exigir_documento_nuevo(propiedad, tipo_documento or 'COMPROBANTE_PAGO', numero_documento, documento)
    contrato_arr = type(contrato_arr).objects.select_for_update().get(pk=contrato_arr.pk)
    sobrepago = resumen_canon(contrato_arr, fecha_pago, importe, aplicar_saldo)
    repetido = PagoArrendamiento.objects.filter(
        contrato_arrendamiento=contrato_arr, fecha_pago=fecha_pago, importe_pagado=importe,
        movimiento__estado__nombre_estado='Activo').first()
    if repetido:
        raise ReglaMovimiento(f'Ese pago ya está registrado con el recibo {repetido.numero_recibo} (misma fecha e importe). '
                              'Si es un pago distinto, revisa el importe o la fecha.')
    periodo = obtener_periodo(fecha_pago)
    exigir_periodo_abierto(periodo, propiedad.usuario_id)
    tratamiento = tratamiento or ('SALDO' if aplicar_excedente else None)
    if sobrepago['excedente'] > 0 and tratamiento not in {'SALDO', 'DEVOLUCION'}:
        raise ReglaMovimiento('Elige saldo a favor o devolución para el excedente.')
    reparto = sobrepago
    if reparto['excedente'] > 0 and tratamiento == 'SALDO':
        reparto['saldo_nuevo'] = reparto['excedente']
    categoria = categoria_sistema('INGRESO', CAT_CANON)
    desc = f'Canon {periodo}'
    reembolso = reparto['excedente'] if tratamiento == 'DEVOLUCION' else calculos.CERO
    if documento and numero_documento:
        documento.numero_documento = numero_documento
        documento.save(update_fields=['numero_documento'])
    if numero_documento:
        desc = _con_numero(desc, numero_documento)
    mov = MovimientoFinanciero.objects.create(
        estado=estado('Activo'), periodo=periodo, propiedad=propiedad, categoria=categoria, tipo_movimiento='INGRESO',
        documento=documento, descripcion_movimiento=desc, fecha_efectiva=fecha_pago, monto=importe)
    pago = PagoArrendamiento.objects.create(
        movimiento=mov, contrato_arrendamiento=contrato_arr, numero_recibo=f'R-{fecha_pago.year}-{mov.pk:06d}',
        fecha_pago=fecha_pago, importe_pagado=importe, saldo_aplicado=reparto['saldo_aplicado'], reembolso=reembolso)
    if reparto['saldo_aplicado'] > 0:
        restante = reparto['saldo_aplicado']
        for s in _saldos_previos(contrato_arr, fecha_pago).select_for_update(of=('self',)).order_by('pk'):
            libre = calculos.saldo_pendiente(s.importe_favor, s.importe_aplicado)
            if libre <= 0 or restante <= 0:
                continue
            usar = min(libre, restante)
            s.importe_aplicado += usar
            s.save(update_fields=['importe_aplicado'])
            AplicacionSaldo.objects.create(saldo=s, pago_arrendamiento=pago, fecha_aplicacion=fecha_pago,
                                            importe_aplicado=usar)
            restante -= usar
    if reparto['saldo_nuevo'] > 0:
        SaldoFavor.objects.create(pago_arrendamiento=pago, importe_favor=reparto['saldo_nuevo'])
    auditar(usuario, f'Pago de canon {pago.numero_recibo} por {importe} (contrato {contrato_arr.contrato_id})', 'CREAR')
    return pago, reparto


@transaction.atomic
def registrar_devolucion(usuario, pago, fecha, monto=None, observacion='', documento=None, tipo_documento=None, numero_documento=''):
    """RF-20: devuelve exclusivamente el excedente elegido para devolución."""
    pago = PagoArrendamiento.objects.select_for_update().get(pk=pago.pk)
    mov_pago = pago.movimiento
    if not sigue_activa(mov_pago.propiedad):
        raise ReglaMovimiento('Activa la propiedad para registrar devoluciones.')
    pendiente = pendiente_devolucion(pago)
    if fecha < pago.fecha_pago:
        raise ReglaMovimiento('La devolución no puede ser anterior al cobro original.')
    if pendiente <= 0 or (monto is not None and calculos.redondear(monto) != pendiente):
        raise ReglaMovimiento('Solo se puede devolver el excedente pendiente del cobro.')
    monto = pendiente
    categoria = categoria_sistema('EGRESO', CAT_DEVOLUCION)
    inq = pago.contrato_arrendamiento.inquilino.usuario_externo
    desc = f'Devolución a {inq} del pago {pago.numero_recibo}'
    if observacion:
        desc += f' {observacion}'
    movimiento = registrar_movimiento(usuario, mov_pago.propiedad, 'EGRESO', categoria, fecha, monto, desc, documento, permitir_duplicado=True,
                                tipo_documento=tipo_documento or 'COMPROBANTE_PAGO', numero_documento=numero_documento)

    Devolucion.objects.create(pago_arrendamiento=pago, movimiento=movimiento, fecha_devolucion=fecha,
                              importe_devuelto=monto, motivo_devolucion=observacion)
    return movimiento


@transaction.atomic
def adjuntar_documento(usuario, mov, documento, tipo_documento=None, numero_documento=''):
    """Vincula una factura, comprobante o recibo a un movimiento YA registrado sin documento.

    No crea otro movimiento ni cambia tipo, categoría, fecha o importe: solo completa `id_documento` (y el número del
    documento en la descripción, si se indicó). La acción queda en auditoría."""
    mov = MovimientoFinanciero.objects.select_for_update().select_related('estado', 'propiedad').get(pk=mov.pk)
    if documento is None:
        raise ReglaMovimiento('Selecciona el archivo que quieres adjuntar.')
    if mov.estado.nombre_estado != 'Activo':
        raise ReglaMovimiento('Solo se adjuntan documentos a movimientos activos.')
    if mov.documento_id:
        raise ReglaMovimiento('Este movimiento ya tiene un documento asociado.')
    exigir_periodo_abierto(type(mov.periodo).objects.get(pk=mov.periodo_id), mov.propiedad.usuario_id)
    _bloquear_propietario(mov.propiedad)
    numero_documento = (numero_documento or '').strip()
    # El mismo número o el mismo archivo no se registran dos veces (igual que al registrar un movimiento nuevo).
    exigir_documento_nuevo(mov.propiedad, tipo_documento, numero_documento, documento)
    campos = ['documento']
    mov.documento = documento
    if numero_documento:
        documento.numero_documento = numero_documento
        documento.save(update_fields=['numero_documento'])
    if numero_documento and not numero_de(mov.descripcion_movimiento):
        mov.descripcion_movimiento = _con_numero(mov.descripcion_movimiento or '', numero_documento)
        campos.append('descripcion_movimiento')
    mov.save(update_fields=campos)
    auditar(usuario, f'Documento {documento.pk} adjuntado al movimiento {mov.pk} ya registrado '
                     f'({mov.tipo_movimiento.lower()} {mov.monto}); no se creó otro movimiento', 'MODIFICAR')
    return mov


@transaction.atomic
def anular_movimiento(usuario, mov, motivo):
    """RF-23: anulación con fecha y motivo (el usuario queda en auditoría). Solo en meses abiertos."""
    mov = MovimientoFinanciero.objects.select_for_update().get(pk=mov.pk)
    motivo = (motivo or '').strip()
    if not motivo:
        raise ReglaMovimiento('Indique el motivo de la anulación.')
    if mov.estado.nombre_estado == 'Anulado':
        raise ReglaMovimiento('El movimiento ya está anulado.')
    exigir_periodo_abierto(type(mov.periodo).objects.get(pk=mov.periodo_id), mov.propiedad.usuario_id)
    if PagoComision.objects.filter(movimiento=mov).exists():
        raise ReglaMovimiento('Este egreso es el pago de una comisión de administrador y no se anula desde aquí.')
    if mov.documento_id and mov.tipo_movimiento == 'INGRESO' and InformeMensual.objects.filter(documento_id=mov.documento_id).exists():
        raise ReglaMovimiento('Este ingreso proviene de un informe mensual confirmado y no se anula desde aquí.')
    pago = PagoArrendamiento.objects.filter(movimiento=mov).first()
    if pago:
        if Devolucion.objects.filter(pago_arrendamiento=pago, movimiento__estado__nombre_estado='Activo').exists() or MovimientoFinanciero.objects.filter(estado__nombre_estado='Activo', propiedad=mov.propiedad,
                                               descripcion_movimiento__contains=f'[devolucion_pago={pago.pk}]').exists():
            raise ReglaMovimiento('Este pago tiene una devolución activa asociada.')
        if saldo_aplicado_de(mov) > 0:
            raise ReglaMovimiento('Este pago aplicó saldo a favor de otro pago; no se puede anular de forma aislada.')
        saldo = SaldoFavor.objects.filter(pago_arrendamiento=pago).first()
        if saldo and saldo.importe_aplicado > 0:
            raise ReglaMovimiento('El saldo a favor generado por este pago ya se aplicó a otro pago; no se puede anular.')
    mov.estado = estado('Anulado')
    mov.usuario_anula = usuario
    mov.fecha_anulacion = timezone.now()
    mov.motivo_anulacion = motivo[:250]
    mov.save(update_fields=['estado', 'usuario_anula', 'fecha_anulacion', 'motivo_anulacion'])
    auditar(usuario, f'Movimiento {mov.pk} anulado. Motivo: {motivo}', 'ANULAR', tabla='movimientos_financieros', registro_id=mov.pk)
    return mov


@transaction.atomic
def reactivar_movimiento(usuario, mov, motivo):
    mov = MovimientoFinanciero.objects.select_for_update().get(pk=mov.pk)
    periodo = type(mov.periodo).objects.select_for_update().get(pk=mov.periodo_id)
    exigir_periodo_abierto(periodo, mov.propiedad.usuario_id)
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
        origen_id = (Devolucion.objects.filter(movimiento=mov).values_list('pago_arrendamiento_id', flat=True).first()
                     or id_pago_devolucion(mov.descripcion_movimiento))
        origen = PagoArrendamiento.objects.filter(
            pk=origen_id, movimiento__propiedad=mov.propiedad, movimiento__estado__nombre_estado='Activo').first()
        if not origen:
            raise ReglaMovimiento('El pago original ya no está activo.')
        if mov.monto > pendiente_devolucion(origen):
            raise ReglaMovimiento('El pago original ya tiene devoluciones que impiden reactivar este registro.')
    elif _verificar_duplicado(mov.propiedad, mov.tipo_movimiento, mov.categoria, mov.fecha_efectiva, mov.monto):
        raise ReglaMovimiento('Existe otro movimiento activo con los mismos datos.')
    auditar(usuario, f'Movimiento {mov.pk} reactivado. Motivo: {motivo}. Anulación anterior: {mov.motivo_anulacion}', 'REACTIVAR', tabla='movimientos_financieros', registro_id=mov.pk)
    mov.estado = estado('Activo')
    mov.usuario_anula = None
    mov.fecha_anulacion = None
    mov.motivo_anulacion = None
    mov.save(update_fields=['estado', 'usuario_anula', 'fecha_anulacion', 'motivo_anulacion'])
    return mov


def totales(movimientos):
    ing = sum((m.monto for m in movimientos if m.tipo_movimiento == 'INGRESO' and m.estado.nombre_estado == 'Activo'), calculos.CERO)
    egr = sum((m.monto for m in movimientos if m.tipo_movimiento == 'EGRESO' and m.estado.nombre_estado == 'Activo'), calculos.CERO)
    return ing, egr
