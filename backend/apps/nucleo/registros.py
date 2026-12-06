"""Relaciones de aplicación registradas en las tablas originales de auditoría."""
import json
from datetime import date

from django.db import transaction

from .auditoria import auditar
from .models import AccionAuditoria, Usuario

AUTORIZAR = 'ACCESO_CONTABLE_AUTORIZAR'
REVOCAR = 'ACCESO_CONTABLE_REVOCAR'
EXTERNO = 'EXTERNO_TITULAR'
INVENTARIO = 'INVENTARIO_METADATOS'
PREFIJO = 'SWGI:v1:'


def _clave(clase, pk):
    return f'{PREFIJO}{clase}:{int(pk)}:'


def _eventos(acciones, clase, pk=None):
    clave = f'{PREFIJO}{clase}:' if pk is None else _clave(clase, pk)
    return AccionAuditoria.objects.filter(
        accion__in=acciones, auditoria__descripcion_auditoria__startswith=clave,
    ).order_by('auditoria_id', 'pk')


def _leer(texto, clase):
    prefijo = f'{PREFIJO}{clase}:'
    if not texto.startswith(prefijo):
        return None, {}
    try:
        identificador, datos = texto[len(prefijo):].split(':', 1)
        valores = json.loads(datos)
        return int(identificador), valores if isinstance(valores, dict) else {}
    except (ValueError, TypeError):
        return None, {}


def _guardar(actor, accion, clase, pk, datos):
    return auditar(actor, _clave(clase, pk) + json.dumps(datos, ensure_ascii=False, separators=(',', ':')), accion)


def _estados_contables(*, propietario=None, contador=None):
    eventos = _eventos((AUTORIZAR, REVOCAR), 'contador', contador)
    if propietario is not None:
        eventos = eventos.filter(auditoria__usuario_id=propietario)
    estados = {}
    for dueño, texto, accion in eventos.values_list(
        'auditoria__usuario_id', 'auditoria__descripcion_auditoria', 'accion',
    ):
        sujeto, _ = _leer(texto, 'contador')
        if sujeto is not None:
            estados[dueño, sujeto] = accion == AUTORIZAR
    return estados


def propietarios_de_contador(contador_id):
    return [dueño for (dueño, contador), activo in _estados_contables(contador=contador_id).items() if activo]


def contadores_de_propietario(propietario_id):
    return [contador for (dueño, contador), activo in _estados_contables(propietario=propietario_id).items() if activo]


@transaction.atomic
def registrar_autorizacion(propietario, contador, habilitar):
    # Serializa altas y revocaciones del mismo propietario sin una tabla adicional.
    propietario = Usuario.objects.select_for_update(no_key=True).get(pk=propietario.pk)
    previo = _estados_contables(propietario=propietario.pk, contador=contador)
    if previo.get((propietario.pk, contador), False) == habilitar:
        return False
    _guardar(propietario, AUTORIZAR if habilitar else REVOCAR, 'contador', contador, {})
    return True


def importar_autorizacion(propietario, contador):
    if (propietario.pk, contador) not in _estados_contables(propietario=propietario.pk, contador=contador):
        registrar_autorizacion(propietario, contador, True)


def titular_externo(externo_id):
    evento = _eventos((EXTERNO,), 'externo', externo_id).values_list(
        'auditoria__descripcion_auditoria', flat=True,
    ).last()
    return _leer(evento, 'externo')[1].get('propietario') if evento else None


def clasificar_externos(propietario):
    titulares = {}
    for texto in _eventos((EXTERNO,), 'externo').values_list('auditoria__descripcion_auditoria', flat=True):
        pk, datos = _leer(texto, 'externo')
        if pk is not None and isinstance(datos.get('propietario'), int):
            titulares[pk] = datos['propietario']
    propios = [pk for pk, dueño in titulares.items() if dueño == propietario]
    ajenos = [pk for pk, dueño in titulares.items() if dueño != propietario]
    return propios, ajenos


def registrar_titular_externo(actor, externo_id, propietario):
    return _guardar(actor, EXTERNO, 'externo', externo_id, {'propietario': propietario})


def registrar_metadatos_item(actor, item_id, incorporacion, origen=None):
    return _guardar(actor, INVENTARIO, 'item', item_id, {'incorporacion': incorporacion.isoformat(), 'origen': origen})


def metadatos_item(item):
    evento = _eventos((INVENTARIO,), 'item', item.pk).values_list(
        'auditoria__descripcion_auditoria', flat=True,
    ).last()
    if not evento:
        return item.fecha_registro, None
    datos = _leer(evento, 'item')[1]
    try:
        incorporacion = date.fromisoformat(datos['incorporacion'])
    except (KeyError, ValueError, TypeError):
        incorporacion = item.fecha_registro
    origen = datos.get('origen')
    return incorporacion, origen if isinstance(origen, int) else None


def tiene_metadatos_item(item_id):
    return _eventos((INVENTARIO,), 'item', item_id).exists()
