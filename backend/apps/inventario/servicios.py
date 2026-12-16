"""Inventario de propiedades (RF-31 a RF-35)."""
from decimal import Decimal

from django.db import transaction
from django.utils.timezone import localdate

from apps.contratos.servicios import modalidad_actual
from apps.propiedades.servicios import sigue_activa
from apps.nucleo.auditoria import auditar
from apps.nucleo.registros import cantidades_repuestas, registrar_metadatos_item, registrar_reposicion, reposicion_confirmada
from apps.nucleo.models import Estado, HistorialInventario, ItemInventario
from apps.nucleo.servicios import calculos

BAJA = 'Dado de baja'
CATEGORIA_REPOSICION = 'Reposición de inventario'
REPOSICION_TEMPORAL = 'En renta temporal la reposición la gestiona el administrador externo'


class ReglaInventario(Exception):
    pass


def estado(nombre):
    return Estado.objects.get(entidad_estados='ITEM', nombre_estado=nombre)


def items_activos(propiedad):
    """RN-20: el inventario activo excluye los ítems dados de baja."""
    return ItemInventario.objects.select_related('estado', 'categoria').filter(propiedad=propiedad).exclude(estado__nombre_estado=BAJA)


def items_baja(propiedad):
    return ItemInventario.objects.select_related('estado', 'categoria').filter(
        propiedad=propiedad, estado__nombre_estado=BAJA).order_by('-fecha_registro')


def valor_total_activo(propiedad):
    """RF-34: suma de cantidad x valor unitario de los ítems activos."""
    return sum((calculos.valor_total_item(i.cantidad, i.valor_unitario) for i in items_activos(propiedad)), calculos.CERO)


DANADO = 'Dañado'


def resumen_valor(propiedad):
    """Valor del equipamiento activo y cuánto de él está dañado (sigue siendo activo hasta que se da de baja, RN-20)."""
    total = danado = calculos.CERO
    unidades = unidades_danadas = filas = 0
    for i in items_activos(propiedad):
        filas += 1
        valor = calculos.valor_total_item(i.cantidad, i.valor_unitario)
        total += valor
        unidades += i.cantidad
        if i.estado.nombre_estado == DANADO:
            danado += valor
            unidades_danadas += i.cantidad
    return {'total': total, 'danado': danado, 'operativo': total - danado,
            'unidades': unidades, 'unidades_danadas': unidades_danadas, 'unidades_operativas': unidades - unidades_danadas,
            'items': filas}


def _fechas(datos):
    hoy = localdate()
    incorporacion = datos.get('fecha_incorporacion', datos.get('fecha_registro', hoy))
    if incorporacion > hoy:
        raise ReglaInventario('La incorporación no puede tener una fecha futura.')
    compra = datos.get('fecha_adquisicion')
    if not compra:
        raise ReglaInventario('La fecha de adquisición es obligatoria.')
    if compra > incorporacion:
        raise ReglaInventario('La adquisición no puede ser posterior a la incorporación.')
    return hoy, incorporacion


def normalizar_nombre(texto):
    """' Cama  QUEEN ' -> 'cama queen': mismo ítem sin importar mayúsculas ni espacios."""
    return ' '.join((texto or '').split()).casefold()


def item_existente(propiedad, d, excluir=None):
    """Ítem activo de la propiedad con el mismo nombre. Devuelve (item, igual): `igual` indica que también coinciden
    categoría, precio unitario y estado, de modo que las unidades nuevas se pueden sumar sin perder información."""
    nombre = normalizar_nombre(d['descripcion'])
    candidatos = items_activos(propiedad).select_for_update(of=('self',)).order_by('pk')
    if excluir:
        candidatos = candidatos.exclude(pk=excluir)
    for item in candidatos:
        if normalizar_nombre(item.descripcion_item) == nombre:
            estado_nuevo = d.get('estado') or estado('Nuevo')
            igual = (item.categoria_id == d['categoria'].pk and item.valor_unitario == d['valor_unitario']
                     and item.estado_id == estado_nuevo.pk)
            return item, igual
    return None, False


def _diferencias(item, d):
    estado_nuevo = d.get('estado') or estado('Nuevo')
    partes = []
    if item.categoria_id != d['categoria'].pk:
        partes.append(f'categoría {item.categoria}')
    if item.valor_unitario != d['valor_unitario']:
        partes.append(f'precio unitario $ {item.valor_unitario}')
    if item.estado_id != estado_nuevo.pk:
        partes.append(f'estado {item.estado}')
    return ', '.join(partes)


def _sumar_unidades(usuario, item, d, nota):
    item.cantidad += d['cantidad']
    item.save(update_fields=['cantidad'])
    compra = d.get('fecha_adquisicion')
    texto = f'{nota}: se sumaron {d["cantidad"]} unidades' + (f' adquiridas el {compra:%d/%m/%Y}' if compra else '') + \
        f'. Total: {item.cantidad}.'
    if d.get('observaciones'):
        texto += f' {d["observaciones"]}'
    HistorialInventario.objects.create(item=item, estado=item.estado, usuario=usuario, observaciones_historial=texto[:500])
    auditar(usuario, f'Ítem {item.pk}: {texto}', 'MODIFICAR')
    return item


@transaction.atomic
def registrar_item(usuario, propiedad, d):
    """Registra un bien. Si ya existe uno activo con el mismo nombre, categoría, precio y estado, se le suman las
    unidades en lugar de duplicarlo; si existe con el mismo nombre pero otros datos, se pide un nombre que lo distinga.
    El ítem devuelto tiene `sumado=True` cuando las unidades se agregaron a uno existente."""
    if not sigue_activa(propiedad):
        raise ReglaInventario('Activa la propiedad antes de agregar inventario.')
    registro, incorporacion = _fechas(d)
    existente, igual = item_existente(propiedad, d)
    if existente and igual:
        existente = _sumar_unidades(usuario, existente, d, 'Ingreso de unidades')
        existente.sumado = True
        return existente
    if existente:
        raise ReglaInventario(
            f'Ya existe «{existente.descripcion_item}» en esta propiedad con otros datos ({_diferencias(existente, d)}). '
            f'Si es el mismo bien, usa ese ítem; si es otro, ponle un nombre que lo distinga (por ejemplo, «{existente.descripcion_item} sala»).')
    item = ItemInventario.objects.create(
        estado=d['estado'], propiedad=propiedad, categoria=d['categoria'], descripcion_item=d['descripcion'],
        observaciones_item=d.get('observaciones') or None, cantidad=d['cantidad'], valor_unitario=d['valor_unitario'],
        fecha_registro=registro, fecha_incorporacion=incorporacion)
    registrar_metadatos_item(usuario, item.pk, adquisicion=d['fecha_adquisicion'])
    item.fecha_adquisicion = d['fecha_adquisicion']
    HistorialInventario.objects.create(item=item, estado=item.estado, usuario=usuario, observaciones_historial='Registro inicial')
    auditar(usuario, f'Ítem {item.pk} registrado en la propiedad {propiedad.pk}', 'CREAR')
    item.sumado = False
    return item


@transaction.atomic
def cambiar_estado(usuario, item, nuevo, observaciones='', cantidad_baja=None):
    """RF-32. Un ítem dado de baja se conserva en el historial y ya no cambia de estado."""
    item = ItemInventario.objects.select_for_update().get(pk=item.pk)
    if not sigue_activa(item.propiedad):
        raise ReglaInventario('Activa la propiedad antes de cambiar el estado o dar de baja ítems.')
    if item.estado.nombre_estado == BAJA:
        raise ReglaInventario('El ítem ya fue dado de baja y se conserva solo para consulta.')
    if nuevo.pk == item.estado_id:
        raise ReglaInventario('El ítem ya tiene ese estado.')
    if nuevo.nombre_estado == BAJA:
        cantidad = item.cantidad if cantidad_baja is None else cantidad_baja
        if not isinstance(cantidad, int) or not 1 <= cantidad <= item.cantidad:
            raise ReglaInventario('La baja debe estar entre 1 y las unidades activas.')
        if cantidad < item.cantidad:
            item.cantidad -= cantidad
            item.save(update_fields=['cantidad'])
            baja = ItemInventario.objects.create(
                estado=nuevo, propiedad=item.propiedad, categoria=item.categoria,
                descripcion_item=item.descripcion_item, observaciones_item=observaciones or None,
                cantidad=cantidad, valor_unitario=item.valor_unitario, fecha_registro=item.fecha_registro,
                fecha_incorporacion=item.fecha_incorporacion)
            registrar_metadatos_item(usuario, baja.pk, origen=item.pk, adquisicion=item.fecha_adquisicion)
            baja.item_origen_id = item.pk
            baja.fecha_adquisicion = item.fecha_adquisicion
            nota = f'Baja parcial de {cantidad} unidades. Quedan {item.cantidad} activas. {observaciones}'.strip()
            HistorialInventario.objects.create(item=item, estado=item.estado, usuario=usuario, observaciones_historial=nota)
            HistorialInventario.objects.create(item=baja, estado=nuevo, usuario=usuario, observaciones_historial=nota)
            auditar(usuario, f'Ítem {item.pk}: {nota}', 'ESTADO')
            return baja
    item.estado = nuevo
    item.save(update_fields=['estado'])
    HistorialInventario.objects.create(item=item, estado=nuevo, usuario=usuario, observaciones_historial=observaciones or None)
    auditar(usuario, f'Ítem {item.pk}: estado -> {nuevo}', 'ESTADO')
    return item


SESION_REPOSICION = 'reposicion_inventario'


def unidades_repuestas(item_baja, repuestas=None):
    """Unidades de la baja que ya se repusieron (sumando todas las reposiciones)."""
    if not item_baja.item_remplazo_id:
        return 0
    repuestas = cantidades_repuestas() if repuestas is None else repuestas
    # Versiones anteriores no guardaban la cantidad repuesta: el ítem de reposición la tenía completa.
    return min(repuestas.get(item_baja.pk, item_baja.item_remplazo.cantidad), item_baja.cantidad)


def unidades_faltantes(item_baja, repuestas=None):
    return max(item_baja.cantidad - unidades_repuestas(item_baja, repuestas), 0)


def validar_reposicion(item_baja):
    if modalidad_actual(item_baja.propiedad) == 'Temporal':
        raise ReglaInventario(REPOSICION_TEMPORAL)
    if item_baja.estado.nombre_estado != BAJA:
        raise ReglaInventario('Solo se puede reponer un ítem dado de baja.')
    if item_baja.item_remplazo_id and unidades_faltantes(item_baja) == 0:
        raise ReglaInventario('Este ítem ya está repuesto por completo.')


@transaction.atomic
def reponer(usuario, item_baja, d, *, borrador=None):
    """RF-33: crea un ítem nuevo (o suma a uno igual) y lo vincula al bien dado de baja. Se puede reponer en varias veces hasta
    completar las unidades dadas de baja; el vínculo apunta a la reposición más reciente y cada una queda registrada."""
    if not sigue_activa(item_baja.propiedad):
        raise ReglaInventario('Activa la propiedad antes de reponer inventario.')
    item_baja = ItemInventario.objects.select_for_update().get(pk=item_baja.pk)
    if reposicion_confirmada(item_baja.pk, borrador):
        raise ReglaInventario('Esta reposición ya fue confirmada.')
    validar_reposicion(item_baja)
    faltan = unidades_faltantes(item_baja)
    if d['cantidad'] < 1:
        raise ReglaInventario('Indica al menos una unidad para reponer.')
    if d['cantidad'] > faltan:
        raise ReglaInventario(
            f'Solo se dieron de baja {item_baja.cantidad} unidades: no se pueden reponer más.' if faltan == item_baja.cantidad else
            f'Ya se repusieron {item_baja.cantidad - faltan} de {item_baja.cantidad} unidades: solo faltan {faltan}, no se pueden reponer más.')
    registro, incorporacion = _fechas(d)
    existente, igual = item_existente(item_baja.propiedad, {**d, 'estado': estado('Nuevo')})
    if existente and not igual:
        raise ReglaInventario(
            f'Ya existe «{existente.descripcion_item}» activo con otros datos ({_diferencias(existente, {**d, "estado": estado("Nuevo")})}). '
            'Usa el mismo precio y categoría para sumarlo, o ponle un nombre que lo distinga.')
    if existente:
        # La reposición se suma al ítem activo igual y la baja queda enlazada a él (sin ítems duplicados).
        nuevo = _sumar_unidades(usuario, existente, d, f'Reposición del ítem {item_baja.pk}')
        item_baja.item_remplazo = nuevo
        item_baja.save(update_fields=['item_remplazo'])
        registrar_reposicion(usuario, item_baja.pk, d['cantidad'], nuevo.pk, borrador=borrador)
        auditar(usuario, f'Ítem {item_baja.pk} repuesto con {d["cantidad"]} unidades sumadas al ítem {nuevo.pk}', 'REPOSICION')
        return nuevo
    nuevo = ItemInventario.objects.create(
        estado=estado('Nuevo'), propiedad=item_baja.propiedad, categoria=d['categoria'], descripcion_item=d['descripcion'],
        observaciones_item=d.get('observaciones') or None, cantidad=d['cantidad'], valor_unitario=d['valor_unitario'],
        fecha_registro=registro, fecha_incorporacion=incorporacion)
    registrar_metadatos_item(usuario, nuevo.pk, adquisicion=d['fecha_adquisicion'])
    nuevo.fecha_adquisicion = d['fecha_adquisicion']
    HistorialInventario.objects.create(item=nuevo, estado=nuevo.estado, usuario=usuario,
                                       observaciones_historial=f'Reposición del ítem {item_baja.pk}')
    item_baja.item_remplazo = nuevo
    item_baja.save(update_fields=['item_remplazo'])
    registrar_reposicion(usuario, item_baja.pk, d['cantidad'], nuevo.pk, borrador=borrador)
    auditar(usuario, f'Ítem {item_baja.pk} repuesto por el ítem {nuevo.pk} ({d["cantidad"]} unidades)', 'REPOSICION')
    return nuevo
