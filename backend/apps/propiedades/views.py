import datetime

from django.contrib import messages
from django.db import connection, transaction
from django.db.models import OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from apps.nucleo.auditoria import auditar
from apps.nucleo.models import (ContratoAdministracion, ContratoArrendamiento, Estado, ModalidadRenta, Propiedad,
                                PropiedadModalidadRenta, TipoInmueble, Usuario)
from apps.nucleo.permisos import ADMIN, PROPIETARIO, nombre_rol, permiso_requerido, propiedad_permitida, propiedades_visibles

from . import servicios
from .forms import FormularioCambioModalidad, FormularioPropiedad
from .territorio import ECUADOR


def _duplicados_catastro(d, propiedad_id=None):
    """Un mismo número de predio o clave catastral no puede repetirse en el mismo cantón (propiedades.identificador)."""
    normalizar = lambda valor: ''.join(c for c in (valor or '').upper() if c.isalnum())
    tipo, valor = d.get('tipo_identificador'), normalizar(d.get('identificador'))
    if not tipo or not valor:
        return {}
    existentes = (Propiedad.objects.filter(provincia=d.get('provincia'), ciudad=d.get('ciudad'))
                  .exclude(pk=propiedad_id).exclude(identificador__isnull=True).exclude(identificador=''))
    for otra in existentes.only('identificador'):
        if otra.tipo_identificador == tipo and normalizar(otra.valor_identificador) == valor:
            return {'identificador': 'Ya hay una propiedad registrada con este identificador en el cantón.'}
    return {}


def _nombre_repetido(nombre, propietario_id, propiedad_id=None, propio=True):
    """Un mismo propietario no puede tener dos propiedades con el mismo nombre (sin distinguir mayúsculas ni espacios)."""
    buscado = ' '.join((nombre or '').split()).casefold()
    if not buscado:
        return {}
    for otro in Propiedad.objects.filter(usuario_id=propietario_id).exclude(pk=propiedad_id).values_list('nombre_propiedad', flat=True):
        if ' '.join(otro.split()).casefold() == buscado:
            quien = 'Ya tienes' if propio else 'Ese propietario ya tiene'
            return {'nombre_propiedad': f'{quien} una propiedad llamada «{otro}». Usa otro nombre para distinguirla.'}
    return {}


@permiso_requerido('propiedades.editar')
@require_POST
def verificar_catastro(request, pk=None):
    if pk:
        propiedad_permitida(request.user, pk)
    datos = {k: request.POST.get(k, '').strip() for k in ('provincia', 'ciudad', 'tipo_identificador', 'identificador')}
    if (datos['ciudad'] not in ECUADOR.get(datos['provincia'], {}) or any(len(v) > 80 for v in datos.values())
            or datos['tipo_identificador'] not in Propiedad.TIPOS_IDENTIFICADOR):
        return JsonResponse({'errores': {}})
    errores = _duplicados_catastro(datos, pk)
    return JsonResponse({'errores': errores})


def _guardar_propiedad(request, form):
    with transaction.atomic():
        # La escritura y el cotejo se serializan para impedir altas simultáneas.
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [76101201])
        elegido = form.cleaned_data.get('propietario')       # solo lo elige el administrador al registrar
        propietario = form.instance.usuario_id if form.instance.pk else (elegido.pk if elegido else request.user.pk)
        errores = {**_nombre_repetido(form.cleaned_data.get('nombre_propiedad'), propietario, form.instance.pk,
                                     propio=propietario == request.user.pk),
                   **_duplicados_catastro(form.cleaned_data, form.instance.pk)}
        if errores:
            for campo, mensaje in errores.items():
                form.add_error(campo, mensaje)
            return None
        p = form.save(commit=False)   # incluye propiedades.identificador
        if p.pk is None:
            p.usuario = elegido or request.user
            if p.estado_id is None:
                p.estado = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Activa')
        p.save()
        if form.creando:
            servicios.registrar_inicial(p, form.cleaned_data['modalidad'], form.cleaned_data['modalidad_desde'])
        a_nombre = f' (propietario {p.usuario.persona.email})' if p.usuario_id != request.user.pk else ''
        auditar(request.user, f'Propiedad {p.pk}: {p.nombre_propiedad}{a_nombre}', 'CREAR' if form.creando else 'MODIFICAR')
    return p



@permiso_requerido('propiedades.ver')
def lista(request):
    """RF-02: listado con filtros por modalidad de renta y por tipo de inmueble."""
    hoy = datetime.date.today()
    vigente = (PropiedadModalidadRenta.objects.filter(propiedad=OuterRef('pk'), fecha_inicio__lte=hoy)
               .filter(Q(fecha_fin__isnull=True) | Q(fecha_fin__gte=hoy)).order_by('-fecha_inicio'))
    es_admin = nombre_rol(request.user) == ADMIN
    qs = (propiedades_visibles(request.user).select_related('estado', 'tipo_inmueble', 'usuario__persona')
          .annotate(modalidad_actual=Subquery(vigente.values('modalidad__nombre_modalidad')[:1]),
                    modalidad_actual_id=Subquery(vigente.values('modalidad_id')[:1])).order_by('nombre_propiedad'))
    f_mod, f_tipo = request.GET.get('modalidad', ''), request.GET.get('tipo', '')
    if f_mod.isdigit():
        qs = qs.filter(modalidad_actual_id=int(f_mod))
    if f_tipo.isdigit():
        qs = qs.filter(tipo_inmueble_id=int(f_tipo))
    f_prop, f_q, propietarios = request.GET.get('propietario', ''), ' '.join((request.GET.get('q') or '').split())[:80], []
    if es_admin:
        # El administrador ve a quién pertenece cada propiedad y busca por propietario (nombre, apellido, usuario o correo).
        propietarios = list(Usuario.objects.select_related('persona').filter(rol__nombre_roles=PROPIETARIO)
                            .order_by('persona__nombre_persona', 'persona__apellido', 'pk'))
        if f_prop.isdigit():
            qs = qs.filter(usuario_id=int(f_prop))
        for palabra in f_q.split():
            qs = qs.filter(Q(usuario__persona__nombre_persona__icontains=palabra) | Q(usuario__persona__apellido__icontains=palabra)
                           | Q(usuario__nombre_usuario__icontains=palabra) | Q(usuario__persona__email__icontains=palabra)
                           | Q(nombre_propiedad__icontains=palabra))
    else:
        f_prop = f_q = ''
    return render(request, 'propiedades/lista.html', {
        'propiedades': qs, 'modalidades': ModalidadRenta.objects.order_by('id'),
        'tipos': TipoInmueble.objects.order_by('id'), 'f_mod': f_mod, 'f_tipo': f_tipo,
        'es_admin': es_admin, 'propietarios': propietarios, 'f_prop': f_prop, 'f_q': f_q})


def _volver_desde(request):
    """Regresa a la ficha desde la que se abrió «Registrar otra propiedad»; si no, al listado."""
    desde = request.GET.get('desde', '')
    if desde.isascii() and desde.isdigit() and len(desde) <= 10 and propiedades_visibles(request.user).filter(pk=desde).exists():
        return reverse('propiedades:ficha', args=[int(desde)])
    return reverse('propiedades:lista')


@permiso_requerido('propiedades.editar')
@require_http_methods(['GET', 'POST'])
def crear(request):
    """RF-01: registrar propiedad con tipo de inmueble y modalidad de renta."""
    es_admin = nombre_rol(request.user) == ADMIN
    inicial = {}
    desde = request.GET.get('desde', '')
    if es_admin and desde.isascii() and desde.isdigit() and len(desde) <= 10:
        origen = propiedades_visibles(request.user).filter(pk=int(desde)).first()
        if origen:
            inicial['propietario'] = origen.usuario_id       # «Registrar otra propiedad» desde una ficha: mismo propietario
    form = FormularioPropiedad(request.POST or None, creando=True, con_propietario=es_admin, initial=inicial)
    if request.method == 'POST' and form.is_valid():
        p = _guardar_propiedad(request, form)
        if p:
            messages.success(request, 'Propiedad registrada.')
            return redirect('propiedades:ficha', pk=p.pk)
    return render(request, 'nucleo/formulario.html', {'form': form, 'ecuador': ECUADOR, 'verificar_catastro': reverse('propiedades:verificar_catastro'), 'titulo': 'Nueva propiedad',
                                                      'volver_url': _volver_desde(request)})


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
@require_POST
@transaction.atomic
def activar(request, pk):
    p = propiedad_permitida(request.user, pk)
    p = Propiedad.objects.select_for_update(no_key=True).get(pk=p.pk)
    if p.estado.nombre_estado == 'Inactiva':
        p.estado = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Activa')
        p.save(update_fields=['estado'])
        auditar(request.user, f'Propiedad {p.pk}: Inactiva → Activa', 'MODIFICAR')
        messages.success(request, 'Propiedad activada.')
    return redirect('propiedades:ficha', pk=p.pk)


@permiso_requerido('propiedades.editar')
@require_http_methods(['GET', 'POST'])
def editar(request, pk):
    """RF-04: modificar datos de la propiedad."""
    p = propiedad_permitida(request.user, pk)
    if p.usuario_id != request.user.pk and nombre_rol(request.user) != ADMIN:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    form = FormularioPropiedad(request.POST or None, instance=p)
    if request.method == 'POST' and form.is_valid() and _guardar_propiedad(request, form):
        messages.success(request, 'Propiedad actualizada.')
        return redirect('propiedades:ficha', pk=p.pk)
    return render(request, 'nucleo/formulario.html', {'form': form, 'ecuador': ECUADOR, 'verificar_catastro': reverse('propiedades:verificar_catastro_edicion', args=[pk]), 'titulo': f'Editar {p.nombre_propiedad}',
                                                      'volver_url': f'/propiedades/{p.pk}/'})


@permiso_requerido('propiedades.editar')
@require_http_methods(['GET', 'POST'])
def cambiar_modalidad(request, pk):
    """RF-04 / RF-05 / RF-06: corrección inmediata o cambio programado de modalidad."""
    p = propiedad_permitida(request.user, pk)
    if p.estado.nombre_estado == 'Inactiva':
        messages.warning(request, 'Activa la propiedad para cambiar su modalidad de renta.')
        return redirect('propiedades:ficha', pk=p.pk)
    hoy = datetime.date.today()
    actual = servicios.fila_vigente(p, hoy)
    form = FormularioCambioModalidad(request.POST or None, modalidad_actual=actual.modalidad_id if actual else None)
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
