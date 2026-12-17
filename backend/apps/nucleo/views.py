import datetime
from types import SimpleNamespace

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from . import autenticacion
from .auditoria import auditar
from .registros import (contadores_de_propietario, cuentas_desactivadas,
                       registrar_autorizacion, registrar_estado_cuenta)
from .forms import (USUARIO_OCUPADO, FormularioAcceso, FormularioPerfil, FormularioRegistro, FormularioUsuario, FormularioVinculo,
                    limpiar_correo, limpiar_usuario)
from .models import Contrato, Documento, Persona, PeriodoMensual, Rol, Usuario
from .permisos import ADMIN, CONTADOR, ROLES, PROPIETARIO, nombre_rol, permiso_requerido, propietario_activo, propiedades_visibles, propietarios_autorizados, tiene_permiso
from .servicios import documentos as srv_documentos
from .servicios import correo, fechas, rentabilidad
from .servicios.periodos import fecha_de_cierre


@require_http_methods(['GET', 'POST'])
def acceso(request):
    """API-09: GET/POST /acceso/ — inicio de sesión (RF-42)."""
    if request.user.is_authenticated:
        return redirect('inicio')
    form = FormularioAcceso(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        # El campo acepta el correo o el nombre de usuario.
        usuario = authenticate(request, username=form.cleaned_data['identificador'].strip(),
                               password=form.cleaned_data['password'])
        if usuario is not None:
            login(request, usuario)
            siguiente = request.GET.get('next') or ''
            return redirect(siguiente if siguiente.startswith('/') and not siguiente.startswith('//') else ('gestion_contable' if nombre_rol(usuario) == CONTADOR else 'inicio'))
        if autenticacion.cuenta_desactivada(form.cleaned_data['identificador'], form.cleaned_data['password']):
            messages.error(request, 'Tu cuenta está desactivada. Comunícate con el administrador del sistema.')
        else:
            messages.error(request, 'Correo, usuario o contraseña incorrectos.')   # mensaje genérico: no revela cuál falló
    return render(request, 'nucleo/acceso.html', {'form': form})


@require_POST
def validar_cuenta(request):
    """Comprobación mientras se escribe (crear cuenta y actualizar perfil): nombre de usuario y correo, con las mismas reglas que
    al guardar. Responde {'error': texto} o {'error': ''}. Limitada por dirección IP para que no sirva de listado de cuentas."""
    clave = f'validar-cuenta:{request.META.get("REMOTE_ADDR", "")}'
    cache.add(clave, 0, 60)
    if cache.incr(clave) > 60:
        return JsonResponse({'error': 'Demasiadas comprobaciones seguidas. Espera un minuto e inténtalo de nuevo.'}, status=429)
    campo, valor = request.POST.get('campo', ''), request.POST.get('valor', '')[:200]
    propio = request.user if request.user.is_authenticated else None
    try:
        if campo == 'usuario':
            limpiar_usuario(valor, propio.pk if propio else None)
        elif campo == 'email':
            correo_limpio = limpiar_correo(valor, propio.email_usuario if propio else None)
            repetido = Persona.objects.filter(email__iexact=correo_limpio)
            if propio:
                repetido = repetido.exclude(pk=propio.persona_id)
            if repetido.exists():
                raise ValidationError('Ya existe una cuenta con ese correo.' if propio else 'Ya existe una cuenta con ese correo. Inicie sesión o use otro correo.')
        else:
            return JsonResponse({'error': ''}, status=400)
    except ValidationError as error:
        return JsonResponse({'error': error.messages[0]})
    return JsonResponse({'error': ''})


@require_http_methods(['GET', 'POST'])
def registro(request):
    """GET/POST /registro/ — crea una cuenta con rol Propietario y abre la sesión (se puede desactivar: SWGI_REGISTRO_ABIERTO=0)."""
    if request.user.is_authenticated:
        return redirect('inicio')
    if not settings.REGISTRO_ABIERTO:
        raise Http404('El registro de usuarios está desactivado.')
    form = FormularioRegistro(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        try:
            with transaction.atomic():
                autenticacion.bloquear_nombres_de_usuario()
                if autenticacion.nombre_usuario_ocupado(d['usuario']):
                    raise autenticacion.NombreOcupado
                rol = Rol.objects.get(nombre_roles=d["rol"] or PROPIETARIO)
                usuario = Usuario.objects.create_user(d['email'], d['password'], nombre_usuario=d['usuario'], nombre=d['nombre'],
                                                      apellido=d['apellido'], rol=rol)
                auditar(usuario, f'Registro de usuario: {usuario.email_usuario} ({rol})', 'REGISTRAR')
        except autenticacion.NombreOcupado:
            form.add_error('usuario', USUARIO_OCUPADO)
        except IntegrityError:
            form.add_error('email', 'Ya existe una cuenta con ese correo. Inicie sesión o use otro correo.')
        else:
            login(request, usuario)
            messages.success(request, f'Cuenta creada. Bienvenido(a), {usuario.nombre_usuario}.')
            return redirect('gestion_contable' if nombre_rol(usuario) == CONTADOR else 'inicio')
    return render(request, 'nucleo/registro.html', {'form': form})


@require_POST
def salir(request):
    """API-09: POST /salir/"""
    logout(request)
    return redirect('acceso')


def _leer_periodo(texto, hoy):
    """'2026-11' -> (2026, 11); si no es válido, el mes actual."""
    try:
        anio, mes = (int(x) for x in (texto or '').split('-'))
        datetime.date(anio, mes, 1)
        return anio, mes
    except (ValueError, TypeError):
        return hoy.year, hoy.month


def _opciones_periodo(anio, mes, hoy):
    """Períodos para el filtro: los existentes en el sistema, el actual y el seleccionado (más recientes primero)."""
    pares = {(p.anio, p.mes) for p in PeriodoMensual.objects.all()} | {(hoy.year, hoy.month), (anio, mes)}
    return [{'valor': f'{a}-{m:02d}', 'texto': fechas.nombre_periodo(a, m)} for a, m in sorted(pares, reverse=True)[:36]]


@login_required
def inicio(request):
    """PANT-01: rentabilidad mensual — indicadores, filtros por período y propiedad, gráfico por propiedad y alertas (RF-13).

    El administrador del sistema no maneja finanzas: en su lugar ve el panel de administración."""
    if nombre_rol(request.user) == ADMIN:
        return _panel_admin(request)
    hoy = datetime.date.today()
    props = propiedades_visibles(request.user)
    contratos = Contrato.objects.filter(documento__propiedad__in=props).select_related('estado', 'documento__propiedad')
    vigentes = contratos.filter(estado__nombre_estado='Vigente')
    alertas = [c for c in vigentes.exclude(dias_alerta__isnull=True).order_by('fecha_fin')
               if fechas.alerta_vencimiento(c.fecha_fin, c.dias_alerta, hoy)]
    for c in alertas:
        c.faltan = fechas.dias_para_vencer(c.fecha_fin, hoy)
    ctx = {'alertas': alertas, 'ver_finanzas': tiene_permiso(request.user, 'movimientos.ver')}
    if ctx['ver_finanzas']:
        anio, mes = _leer_periodo(request.GET.get('periodo'), hoy)
        seleccion = props.filter(pk=int(request.GET['propiedad'])).first() if request.GET.get('propiedad', '').isdigit() else None
        filas, tot, periodo = rentabilidad.calcular(anio, mes, [seleccion] if seleccion else list(props.order_by('nombre_propiedad')))
        con_datos = [f for f in filas if f['ingresos'] or f['egresos'] or f['comision']]
        grafico = {'etiquetas': [str(f['propiedad']) for f in con_datos],
                   'ingresos': [float(f['ingresos']) for f in con_datos],
                   'egresos': [float(f['egresos']) for f in con_datos]}
        cierre = fecha_de_cierre(periodo, propietario_activo(request.user))
        ctx.update({
            'anio': anio, 'mes': mes, 'periodo_texto': fechas.nombre_periodo(anio, mes), 'tot': tot, 'grafico': grafico,
            'altura_grafico': 70 + 64 * len(con_datos), 'cerrado': bool(cierre),
            'fecha_cierre': cierre,
            'periodos': _opciones_periodo(anio, mes, hoy), 'periodo_valor': f'{anio}-{mes:02d}',
            'propiedades': props.order_by('nombre_propiedad'), 'propiedad_valor': seleccion.pk if seleccion else None,
            'filtrado': bool(seleccion) or (anio, mes) != (hoy.year, hoy.month)})
    return render(request, 'nucleo/inicio.html', ctx)


def _panel_admin(request):
    usuarios = list(Usuario.objects.filter(rol__nombre_roles__in=ROLES).select_related('rol', 'persona'))
    inactivos = cuentas_desactivadas()
    por_rol = {}
    for u in usuarios:
        fila = por_rol.setdefault(u.rol.nombre_roles, {'rol': u.rol.nombre_roles, 'activos': 0, 'inactivos': 0})
        fila['inactivos' if u.pk in inactivos else 'activos'] += 1
    recientes = sorted(usuarios, key=lambda u: u.pk, reverse=True)[:5]
    for u in recientes:
        u.cuenta_activa = u.pk not in inactivos
    hoy = datetime.date.today()
    alertas = [c for c in Contrato.objects.filter(estado__nombre_estado='Vigente').exclude(dias_alerta__isnull=True)
               .select_related('documento__propiedad').order_by('fecha_fin')
               if fechas.alerta_vencimiento(c.fecha_fin, c.dias_alerta, hoy)]
    for c in alertas:
        c.faltan = fechas.dias_para_vencer(c.fecha_fin, hoy)
    return render(request, 'nucleo/panel_admin.html', {
        'total': len(usuarios), 'activos': len(usuarios) - len(inactivos & {u.pk for u in usuarios}),
        'inactivos': len(inactivos & {u.pk for u in usuarios}), 'por_rol': sorted(por_rol.values(), key=lambda f: f['rol']),
        'recientes': recientes, 'alertas': alertas, 'correo_activo': correo.activo(), 'correo_remitente': settings.EMAIL_HOST_USER,
        'soporte_correo': settings.SWGI_SOPORTE_CORREO, 'soporte_telefono': settings.SWGI_SOPORTE_TELEFONO})


# --- Gestión de usuarios (rol Administrador del sistema) --------------------------------------------

@permiso_requerido('usuarios.gestionar')
def usuarios_lista(request):
    usuarios = list(Usuario.objects.filter(rol__nombre_roles__in=ROLES).select_related('rol', 'persona').order_by('nombre_usuario'))
    inactivos = cuentas_desactivadas()
    for u in usuarios:
        u.cuenta_activa = u.pk not in inactivos
    estado = request.GET.get('estado', '')
    rol = request.GET.get('rol', '')
    texto = (request.GET.get('q') or '').strip().lower()
    visibles = [u for u in usuarios
                if (estado != 'activos' or u.cuenta_activa) and (estado != 'inactivos' or not u.cuenta_activa)
                and (not rol or u.rol.nombre_roles == rol)
                and (not texto or texto in u.nombre_usuario.lower() or texto in (u.email_usuario or '').lower())]
    return render(request, 'nucleo/usuarios_lista.html', {
        'usuarios': visibles, 'total': len(usuarios), 'n_inactivos': sum(1 for u in usuarios if not u.cuenta_activa),
        'roles': Rol.objects.filter(nombre_roles__in=ROLES).order_by('id'), 'f_estado': estado, 'f_rol': rol, 'f_q': request.GET.get('q', '')})


@permiso_requerido('usuarios.gestionar')
@require_POST
def usuario_estado(request, pk):
    """Activa o desactiva una cuenta. Una cuenta desactivada no inicia sesión y su sesión abierta se cierra sola."""
    usuario = get_object_or_404(Usuario.objects.select_related('rol', 'persona'), pk=pk)
    activar = request.POST.get('accion') == 'activar'
    motivo = (request.POST.get('motivo') or '').strip()[:200]
    with transaction.atomic():
        # Se serializa con el bloqueo del rol administrador para que dos administradores no se desactiven a la vez.
        Rol.objects.select_for_update().get(nombre_roles=ADMIN)
        inactivos = cuentas_desactivadas()
        if not activar:
            if usuario.pk == request.user.pk:
                messages.error(request, 'No puedes desactivar tu propia cuenta.')
                return redirect('usuarios_lista')
            if usuario.rol.nombre_roles == ADMIN:
                otros = Usuario.objects.filter(rol=usuario.rol).exclude(pk=usuario.pk).exclude(pk__in=inactivos)
                if not otros.exists():
                    messages.error(request, 'Debe quedar al menos un administrador del sistema activo.')
                    return redirect('usuarios_lista')
        if (usuario.pk in inactivos) == (not activar):
            messages.info(request, f'La cuenta de {usuario.nombre_usuario} ya estaba {"activa" if activar else "desactivada"}.')
            return redirect('usuarios_lista')
        registrar_estado_cuenta(request.user, usuario.pk, activar, motivo)
        auditar(request.user, f'Cuenta {"activada" if activar else "desactivada"}: {usuario.email_usuario}', 'MODIFICAR')
    usuario._swgi_activa = activar
    avisado = correo.aviso_cuenta(usuario, activar, request.user, motivo) if correo.activo() else False
    messages.success(request, f'Cuenta de {usuario.nombre_usuario} {"activada" if activar else "desactivada"}.'
                     + (' Se le avisó por correo.' if avisado else ''))
    return redirect('usuarios_lista')


@permiso_requerido('usuarios.gestionar')
@require_http_methods(['GET', 'POST'])
def usuario_form(request, pk=None):
    usuario = get_object_or_404(Usuario.objects.select_related('persona'), pk=pk) if pk else None
    inicial = {'nombre': usuario.persona.nombre_persona, 'apellido': usuario.persona.apellido or '', 'usuario': usuario.nombre_usuario,
               'email': usuario.email_usuario, 'rol': usuario.rol_id} if usuario else None
    es_propio = bool(usuario and usuario.pk == request.user.pk)
    form = FormularioUsuario(request.POST or None, usuario=usuario, bloquear_rol=es_propio, initial=inicial)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            autenticacion.bloquear_nombres_de_usuario()
            if autenticacion.nombre_usuario_ocupado(d['usuario'], usuario.pk if usuario else None):
                form.add_error('usuario', USUARIO_OCUPADO)
                return render(request, 'nucleo/formulario.html', {
                    'form': form, 'titulo': 'Editar usuario' if usuario else 'Nuevo usuario', 'volver': 'usuarios_lista',
                    'volver_arriba': 'Regresar a usuarios'})
            if usuario is None:
                usuario = Usuario.objects.create_user(d['email'], d['password'], nombre_usuario=d['usuario'], nombre=d['nombre'],
                                                      apellido=d['apellido'], rol=d['rol'])
                auditar(request.user, f'Usuario creado: {usuario.email_usuario} ({d["rol"]})', 'CREAR')
            else:
                admin = Rol.objects.select_for_update().get(nombre_roles=ADMIN)
                usuario = Usuario.objects.select_for_update().get(pk=usuario.pk)
                rol_nuevo = usuario.rol if es_propio else d['rol']
                if usuario.rol_id == admin.pk and rol_nuevo.pk != admin.pk and not Usuario.objects.filter(rol=admin).exclude(pk=usuario.pk).exists():
                    form.add_error('rol', 'Debe quedar al menos un administrador del sistema.')
                    return render(request, 'nucleo/formulario.html', {
                        'form': form, 'titulo': 'Editar usuario', 'volver': 'usuarios_lista', 'volver_arriba': 'Regresar a usuarios'})
                usuario.nombre_usuario, usuario.rol = d['usuario'], rol_nuevo
                usuario.persona.nombre_persona, usuario.persona.apellido, usuario.persona.email = d['nombre'], d['apellido'], d['email']
                usuario.persona.save()
                if d['password']:
                    usuario.set_password(d['password'])
                usuario.save()
                auditar(request.user, f'Usuario modificado: {usuario.email_usuario} ({d["rol"]})', 'MODIFICAR')
        messages.success(request, 'Usuario guardado.')
        return redirect('usuarios_lista')
    return render(request, 'nucleo/formulario.html', {
        'form': form, 'titulo': 'Editar usuario' if usuario else 'Nuevo usuario', 'volver': 'usuarios_lista',
        'volver_arriba': 'Regresar a usuarios'})


# --- Descarga de documentos (RF-11, RNF-01) ----------------------------------------------------------

@permiso_requerido('documentos.descargar')
def documento_descargar(request, pk):
    documento = get_object_or_404(Documento, pk=pk)
    if not propiedades_visibles(request.user).filter(pk=documento.propiedad_id).exists():
        raise Http404
    try:
        ruta = srv_documentos.ruta_absoluta(documento)
    except PermissionError:
        raise Http404
    if not ruta.is_file():
        raise Http404('El archivo no está disponible en el almacenamiento.')
    auditar(request.user, f'Descarga del documento {documento.pk} de la propiedad {documento.propiedad_id}', 'DESCARGAR')
    return FileResponse(open(ruta, 'rb'), as_attachment=True, filename=srv_documentos.nombre_descarga(documento))


def error_403(request, exception=None):
    return render(request, 'nucleo/error.html', {'codigo': 403, 'mensaje': 'No tiene permiso para realizar esta acción.'}, status=403)


def error_404(request, exception=None):
    return render(request, 'nucleo/error.html', {'codigo': 404, 'mensaje': 'No se encontró lo que busca.'}, status=404)


@login_required
@require_http_methods(['GET', 'POST'])
def perfil(request):
    usuario = request.user
    persona = usuario.persona
    form = FormularioPerfil(request.POST or None, usuario=usuario, initial={
        'nombre': persona.nombre_persona, 'apellido': persona.apellido or '', 'usuario': usuario.nombre_usuario,
        'email': persona.email,
    })
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        try:
            with transaction.atomic():
                autenticacion.bloquear_nombres_de_usuario()
                if autenticacion.nombre_usuario_ocupado(d['usuario'], usuario.pk):
                    raise autenticacion.NombreOcupado
                persona.nombre_persona, persona.apellido, persona.email = d['nombre'], d['apellido'], d['email']
                persona.save(update_fields=['nombre_persona', 'apellido', 'email'])
                usuario.nombre_usuario = d['usuario']
                if d.get('nueva'):
                    usuario.set_password(d['nueva'])
                usuario.save(update_fields=['nombre_usuario', 'password'] if d.get('nueva') else ['nombre_usuario'])
                auditar(usuario, 'Actualizó su perfil', 'EDITAR')
        except autenticacion.NombreOcupado:
            form.add_error('usuario', USUARIO_OCUPADO)
        except IntegrityError:
            form.add_error('email', 'El correo ya está en uso.')
        else:
            if d.get('nueva'):
                update_session_auth_hash(request, usuario)
            messages.success(request, 'Perfil actualizado.')
            return redirect('perfil')
    return render(request, 'nucleo/formulario.html', {'form': form, 'titulo': 'Actualizar perfil', 'volver': 'inicio'})


@login_required
@require_http_methods(['GET', 'POST'])
def gestion_contable(request):
    rol = nombre_rol(request.user)
    if rol not in (PROPIETARIO, CONTADOR):
        raise PermissionDenied
    form = FormularioVinculo(request.POST or None) if rol == PROPIETARIO else None
    if form is not None and request.method == 'POST' and form.is_valid():
        contador = Usuario.objects.filter(
            persona__email__iexact=form.cleaned_data['email'], rol__nombre_roles=CONTADOR,
        ).first()
        if contador is None:
            form.add_error('email', 'Ese correo debe estar registrado como contador o asistente.')
        else:
            if registrar_autorizacion(request.user, contador.pk, True):
                avisado = correo.aviso_contador_autorizado(request.user, contador)
                messages.success(request, f'Acceso autorizado a {contador.nombre_usuario}.'
                                 + (' Le llegó un aviso a su correo.' if avisado else
                                    ' No se pudo enviar el aviso por correo; el acceso quedó activo.'))
            else:
                messages.info(request, f'{contador.nombre_usuario} ya tenía acceso.')
            return redirect('gestion_contable')
    opciones = propietarios_autorizados(request.user) if rol == CONTADOR else None
    vinculos = None
    if form is not None:
        contadores = Usuario.objects.filter(pk__in=contadores_de_propietario(request.user.pk)).select_related('persona').order_by('pk')
        vinculos = [SimpleNamespace(pk=contador.pk, contador=contador) for contador in contadores]
    return render(request, 'nucleo/gestion_contable.html', {'form': form, 'opciones': opciones, 'vinculos': vinculos})


@login_required
@require_POST
def seleccionar_propietario(request, pk):
    if nombre_rol(request.user) != CONTADOR:
        raise PermissionDenied
    propietario = get_object_or_404(propietarios_autorizados(request.user), pk=pk)
    request.session['propietario_contable_id'] = propietario.pk
    # Un justificante que quedó en revisión pertenece al espacio anterior.
    pendiente = request.session.pop('doc_pendiente', None)
    if pendiente:
        srv_documentos.descartar_temporal(pendiente['token'])
    return redirect('inicio')


@login_required
@require_POST
def revocar_contador(request, pk):
    if nombre_rol(request.user) != PROPIETARIO:
        raise PermissionDenied
    if not registrar_autorizacion(request.user, pk, False):
        raise Http404
    contador = Usuario.objects.select_related('persona').filter(pk=pk).first()
    if contador and correo.activo():
        correo.aviso_contador_revocado(request.user, contador)
    messages.success(request, 'Acceso revocado.')
    return redirect('gestion_contable')
