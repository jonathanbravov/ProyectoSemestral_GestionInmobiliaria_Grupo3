"""Personas externas (inquilinos y administradores externos) en una sola pantalla.

Una persona se registra una vez y se le asigna uno o los dos tipos; el tipo se puede ampliar después sin duplicar datos.
"""
from urllib.parse import urlencode

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.core.exceptions import PermissionDenied
from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.nucleo.auditoria import auditar
from apps.nucleo.registros import registrar_titular_externo, titular_externo
from apps.nucleo.models import (AdministradorExterno, ContratoAdministracion, ContratoArrendamiento, Inquilino, Persona,
                                TelefonoUsuarioExterno, Usuario, UsuarioExterno)
from apps.nucleo.permisos import externos_visibles, permiso_requerido, propiedades_visibles, propietario_activo
from apps.nucleo.servicios import saldos

from .forms import FormularioPersona

FILTROS = (('', 'Todos'), ('inquilino', 'Inquilinos'), ('administrador', 'Administradores externos'))


@permiso_requerido('personas.ver')
def lista(request):
    tipo = request.GET.get('tipo', '')
    q = (request.GET.get('q') or '').strip()
    externos = (externos_visibles(request.user).exclude(persona_id__in=Usuario.objects.values('persona_id'))
                .select_related('persona').order_by('persona__nombre_persona', 'persona__apellido'))
    if q:
        externos = externos.filter(Q(persona__nombre_persona__icontains=q) | Q(persona__apellido__icontains=q) |
                                   Q(persona__ci_ruc__icontains=q) | Q(persona__email__icontains=q))
    inquilinos = dict(Inquilino.objects.values_list('usuario_externo_id', 'pk'))
    admins = dict(AdministradorExterno.objects.values_list('usuario_externo_id', 'pk'))
    if tipo == 'inquilino':
        externos = externos.filter(pk__in=inquilinos)
    elif tipo == 'administrador':
        externos = externos.filter(pk__in=admins)
    else:
        tipo = ''
    filas = list(externos)
    telefonos = {}
    for t in TelefonoUsuarioExterno.objects.filter(persona__in=[f.persona_id for f in filas]):
        telefonos.setdefault(t.persona_id, []).append(t.telefono)
    # Propiedades vinculadas por contratos vigentes (solo las que el usuario puede ver).
    visibles = set(propiedades_visibles(request.user).values_list('pk', flat=True))
    por_inquilino, por_admin = {}, {}
    for ca in (ContratoArrendamiento.objects.select_related('contrato__estado', 'contrato__documento__propiedad')
               .filter(contrato__estado__nombre_estado='Vigente')):
        p = ca.contrato.documento.propiedad
        if p.pk in visibles:
            por_inquilino.setdefault(ca.inquilino_id, []).append(p)
    for cad in (ContratoAdministracion.objects.select_related('contrato__estado', 'contrato__documento__propiedad')
                .filter(contrato__estado__nombre_estado='Vigente')):
        p = cad.contrato.documento.propiedad
        if p.pk in visibles:
            por_admin.setdefault(cad.administrador_externo_id, []).append(p)
    for f in filas:
        f.es_inquilino, f.es_administrador = f.pk in inquilinos, f.pk in admins
        f.telefonos = ', '.join(telefonos.get(f.persona_id, []))
        f.como_inquilino = por_inquilino.get(inquilinos.get(f.pk), [])
        f.como_administrador = por_admin.get(admins.get(f.pk), [])
        # Saldos derivados de los pagos (sin columnas nuevas): a favor del inquilino / del administrador.
        f.saldo_inquilino = saldos.saldo_inquilino(inquilinos[f.pk], visibles) if f.es_inquilino else None
        f.saldo_administrador = saldos.saldo_administrador(admins[f.pk], visibles) if f.es_administrador else None
    return render(request, 'personas/lista.html', {'filas': filas, 'tipo': tipo, 'q': q, 'filtros': FILTROS})


def _sincronizar_tipo(externo, modelo, marcado, nombre):
    """Crea o quita el tipo. Quitarlo falla (con mensaje claro) si la persona ya tiene contratos con ese tipo."""
    existente = modelo.objects.filter(usuario_externo=externo).first()
    if marcado and existente is None:
        modelo.objects.create(usuario_externo=externo)
    elif not marcado and existente is not None:
        try:
            with transaction.atomic():
                existente.delete()
        except ProtectedError:
            raise ValueError(f'No se puede quitar el tipo «{nombre}»: la persona ya tiene contratos o registros como {nombre.lower()}.')


@permiso_requerido('personas.editar')
@require_http_methods(['GET', 'POST'])
def formulario(request, pk=None):
    propietario = propietario_activo(request.user)
    if not propietario:
        raise PermissionDenied
    externo = get_object_or_404(externos_visibles(request.user).select_related('persona'), pk=pk) if pk else None
    if externo and (titular_externo(externo.pk) not in (None, propietario)
                    or Usuario.objects.filter(persona_id=externo.persona_id).exists()):
        raise PermissionDenied
    inicial = {'es_inquilino': True}
    volver_url = reverse('personas:lista')
    tipo = request.GET.get('contrato')
    propiedad_id = request.GET.get('propiedad', '')
    tipo = tipo if not externo and tipo in ('arrendamiento', 'administracion') else None
    if tipo:
        if propiedad_id:
            if not propiedad_id.isascii() or not propiedad_id.isdigit() or len(propiedad_id) > 10:
                raise PermissionDenied
            get_object_or_404(propiedades_visibles(request.user), pk=propiedad_id)
        volver_url = reverse('contratos:crear', args=[tipo])
        if propiedad_id:
            volver_url += '?' + urlencode({'propiedad': propiedad_id})
    if externo:
        per = externo.persona
        inicial = {'ci_ruc': per.ci_ruc, 'nombre': per.nombre_persona, 'apellido': per.apellido, 'email': per.email,
                   'telefonos': '\n'.join(TelefonoUsuarioExterno.objects.filter(persona=per).values_list('telefono', flat=True)),
                   'es_inquilino': Inquilino.objects.filter(usuario_externo=externo).exists(),
                   'es_administrador': AdministradorExterno.objects.filter(usuario_externo=externo).exists()}
    ambos_previos = bool(externo and inicial.get('es_inquilino') and inicial.get('es_administrador'))
    form = FormularioPersona(request.POST or None, externo=externo, tipo=tipo, initial=inicial, ambos_previos=ambos_previos)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        email = (d['email'] or '').strip().lower() or None
        persona = externo.persona if externo else Persona.objects.filter(ci_ruc=d['ci_ruc']).first() or Persona(ci_ruc=d['ci_ruc'])
        if persona.pk and Persona.objects.filter(ci_ruc=d['ci_ruc']).exclude(pk=persona.pk).exists():
            form.add_error('ci_ruc', 'Esa cédula/RUC ya está registrada para otra persona.')
        elif email and Persona.objects.filter(email__iexact=email).exclude(pk=persona.pk).exists():
            form.add_error('email', 'Ese correo ya está registrado para otra persona.')
        elif externo is None and persona.pk and UsuarioExterno.objects.filter(persona=persona).exists():
            form.add_error('ci_ruc', 'Esa persona ya está registrada: búsquela en la lista y edítela para agregarle otro tipo.')
        else:
            try:
                with transaction.atomic():
                    persona.ci_ruc, persona.nombre_persona, persona.apellido, persona.email = d['ci_ruc'], d['nombre'], d['apellido'] or None, email
                    persona.save()
                    if externo is None:
                        externo = UsuarioExterno.objects.create(persona=persona)
                        registrar_titular_externo(request.user, externo.pk, propietario)
                    _sincronizar_tipo(externo, Inquilino, d['es_inquilino'], 'Inquilino')
                    _sincronizar_tipo(externo, AdministradorExterno, d['es_administrador'], 'Administrador externo')
                    TelefonoUsuarioExterno.objects.filter(persona=persona).delete()
                    for t in d['telefonos']:
                        TelefonoUsuarioExterno.objects.create(persona=persona, telefono=t)
                    tipos = ' y '.join(n for n, m in (('inquilino', d['es_inquilino']), ('administrador externo', d['es_administrador'])) if m)
                    auditar(request.user, f'Persona guardada: {externo} ({tipos})', 'GUARDAR')
            except ValueError as e:
                form.add_error(None, str(e))
            except IntegrityError:
                form.add_error(None, 'No se pudo guardar: la cédula/RUC o el correo ya están en uso.')
            else:
                messages.success(request, 'Datos guardados.')
                if tipo:
                    modelo = Inquilino if tipo == 'arrendamiento' else AdministradorExterno
                    pk_contraparte = modelo.objects.get(usuario_externo=externo).pk
                    separador = '&' if '?' in volver_url else '?'
                    volver_url += separador + urlencode({'contraparte': pk_contraparte})
                return redirect(volver_url)
    return render(request, 'personas/formulario.html', {'form': form, 'externo': externo, 'volver_url': volver_url,
                  'tipo_fijo': tipo, 'titulo': ('Editar inquilino / administrador' if externo else
                      {'administracion': 'Nuevo administrador externo', 'arrendamiento': 'Nuevo inquilino'}.get(tipo, 'Nuevo inquilino / administrador'))})
