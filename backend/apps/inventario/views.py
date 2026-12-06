import datetime
from urllib.parse import urlencode
from uuid import uuid4

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.nucleo.models import HistorialInventario, ItemInventario
from apps.nucleo.permisos import permiso_requerido, propiedad_permitida, propiedades_visibles, tiene_permiso
from apps.nucleo.servicios import calculos, pdfs
from apps.contratos.servicios import modalidad_actual

from . import servicios
from .forms import FormularioEstado, FormularioItem


@permiso_requerido('inventario.ver')
def lista(request):
    """Resumen de inventario por propiedad con el valor del equipamiento activo (RF-34)."""
    filas = [{'p': p, 'activos': servicios.items_activos(p).count(), 'valor': servicios.valor_total_activo(p)}
             for p in propiedades_visibles(request.user).order_by('nombre_propiedad')]
    return render(request, 'inventario/lista.html', {'filas': filas})


@permiso_requerido('inventario.ver')
def propiedad(request, pk):
    p = propiedad_permitida(request.user, pk)
    activos = list(servicios.items_activos(p).order_by('categoria__nombre_categoria', 'descripcion_item'))
    for i in activos:
        i.total = calculos.valor_total_item(i.cantidad, i.valor_unitario)
    baja = list(servicios.items_baja(p))
    for i in baja:
        i.remplazo = ItemInventario.objects.filter(pk=i.item_remplazo_id).first() if i.item_remplazo_id else None
    return render(request, 'inventario/propiedad.html', {
        'p': p, 'activos': activos, 'baja': baja, 'valor_total': servicios.valor_total_activo(p),
        'es_temporal': modalidad_actual(p) == 'Temporal'})


@permiso_requerido('inventario.editar')
@require_http_methods(['GET', 'POST'])
def nuevo_item(request, pk):
    """RF-31"""
    p = propiedad_permitida(request.user, pk)
    form = FormularioItem(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        servicios.registrar_item(request.user, p, form.cleaned_data)
        messages.success(request, 'Ítem registrado.')
        return redirect('inventario:propiedad', pk=p.pk)
    return render(request, 'nucleo/formulario.html', {'form': form, 'titulo': f'Nuevo ítem — {p}', 'ayuda': 'Las categorías de inventario se administran en Movimientos → Categorías.', 'volver_url': f'/inventario/propiedad/{p.pk}/'})


@permiso_requerido('inventario.editar')
@require_http_methods(['GET', 'POST'])
def cambiar_estado(request, pk):
    """RF-32"""
    item = get_object_or_404(ItemInventario.objects.select_related('estado', 'propiedad'), pk=pk,
                             propiedad__in=propiedades_visibles(request.user))
    form = FormularioEstado(request.POST or None, cantidad_activa=item.cantidad, initial={'estado': item.estado_id})
    if request.method == 'POST' and form.is_valid():
        try:
            servicios.cambiar_estado(request.user, item, form.cleaned_data['estado'], form.cleaned_data['observaciones'], form.cleaned_data['cantidad_baja'])
        except servicios.ReglaInventario as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, 'Estado actualizado.')
            return redirect('inventario:propiedad', pk=item.propiedad_id)
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'titulo': f'Estado del ítem: {item.descripcion_item}', 'volver_url': f'/inventario/propiedad/{item.propiedad_id}/',
        'ayuda': 'Al dar de baja, indica cuántas unidades se retiran. Las demás siguen activas.'})


@permiso_requerido('inventario.editar')
@require_http_methods(['GET', 'POST'])
def reponer(request, pk):
    """RF-33"""
    item = get_object_or_404(ItemInventario.objects.select_related('estado', 'propiedad'), pk=pk,
                             propiedad__in=propiedades_visibles(request.user))
    if modalidad_actual(item.propiedad) == 'Temporal':
        messages.error(request, servicios.REPOSICION_TEMPORAL)
        return redirect('inventario:propiedad', pk=item.propiedad_id)
    form = FormularioItem(request.POST or None, con_estado=False,
                          initial={'descripcion': item.descripcion_item, 'categoria': item.categoria_id,
                                   'cantidad': item.cantidad, 'valor_unitario': item.valor_unitario})
    if request.method == 'POST' and form.is_valid():
        try:
            servicios.validar_reposicion(item)
            if not tiene_permiso(request.user, 'movimientos.registrar'):
                raise servicios.ReglaInventario('No tiene permiso para registrar el egreso de reposición.')
        except servicios.ReglaInventario as e:
            form.add_error(None, str(e))
        else:
            d = form.cleaned_data
            token = uuid4().hex
            request.session[servicios.SESION_REPOSICION] = {
                'token': token, 'item': item.pk, 'propiedad': item.propiedad_id,
                'datos': {**d, 'categoria': d['categoria'].pk, 'valor_unitario': str(d['valor_unitario']),
                          'fecha_incorporacion': d['fecha_incorporacion'].isoformat()},
            }
            consulta = urlencode({'desde_propiedad': item.propiedad_id, 'reposicion_borrador': token})
            return redirect(f"{reverse('movimientos:registrar')}?{consulta}")
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'titulo': f'Reponer: {item.descripcion_item}', 'volver_url': f'/inventario/propiedad/{item.propiedad_id}/'})


@permiso_requerido('inventario.ver')
def historial(request, pk):
    item = get_object_or_404(ItemInventario.objects.select_related('estado', 'propiedad'), pk=pk,
                             propiedad__in=propiedades_visibles(request.user))
    cambios = HistorialInventario.objects.select_related('estado', 'usuario').filter(item=item).order_by('-fecha_cambio')
    return render(request, 'inventario/historial.html', {'item': item, 'cambios': cambios})


@permiso_requerido('inventario.ver')
def acta(request, pk):
    """RF-35: acta de entrega valorizada en PDF (propiedades de renta temporal)."""
    p = propiedad_permitida(request.user, pk)
    if modalidad_actual(p) != 'Temporal':
        messages.error(request, 'El acta de entrega valorizada aplica a propiedades de renta temporal.')
        return redirect('inventario:propiedad', pk=p.pk)
    items = [(i.descripcion_item, str(i.categoria), i.cantidad, i.valor_unitario,
              calculos.valor_total_item(i.cantidad, i.valor_unitario), str(i.estado))
             for i in servicios.items_activos(p).order_by('categoria__nombre_categoria', 'descripcion_item')]
    contenido = pdfs.acta_pdf({'propiedad': p.nombre_propiedad, 'direccion': p.direccion, 'fecha': datetime.date.today(),
                               'items': items, 'total': servicios.valor_total_activo(p)})
    resp = HttpResponse(contenido, content_type='application/pdf')
    resp['Content-Disposition'] = f'inline; filename="acta_entrega_{p.pk}.pdf"'
    return resp
