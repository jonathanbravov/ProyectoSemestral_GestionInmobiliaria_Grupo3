import datetime

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.nucleo.atencion import texto_porcentaje
from apps.nucleo.auditoria import auditar
from apps.nucleo.models import Contrato, ContratoAdministracion, ContratoArrendamiento
from apps.nucleo.permisos import permiso_requerido, propiedades_visibles
from apps.nucleo.servicios import fechas

from . import servicios
from .forms import FormularioAdministracion, FormularioArrendamiento

FORMULARIOS = {'arrendamiento': FormularioArrendamiento, 'administracion': FormularioAdministracion}


def _contratos_visibles(usuario):
    return Contrato.objects.filter(documento__propiedad__in=propiedades_visibles(usuario))


def _fila(c, hoy):
    arr = getattr(c, '_arr', None)
    return {'c': c, 'tipo': 'Arrendamiento' if arr else 'Administración', 'propiedad': c.documento.propiedad,
            'propiedad_id': c.documento.propiedad_id,
            'con': (arr.inquilino.usuario_externo if arr else c._adm.administrador_externo.usuario_externo),
            'alerta': c.estado.nombre_estado == 'Vigente' and fechas.alerta_vencimiento(c.fecha_fin, c.dias_alerta, hoy),
            'faltan': fechas.dias_para_vencer(c.fecha_fin, hoy)}


@permiso_requerido('contratos.ver')
def lista(request):
    """RF-12 / RF-13: contratos con su estado y alertas de vencimiento."""
    hoy = datetime.date.today()
    servicios.actualizar_estados(hoy)
    qs = _contratos_visibles(request.user).select_related('estado', 'documento__propiedad').order_by('-fecha_inicio')
    f_estado, f_tipo, f_prop = request.GET.get('estado', ''), request.GET.get('tipo', ''), request.GET.get('propiedad', '')
    f_q = ' '.join((request.GET.get('q') or '').split())[:80]
    if f_estado:
        qs = qs.filter(estado__nombre_estado=f_estado)
    propiedad_consulta = None
    desde = request.GET.get('desde_propiedad')
    if desde is not None:
        if not desde.isascii() or not desde.isdigit() or len(desde) > 10:
            raise Http404
        propiedad_consulta = get_object_or_404(propiedades_visibles(request.user), pk=desde)
        f_prop = str(propiedad_consulta.pk)
    if f_prop.isdigit():
        qs = qs.filter(documento__propiedad_id=int(f_prop))
    arr = {a.contrato_id: a for a in ContratoArrendamiento.objects.select_related('inquilino__usuario_externo__persona')}
    adm = {a.contrato_id: a for a in ContratoAdministracion.objects.select_related('administrador_externo__usuario_externo__persona')}
    filas = []
    for c in qs:
        c._arr, c._adm = arr.get(c.pk), adm.get(c.pk)
        if f_tipo == 'arrendamiento' and not c._arr:
            continue
        if f_tipo == 'administracion' and not c._adm:
            continue
        fila = _fila(c, hoy)
        if f_q and f_q.casefold() not in f'{fila["con"]} {fila["propiedad"]} {c.pk}'.casefold():
            continue
        filas.append(fila)
    return render(request, 'contratos/lista.html', {
        'filas': filas, 'f_estado': f_estado, 'f_tipo': f_tipo, 'f_prop': f_prop, 'f_q': f_q,
        'filtrado': bool(f_estado or f_tipo or f_prop or f_q),
        'propiedades': propiedades_visibles(request.user).order_by('nombre_propiedad'), 'propiedad_consulta': propiedad_consulta})


@permiso_requerido('contratos.cargar')
@require_http_methods(['GET', 'POST'])
def crear(request, tipo):
    """RF-08 / RF-09 / RF-10: registrar contrato de arrendamiento o administración con su PDF."""
    if tipo not in FORMULARIOS:
        raise PermissionDenied
    propiedad_id = request.GET.get('propiedad')
    propiedad = get_object_or_404(propiedades_visibles(request.user), pk=propiedad_id) if propiedad_id and propiedad_id.isascii() and propiedad_id.isdigit() and len(propiedad_id) <= 10 else None
    if propiedad and propiedad.estado.nombre_estado != 'Activa':
        messages.warning(request, 'Activa la propiedad antes de registrar contratos.')
        return redirect('propiedades:ficha', pk=propiedad.pk)
    inicial = {'propiedad': propiedad}
    form = FORMULARIOS[tipo](request.POST or None, request.FILES or None, usuario=request.user,
                             propiedad_fija=propiedad, initial=inicial)
    campo = 'inquilino' if tipo == 'arrendamiento' else 'administrador'
    contraparte = request.GET.get('contraparte', '')
    if not form.is_bound and contraparte.isascii() and contraparte.isdigit() and len(contraparte) <= 9:
        form.initial[campo] = form.fields[campo].queryset.filter(pk=contraparte).first()
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        try:
            c = servicios.registrar_contrato(tipo, d['propiedad'], d['archivo'], d)
        except ValidationError as error:      # otro contrato se registró entre la revisión y la confirmación
            form.add_error('fecha_inicio', error)
        else:
            auditar(request.user, f'Contrato {tipo} {c.pk} registrado en la propiedad {d["propiedad"].pk}', 'CREAR')
            messages.success(request, 'Contrato registrado.')
            return redirect('contratos:detalle', pk=c.pk)
    titulo = 'Nuevo contrato de arrendamiento' if tipo == 'arrendamiento' else 'Nuevo contrato de administración'
    return render(request, 'contratos/formulario_revision.html', {
        'form': form, 'titulo': titulo, 'rangos_ocupados': form.rangos_ocupados(),
        'volver_url': reverse('propiedades:ficha', args=[propiedad.pk]) if propiedad else reverse('contratos:lista'),
        'persona_url': f"{reverse('personas:nueva')}?contrato={tipo}" + (f'&propiedad={propiedad.pk}' if propiedad else ''),
        'persona_campo': campo,
        'persona_texto': 'Registrar inquilino' if tipo == 'arrendamiento' else 'Registrar administrador externo'})


@permiso_requerido('contratos.ver')
def detalle(request, pk):
    contrato = get_object_or_404(_contratos_visibles(request.user).select_related('estado', 'documento__propiedad'), pk=pk)
    arr = ContratoArrendamiento.objects.select_related('inquilino__usuario_externo__persona').filter(contrato=contrato).first()
    adm = ContratoAdministracion.objects.select_related('administrador_externo__usuario_externo__persona').filter(contrato=contrato).first()
    anteriores, posteriores = servicios.cadena(contrato)
    hoy = datetime.date.today()
    return render(request, 'contratos/detalle.html', {
        'c': contrato, 'arr': arr, 'adm': adm, 'anteriores': anteriores, 'posteriores': posteriores,
        'faltan': fechas.dias_para_vencer(contrato.fecha_fin, hoy),
        'alerta': contrato.estado.nombre_estado == 'Vigente' and fechas.alerta_vencimiento(contrato.fecha_fin, contrato.dias_alerta, hoy),
        'puede_renovar': (contrato.estado.nombre_estado != 'Terminado'
                         and contrato.documento.propiedad.estado.nombre_estado == 'Activa')})


@permiso_requerido('contratos.cargar')
@require_http_methods(['GET', 'POST'])
def renovar(request, pk):
    """RF-14 / RF-15: la renovación o modificación es un contrato NUEVO vinculado al anterior; el anterior queda
    Terminado con su PDF y sus datos."""
    anterior = get_object_or_404(_contratos_visibles(request.user).select_related('estado', 'documento__propiedad'), pk=pk)
    if anterior.estado.nombre_estado == 'Terminado':
        messages.error(request, 'Ese contrato ya está terminado (por ejemplo, ya fue renovado).')
        return redirect('contratos:detalle', pk=pk)
    if anterior.documento.propiedad.estado.nombre_estado != 'Activa':
        messages.warning(request, 'Activa la propiedad antes de renovar contratos.')
        return redirect('propiedades:ficha', pk=anterior.documento.propiedad_id)
    tipo = servicios.tipo_de(anterior)
    arr = ContratoArrendamiento.objects.filter(contrato=anterior).first()
    adm = ContratoAdministracion.objects.filter(contrato=anterior).first()
    inicial = {'propiedad': anterior.documento.propiedad_id, 'fecha_inicio': anterior.fecha_fin + datetime.timedelta(days=1),
               'dias_alerta': anterior.dias_alerta}
    if arr:
        inicial.update(inquilino=arr.inquilino_id, garantia=arr.garantia, pago_mensual=arr.pago_mensual, dia_pago=arr.dia_pago)
    if adm:
        inicial.update(administrador=adm.administrador_externo_id, porcentaje_comision=texto_porcentaje(adm.porcentaje_comision),
                       penalizacion=adm.penalizacion)
    form = FORMULARIOS[tipo](request.POST or None, request.FILES or None, usuario=request.user,
                             propiedad_fija=anterior.documento.propiedad, reemplaza=anterior, initial=inicial)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        try:
            nuevo = servicios.registrar_contrato(tipo, d['propiedad'], d['archivo'], d, anterior=anterior)
        except ValidationError as error:
            form.add_error('fecha_inicio', error)
        else:
            auditar(request.user, f'Contrato {anterior.pk} renovado por el contrato {nuevo.pk}', 'RENOVAR')
            messages.success(request, 'Contrato renovado. El contrato anterior quedó Terminado y se conserva para consulta.')
            return redirect('contratos:detalle', pk=nuevo.pk)
    return render(request, 'contratos/formulario_revision.html', {
        'form': form, 'rangos_ocupados': form.rangos_ocupados(), 'titulo': f'Renovar o modificar condiciones del contrato {anterior.pk}', 'volver_url': f'/contratos/{anterior.pk}/',
        'ayuda': 'Se registrará un contrato nuevo vinculado a este. Cargue el PDF del contrato renovado.'})

