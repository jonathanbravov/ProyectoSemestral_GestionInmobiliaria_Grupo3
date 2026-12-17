"""Persistencia de relaciones del modelo Respaldo y lectura de eventos heredados."""
import json
from datetime import date

from django.db import transaction
from django.utils import timezone

from .auditoria import auditar
from .models import (AccesoUsuario, AccionAuditoria, AdministradorExterno, AvisoContrato, Contrato,
                     Estado, ItemInventario, PorcentajeComision, Reposicion, Soporte, Usuario, UsuarioExterno)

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
    qs = AccesoUsuario.objects.order_by('fecha_otorgado', 'pk')
    if propietario is not None:
        qs = qs.filter(otorga_id=propietario)
    if contador is not None:
        qs = qs.filter(recibe_id=contador)
    return {(dueno, usuario): fin is None for dueno, usuario, fin in
            qs.values_list('otorga_id', 'recibe_id', 'fecha_revocado')}


def propietarios_de_contador(contador_id):
    return [dueño for (dueño, contador), activo in _estados_contables(contador=contador_id).items() if activo]


def contadores_de_propietario(propietario_id):
    return [contador for (dueño, contador), activo in _estados_contables(propietario=propietario_id).items() if activo]


@transaction.atomic
def registrar_autorizacion(propietario, contador, habilitar):
    # Serializa altas y revocaciones del mismo propietario.
    propietario = Usuario.objects.select_for_update(no_key=True).get(pk=propietario.pk)
    previo = _estados_contables(propietario=propietario.pk, contador=contador)
    if previo.get((propietario.pk, contador), False) == habilitar:
        return False
    if habilitar:
        AccesoUsuario.objects.create(otorga=propietario, recibe_id=contador)
    else:
        AccesoUsuario.objects.filter(otorga=propietario, recibe_id=contador, fecha_revocado__isnull=True).update(
            fecha_revocado=timezone.now())
    _guardar(propietario, AUTORIZAR if habilitar else REVOCAR, 'contador', contador, {})
    return True


def importar_autorizacion(propietario, contador):
    if (propietario.pk, contador) not in _estados_contables(propietario=propietario.pk, contador=contador):
        registrar_autorizacion(propietario, contador, True)


def titular_externo(externo_id):
    return UsuarioExterno.objects.filter(pk=externo_id).values_list('usuario_registro_id', flat=True).first()


def clasificar_externos(propietario):
    titulares = UsuarioExterno.objects.exclude(usuario_registro__isnull=True)
    propios = list(titulares.filter(usuario_registro_id=propietario).values_list('pk', flat=True))
    ajenos = list(titulares.exclude(usuario_registro_id=propietario).values_list('pk', flat=True))
    return propios, ajenos


def registrar_titular_externo(actor, externo_id, propietario):
    UsuarioExterno.objects.filter(pk=externo_id).update(usuario_registro_id=propietario)
    return _guardar(actor, EXTERNO, 'externo', externo_id, {'propietario': propietario})


def registrar_administrador_externo(persona_id):
    """Usa la misma persona para la cuenta y la contraparte de contratos."""
    externo, _ = UsuarioExterno.objects.get_or_create(persona_id=persona_id)
    AdministradorExterno.objects.get_or_create(usuario_externo=externo)


def registrar_metadatos_item(actor, item_id, origen=None, adquisicion=None):
    ItemInventario.objects.filter(pk=item_id).update(item_origen_id=origen, fecha_adquisicion=adquisicion)
    return _guardar(actor, INVENTARIO, 'item', item_id, {
        'origen': origen, 'adquisicion': adquisicion.isoformat() if adquisicion else None,
    })


def _datos_item(item_id):
    evento = _eventos((INVENTARIO,), 'item', item_id).values_list(
        'auditoria__descripcion_auditoria', flat=True,
    ).last()
    return _leer(evento, 'item')[1] if evento else {}


def adquisicion_item(item):
    return item.fecha_adquisicion


def adquisiciones_items():
    return dict(ItemInventario.objects.exclude(fecha_adquisicion__isnull=True).values_list('pk', 'fecha_adquisicion'))


def origen_item(item):
    return item.item_origen_id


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
PORCENTAJE_ALTA = 'CATALOGO_COMISION_ALTA'
PORCENTAJE_BAJA = 'CATALOGO_COMISION_BAJA'


def porcentajes_habilitados():
    return list(PorcentajeComision.objects.filter(fecha_vigencia_hasta__isnull=True)
                .order_by('porcentaje').values_list('porcentaje', flat=True))


def registrar_porcentaje(actor, porcentaje, habilitar=True):
    if habilitar:
        PorcentajeComision.objects.get_or_create(porcentaje=porcentaje, fecha_vigencia_hasta=None)
    else:
        PorcentajeComision.objects.filter(porcentaje=porcentaje, fecha_vigencia_hasta__isnull=True).update(
            fecha_vigencia_hasta=timezone.localdate())
    centesimas = int(porcentaje * 100)
    return _guardar(actor, PORCENTAJE_ALTA if habilitar else PORCENTAJE_BAJA, 'comision', centesimas,
                    {'porcentaje': str(porcentaje)})


# --- Activación y desactivación de cuentas (administrador del sistema) ---------------------------------
CUENTA_ACTIVAR = 'CUENTA_ACTIVAR'
CUENTA_DESACTIVAR = 'CUENTA_DESACTIVAR'


def registrar_estado_cuenta(actor, usuario_id, activa, motivo=''):
    estado = Estado.objects.get_or_create(entidad_estados='USUARIO', nombre_estado='Activa' if activa else 'Inactiva')[0]
    Usuario.objects.filter(pk=usuario_id).update(estado=estado, motivo_desactivacion=None if activa else (motivo or '')[:200])
    return _guardar(actor, CUENTA_ACTIVAR if activa else CUENTA_DESACTIVAR, 'cuenta', usuario_id,
                    {'motivo': (motivo or '')[:200]})


def cuenta_desactivada(usuario_id):
    return Usuario.objects.filter(pk=usuario_id, estado__entidad_estados='USUARIO', estado__nombre_estado='Inactiva').exists()


def cuentas_desactivadas():
    return set(Usuario.objects.filter(estado__entidad_estados='USUARIO', estado__nombre_estado='Inactiva')
               .values_list('pk', flat=True))


# --- Avisos por correo ya enviados (para no repetirlos) --------------------------------------------------

def aviso_enviado(accion, clase, pk, referencia=None):
    """True si ya se registró ese aviso; `referencia` distingue, por ejemplo, el vencimiento de un contrato renovado."""
    if clase == 'contrato':
        return AvisoContrato.objects.filter(contrato_id=pk, etapa_aviso=accion).exists()
    for texto in _eventos((accion,), clase, pk).values_list('auditoria__descripcion_auditoria', flat=True):
        if referencia is None or _leer(texto, clase)[1].get('referencia') == referencia:
            return True
    return False


def registrar_aviso(actor, accion, clase, pk, referencia=None):
    if clase == 'contrato':
        AvisoContrato.objects.get_or_create(contrato_id=pk, etapa_aviso=accion)
    return _guardar(actor, accion, clase, pk, {'referencia': referencia})


# --- Solicitudes de soporte (resumen para el administrador del sistema) --------------------------------
SOPORTE_SOLICITUD = 'SOPORTE_SOLICITUD'
SOPORTE_DESCARTAR = 'SOPORTE_DESCARTAR'


def registrar_solicitud_soporte(actor, catalogo, opcion, enviado):
    _guardar(actor, SOPORTE_SOLICITUD, 'soporte', actor.pk, {'catalogo': catalogo, 'opcion': opcion[:50], 'enviado': bool(enviado)})
    return Soporte.objects.create(usuario_solicita=actor, catalogo_soporte=catalogo,
                                  opcion_solicitada=opcion[:50], correo_enviado=enviado)


def solicitudes_soporte_registradas():
    return [(s.pk, s.fecha_solicitud, s.usuario_solicita, {'catalogo': s.catalogo_soporte,
             'opcion': s.opcion_solicitada, 'enviado': s.correo_enviado})
            for s in Soporte.objects.select_related('usuario_solicita__rol', 'usuario_solicita__persona').order_by('-pk')]


def registrar_descarte_solicitud(actor, solicitud_id, motivo=''):
    _guardar(actor, SOPORTE_DESCARTAR, 'soporte_cierre', solicitud_id, {'motivo': (motivo or '')[:200]})
    Soporte.objects.filter(pk=solicitud_id).update(usuario_atiende=actor, fecha_resolucion=timezone.now(),
                                                  respuesta_soporte=(motivo or '')[:200])


def solicitudes_descartadas():
    return dict(Soporte.objects.filter(fecha_resolucion__isnull=False).values_list('pk', 'respuesta_soporte'))


# --- Reposiciones de inventario ---------------------------------------------------------------------------
REPOSICION = 'INVENTARIO_REPOSICION'


def registrar_reposicion(actor, item_baja_id, cantidad, item_nuevo_id=None, *, borrador=None):
    return Reposicion.objects.create(item_id=item_baja_id, item_repone_id=item_nuevo_id, cantidad_repuesta=cantidad,
                                     observaciones_reposicion=borrador)


def reposicion_confirmada(item_baja_id, borrador):
    return bool(borrador and Reposicion.objects.filter(item_id=item_baja_id, observaciones_reposicion=borrador).exists())


def reposiciones():
    lista = {}
    for pk, item, cantidad in Reposicion.objects.order_by('pk').values_list('item_id', 'item_repone_id', 'cantidad_repuesta'):
        lista.setdefault(pk, []).append((item, cantidad))
    return lista


def cantidades_repuestas():
    """{id del ítem dado de baja: unidades repuestas en total (suma de todas las reposiciones)}"""
    return {pk: sum(c for _, c in partes) for pk, partes in reposiciones().items()}


def ultimas_repuestas():
    """{id del ítem dado de baja: unidades de la última reposición}"""
    return {pk: partes[-1][1] for pk, partes in reposiciones().items()}
