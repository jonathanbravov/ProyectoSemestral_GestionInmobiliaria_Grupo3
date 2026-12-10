"""Avisos por correo al propietario cuando el plazo de alerta de un contrato se acerca a cero."""
from django.db import transaction
from django.utils.timezone import localdate

from apps.nucleo.models import Contrato, ContratoAdministracion, ContratoArrendamiento
from apps.nucleo.registros import aviso_enviado, registrar_aviso
from apps.nucleo.servicios import correo, fechas

ACCIONES = {'inicio': 'CONTRATO_AVISO_INICIO', 'urgente': 'CONTRATO_AVISO_URGENTE', 'vence_hoy': 'CONTRATO_AVISO_HOY'}


def _contraparte(contrato):
    arr = (ContratoArrendamiento.objects.select_related('inquilino__usuario_externo__persona')
           .filter(contrato=contrato).first())
    if arr:
        return 'Arrendamiento', arr.inquilino.usuario_externo
    adm = (ContratoAdministracion.objects.select_related('administrador_externo__usuario_externo__persona')
           .filter(contrato=contrato).first())
    if adm:
        return 'Administración', adm.administrador_externo.usuario_externo
    return 'Contrato', '—'


def revisar(hoy=None, reenviar=False):
    """Envía los avisos pendientes. Devuelve (enviados, errores, omitidos_sin_correo).

    Un contrato recibe como máximo un correo por etapa y por vencimiento (si se renueva, vuelve a avisar). Si varias
    etapas quedaron pendientes a la vez (por ejemplo, el sistema estuvo apagado), solo se envía la más urgente."""
    hoy = hoy or localdate()
    consulta = Contrato.objects.filter(estado__nombre_estado='Vigente', fecha_fin__gte=hoy,
                                       fecha_inicio__lte=hoy, dias_alerta__isnull=False)
    enviados = errores = sin_correo = 0
    for pk in list(consulta.values_list('pk', flat=True)):
        with transaction.atomic():
            c = (consulta.select_for_update(of=('self',)).select_related('documento__propiedad__usuario__persona')
                 .filter(pk=pk).first())
            if not c:
                continue
            etapas = fechas.etapas_de_aviso(c.fecha_fin, c.dias_alerta, hoy)
            referencia = c.fecha_fin.isoformat()
            pendientes = [e for e in etapas if reenviar or not aviso_enviado(ACCIONES[e], 'contrato', c.pk, referencia)]
            if not pendientes:
                continue
            propiedad = c.documento.propiedad
            propietario = propiedad.usuario
            if not propietario.email_usuario or not propietario.is_active:
                sin_correo += 1
                continue
            tipo, contraparte = _contraparte(c)
            etapa = pendientes[-1]
            if correo.aviso_contrato(propietario, c, tipo, propiedad, contraparte, (c.fecha_fin - hoy).days, etapa):
                for e in pendientes:
                    registrar_aviso(propietario, ACCIONES[e], 'contrato', c.pk, referencia)
                enviados += 1
            else:
                errores += 1
    return enviados, errores, sin_correo
