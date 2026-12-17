from decimal import Decimal, InvalidOperation

from django.db import connection
from django.utils.dateparse import parse_date

from . import registros as r
from .models import (AccesoUsuario, AvisoContrato, Devolucion, Documento, Estado, ItemInventario,
                     MovimientoFinanciero, PagoArrendamiento, PorcentajeComision, Reposicion,
                     Soporte, Usuario, UsuarioExterno)


def trasladar_datos():
    """Traslada registros heredados una vez, en la transacción de sincronización."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT obj_description('accesos_usuario'::regclass, 'pg_class')")
        if cursor.fetchone()[0] == 'SWGI: respaldo v1 migrado':
            return
    eventos = r.AccionAuditoria.objects.select_related('auditoria').order_by('auditoria_id', 'pk')
    acciones = {
        r.AUTORIZAR: 'contador', r.REVOCAR: 'contador', r.EXTERNO: 'externo', r.INVENTARIO: 'item',
        r.PORCENTAJE_ALTA: 'comision', r.PORCENTAJE_BAJA: 'comision', r.CUENTA_ACTIVAR: 'cuenta',
        r.CUENTA_DESACTIVAR: 'cuenta', r.SOPORTE_SOLICITUD: 'soporte', r.SOPORTE_DESCARTAR: 'soporte_cierre',
        r.REPOSICION: 'reposicion',
    }
    usuarios = set(Usuario.objects.values_list('pk', flat=True))
    items = set(ItemInventario.objects.values_list('pk', flat=True))
    for evento in eventos:
        aud = evento.auditoria
        accion = evento.accion
        texto = aud.descripcion_auditoria or ''
        actor, fecha = aud.usuario_id, aud.fecha_cambio
        if accion == 'ANULAR' and texto.startswith('Movimiento '):
            pk = texto.split(maxsplit=2)[1]
            if pk.isascii() and pk.isdigit() and len(pk) <= 10:
                MovimientoFinanciero.objects.filter(pk=int(pk), fecha_anulacion__isnull=False).update(usuario_anula_id=actor)
        if accion not in acciones:
            if texto.startswith('SWGI:v1:contrato:'):
                pk, _ = r._leer(texto, 'contrato')
                if pk and r.Contrato.objects.filter(pk=pk).exists():
                    AvisoContrato.objects.get_or_create(contrato_id=pk, etapa_aviso=accion, defaults={'fecha_envio': fecha})
            continue
        pk, datos = r._leer(texto, acciones[accion])
        if not pk:
            continue
        if accion in (r.AUTORIZAR, r.REVOCAR) and pk in usuarios:
            vigentes = AccesoUsuario.objects.filter(otorga_id=actor, recibe_id=pk, fecha_revocado__isnull=True)
            if accion == r.AUTORIZAR and actor != pk and not vigentes.exists():
                AccesoUsuario.objects.create(otorga_id=actor, recibe_id=pk, fecha_otorgado=fecha)
            elif accion == r.REVOCAR:
                vigentes.update(fecha_revocado=fecha)
        elif accion == r.EXTERNO and datos.get('propietario') in usuarios:
            UsuarioExterno.objects.filter(pk=pk).update(usuario_registro_id=datos['propietario'])
        elif accion == r.INVENTARIO:
            cambios = {}
            if datos.get('origen') in items:
                cambios['item_origen_id'] = datos['origen']
            try:
                compra = parse_date(datos.get('adquisicion') or '')
            except (TypeError, ValueError):
                compra = None
            if compra:
                cambios['fecha_adquisicion'] = compra
            if cambios:
                ItemInventario.objects.filter(pk=pk).update(**cambios)
        elif accion in (r.PORCENTAJE_ALTA, r.PORCENTAJE_BAJA):
            try:
                porcentaje = Decimal(str(datos.get('porcentaje')))
                if not 0 < porcentaje < 100:
                    continue
            except InvalidOperation:
                continue
            if accion == r.PORCENTAJE_ALTA:
                PorcentajeComision.objects.get_or_create(porcentaje=porcentaje, fecha_vigencia_hasta=None,
                                                         defaults={'fecha_vigencia_desde': fecha.date()})
            else:
                PorcentajeComision.objects.filter(porcentaje=porcentaje, fecha_vigencia_hasta__isnull=True).update(
                    fecha_vigencia_hasta=fecha.date())
        elif accion in (r.CUENTA_ACTIVAR, r.CUENTA_DESACTIVAR):
            activa = accion == r.CUENTA_ACTIVAR
            estado = Estado.objects.get_or_create(entidad_estados='USUARIO', nombre_estado='Activa' if activa else 'Inactiva')[0]
            Usuario.objects.filter(pk=pk).update(estado=estado, motivo_desactivacion=None if activa else datos.get('motivo', '')[:200])
        elif accion == r.SOPORTE_SOLICITUD and datos.get('catalogo') and datos.get('opcion'):
            Soporte.objects.get_or_create(pk=aud.pk, defaults={
                'usuario_solicita_id': actor, 'fecha_solicitud': fecha, 'catalogo_soporte': datos['catalogo'],
                'opcion_solicitada': datos['opcion'][:50], 'correo_enviado': bool(datos.get('enviado')),
            })
        elif accion == r.SOPORTE_DESCARTAR:
            Soporte.objects.filter(pk=pk).update(usuario_atiende_id=actor, fecha_resolucion=fecha,
                                                 respuesta_soporte=datos.get('motivo', ''))
        elif accion == r.REPOSICION and pk in items and isinstance(datos.get('cantidad'), int) and datos['cantidad'] > 0:
            Reposicion.objects.create(item_id=pk, item_repone_id=datos['item'] if datos.get('item') in items else None,
                                      cantidad_repuesta=datos['cantidad'], fecha_reposicion=fecha,
                                      observaciones_reposicion=datos.get('borrador'))
    trasladar_finanzas()
    with connection.cursor() as cursor:
        cursor.execute("SELECT setval(pg_get_serial_sequence('soporte','id_soporte'), COALESCE(MAX(id_soporte),1), COUNT(*)>0) FROM soporte")
        cursor.execute("COMMENT ON TABLE accesos_usuario IS 'SWGI: respaldo v1 migrado'")


def trasladar_finanzas():
    from apps.movimientos.servicios import RE_REEMBOLSO, RE_SALDO, id_pago_devolucion, numero_de

    for pago in PagoArrendamiento.objects.select_related('movimiento').iterator():
        descripcion = pago.movimiento.descripcion_movimiento or ''
        saldo = RE_SALDO.search(descripcion)
        reembolso = RE_REEMBOLSO.search(descripcion)
        PagoArrendamiento.objects.filter(pk=pago.pk).update(
            saldo_aplicado=Decimal(saldo.group(1)) if saldo else pago.saldo_aplicado,
            reembolso=Decimal(reembolso.group(1)) if reembolso else pago.reembolso)
    for mov in MovimientoFinanciero.objects.exclude(descripcion_movimiento__isnull=True).iterator():
        texto = mov.descripcion_movimiento or ''
        numero = numero_de(texto)
        if mov.documento_id and numero:
            Documento.objects.filter(pk=mov.documento_id, numero_documento__isnull=True).update(numero_documento=numero)
        origen = id_pago_devolucion(texto)
        if origen and mov.tipo_movimiento == 'EGRESO' and PagoArrendamiento.objects.filter(
                pk=origen, movimiento__propiedad_id=mov.propiedad_id).exists():
            Devolucion.objects.get_or_create(movimiento=mov, defaults={
                'pago_arrendamiento_id': origen, 'importe_devuelto': mov.monto, 'fecha_devolucion': mov.fecha_efectiva,
                'motivo_devolucion': texto})
