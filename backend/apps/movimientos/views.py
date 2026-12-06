import datetime
import mimetypes

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from contextlib import nullcontext

from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.timezone import localdate
from urllib.parse import urlencode
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.inventario import servicios as srv_inventario
from apps.inventario.forms import FormularioItem
from apps.nucleo.auditoria import auditar
from apps.nucleo.models import (Categoria, ItemInventario, MovimientoFinanciero, PagoArrendamiento, PeriodoMensual, SaldoFavor)
from apps.nucleo.permisos import permiso_requerido, propiedades_visibles, tiene_permiso
from apps.nucleo.servicios import calculos, documentos as srv_documentos, ia, pdfs
from apps.nucleo.servicios.periodos import PeriodoCerrado

from . import servicios
from .forms import (FormularioAnulacion, FormularioCategoria, FormularioCategoriaEdicion, FormularioDevolucion,
                    FormularioMovimiento, FormularioPagoCanon, FormularioReactivacion, FormularioSubida)

ERRORES_NEGOCIO = (servicios.ReglaMovimiento, PeriodoCerrado)


def _propiedad_flujo(request):
    pk = request.GET.get('desde_propiedad')
    if pk is None:
        return None
    if not pk.isascii() or not pk.isdigit() or len(pk) > 10:
        raise Http404
    return get_object_or_404(propiedades_visibles(request.user), pk=int(pk))


def _contexto_flujo(propiedad):
    return {'propiedad_flujo': propiedad, 'consulta_flujo': f'?desde_propiedad={propiedad.pk}' if propiedad else ''}


def _volver_a(nombre, propiedad, *, filtros=None, **kwargs):
    parametros = dict(filtros or {})
    if propiedad:
        parametros['desde_propiedad'] = propiedad.pk
    consulta = '?' + urlencode(parametros) if parametros else ''
    return redirect(reverse(nombre, kwargs=kwargs) + consulta)


def _volver_al_periodo(propiedad_flujo, movimiento):
    """Muéstralo en su período contable, aunque el comprobante sea de otro mes."""
    filtros = {'anio': movimiento.periodo.anio, 'mes': movimiento.periodo.mes}
    if not propiedad_flujo:
        hoy = localdate()
        if (movimiento.periodo.anio, movimiento.periodo.mes) == (hoy.year, hoy.month):
            return _volver_a('movimientos:lista', None)
    return _volver_a('movimientos:lista', propiedad_flujo, filtros=filtros)


def _datos_recibos(movs):
    """RF-19: solo pagos asociados a movimientos y propiedades visibles."""
    devoluciones = {}
    for mov in movs:
        if mov.tipo_movimiento == 'EGRESO' and mov.categoria.nombre_categoria == servicios.CAT_DEVOLUCION:
            pago_id = servicios.id_pago_devolucion(mov.descripcion_movimiento)
            if pago_id is not None:
                devoluciones[mov.pk] = pago_id
    pagos = PagoArrendamiento.objects.select_related('movimiento__estado').filter(
        Q(movimiento_id__in=[mov.pk for mov in movs]) |
        Q(pk__in=devoluciones.values(), movimiento__propiedad_id__in={mov.propiedad_id for mov in movs}))
    por_movimiento, por_id = {}, {}
    for pago in pagos:
        por_movimiento[pago.movimiento_id] = pago
        por_id[pago.pk] = pago
    pendientes = servicios.pendientes_devolucion(por_movimiento[mov.pk] for mov in movs if mov.pk in por_movimiento)
    for mov in movs:
        pago = por_movimiento.get(mov.pk)
        if pago:
            mov.saldo_aplicado_visible = servicios.saldo_aplicado_de(mov)
            mov.excedente_por_devolver = pendientes.get(pago.pk)
        else:
            pago = por_id.get(devoluciones.get(mov.pk))
        if pago and pago.movimiento.propiedad_id == mov.propiedad_id:
            mov.pago_recibo_id = pago.pk


@permiso_requerido('movimientos.ver')
def lista(request):
    """RF-22: ingresos y egresos por propiedad y por mes."""
    hoy = localdate()
    props = propiedades_visibles(request.user).order_by('nombre_propiedad')
    try:
        anio, mes = int(request.GET.get('anio', hoy.year)), int(request.GET.get('mes', hoy.month))
        if not (1 <= mes <= 12 and 2000 <= anio <= 2100):
            raise ValueError
    except ValueError:
        anio, mes = hoy.year, hoy.month
    qs = (MovimientoFinanciero.objects.select_related('estado', 'categoria', 'propiedad', 'periodo', 'documento')
          .filter(propiedad__in=props, periodo__anio=anio, periodo__mes=mes).order_by('-fecha_efectiva', '-pk'))
    propiedad_flujo = _propiedad_flujo(request)
    f_prop = str(propiedad_flujo.pk) if propiedad_flujo else request.GET.get('propiedad', '')
    if f_prop.isdigit():
        qs = qs.filter(propiedad_id=int(f_prop))
    if request.GET.get('tipo') in ('INGRESO', 'EGRESO'):
        qs = qs.filter(tipo_movimiento=request.GET['tipo'])
    movs = list(qs)
    _datos_recibos(movs)
    ingresos, egresos = servicios.totales(movs)
    periodo = PeriodoMensual.objects.filter(anio=anio, mes=mes).first()
    return render(request, 'movimientos/lista.html', {
        'movs': movs, 'ingresos': ingresos, 'egresos': egresos, 'balance': ingresos - egresos, 'anio': anio, 'mes': mes,
        'propiedades': props, 'f_prop': f_prop, 'f_tipo': request.GET.get('tipo', ''),
        'cerrado': bool(periodo and periodo.fecha_cierre), 'anios': range(min(hoy.year - 4, anio), max(hoy.year + 1, anio) + 1),
        'meses': range(1, 13), **_contexto_flujo(propiedad_flujo)})


def _mostrar(request, form, titulo, ayuda=None, volver='movimientos:lista'):
    return render(request, 'nucleo/formulario.html', {'form': form, 'titulo': titulo, 'ayuda': ayuda, 'volver': volver})


# --- Documento pendiente: se carga una sola vez y puede usarse en cualquier tipo de registro --------------------------

SESION = 'doc_pendiente'
TIPOS_CANON_O_DEVOLUCION = ('COMPROBANTE_PAGO', 'RECIBO')


def _pendiente(request):
    """Documento cargado y leído por la IA que aún no se ha registrado (vive en la sesión del usuario)."""
    pend = request.session.get(SESION)
    if pend and srv_documentos.ruta_temporal(pend['token']) is None:
        request.session.pop(SESION, None)
        return None
    propiedad = _propiedad_flujo(request)
    if pend and pend.get('propiedad_id') != (propiedad.pk if propiedad else None):
        return None
    return pend


def _contexto_documento(pend):
    if not pend:
        return {'pend': None}
    ext = pend['nombre'].rsplit('.', 1)[-1].lower()
    leidos = [n for n, v in (('importe', pend['importe']), ('fecha', pend['fecha']), ('descripción', pend['descripcion'])) if v]
    con_datos = pend['origen'] != 'manual' and bool(leidos)
    origen = 'la lectura del PDF' if pend['origen'] == 'pdf_local' else 'la IA'
    aviso = (f'Datos sugeridos por {origen} ({", ".join(leidos)}): compárelos con el original y corríjalos si hace falta.'
             if con_datos else 'No se pudieron leer datos del documento: capture la información viendo la imagen o el PDF.')
    return {'pend': pend, 'aviso_ia': aviso, 'con_datos': con_datos, 'tipo_leido': ia.TIPOS_DOCUMENTO.get(pend['tipo_documento'], ''),
            'previa_imagen': ext in ('png', 'jpg', 'jpeg', 'webp'), 'previa_pdf': ext == 'pdf'}


def _resolver_categoria(nombre, sentido):
    if not nombre:
        return None
    candidatas = list(servicios.categorias_libres().filter(nombre_categoria__iexact=nombre))
    for c in candidatas:
        if sentido and c.entidad_categoria == sentido:
            return c
    return candidatas[0] if candidatas and not sentido else None


def _guardar_pendiente(request, archivo, datos, propiedad=None):
    anterior = request.session.pop(SESION, None)
    if anterior:
        srv_documentos.descartar_temporal(anterior['token'])
    token, _ = srv_documentos.guardar_temporal(archivo)
    descripcion, numero = datos.get('descripcion') or '', datos.get('numero') or ''
    if numero and numero not in descripcion:
        descripcion = f'{descripcion} · N.º {numero}' if descripcion else f'N.º {numero}'
    sentido = datos.get('sentido')
    cat = _resolver_categoria(datos.get('categoria'), sentido)
    request.session[SESION] = {
        'token': token, 'nombre': archivo.name, 'origen': datos['origen'],
        'propiedad_id': propiedad.pk if propiedad else None,
        'importe': str(datos['importe']) if datos['importe'] is not None else '',
        'fecha': datos['fecha'].isoformat() if datos['fecha'] else '', 'descripcion': descripcion[:250],
        'tipo_documento': datos.get('tipo_documento') or '', 'sentido': sentido or '', 'categoria': cat.pk if cat else None}
    return request.session[SESION]


def _carpeta(tipo_documento):
    return servicios.CARPETAS_DOCUMENTO.get(tipo_documento) or servicios.CARPETAS_DOCUMENTO['OTRO']


def _contexto_guardado(pend, propiedad, archivo, tipo_documento):
    """Gestor de contexto que deja el documento definitivo (el pendiente o el recién adjuntado) o nada si no hay."""
    carpeta = _carpeta(tipo_documento)
    if pend:
        return srv_documentos.promocion_temporal(pend['token'], propiedad, carpeta)
    if archivo:
        return srv_documentos.documento_guardado(propiedad, archivo, carpeta)
    return nullcontext(None)


def _confirmar_documento(request, form, pend):
    if request.method != 'POST':
        return False
    valido = form.is_valid()
    token = request.POST.get('documento_pendiente')
    if token is not None and (not pend or token != pend['token']):
        form.add_error(None, 'El documento de esta revisión ya no está disponible. Regresa y vuelve a cargarlo antes de guardar.')
        return False
    return valido


def _fin_registro(request, pend):
    if pend:
        request.session.pop(SESION, None)


@permiso_requerido('movimientos.registrar')
@require_http_methods(['GET', 'POST'])
def nuevo(request):
    """Punto único de entrada: se carga el documento (la IA lo identifica) o se elige un registro manual."""
    propiedad_flujo = _propiedad_flujo(request)
    form = FormularioSubida(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        archivo = form.cleaned_data['archivo']
        contenido = archivo.read()
        archivo.seek(0)
        try:
            datos = ia.extraer_datos(archivo.name, contenido, [c.nombre_categoria for c in servicios.categorias_libres()])
        except ia.IAError as e:
            datos = dict(ia.CAMPOS_VACIOS)
            messages.warning(request, f'No se pudo procesar con IA ({e}). Puede capturar los datos manualmente.')
        _guardar_pendiente(request, archivo, datos, propiedad_flujo)
        return _volver_a('movimientos:registrar', propiedad_flujo)
    return render(request, 'movimientos/nuevo.html', {'form': form, **_contexto_documento(_pendiente(request)), **_contexto_flujo(propiedad_flujo)})


@permiso_requerido('movimientos.registrar')
@require_http_methods(['GET', 'POST'])
def registrar(request):
    """RF-20 / RF-21: gasto o ingreso general, con el documento cargado (identificado por la IA) o sin él."""
    servicios.asegurar_categorias_sistema()
    propiedad_flujo = _propiedad_flujo(request)
    pend = _pendiente(request)
    tipo_manual = request.GET.get('tipo')
    inicial = {'tipo': tipo_manual} if tipo_manual in ('INGRESO', 'EGRESO') else {}
    token = request.GET.get('reposicion_borrador')
    anterior = request.GET.get('reposicion')
    es_reposicion = token is not None or anterior is not None
    borrador = None
    if es_reposicion:
        if not tiene_permiso(request.user, 'inventario.editar'):
            raise PermissionDenied
        if not propiedad_flujo:
            raise Http404
        pend = None
        if token is not None:
            borrador = request.session.get(srv_inventario.SESION_REPOSICION)
            if not borrador or borrador['token'] != token or borrador['propiedad'] != propiedad_flujo.pk:
                raise Http404
            baja = get_object_or_404(ItemInventario, pk=borrador['item'], propiedad=propiedad_flujo)
            form_item = FormularioItem(borrador['datos'], con_estado=False)
            if not form_item.is_valid():
                messages.error(request, 'Revise de nuevo los datos del bien de reemplazo.')
                return redirect('inventario:reponer', pk=baja.pk)
            item = form_item.cleaned_data
            cantidad, valor, descripcion = item['cantidad'], item['valor_unitario'], item['descripcion']
        else:
            if not anterior.isascii() or not anterior.isdigit() or len(anterior) > 10:
                raise Http404
            baja = get_object_or_404(ItemInventario.objects.select_related('item_remplazo'),
                                     propiedad=propiedad_flujo, item_remplazo_id=int(anterior),
                                     item_remplazo__propiedad=propiedad_flujo)
            nuevo = baja.item_remplazo
            cantidad, valor, descripcion = nuevo.cantidad, nuevo.valor_unitario, nuevo.descripcion_item
        categoria, creada = Categoria.objects.get_or_create(
            entidad_categoria='EGRESO', nombre_categoria=srv_inventario.CATEGORIA_REPOSICION)
        if creada:
            auditar(request.user, f'Categoría de egreso creada: {categoria}', 'CREAR')
        inicial.update(tipo='EGRESO', categoria=categoria, monto=calculos.valor_total_item(cantidad, valor),
                       descripcion=f'Reposición de inventario: {descripcion}'[:250])
    elif pend:
        inicial = {'tipo': pend['sentido'] or 'EGRESO', 'fecha_efectiva': pend['fecha'] or localdate().isoformat(),
                   'monto': pend['importe'] or None, 'descripcion': pend['descripcion'],
                   'tipo_documento': pend['tipo_documento'] or 'FACTURA', 'categoria': pend['categoria']}
    form = FormularioMovimiento(request.POST or None, request.FILES or None, initial=inicial, usuario=request.user,
                                con_documento=bool(pend), propiedad=propiedad_flujo)
    if es_reposicion:
        form.fields['tipo'].disabled = True
    if _confirmar_documento(request, form, pend):
        d = form.cleaned_data
        try:
            with transaction.atomic(), _contexto_guardado(pend, d['propiedad'], d.get('archivo'), d['tipo_documento'] or 'OTRO') as doc:
                if borrador:
                    srv_inventario.reponer(request.user, baja, item)
                movimiento = servicios.registrar_movimiento(request.user, d['propiedad'], d['tipo'], d['categoria'], d['fecha_efectiva'],
                                               d['monto'], d['descripcion'], doc, d['permitir_duplicado'])
        except servicios.MovimientoDuplicado as e:
            form.add_error('permitir_duplicado', str(e) + ' Marque la casilla si es un movimiento distinto.')
        except FileNotFoundError as e:
            request.session.pop(SESION, None)
            messages.error(request, str(e))
            return _volver_a('movimientos:nuevo', propiedad_flujo)
        except (srv_inventario.ReglaInventario, *ERRORES_NEGOCIO) as e:
            form.add_error(None, str(e))
        else:
            _fin_registro(request, pend)
            if es_reposicion:
                if borrador:
                    request.session.pop(srv_inventario.SESION_REPOSICION, None)
                messages.success(request, 'Reposición y egreso registrados.')
                return redirect('inventario:propiedad', pk=propiedad_flujo.pk)
            messages.success(request, 'Movimiento registrado' + (' con su documento.' if pend or d.get('archivo') else '.'))
            return _volver_al_periodo(propiedad_flujo, movimiento)
    sugiere_canon = bool(pend and pend['sentido'] == 'INGRESO' and pend['tipo_documento'] in TIPOS_CANON_O_DEVOLUCION)
    return render(request, 'movimientos/registrar.html', {
        'form': form, 'titulo': 'Registrar gasto o ingreso',
        'ayuda': 'Para un gasto (luz, agua, mantenimiento…) u otro ingreso. El cobro del alquiler y las devoluciones tienen su propio registro.',
        'sugiere_canon': sugiere_canon, 'es_reposicion': es_reposicion, **_contexto_documento(pend), **_contexto_flujo(propiedad_flujo)})


@permiso_requerido('movimientos.registrar')
@require_http_methods(['GET', 'POST'])
def pago_canon(request):
    """RF-18: registrar un pago de canon (completo, parcial o superior al canon); puede adjuntar el comprobante."""
    propiedad_flujo = _propiedad_flujo(request)
    pend = _pendiente(request)
    inicial = {'fecha_pago': pend['fecha'] or localdate().isoformat(), 'importe_pagado': pend['importe'] or None} if pend else {}
    form = FormularioPagoCanon(request.POST or None, request.FILES or None, initial=inicial, usuario=request.user, con_documento=bool(pend), propiedad=propiedad_flujo)
    if _confirmar_documento(request, form, pend):
        d = form.cleaned_data
        propiedad = d['contrato'].contrato.documento.propiedad
        tipo_doc = pend['tipo_documento'] if pend and pend['tipo_documento'] in TIPOS_CANON_O_DEVOLUCION else 'COMPROBANTE_PAGO'
        try:
            with transaction.atomic(), _contexto_guardado(pend, propiedad, d.get('archivo'), tipo_doc) as doc:
                pago, reparto = servicios.registrar_pago_canon(request.user, d['contrato'], d['fecha_pago'], d['importe_pagado'],
                                                               aplicar_saldo=True, tratamiento=d['tratamiento'], documento=doc)
        except FileNotFoundError as e:
            request.session.pop(SESION, None)
            messages.error(request, str(e))
            return _volver_a('movimientos:nuevo', propiedad_flujo)
        except ERRORES_NEGOCIO as e:
            form.add_error(None, str(e))
        else:
            _fin_registro(request, pend)
            messages.success(request, f'Pago registrado. Recibo {pago.numero_recibo}. Pendiente del canon: '
                                      f'$ {reparto["pendiente_final"]}.')
            return _volver_a('movimientos:recibo', propiedad_flujo, pk=pago.pk)
    return render(request, 'movimientos/pago_canon.html', {
        'form': form, 'titulo': 'Cobro de canon',
        'ayuda': 'El saldo a favor de períodos anteriores se aplica automáticamente al canon. El ingreso es el dinero recibido hoy.',
        **_contexto_documento(pend), **_contexto_flujo(propiedad_flujo)})


@permiso_requerido('movimientos.registrar')
@require_http_methods(['GET', 'POST'])
def devolucion(request):
    """RF-20: devolución de un pago en exceso, asociada a la propiedad, el inquilino y el pago original."""
    propiedad_flujo = _propiedad_flujo(request)
    pend = _pendiente(request)
    inicial = {'fecha': pend['fecha'] or localdate().isoformat()} if pend else {}
    form = FormularioDevolucion(request.POST or None, request.FILES or None, initial=inicial, usuario=request.user, con_documento=bool(pend), propiedad=propiedad_flujo)
    if _confirmar_documento(request, form, pend):
        d = form.cleaned_data
        tipo_doc = pend['tipo_documento'] if pend and pend['tipo_documento'] in TIPOS_CANON_O_DEVOLUCION else 'COMPROBANTE_PAGO'
        try:
            with transaction.atomic(), _contexto_guardado(pend, d['pago'].movimiento.propiedad, d.get('archivo'), tipo_doc) as doc:
                movimiento = servicios.registrar_devolucion(request.user, d['pago'], d['fecha'], observacion=d['observacion'], documento=doc)
        except FileNotFoundError as e:
            request.session.pop(SESION, None)
            messages.error(request, str(e))
            return _volver_a('movimientos:nuevo', propiedad_flujo)
        except ERRORES_NEGOCIO as e:
            form.add_error(None, str(e))
        else:
            _fin_registro(request, pend)
            messages.success(request, 'Devolución registrada como egreso.')
            return _volver_al_periodo(propiedad_flujo, movimiento)
    montos = {p.pk: str(servicios.pendiente_devolucion(p)) for p in form.fields['pago'].queryset}
    return render(request, 'movimientos/devolucion.html', {
        'form': form, 'montos': montos, 'titulo': 'Devolución de pago en exceso',
        'ayuda': 'La devolución queda asociada al pago original, su inquilino y la propiedad.', **_contexto_documento(pend), **_contexto_flujo(propiedad_flujo)})


@permiso_requerido('movimientos.ver')
def recibo(request, pk):
    """RF-19: recibo en PDF imprimible (?pdf=1 descarga el archivo; sin parámetro muestra la pantalla del pago)."""
    pago = get_object_or_404(PagoArrendamiento.objects.select_related(
        'movimiento__propiedad', 'movimiento__periodo', 'contrato_arrendamiento__inquilino__usuario_externo__persona',
        'contrato_arrendamiento__contrato__documento__propiedad'),
        pk=pk, movimiento__propiedad__in=propiedades_visibles(request.user))
    ca = pago.contrato_arrendamiento
    saldo = SaldoFavor.objects.filter(pago_arrendamiento=pago).first()
    pendiente = servicios.canon_pendiente(ca, pago.movimiento.periodo, hasta_pago_id=pago.pk)
    if request.GET.get('pdf'):
        contenido = pdfs.recibo_pdf({
            'numero_recibo': pago.numero_recibo, 'fecha_pago': pago.fecha_pago, 'propiedad': str(pago.movimiento.propiedad),
            'inquilino': str(ca.inquilino.usuario_externo), 'periodo': str(pago.movimiento.periodo), 'canon': ca.pago_mensual,
            'importe_pagado': pago.importe_pagado, 'saldo_aplicado': servicios.saldo_aplicado_de(pago.movimiento),
            'excedente_a_favor': saldo.importe_favor if saldo else calculos.CERO, 'pendiente': pendiente,
            'importe_devolucion': servicios.importe_para_devolver(pago),
            'emitido_por': request.user.nombre_usuario})
        resp = HttpResponse(contenido, content_type='application/pdf')
        resp['Content-Disposition'] = f'inline; filename="recibo_{pago.numero_recibo}.pdf"'
        return resp
    return render(request, 'movimientos/recibo.html', {
        'pago': pago, 'saldo': saldo, 'pendiente': pendiente, 'aplicado': servicios.saldo_aplicado_de(pago.movimiento),
        'importe_devolucion': servicios.importe_para_devolver(pago), 'pendiente_devolucion': servicios.pendiente_devolucion(pago),
        **_contexto_flujo(_propiedad_flujo(request)),
        'consulta_periodo': urlencode({'anio': pago.movimiento.periodo.anio, 'mes': pago.movimiento.periodo.mes,
                                      'propiedad': pago.movimiento.propiedad_id})})


@permiso_requerido('movimientos.anular')
@require_http_methods(['GET', 'POST'])
def anular(request, pk, reactivar=False):
    """RF-23: anular un movimiento de un mes abierto con motivo (el usuario y la fecha quedan registrados)."""
    mov = get_object_or_404(MovimientoFinanciero.objects.select_related('estado', 'periodo', 'propiedad', 'categoria'),
                            pk=pk, propiedad__in=propiedades_visibles(request.user))
    propiedad_flujo = _propiedad_flujo(request)
    if propiedad_flujo and mov.propiedad_id != propiedad_flujo.pk:
        raise Http404
    form = (FormularioReactivacion if reactivar else FormularioAnulacion)(request.POST or None)
    accion = 'Reactivar' if reactivar else 'Anular'
    if request.method == 'POST' and form.is_valid():
        try:
            operacion = servicios.reactivar_movimiento if reactivar else servicios.anular_movimiento
            operacion(request.user, mov, form.cleaned_data['motivo'])
        except ERRORES_NEGOCIO as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, 'Movimiento reactivado.' if reactivar else 'Movimiento anulado.')
            return _volver_al_periodo(propiedad_flujo, mov)
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'titulo': f'¿Confirmas {accion.lower()} el movimiento {mov.pk}?',
        'ayuda': f'{mov.propiedad} · {mov.categoria} · USD {mov.monto:.2f}. El cambio quedará registrado en la auditoría.',
        'boton': f'Confirmar y {accion.lower()}',
        'volver_url': reverse('movimientos:lista') + _contexto_flujo(propiedad_flujo)['consulta_flujo']})



@permiso_requerido('movimientos.registrar')
@xframe_options_sameorigin
def documento_vista_previa(request):
    """Muestra el documento cargado (aún sin confirmar) junto al formulario. Solo el usuario de la sesión."""
    pend = _pendiente(request)
    ruta = srv_documentos.ruta_temporal(pend['token']) if pend else None
    tipo = mimetypes.guess_type(ruta.name)[0] if ruta else None
    if ruta is None or tipo not in ('application/pdf', 'image/png', 'image/jpeg', 'image/webp'):
        raise Http404('No hay un documento pendiente.')
    respuesta = FileResponse(open(ruta, 'rb'), content_type=tipo)
    respuesta['Content-Disposition'] = 'inline'
    return respuesta


@permiso_requerido('movimientos.registrar')
@require_POST
def documento_descartar(request):
    propiedad_flujo = _propiedad_flujo(request)
    pend = _pendiente(request)
    if pend:
        request.session.pop(SESION, None)
        srv_documentos.descartar_temporal(pend['token'])
    return _volver_a('movimientos:nuevo', propiedad_flujo)


# --- Categorías (RN-06 / HU-14): se ven, se crean, se renombran y se eliminan si nadie las usa --------------------------

NOMBRES_ENTIDAD = (('INGRESO', 'Ingresos'), ('EGRESO', 'Egresos'), ('INVENTARIO', 'Inventario (tipos de bien)'))


def _usos():
    movs = dict(MovimientoFinanciero.objects.values_list('categoria').annotate(n=Count('pk')))
    items = dict(ItemInventario.objects.values_list('categoria').annotate(n=Count('pk')))
    return movs, items


@permiso_requerido('movimientos.ver')
@require_http_methods(['GET', 'POST'])
def categorias(request):
    """Lista de categorías por tipo con su uso, y alta de nuevas categorías en la misma pantalla."""
    servicios.asegurar_categorias_sistema()
    propiedad_flujo = _propiedad_flujo(request)     # si venía de los movimientos de una propiedad, se conserva al volver
    form = FormularioCategoria(request.POST or None, initial={'entidad': request.GET.get('tipo', 'EGRESO')})
    if request.method == 'POST':
        if not tiene_permiso(request.user, 'movimientos.registrar'):
            raise PermissionDenied
        if form.is_valid():
            c = Categoria.objects.create(entidad_categoria=form.cleaned_data['entidad'], nombre_categoria=form.cleaned_data['nombre'].strip(),
                                         descripcion_categoria=form.cleaned_data['descripcion'].strip() or None)
            auditar(request.user, f'Categoría creada: {c.entidad_categoria} / {c.nombre_categoria}', 'CREAR')
            messages.success(request, f'Categoría «{c.nombre_categoria}» creada. Ya puede elegirla al registrar.')
            return _volver_a('movimientos:categorias', propiedad_flujo)
    movs, items = _usos()
    grupos = []
    for clave, titulo in NOMBRES_ENTIDAD:
        filas = []
        for c in Categoria.objects.filter(entidad_categoria=clave).order_by('nombre_categoria'):
            sistema = servicios.es_categoria_sistema(c)
            usos = movs.get(c.pk, 0) + items.get(c.pk, 0)
            filas.append({'c': c, 'sistema': sistema, 'usos': usos, 'nota': servicios.CATEGORIAS_SISTEMA.get((clave, c.nombre_categoria)),
                          'eliminable': not sistema and usos == 0})
        grupos.append({'clave': clave, 'titulo': titulo, 'filas': filas})
    return render(request, 'movimientos/categorias.html', {'grupos': grupos, 'form': form, **_contexto_flujo(propiedad_flujo)})


def _categoria(pk):
    return get_object_or_404(Categoria, pk=pk, entidad_categoria__in=[e for e, _ in NOMBRES_ENTIDAD])


@permiso_requerido('movimientos.registrar')
@require_http_methods(['GET', 'POST'])
def categoria_editar(request, pk):
    """Renombra una categoría o cambia su descripción. Las categorías del sistema no se editan."""
    c = _categoria(pk)
    propiedad_flujo = _propiedad_flujo(request)
    if servicios.es_categoria_sistema(c):
        messages.error(request, 'Es una categoría del sistema: sus cálculos dependen de ella y no se puede renombrar.')
        return _volver_a('movimientos:categorias', propiedad_flujo)
    form = FormularioCategoriaEdicion(request.POST or None, categoria=c,
                                      initial={'nombre': c.nombre_categoria, 'descripcion': c.descripcion_categoria or ''})
    if request.method == 'POST' and form.is_valid():
        antes = c.nombre_categoria
        c.nombre_categoria = form.cleaned_data['nombre']
        c.descripcion_categoria = form.cleaned_data['descripcion'].strip() or None
        c.save(update_fields=['nombre_categoria', 'descripcion_categoria'])
        auditar(request.user, f'Categoría {c.entidad_categoria} renombrada: {antes} -> {c.nombre_categoria}', 'EDITAR')
        messages.success(request, 'Categoría actualizada.')
        return _volver_a('movimientos:categorias', propiedad_flujo)
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'titulo': f'Editar categoría: {c.nombre_categoria}',
        'volver_url': reverse('movimientos:categorias') + _contexto_flujo(propiedad_flujo)['consulta_flujo'],
        'ayuda': 'El cambio de nombre se refleja en todos los movimientos e ítems que ya usan la categoría.'})


@permiso_requerido('movimientos.registrar')
@require_POST
def categoria_eliminar(request, pk):
    """Solo se elimina una categoría que nadie usa y que no es del sistema."""
    c = _categoria(pk)
    propiedad_flujo = _propiedad_flujo(request)
    movs, items = _usos()
    if servicios.es_categoria_sistema(c):
        messages.error(request, 'Es una categoría del sistema y no se puede eliminar.')
    elif movs.get(c.pk, 0) + items.get(c.pk, 0):
        messages.error(request, 'La categoría está en uso (movimientos o ítems); no se puede eliminar.')
    else:
        nombre = c.nombre_categoria
        c.delete()
        auditar(request.user, f'Categoría eliminada: {nombre}', 'ELIMINAR')
        messages.success(request, f'Categoría «{nombre}» eliminada.')
    return _volver_a('movimientos:categorias', propiedad_flujo)


@permiso_requerido('movimientos.registrar')
@require_safe
def previsualizar_canon(request):
    propiedad = _propiedad_flujo(request)
    form = FormularioPagoCanon(usuario=request.user, propiedad=propiedad)
    try:
        contrato = form.fields['contrato'].clean(request.GET.get('contrato'))
        fecha = form.fields['fecha_pago'].clean(request.GET.get('fecha'))
        importe = form.fields['importe_pagado'].clean(request.GET.get('importe'))
        resumen = servicios.resumen_canon(contrato, fecha, importe)
    except (ValidationError, servicios.ReglaMovimiento, PeriodoCerrado) as error:
        mensaje = error.messages[0] if isinstance(error, ValidationError) else str(error)
        return JsonResponse({'error': mensaje}, status=400)
    return JsonResponse(resumen)
