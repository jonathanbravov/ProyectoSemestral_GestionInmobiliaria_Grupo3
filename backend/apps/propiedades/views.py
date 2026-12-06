import datetime

from django.contrib import messages
from django.db import transaction
from django.db.models import OuterRef, Q, Subquery
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from apps.nucleo.auditoria import auditar
from apps.nucleo.models import (ContratoAdministracion, ContratoArrendamiento, Estado, ModalidadRenta, Propiedad,
                                PropiedadModalidadRenta, TipoInmueble)
from apps.nucleo.permisos import permiso_requerido, propiedad_permitida, propiedades_visibles

from . import servicios
from .forms import FormularioCambioModalidad, FormularioPropiedad


@permiso_requerido('propiedades.ver')
def lista(request):
    """RF-02: listado con filtros por modalidad de renta y por tipo de inmueble."""
    hoy = datetime.date.today()
    vigente = (PropiedadModalidadRenta.objects.filter(propiedad=OuterRef('pk'), fecha_inicio__lte=hoy)
               .filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)).order_by('-fecha_inicio'))
    qs = (propiedades_visibles(request.user).select_related('estado', 'tipo_inmueble')
          .annotate(modalidad_actual=Subquery(vigente.values('modalidad__nombre_modalidad')[:1]),
                    modalidad_actual_id=Subquery(vigente.values('modalidad_id')[:1])).order_by('nombre_propiedad'))
    f_mod, f_tipo = request.GET.get('modalidad', ''), request.GET.get('tipo', '')
    if f_mod.isdigit():
        qs = qs.filter(modalidad_actual_id=int(f_mod))
    if f_tipo.isdigit():
        qs = qs.filter(tipo_inmueble_id=int(f_tipo))
    return render(request, 'propiedades/lista.html', {
        'propiedades': qs, 'modalidades': ModalidadRenta.objects.order_by('id'),
        'tipos': TipoInmueble.objects.order_by('id'), 'f_mod': f_mod, 'f_tipo': f_tipo})


@permiso_requerido('propiedades.editar')
@require_http_methods(['GET', 'POST'])
def crear(request):
    """RF-01: registrar propiedad con tipo de inmueble y modalidad de renta."""
    form = FormularioPropiedad(request.POST or None, creando=True)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            p = form.save(commit=False)
            p.usuario = request.user
            if p.estado_id is None:
                p.estado = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Activa')
            p.save()
            servicios.registrar_inicial(p, form.cleaned_data['modalidad'], form.cleaned_data['modalidad_desde'])
            auditar(request.user, f'Propiedad registrada: {p.nombre_propiedad} (id {p.pk})', 'CREAR')
        messages.success(request, 'Propiedad registrada.')
        return redirect('propiedades:ficha', pk=p.pk)
    return render(request, 'nucleo/formulario.html', {'form': form, 'titulo': 'Nueva propiedad', 'volver': 'propiedades:lista'})


@permiso_requerido('propiedades.ver')
def ficha(request, pk):
    """RF-03: ficha con datos principales."""
    hoy = datetime.date.today()
    p = propiedad_permitida(request.user, pk)
    contratos_arr = (ContratoArrendamiento.objects.select_related('contrato__estado', 'inquilino__usuario_externo__persona')
                     .filter(contrato__documento__propiedad=p).order_by('-contrato__fecha_inicio'))
    contratos_adm = (ContratoAdministracion.objects.select_related('contrato__estado', 'administrador_externo__usuario_externo__persona')
                     .filter(contrato__documento__propiedad=p).order_by('-contrato__fecha_inicio'))
    return render(request, 'propiedades/ficha.html', {
        'p': p, 'vigente': servicios.fila_vigente(p, hoy), 'pendiente': servicios.cambio_programado(p, hoy),
        'historial': servicios.historial(p), 'contratos_arr': contratos_arr, 'contratos_adm': contratos_adm})


@permiso_requerido('propiedades.editar')
@require_http_methods(['GET', 'POST'])
def editar(request, pk):
    """RF-04: modificar datos de la propiedad."""
    p = propiedad_permitida(request.user, pk)
    if p.usuario_id != request.user.pk:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    form = FormularioPropiedad(request.POST or None, instance=p)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.save()
            auditar(request.user, f'Propiedad modificada: {p.nombre_propiedad} (id {p.pk})', 'MODIFICAR')
        messages.success(request, 'Propiedad actualizada.')
        return redirect('propiedades:ficha', pk=p.pk)
    return render(request, 'nucleo/formulario.html', {'form': form, 'titulo': f'Editar {p.nombre_propiedad}',
                                                      'volver_url': f'/propiedades/{p.pk}/'})


@permiso_requerido('propiedades.editar')
@require_http_methods(['GET', 'POST'])
def cambiar_modalidad(request, pk):
    """RF-04 / RF-05 / RF-06: corrección inmediata o cambio programado de modalidad."""
    p = propiedad_permitida(request.user, pk)
    hoy = datetime.date.today()
    form = FormularioCambioModalidad(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        nueva, accion = form.cleaned_data['modalidad'], form.cleaned_data['accion']
        try:
            if accion == 'programar':
                fila = servicios.programar_cambio(p, nueva, hoy)
                msg = f'Cambio programado: {nueva} regirá desde {fila.fecha_inicio:%d/%m/%Y}.'
            else:
                servicios.corregir_modalidad(p, nueva, hoy)
                msg = f'Modalidad corregida a {nueva}.'
            auditar(request.user, f'Modalidad de la propiedad {p.pk}: {accion} -> {nueva}', 'MODALIDAD')
            messages.success(request, msg)
            return redirect('propiedades:ficha', pk=p.pk)
        except servicios.ReglaModalidad as e:
            form.add_error(None, str(e))
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'titulo': f'Modalidad de {p.nombre_propiedad}', 'volver_url': f'/propiedades/{p.pk}/',
        'ayuda': 'Una propiedad solo puede tener una modalidad de renta dentro de un mismo mes calendario.'})


@permiso_requerido('propiedades.editar')
@require_POST
def cancelar_cambio(request, pk):
    p = propiedad_permitida(request.user, pk)
    try:
        servicios.cancelar_cambio(p, datetime.date.today())
        auditar(request.user, f'Cambio de modalidad cancelado en la propiedad {p.pk}', 'MODALIDAD')
        messages.success(request, 'Cambio programado cancelado.')
    except servicios.ReglaModalidad as e:
        messages.error(request, str(e))
    return redirect('propiedades:ficha', pk=p.pk)
