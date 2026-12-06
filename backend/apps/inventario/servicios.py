"""Inventario de propiedades (RF-31 a RF-35)."""
from decimal import Decimal

from django.db import transaction
from django.utils.timezone import localdate

from apps.contratos.servicios import modalidad_actual
from apps.nucleo.auditoria import auditar
from apps.nucleo.registros import registrar_metadatos_item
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


def _fechas(datos):
    hoy = localdate()
    incorporacion = datos.get('fecha_incorporacion', datos.get('fecha_registro', hoy))
    if incorporacion > hoy:
        raise ReglaInventario('La incorporación no puede tener una fecha futura.')
    return hoy, incorporacion


@transaction.atomic
def registrar_item(usuario, propiedad, d):
    registro, incorporacion = _fechas(d)
    item = ItemInventario.objects.create(
        estado=d['estado'], propiedad=propiedad, categoria=d['categoria'], descripcion_item=d['descripcion'],
        observaciones_item=d.get('observaciones') or None, cantidad=d['cantidad'], valor_unitario=d['valor_unitario'],
        fecha_registro=registro)
    registrar_metadatos_item(usuario, item.pk, incorporacion)
    HistorialInventario.objects.create(item=item, estado=item.estado, usuario=usuario, observaciones_historial='Registro inicial')
    auditar(usuario, f'Ítem {item.pk} registrado en la propiedad {propiedad.pk}', 'CREAR')
    return item


@transaction.atomic
def cambiar_estado(usuario, item, nuevo, observaciones='', cantidad_baja=None):
    """RF-32. Un ítem dado de baja se conserva en el historial y ya no cambia de estado."""
    item = ItemInventario.objects.select_for_update().get(pk=item.pk)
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
                cantidad=cantidad, valor_unitario=item.valor_unitario, fecha_registro=item.fecha_registro)
            registrar_metadatos_item(usuario, baja.pk, item.fecha_incorporacion, item.pk)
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


def validar_reposicion(item_baja):
    if modalidad_actual(item_baja.propiedad) == 'Temporal':
        raise ReglaInventario(REPOSICION_TEMPORAL)
    if item_baja.estado.nombre_estado != BAJA:
        raise ReglaInventario('Solo se puede reponer un ítem dado de baja.')
    if item_baja.item_remplazo_id:
        raise ReglaInventario('Este ítem ya tiene un reemplazo registrado.')


@transaction.atomic
def reponer(usuario, item_baja, d):
    """RF-33: crea un ítem nuevo y lo vincula al bien dado de baja."""
    item_baja = ItemInventario.objects.select_for_update().get(pk=item_baja.pk)
    validar_reposicion(item_baja)
    registro, incorporacion = _fechas(d)
    nuevo = ItemInventario.objects.create(
        estado=estado('Nuevo'), propiedad=item_baja.propiedad, categoria=d['categoria'], descripcion_item=d['descripcion'],
        observaciones_item=d.get('observaciones') or None, cantidad=d['cantidad'], valor_unitario=d['valor_unitario'],
        fecha_registro=registro)
    registrar_metadatos_item(usuario, nuevo.pk, incorporacion)
    HistorialInventario.objects.create(item=nuevo, estado=nuevo.estado, usuario=usuario,
                                       observaciones_historial=f'Reposición del ítem {item_baja.pk}')
    item_baja.item_remplazo = nuevo
    item_baja.save(update_fields=['item_remplazo'])
    auditar(usuario, f'Ítem {item_baja.pk} repuesto por el ítem {nuevo.pk}', 'REPOSICION')
    return nuevo
