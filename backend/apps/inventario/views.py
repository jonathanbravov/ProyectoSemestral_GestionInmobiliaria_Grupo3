import datetime
from urllib.parse import urlencode
from uuid import uuid4

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.nucleo import registros
from apps.nucleo.models import HistorialInventario, ItemInventario
from apps.nucleo.permisos import permiso_requerido, propiedad_permitida, propiedades_visibles, tiene_permiso
from apps.nucleo.servicios import calculos, pdfs
from apps.contratos.servicios import modalidad_actual

from . import servicios
from .forms import FormularioEstado, FormularioItem


def _origen(request):
    """El inventario se abre desde el menú (lista → propiedad) o desde la ficha de una propiedad. «Regresar» vuelve al lugar de origen:
    cuando se llegó desde la lista del inventario se conserva `?desde=inventario` en todos los enlaces y redirecciones."""
    desde = request.GET.get('desde') == 'inventario'
    return {'origen_q': '?desde=inventario' if desde else '', 'origen_a': '&desde=inventario' if desde else '', 'desde_lista': desde}


def _a_propiedad(request, pk):
    return reverse('inventario:propiedad', args=[pk]) + _origen(request)['origen_q']


@permiso_requerido('inventario.ver')
def lista(request):
    """Resumen de inventario por propiedad con el valor del equipamiento activo (RF-34)."""
    filas = []
    for p in propiedades_visibles(request.user).order_by('nombre_propiedad'):
        r = servicios.resumen_valor(p)
        filas.append({'p': p, 'activos': r['items'], 'valor': r['total'], 'danados': r['unidades_danadas'], 'valor_danado': r['danado']})
    return render(request, 'inventario/lista.html', {
        'filas': filas, 'total_valor': sum((f['valor'] for f in filas), calculos.CERO),
        'total_activos': sum(f['activos'] for f in filas), 'total_danados': sum(f['danados'] for f in filas)})


@permiso_requerido('inventario.ver')
def propiedad(request, pk):
    p = propiedad_permitida(request.user, pk)
    activos = list(servicios.items_activos(p).order_by('categoria__nombre_categoria', 'descripcion_item'))
    adquisiciones = registros.adquisiciones_items()
    for i in activos:
        i.total = calculos.valor_total_item(i.cantidad, i.valor_unitario)
        i.adquisicion = adquisiciones.get(i.pk)
        i.danado = i.estado.nombre_estado == servicios.DANADO
    baja = list(servicios.items_baja(p))
    reemplazos = ItemInventario.objects.in_bulk([i.item_remplazo_id for i in baja if i.item_remplazo_id])
    repuestas = registros.cantidades_repuestas()
    fechas_baja = dict(HistorialInventario.objects.filter(item__in=baja, estado__nombre_estado=servicios.BAJA)
                       .order_by('fecha_cambio').values_list('item_id', 'fecha_cambio'))
    for i in baja:
        i.remplazo = reemplazos.get(i.item_remplazo_id)
        i.fecha_baja = fechas_baja.get(i.pk)
        i.repuestas = servicios.unidades_repuestas(i, repuestas) if i.remplazo else 0
        i.faltan = i.cantidad - i.repuestas
    resumen = servicios.resumen_valor(p)
    origen = _origen(request)
    return render(request, 'inventario/propiedad.html', {
        'p': p, 'activos': activos, 'baja': baja, 'valor_total': resumen['total'], 'resumen': resumen,
        'es_temporal': modalidad_actual(p) == 'Temporal', **origen,
        'volver_url': reverse('inventario:lista') if origen['desde_lista'] else reverse('propiedades:ficha', args=[p.pk]),
        'volver_texto': 'Regresar al inventario' if origen['desde_lista'] else 'Regresar a la ficha'})


@permiso_requerido('inventario.editar')
@require_http_methods(['GET', 'POST'])
def nuevo_item(request, pk):
    """RF-31"""
    p = propiedad_permitida(request.user, pk)
    if p.estado.nombre_estado != 'Activa':
        messages.warning(request, 'Activa la propiedad antes de agregar inventario.')
        return redirect('propiedades:ficha', pk=p.pk)
    form = FormularioItem(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            item = servicios.registrar_item(request.user, p, form.cleaned_data)
        except servicios.ReglaInventario as e:
            form.add_error('descripcion', str(e))
        else:
            if item.sumado:
                messages.success(request, f'«{item.descripcion_item}» ya existía: se sumaron {form.cleaned_data["cantidad"]} '
                                          f'unidades y ahora tiene {item.cantidad}.')
            else:
                messages.success(request, 'Ítem registrado.')
            return redirect(_a_propiedad(request, p.pk))
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'titulo': f'Nuevo ítem — {p}', 'volver_url': _a_propiedad(request, p.pk),
        'ayuda': 'Si el ítem ya existe con el mismo nombre, categoría, precio y estado, se suman las unidades. '
                 '¿Falta una categoría? Solicítala desde Soporte.'})


@permiso_requerido('inventario.editar')
@require_http_methods(['GET', 'POST'])
def cambiar_estado(request, pk):
    """RF-32"""
    item = get_object_or_404(ItemInventario.objects.select_related('estado', 'propiedad'), pk=pk,
                             propiedad__in=propiedades_visibles(request.user))
    if item.propiedad.estado.nombre_estado != 'Activa':
        messages.warning(request, 'Activa la propiedad antes de cambiar el estado o dar de baja ítems.')
        return redirect('propiedades:ficha', pk=item.propiedad_id)
    inicial = {'estado': item.estado_id}
    if request.GET.get('baja'):
        baja = servicios.estado(servicios.BAJA)
        inicial.update({'estado': baja.pk, 'cantidad_baja': item.cantidad})
    form = FormularioEstado(request.POST or None, cantidad_activa=item.cantidad, initial=inicial)
    if request.method == 'POST' and form.is_valid():
        try:
            servicios.cambiar_estado(request.user, item, form.cleaned_data['estado'], form.cleaned_data['observaciones'], form.cleaned_data['cantidad_baja'])
        except servicios.ReglaInventario as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, 'Estado actualizado.')
            return redirect(_a_propiedad(request, item.propiedad_id))
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'propiedad_consulta': item.propiedad, 'titulo': f'Estado del ítem: {item.descripcion_item}', 'volver_url': _a_propiedad(request, item.propiedad_id),
        'ayuda': 'Al dar de baja, indica cuántas unidades se retiran. Las demás siguen activas.'})


@permiso_requerido('inventario.editar')
@require_http_methods(['GET', 'POST'])
def reponer(request, pk):
    """RF-33"""
    item = get_object_or_404(ItemInventario.objects.select_related('estado', 'propiedad'), pk=pk,
                             propiedad__in=propiedades_visibles(request.user))
    if item.propiedad.estado.nombre_estado != 'Activa':
        messages.warning(request, 'Activa la propiedad antes de reponer inventario.')
        return redirect('propiedades:ficha', pk=item.propiedad_id)
    if modalidad_actual(item.propiedad) == 'Temporal':
        messages.error(request, servicios.REPOSICION_TEMPORAL)
        return redirect(_a_propiedad(request, item.propiedad_id))
    if item.estado.nombre_estado == servicios.BAJA and item.item_remplazo_id and servicios.unidades_faltantes(item) == 0:
        messages.info(request, 'Este ítem ya está repuesto por completo.')
        return redirect(_a_propiedad(request, item.propiedad_id))
    faltan = servicios.unidades_faltantes(item)
    repuestas = item.cantidad - faltan
    plural = lambda n: f'{n} unidad{"es" if n != 1 else ""}'      # noqa: E731
    form = FormularioItem(request.POST or None, con_estado=False,
                          initial={'descripcion': item.descripcion_item, 'categoria': item.categoria_id,
                                   'cantidad': faltan, 'valor_unitario': item.valor_unitario})
    form.fields['cantidad'].max_value = faltan
    form.fields['cantidad'].widget.attrs['max'] = faltan
    form.fields['cantidad'].label = 'Unidades que repones'
    form.fields['cantidad'].help_text = (
        f'Se dieron de baja {plural(item.cantidad)}. ' + (f'Ya repusiste {repuestas}; faltan {faltan}. ' if repuestas else '')
        + 'Puedes reponer todas o solo una parte: mientras falten unidades podrás seguir reponiendo.')
    from django.core.validators import MaxValueValidator
    form.fields['cantidad'].validators.append(MaxValueValidator(
        faltan, f'Solo faltan {plural(faltan)} por reponer.' if repuestas else f'Solo se dieron de baja {plural(item.cantidad)}.'))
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
                          'fecha_incorporacion': d['fecha_incorporacion'].isoformat(),
                          'fecha_adquisicion': d['fecha_adquisicion'].isoformat() if d['fecha_adquisicion'] else ''},
            }
            consulta = urlencode({'desde_propiedad': item.propiedad_id, 'reposicion_borrador': token})
            return redirect(f"{reverse('movimientos:registrar')}?{consulta}")
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'titulo': f'Reponer: {item.descripcion_item}', 'volver_url': _a_propiedad(request, item.propiedad_id)})


@permiso_requerido('inventario.ver')
def item(request, pk):
    """Ficha del ítem: características, valor, fechas, vínculos de baja/reposición e historial de estados."""
    item = get_object_or_404(ItemInventario.objects.select_related('estado', 'propiedad', 'categoria', 'item_remplazo'),
                             pk=pk, propiedad__in=propiedades_visibles(request.user))
    cambios = HistorialInventario.objects.select_related('estado', 'usuario').filter(item=item).order_by('-fecha_cambio')
    origen = item.item_origen_id
    repuestas = registros.cantidades_repuestas()
    reps = registros.reposiciones()
    # Las bajas que este ítem repuso: las enlazadas hoy a él y las que lo usaron en una reposición anterior.
    ids_baja = set(ItemInventario.objects.filter(item_remplazo=item).values_list('pk', flat=True)) | \
        {b for b, partes in reps.items() if any(i == item.pk for i, _ in partes)}
    reemplaza_a = list(ItemInventario.objects.filter(pk__in=ids_baja).order_by('pk'))
    for r in reemplaza_a:
        propias = [c for i, c in reps.get(r.pk, []) if i == item.pk]
        r.repuestas = sum(propias) if propias else repuestas.get(r.pk, min(item.cantidad, r.cantidad))
    dado_de_baja = item.estado.nombre_estado == servicios.BAJA
    otras_reposiciones = []
    if item.item_remplazo_id:
        item.faltan_reposicion = servicios.unidades_faltantes(item, repuestas)
        acumulado = {}
        for i, c in reps.get(item.pk, []):
            if i and i != item.item_remplazo_id:
                acumulado[i] = acumulado.get(i, 0) + c
        anteriores = ItemInventario.objects.in_bulk(list(acumulado))
        otras_reposiciones = [(anteriores[i], c) for i, c in acumulado.items() if i in anteriores]
    return render(request, 'inventario/item.html', {
        'item': item, 'adquisicion': item.fecha_adquisicion, 'cambios': cambios, 'total': calculos.valor_total_item(item.cantidad, item.valor_unitario),
        'origen': ItemInventario.objects.filter(pk=origen).first() if origen else None, 'reemplaza_a': reemplaza_a,
        'dado_de_baja': dado_de_baja, **_origen(request),
        'repuestas': servicios.unidades_repuestas(item, repuestas) if item.item_remplazo_id else None, 'otras_reposiciones': otras_reposiciones,
        'puede_reponer': item.propiedad.estado.nombre_estado == 'Activa' and dado_de_baja and (not item.item_remplazo_id or bool(item.faltan_reposicion)) and modalidad_actual(item.propiedad) != 'Temporal'})


@permiso_requerido('inventario.ver')
def historial(request, pk):
    """Ruta anterior del historial: el historial ahora forma parte de la ficha del ítem."""
    return redirect('inventario:item', pk=pk)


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
