"""Relaciones de aplicación registradas en las tablas originales de auditoría."""
import json
from datetime import date

from django.db import transaction

from .auditoria import auditar
from .models import AccionAuditoria, AdministradorExterno, Usuario, UsuarioExterno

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


def registrar_administrador_externo(persona_id):
    """Usa la misma persona para la cuenta y la contraparte de contratos."""
    externo, _ = UsuarioExterno.objects.get_or_create(persona_id=persona_id)
    AdministradorExterno.objects.get_or_create(usuario_externo=externo)


def registrar_metadatos_item(actor, item_id, origen=None, adquisicion=None):
    """Datos del ítem que el modelo físico no tiene como columna: el lote original de una baja parcial y la
    fecha de adquisición. La fecha de incorporación ya se guarda en items_inventario.fecha_incorporacion."""
    return _guardar(actor, INVENTARIO, 'item', item_id, {
        'origen': origen, 'adquisicion': adquisicion.isoformat() if adquisicion else None,
    })


def _datos_item(item_id):
    evento = _eventos((INVENTARIO,), 'item', item_id).values_list(
        'auditoria__descripcion_auditoria', flat=True,
    ).last()
    return _leer(evento, 'item')[1] if evento else {}


def adquisicion_item(item):
    valor = _datos_item(item.pk).get('adquisicion')
    try:
        return date.fromisoformat(valor) if valor else None
    except (ValueError, TypeError):
        return None


def adquisiciones_items():
    """Fecha de adquisición de todos los ítems en una sola consulta (evita una consulta por fila en los listados)."""
    fechas = {}
    for texto in _eventos((INVENTARIO,), 'item').values_list('auditoria__descripcion_auditoria', flat=True):
        pk, datos = _leer(texto, 'item')
        if pk is None:
            continue
        try:
            fechas[pk] = date.fromisoformat(datos['adquisicion']) if datos.get('adquisicion') else fechas.get(pk)
        except (ValueError, TypeError):
            continue
    return fechas


def origen_item(item):
    origen = _datos_item(item.pk).get('origen')
    return origen if isinstance(origen, int) else None


def incorporaciones_registradas():
    """Fechas de incorporación que versiones anteriores guardaron como evento (solo para migrarlas a la columna)."""
    fechas = {}
    for texto in _eventos((INVENTARIO,), 'item').values_list('auditoria__descripcion_auditoria', flat=True):
        pk, datos = _leer(texto, 'item')
        try:
            if pk is not None and datos.get('incorporacion'):
                fechas[pk] = date.fromisoformat(datos['incorporacion'])
        except (ValueError, TypeError):
            continue
    return fechas


def tiene_metadatos_item(item_id):
    return _eventos((INVENTARIO,), 'item', item_id).exists()


CATASTRO = 'PROPIEDAD_CATASTRO'


def catastro_propiedades():
    """Identificadores que versiones anteriores guardaron como evento (solo para migrarlos a propiedades.identificador)."""
    valores = {}
    for texto in _eventos((CATASTRO,), 'predio').values_list('auditoria__descripcion_auditoria', flat=True):
        pk, datos = _leer(texto, 'predio')
        if pk is not None:
            valores[pk] = datos
    return valores


# --- Porcentajes de comisión habilitados por el administrador del sistema ----------------------------
# El modelo físico no tiene un catálogo de porcentajes: los 20, 25 y 30 % de RN-01 son la base y los que agrega
# el administrador del sistema se registran como eventos, igual que las demás relaciones de aplicación.
PORCENTAJE_ALTA = 'CATALOGO_COMISION_ALTA'
PORCENTAJE_BAJA = 'CATALOGO_COMISION_BAJA'


def porcentajes_habilitados():
    from decimal import Decimal, InvalidOperation
    from .servicios.calculos import PORCENTAJES_COMISION
    estados = dict.fromkeys(PORCENTAJES_COMISION, True)
    for texto, accion in _eventos((PORCENTAJE_ALTA, PORCENTAJE_BAJA), 'comision').values_list(
            'auditoria__descripcion_auditoria', 'accion'):
        _, datos = _leer(texto, 'comision')
        try:
            valor = Decimal(str(datos.get('porcentaje')))
        except (InvalidOperation, TypeError, ValueError):
            continue
        estados[valor] = accion == PORCENTAJE_ALTA
    return sorted(v for v, activo in estados.items() if activo)


def registrar_porcentaje(actor, porcentaje, habilitar=True):
    centesimas = int(porcentaje * 100)
    return _guardar(actor, PORCENTAJE_ALTA if habilitar else PORCENTAJE_BAJA, 'comision', centesimas,
                    {'porcentaje': str(porcentaje)})


# --- Activación y desactivación de cuentas (administrador del sistema) ---------------------------------
# La tabla usuarios no tiene una columna de estado: la decisión del administrador se registra como evento de
# auditoría y rige el último evento de cada cuenta. Una cuenta sin eventos está activa.
CUENTA_ACTIVAR = 'CUENTA_ACTIVAR'
CUENTA_DESACTIVAR = 'CUENTA_DESACTIVAR'


def registrar_estado_cuenta(actor, usuario_id, activa, motivo=''):
    return _guardar(actor, CUENTA_ACTIVAR if activa else CUENTA_DESACTIVAR, 'cuenta', usuario_id,
                    {'motivo': (motivo or '')[:200]})


def cuenta_desactivada(usuario_id):
    if usuario_id is None:
        return False
    ultimo = _eventos((CUENTA_ACTIVAR, CUENTA_DESACTIVAR), 'cuenta', usuario_id).values_list('accion', flat=True).last()
    return ultimo == CUENTA_DESACTIVAR


def cuentas_desactivadas():
    """Conjunto de ids de usuario cuya última decisión fue desactivar la cuenta."""
    estados = {}
    for texto, accion in _eventos((CUENTA_ACTIVAR, CUENTA_DESACTIVAR), 'cuenta').values_list(
            'auditoria__descripcion_auditoria', 'accion'):
        pk, _ = _leer(texto, 'cuenta')
        if pk is not None:
            estados[pk] = accion == CUENTA_DESACTIVAR
    return {pk for pk, desactivada in estados.items() if desactivada}


# --- Avisos por correo ya enviados (para no repetirlos) --------------------------------------------------

def aviso_enviado(accion, clase, pk, referencia=None):
    """True si ya se registró ese aviso; `referencia` distingue, por ejemplo, el vencimiento de un contrato renovado."""
    for texto in _eventos((accion,), clase, pk).values_list('auditoria__descripcion_auditoria', flat=True):
        if referencia is None or _leer(texto, clase)[1].get('referencia') == referencia:
            return True
    return False


def registrar_aviso(actor, accion, clase, pk, referencia=None):
    return _guardar(actor, accion, clase, pk, {'referencia': referencia})


# --- Solicitudes de soporte (resumen para el administrador del sistema) --------------------------------
# Cada solicitud se registra como evento en las tablas de auditoría; descartarla agrega otro evento que apunta
# al id de auditoría de la solicitud. Una solicitud está atendida cuando la opción ya existe en el catálogo.
SOPORTE_SOLICITUD = 'SOPORTE_SOLICITUD'
SOPORTE_DESCARTAR = 'SOPORTE_DESCARTAR'


def registrar_solicitud_soporte(actor, catalogo, opcion, enviado):
    return _guardar(actor, SOPORTE_SOLICITUD, 'soporte', actor.pk,
                    {'catalogo': catalogo, 'opcion': opcion[:50], 'enviado': bool(enviado)})


def solicitudes_soporte_registradas():
    """[(id_auditoria, fecha, usuario, {'catalogo', 'opcion', 'enviado'})] de la más reciente a la más antigua."""
    filas = []
    eventos = (_eventos((SOPORTE_SOLICITUD,), 'soporte').select_related('auditoria__usuario__rol', 'auditoria__usuario__persona')
               .order_by('-auditoria_id'))
    for ev in eventos:
        _, datos = _leer(ev.auditoria.descripcion_auditoria, 'soporte')
        if datos.get('catalogo') and datos.get('opcion'):
            filas.append((ev.auditoria_id, ev.auditoria.fecha_cambio, ev.auditoria.usuario, datos))
    return filas


def registrar_descarte_solicitud(actor, solicitud_id, motivo=''):
    return _guardar(actor, SOPORTE_DESCARTAR, 'soporte_cierre', solicitud_id, {'motivo': (motivo or '')[:200]})


def solicitudes_descartadas():
    """{id_auditoria de la solicitud: motivo}"""
    cerradas = {}
    for texto in _eventos((SOPORTE_DESCARTAR,), 'soporte_cierre').values_list('auditoria__descripcion_auditoria', flat=True):
        pk, datos = _leer(texto, 'soporte_cierre')
        if pk is not None:
            cerradas[pk] = datos.get('motivo') or ''
    return cerradas


# --- Reposiciones de inventario ---------------------------------------------------------------------------
# items_inventario.id_item_remplazo enlaza la baja con el ítem que la repone. Cuando la reposición se suma a un ítem
# que ya existía (mismo nombre, categoría, precio y estado) ese ítem tiene más unidades que las repuestas; aquí se
# guarda cuántas unidades se repusieron para mostrarlo sin confusión.
REPOSICION = 'INVENTARIO_REPOSICION'


def registrar_reposicion(actor, item_baja_id, cantidad, item_nuevo_id=None, *, borrador=None):
    """Cada reposición queda registrada con sus unidades (y el ítem que las recibió): una baja se puede reponer en varias veces."""
    datos = {'cantidad': int(cantidad)}
    if item_nuevo_id:
        datos['item'] = int(item_nuevo_id)
    if borrador:
        datos['borrador'] = borrador
    return _guardar(actor, REPOSICION, 'reposicion', item_baja_id, datos)


def reposicion_confirmada(item_baja_id, borrador):
    if not borrador:
        return False
    eventos = _eventos((REPOSICION,), 'reposicion', item_baja_id)
    return any(_leer(texto, 'reposicion')[1].get('borrador') == borrador
               for texto in eventos.values_list('auditoria__descripcion_auditoria', flat=True))


def reposiciones():
    """{id del ítem dado de baja: [(id del ítem que repuso o None, unidades), ...]} en el orden en que se hicieron."""
    lista = {}
    for texto in _eventos((REPOSICION,), 'reposicion').values_list('auditoria__descripcion_auditoria', flat=True):
        pk, datos = _leer(texto, 'reposicion')
        if pk is not None and isinstance(datos.get('cantidad'), int):
            lista.setdefault(pk, []).append((datos.get('item') if isinstance(datos.get('item'), int) else None, datos['cantidad']))
    return lista


def cantidades_repuestas():
    """{id del ítem dado de baja: unidades repuestas en total (suma de todas las reposiciones)}"""
    return {pk: sum(c for _, c in partes) for pk, partes in reposiciones().items()}


def ultimas_repuestas():
    """{id del ítem dado de baja: unidades de la última reposición}"""
    return {pk: partes[-1][1] for pk, partes in reposiciones().items()}
