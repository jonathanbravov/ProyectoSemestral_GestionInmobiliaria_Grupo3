"""Catálogos del administrador del sistema y solicitudes de soporte.

Flujo: un propietario o contador pide una opción nueva desde Soporte (módulo, catálogo y opción). El correo que
recibe el administrador del sistema dice dónde la verá el usuario, dónde agregarla y trae un enlace que abre
Catálogos con el formulario ya completado. Lo que el administrador agrega en Catálogos está en tablas compartidas
(o, para los porcentajes de comisión, en eventos de auditoría globales), así que aparece para todos los usuarios.
"""
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlencode

from django import forms
from django.conf import settings
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count, ProtectedError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from .auditoria import auditar
from .models import (Usuario, Categoria, ContratoAdministracion, Estado, HistorialInventario, InformeMensual, ItemInventario,
                     MovimientoFinanciero, Plataforma, Propiedad, TipoInmueble)
from .permisos import nombre_rol, permiso_requerido
from . import registros
from .registros import porcentajes_habilitados, registrar_porcentaje
from .servicios import correo

MODULOS = {
    'propiedades': 'Propiedades',
    'inventario': 'Inventario',
    'movimientos': 'Movimientos',
    'contratos': 'Contratos',
    'liquidaciones': 'Liquidaciones e informes',
}

# Catálogos que el administrador del sistema puede ampliar.
#   clave: (etiqueta, módulo, dónde lo ve el usuario, modelo, campo, filtros, opciones del sistema)
# Las «opciones del sistema» son las que el código busca por su nombre y no recrea (estados): no se renombran ni se eliminan.
# Todo lo demás (tipos de inmueble, plataformas, categorías, incluidas las automáticas del sistema, que se recrean solas al usarlas)
# se puede renombrar o eliminar mientras no esté en uso.
CATALOGOS = {
    'tipo_inmueble': ('Tipo de inmueble', 'propiedades',
                      'Propiedades → Registrar o editar propiedad → «Tipo de inmueble» (y filtro del listado)',
                      TipoInmueble, 'nombre_tipo', {}, set()),
    'estado_propiedad': ('Estado de propiedad', 'propiedades', 'Propiedades → Editar propiedad → «Estado»',
                         Estado, 'nombre_estado', {'entidad_estados': 'PROPIEDAD'}, {'Activa'}),
    'categoria_inventario': ('Categoría de inventario', 'inventario', 'Inventario → Nuevo ítem o Reponer → «Categoría»',
                             Categoria, 'nombre_categoria', {'entidad_categoria': 'INVENTARIO'}, set()),
    'estado_item': ('Estado de ítem de inventario', 'inventario',
                    'Inventario → Nuevo ítem y Cambiar estado → «Estado»', Estado, 'nombre_estado',
                    {'entidad_estados': 'ITEM'}, {'Nuevo', 'Dado de baja'}),
    'categoria_ingreso': ('Categoría de ingreso', 'movimientos', 'Movimientos → Registrar movimiento (Ingreso) → «Categoría»',
                          Categoria, 'nombre_categoria', {'entidad_categoria': 'INGRESO'}, set()),
    'categoria_egreso': ('Categoría de egreso (gasto)', 'movimientos', 'Movimientos → Registrar movimiento (Gasto) → «Categoría»',
                         Categoria, 'nombre_categoria', {'entidad_categoria': 'EGRESO'}, set()),
    'porcentaje_comision': ('Porcentaje de comisión', 'contratos',
                            'Contratos → Nuevo contrato de administración o Renovar → «Porcentaje de comisión»',
                            None, None, {}, set()),
    'plataforma': ('Plataforma de reservas', 'liquidaciones', 'Informes mensuales y liquidaciones → «Plataforma»',
                   Plataforma, 'nombre_plataforma', {}, set()),
}
PORCENTAJE = 'porcentaje_comision'
DESCRIPCION = {TipoInmueble: 'descripcion_inmueble', Estado: 'descripcion_estado', Categoria: 'descripcion_categoria'}
UBICACION_ADMIN = 'Menú lateral → Catálogos'


def _sistema(clave):
    """Opciones que el código busca por su nombre y no se recrean solas (estados): no se renombran ni se eliminan.
    Las categorías automáticas (canon, devolución, comisión…) se recrean al usarlas, así que se editan o eliminan como las demás
    mientras no tengan uso."""
    return CATALOGOS[clave][6]


def texto_porcentaje(valor):
    """Decimal('22.50') -> '22.5'"""
    texto = format(Decimal(valor).normalize(), 'f')
    return texto


def porcentajes_disponibles():
    """20, 25 y 30 % (RN-01) más los porcentajes habilitados por el administrador del sistema."""
    return porcentajes_habilitados()


def leer_porcentaje(texto):
    """'22,5' -> Decimal('22.5'). Lanza ValidationError si no es un porcentaje válido (mayor que 0 y menor que 100)."""
    try:
        valor = Decimal(str(texto).strip().replace('%', '').replace(',', '.'))
    except (InvalidOperation, ValueError):
        raise forms.ValidationError('Escribe un número, por ejemplo 15 o 22,5.')
    if not valor.is_finite() or valor <= 0 or valor >= 100:
        raise forms.ValidationError('El porcentaje debe ser mayor que 0 y menor que 100.')
    if valor != valor.quantize(Decimal('0.01')):
        raise forms.ValidationError('Usa como máximo dos decimales.')
    return valor.quantize(Decimal('0.01'))


def existe_opcion(clave, nombre):
    if clave == PORCENTAJE:
        try:
            return leer_porcentaje(nombre) in porcentajes_disponibles()
        except forms.ValidationError:
            return False
    _, _, _, modelo, campo, filtros, _ = CATALOGOS[clave]
    return modelo.objects.filter(**filtros, **{f'{campo}__iexact': ' '.join(nombre.split())}).exists()


def _usos(clave):
    """Cantidad de registros que usan cada opción {pk o porcentaje: n}."""
    if clave == 'tipo_inmueble':
        return dict(Propiedad.objects.values_list('tipo_inmueble').annotate(n=Count('pk')))
    if clave == 'estado_propiedad':
        return dict(Propiedad.objects.values_list('estado').annotate(n=Count('pk')))
    if clave == 'estado_item':
        usos = dict(ItemInventario.objects.values_list('estado').annotate(n=Count('pk')))
        for pk, n in HistorialInventario.objects.values_list('estado').annotate(n=Count('pk')):
            usos[pk] = usos.get(pk, 0) + n
        return usos
    if clave.startswith('categoria_'):
        usos = dict(MovimientoFinanciero.objects.values_list('categoria').annotate(n=Count('pk')))
        for pk, n in ItemInventario.objects.values_list('categoria').annotate(n=Count('pk')):
            usos[pk] = usos.get(pk, 0) + n
        return usos
    if clave == 'plataforma':
        return dict(InformeMensual.objects.values_list('plataforma').annotate(n=Count('pk')))
    if clave == PORCENTAJE:
        return {Decimal(p).quantize(Decimal('0.01')): n for p, n in
                ContratoAdministracion.objects.values_list('porcentaje_comision').annotate(n=Count('pk'))}
    return {}


def _grupos():
    grupos = []
    for clave, (etiqueta, modulo, uso, modelo, campo, filtros, _) in CATALOGOS.items():
        usos, sistema = _usos(clave), _sistema(clave)
        filas = []
        if clave == PORCENTAJE:
            for valor in porcentajes_disponibles():
                texto = texto_porcentaje(valor)
                n = usos.get(valor, 0)
                es_sistema = False
                filas.append({'id': texto, 'nombre': f'{texto} %', 'usos': n, 'sistema': es_sistema,
                              'eliminable': not es_sistema and n == 0, 'editable': n == 0, 'descripcion': ''})
        else:
            for opcion in modelo.objects.filter(**filtros).order_by(campo):
                nombre = getattr(opcion, campo)
                n = usos.get(opcion.pk, 0)
                es_sistema = nombre in sistema
                campo_desc = DESCRIPCION.get(modelo)
                filas.append({'id': opcion.pk, 'nombre': nombre, 'usos': n, 'sistema': es_sistema,
                              'eliminable': not es_sistema and n == 0,
                              'editable': not es_sistema and n == 0,
                              'descripcion': getattr(opcion, campo_desc) or '' if campo_desc else ''})
        grupos.append({'clave': clave, 'etiqueta': etiqueta, 'modulo': MODULOS[modulo], 'clave_modulo': modulo, 'uso': uso, 'filas': filas})
    return grupos


class FormularioCatalogo(forms.Form):
    catalogo = forms.ChoiceField(label='Catálogo', choices=[('', '---------')] + [(k, f'{MODULOS[v[1]]} · {v[0]}') for k, v in CATALOGOS.items()])
    nombre = forms.CharField(label='Nueva opción', max_length=50,
                             help_text='Para el porcentaje de comisión escribe solo el número, por ejemplo 15 o 22,5.')

    def __init__(self, *args, modulo=None, **kwargs):
        super().__init__(*args, **kwargs)
        if modulo:
            # Solo los catálogos del módulo que se está viendo: en «Propiedades» se ofrecen los de propiedades, en «Inventario» los de inventario.
            propios = [(k, v[0]) for k, v in CATALOGOS.items() if v[1] == modulo]
            self.fields['catalogo'].choices = ([('', 'Elige la lista…')] if len(propios) != 1 else []) + propios
            if len(propios) == 1 and not self.is_bound:
                self.initial.setdefault('catalogo', propios[0][0])

    def clean(self):
        d = super().clean()
        clave, nombre = d.get('catalogo'), ' '.join((d.get('nombre') or '').split())
        if not clave or not nombre:
            return d
        if clave == PORCENTAJE:
            try:
                d['porcentaje'] = leer_porcentaje(nombre)
            except forms.ValidationError as error:
                self.add_error('nombre', error)
                return d
        d['nombre'] = nombre
        if existe_opcion(clave, nombre):
            self.add_error('nombre', 'Esta opción ya existe en el catálogo.')
        return d


@permiso_requerido('catalogos.gestionar')
@require_http_methods(['GET', 'POST'])
def catalogos(request):
    # El módulo (pestaña) manda: lo pide el enlace, o se deduce del catálogo pedido (por ejemplo, el enlace del correo de soporte).
    pedido = (request.POST if request.method == 'POST' else request.GET).get('catalogo')
    modulo = request.GET.get('modulo')
    if modulo not in MODULOS:
        modulo = CATALOGOS[pedido][1] if pedido in CATALOGOS else 'propiedades'
    if request.method == 'POST':
        form = FormularioCatalogo(request.POST, modulo=modulo)
    else:
        # El enlace del correo de soporte trae el catálogo y la opción solicitada.
        inicial = {k: request.GET[k][:50] for k in ('catalogo', 'nombre') if request.GET.get(k)}
        if inicial.get('catalogo') not in CATALOGOS or CATALOGOS[inicial['catalogo']][1] != modulo:
            inicial.pop('catalogo', None)
        form = FormularioCatalogo(initial=inicial, modulo=modulo)
    if form.is_valid():
        d = form.cleaned_data
        clave = d['catalogo']
        etiqueta, _, _, modelo, campo, filtros, _ = CATALOGOS[clave]
        pendientes_antes = {f['id'] for f in solicitudes_con_estado() if f['estado'] == 'pendientes' and f['catalogo'] == clave}
        try:
            with transaction.atomic():
                if clave == PORCENTAJE:
                    registrar_porcentaje(request.user, d['porcentaje'], True)
                    nombre = f'{texto_porcentaje(d["porcentaje"])} %'
                else:
                    modelo.objects.create(**filtros, **{campo: d['nombre']})
                    nombre = d['nombre']
                auditar(request.user, f'Catálogo {etiqueta}: se agregó {nombre}', 'CREAR')
        except IntegrityError:
            form.add_error('nombre', 'Esta opción ya existe en el catálogo.')
        else:
            messages.success(request, f'Opción «{nombre}» agregada a {etiqueta}. Ya está disponible para todos los usuarios.')
            if pendientes_antes:
                aplicadas = [f for f in solicitudes_con_estado() if f['id'] in pendientes_antes and f['estado'] == 'atendidas']
                _avisar_respuesta(request, aplicadas, aplicada=True)
            return redirect(reverse('catalogos') + '?' + urlencode({'modulo': CATALOGOS[clave][1]}) + f'#catalogo-{clave}')
    solicitud = request.method == 'GET' and bool(request.GET.get('nombre'))
    grupos = [g for g in _grupos() if g['clave_modulo'] == modulo]
    pestañas = [{'clave': k, 'nombre': v, 'n': sum(1 for c in CATALOGOS.values() if c[1] == k)} for k, v in MODULOS.items()]
    return render(request, 'nucleo/catalogos.html', {'form': form, 'grupos': grupos, 'desde_solicitud': solicitud,
                                                     'modulo': modulo, 'pestanas': pestañas})


class FormularioEdicionCatalogo(forms.Form):
    nombre = forms.CharField(label='Nombre', max_length=50)
    descripcion = forms.CharField(label='Descripción (opcional)', max_length=200, required=False, widget=forms.Textarea(attrs={'rows': 2}))

    def __init__(self, *args, clave, opcion, sistema, con_descripcion, **kwargs):
        super().__init__(*args, **kwargs)
        self.clave, self.opcion = clave, opcion
        if sistema:
            self.fields['nombre'].disabled = True
            self.fields['nombre'].help_text = 'Opción del sistema: SWGI la usa por su nombre, solo se edita la descripción.'
        if not con_descripcion:
            del self.fields['descripcion']

    def clean_nombre(self):
        nombre = ' '.join(self.cleaned_data['nombre'].split())
        _, _, _, modelo, campo, filtros, _ = CATALOGOS[self.clave]
        if modelo.objects.filter(**filtros, **{f'{campo}__iexact': nombre}).exclude(pk=self.opcion.pk).exists():
            raise forms.ValidationError('Ya existe otra opción con ese nombre en este catálogo.')
        return nombre


@permiso_requerido('catalogos.gestionar')
@require_http_methods(['GET', 'POST'])
def catalogo_editar(request, clave, pk):
    """Renombra una opción (o edita su descripción). Lo cambiado se ve de inmediato para todos los usuarios."""
    if clave not in CATALOGOS:
        messages.error(request, 'Esa opción no se puede editar.')
        return redirect('catalogos')
    etiqueta, modulo, _, modelo, campo, filtros, _ = CATALOGOS[clave]
    if clave == PORCENTAJE:
        return _editar_porcentaje(request, pk)
    opcion = modelo.objects.filter(pk=int(pk), **filtros).first() if str(pk).isascii() and str(pk).isdigit() and len(str(pk)) <= 9 else None
    if opcion is None:
        messages.error(request, 'La opción ya no existe.')
        return redirect(reverse('catalogos') + '?' + urlencode({'modulo': modulo}))
    campo_desc = DESCRIPCION.get(modelo)
    sistema = getattr(opcion, campo) in _sistema(clave)
    if sistema or _usos(clave).get(opcion.pk):
        messages.error(request, 'La opción está en uso y no se puede editar.')
        return redirect(reverse('catalogos') + '?' + urlencode({'modulo': modulo}))
    inicial = {'nombre': getattr(opcion, campo), 'descripcion': getattr(opcion, campo_desc) if campo_desc else ''}
    form_edicion = FormularioEdicionCatalogo(request.POST or None, initial=inicial, clave=clave, opcion=opcion,
                                             sistema=sistema, con_descripcion=bool(campo_desc))
    if request.method == 'POST' and form_edicion.is_valid():
        d = form_edicion.cleaned_data
        anterior = getattr(opcion, campo)
        cambios = []
        if not sistema and d['nombre'] != anterior:
            setattr(opcion, campo, d['nombre'])
            cambios.append(campo)
        if campo_desc and (d.get('descripcion') or None) != getattr(opcion, campo_desc):
            setattr(opcion, campo_desc, d.get('descripcion') or None)
            cambios.append(campo_desc)
        if cambios:
            try:
                with transaction.atomic():
                    modelo.objects.select_for_update().get(pk=opcion.pk)
                    if _usos(clave).get(opcion.pk):
                        messages.error(request, 'La opción está en uso y no se puede editar.')
                        return redirect('catalogos')
                    opcion.save(update_fields=cambios)
                    auditar(request.user, f'Catálogo {etiqueta}: «{anterior}» editado (nombre «{getattr(opcion, campo)}»)', 'MODIFICAR')
            except IntegrityError:
                form_edicion.add_error('nombre', 'Ya existe otra opción con ese nombre en este catálogo.')
            else:
                messages.success(request, f'Opción «{getattr(opcion, campo)}» actualizada. El cambio ya se ve para todos los usuarios.')
                return redirect(reverse('catalogos') + '?' + urlencode({'modulo': modulo}) + f'#catalogo-{clave}')
        else:
            messages.info(request, 'No había cambios que guardar.')
            return redirect(reverse('catalogos') + '?' + urlencode({'modulo': modulo}) + f'#catalogo-{clave}')
    grupos = [g for g in _grupos() if g['clave_modulo'] == modulo]
    pestañas = [{'clave': k, 'nombre': v, 'n': sum(1 for c in CATALOGOS.values() if c[1] == k)} for k, v in MODULOS.items()]
    return render(request, 'nucleo/catalogos.html', {
        'form': FormularioCatalogo(initial={'catalogo': clave}, modulo=modulo), 'form_edicion': form_edicion, 'grupos': grupos,
        'modulo': modulo, 'pestanas': pestañas, 'editando': (clave, opcion.pk), 'editando_nombre': getattr(opcion, campo),
        'editando_etiqueta': etiqueta})


class FormularioEdicionPorcentaje(forms.Form):
    nombre = forms.CharField(label='Nuevo porcentaje', max_length=12)

    def clean_nombre(self):
        return leer_porcentaje(self.cleaned_data['nombre'])


def _editar_porcentaje(request, valor):
    volver = reverse('catalogos') + '?modulo=contratos'
    try:
        actual = leer_porcentaje(valor)
    except forms.ValidationError:
        return redirect(volver)
    if actual not in porcentajes_disponibles() or _usos(PORCENTAJE).get(actual):
        messages.error(request, 'La opción no existe o ya está en uso.')
        return redirect(volver)
    form = FormularioEdicionPorcentaje(request.POST or None, initial={'nombre': texto_porcentaje(actual)})
    if request.method == 'POST' and form.is_valid():
        nuevo = form.cleaned_data['nombre']
        if actual == nuevo:
            return redirect(volver)
        if nuevo in porcentajes_disponibles():
            form.add_error('nombre', 'Ese porcentaje ya está disponible.')
        else:
            with transaction.atomic():
                registrar_porcentaje(request.user, actual, False)
                registrar_porcentaje(request.user, nuevo, True)
            messages.success(request, 'Porcentaje actualizado.')
            return redirect(volver)
    return render(request, 'nucleo/formulario.html', {'form': form, 'titulo': 'Editar porcentaje de comisión',
                  'volver_url': volver})


@permiso_requerido('catalogos.gestionar')
@require_POST
def catalogo_eliminar(request, clave, valor):
    """Retira una opción agregada por el administrador que nadie usa. Las opciones del sistema no se eliminan."""
    if clave not in CATALOGOS:
        messages.error(request, 'Catálogo no válido.')
        return redirect('catalogos')
    etiqueta, _, _, modelo, campo, filtros, _ = CATALOGOS[clave]
    fila = next((f for g in _grupos() if g['clave'] == clave for f in g['filas'] if str(f['id']) == valor), None)
    if fila is None:
        messages.error(request, 'La opción ya no existe.')
    elif not fila['eliminable']:
        messages.error(request, 'La opción está en uso por registros o por una operación del sistema.')
    else:
        try:
            with transaction.atomic():
                if clave == PORCENTAJE:
                    registrar_porcentaje(request.user, leer_porcentaje(valor), False)
                else:
                    modelo.objects.filter(pk=int(valor), **filtros).delete()
                auditar(request.user, f'Catálogo {etiqueta}: se eliminó {fila["nombre"]}', 'ELIMINAR')
        except (IntegrityError, ProtectedError):
            messages.error(request, 'La opción está en uso y no se puede eliminar.')
        else:
            messages.success(request, f'Opción «{fila["nombre"]}» eliminada de {etiqueta}.')
    if clave in CATALOGOS:
        return redirect(reverse('catalogos') + '?' + urlencode({'modulo': CATALOGOS[clave][1]}))
    return redirect('catalogos')


# --- Soporte: solicitud de una opción nueva ------------------------------------------------------------

class FormularioSoporte(forms.Form):
    modulo = forms.ChoiceField(label='Módulo donde la necesitas', choices=[('', '---------'), *MODULOS.items()])
    catalogo = forms.ChoiceField(label='Campo o lista que debe tener la opción')
    opcion = forms.CharField(label='Opción que necesitas', max_length=50,
                             help_text='Escribe el nombre tal como quieres verlo. Para un porcentaje de comisión, solo el número (por ejemplo, 15).')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['catalogo'].choices = [('', '---------'), *((k, v[0]) for k, v in CATALOGOS.items())]

    def clean(self):
        d = super().clean()
        modulo, clave, opcion = d.get('modulo'), d.get('catalogo'), ' '.join((d.get('opcion') or '').split())
        if modulo and clave and CATALOGOS[clave][1] != modulo:
            self.add_error('catalogo', 'Ese campo no pertenece al módulo elegido.')
            return d
        if clave and opcion:
            if clave == PORCENTAJE:
                try:
                    opcion = texto_porcentaje(leer_porcentaje(opcion))
                except forms.ValidationError as error:
                    self.add_error('opcion', error)
                    return d
            d['opcion'] = opcion
            if existe_opcion(clave, opcion):
                self.add_error('opcion', 'Esa opción ya está disponible en la lista. Revisa el formulario antes de solicitarla.')
        return d


def _datos_solicitud(request, d):
    """Datos de la solicitud, ordenados una sola vez para el correo automático y para el borrador de Gmail."""
    etiqueta, modulo, uso, *_ = CATALOGOS[d['catalogo']]
    opcion = f'{d["opcion"]} %' if d['catalogo'] == PORCENTAJE else d['opcion']
    ruta = reverse('catalogos') + '?' + urlencode({'catalogo': d['catalogo'], 'nombre': d['opcion']})
    usuario = request.user
    return {'etiqueta': etiqueta, 'modulo': MODULOS[modulo], 'uso': uso, 'opcion': opcion,
            'enlace': correo.enlace(ruta) or request.build_absolute_uri(ruta),
            'persona': str(usuario.persona), 'correo': usuario.email_usuario, 'rol': nombre_rol(usuario)}


def _asunto_solicitud(datos):
    return f'Nueva opción para «{datos["etiqueta"]}»: {datos["opcion"]}'


def _texto_solicitud(datos):
    """Texto plano escrito en primera persona (lo envía el propio usuario cuando usa «Abrir en Gmail»)."""
    return (
        'Hola, administrador de SWGI:\n\n'
        f'Necesito que agregues una opción nueva en una lista del sistema.\n\n'
        f'  Módulo:         {datos["modulo"]}\n'
        f'  Lista:          {datos["etiqueta"]}\n'
        f'  Opción nueva:   «{datos["opcion"]}»\n'
        f'  La veré en:     {datos["uso"]}\n\n'
        'Para agregarla:\n'
        f'  1. Abre este enlace e inicia sesión como administrador:\n     {datos["enlace"]}\n'
        '  2. Revisa el texto y pulsa «Agregar opción».\n'
        f'  (Ruta manual: {UBICACION_ADMIN} → pestaña {datos["modulo"]} → {datos["etiqueta"]}.)\n\n'
        'Cuando la agregues, quedará disponible para todos los usuarios.\n\n'
        'Gracias,\n'
        f'{datos["persona"]}\n'
        f'{datos["rol"]} · {datos["correo"]}\n')


DOMINIOS_DE_PRUEBA = ('.test', '.example', '.invalid', '.localhost')   # direcciones de demostración: no reciben correo real


def _destinatarios_soporte():
    """Quién recibe las solicitudes: SWGI_SOPORTE_CORREO o, si no se configuró, los administradores con cuenta activa."""
    if settings.SWGI_SOPORTE_CORREO:
        return [settings.SWGI_SOPORTE_CORREO]
    from .permisos import ADMIN
    from .registros import cuentas_desactivadas
    inactivos = cuentas_desactivadas()
    return [u.email_usuario for u in Usuario.objects.filter(rol__nombre_roles=ADMIN).select_related('persona')
            if u.pk not in inactivos and u.email_usuario]


def _enlaces_gmail(destinatarios, asunto, texto):
    """Plan B cuando el servidor no puede enviar: el propio usuario abre el borrador ya escrito en su Gmail o en su programa de correo."""
    para = ','.join(destinatarios)
    gmail = 'https://mail.google.com/mail/?' + urlencode({'view': 'cm', 'fs': 1, 'to': para, 'su': asunto, 'body': texto})
    return gmail, 'mailto:' + para + '?' + urlencode({'subject': asunto, 'body': texto}, quote_via=quote)


@permiso_requerido('soporte.usar')
@require_http_methods(['GET', 'POST'])
def soporte(request):
    form = FormularioSoporte(request.POST if request.method == 'POST' else None)
    destinatarios = _destinatarios_soporte()
    respaldo = None
    if form.is_valid():
        d = form.cleaned_data
        datos = _datos_solicitud(request, d)
        asunto, texto = _asunto_solicitud(datos), _texto_solicitud(datos)
        if not destinatarios:
            form.add_error(None, 'Todavía no hay un correo de soporte configurado. Pídele la opción al administrador del sistema.')
        elif correo.enviar(asunto, 'Solicitud de una opción nueva',
                           [f'{datos["persona"]} necesita una opción que todavía no existe en una lista del sistema.',
                            'Agrégala en Catálogos: quedará disponible para todos los usuarios.'],
                           destinatarios, responder_a=request.user.email_usuario,
                           detalle=[('Solicitante', f'{datos["persona"]} ({datos["rol"]})'), ('Correo', datos['correo']),
                                    ('Módulo', datos['modulo']), ('Lista', datos['etiqueta']), ('Opción nueva', datos['opcion']),
                                    ('La verá en', datos['uso'])],
                           boton=('Agregar en Catálogos', datos['enlace'])):
            registros.registrar_solicitud_soporte(request.user, d['catalogo'], d['opcion'], True)
            messages.success(request, 'Solicitud enviada al administrador del sistema. Te avisaremos por correo cuando la apliquen o la descarten.')
            return redirect('soporte')
        else:
            # Aunque el correo falle, la solicitud queda en el resumen del administrador.
            registros.registrar_solicitud_soporte(request.user, d['catalogo'], d['opcion'], False)
            gmail, mailto = _enlaces_gmail(destinatarios, 'SWGI | ' + asunto, texto)
            respaldo = {'gmail': gmail, 'mailto': mailto, 'motivo': correo.ultimo_error()}
            form.add_error(None, 'El servidor no pudo enviar la solicitud, pero no se perdió: usa «Abrir en Gmail» para enviarla tú mismo '
                                 'con el texto ya escrito.' + (f' Motivo: {respaldo["motivo"]}' if respaldo['motivo'] else ''))
    mapa = {modulo: [{'clave': k, 'etiqueta': v[0], 'uso': v[2]} for k, v in CATALOGOS.items() if v[1] == modulo]
            for modulo in MODULOS}
    return render(request, 'nucleo/soporte.html', {'form': form, 'campos_soporte': mapa, 'respaldo': respaldo,
                  'disponible': bool(destinatarios), 'telefono': settings.SWGI_SOPORTE_TELEFONO,
                  'correo': settings.SWGI_SOPORTE_CORREO})


# --- Resumen de solicitudes para el administrador del sistema ----------------------------------------------
# El administrador no pide soporte: lo da. En lugar del formulario ve las solicitudes recibidas y su estado.

ESTADOS_SOLICITUD = (('pendientes', 'Pendientes'), ('atendidas', 'Atendidas'), ('descartadas', 'Descartadas'), ('todas', 'Todas'))


def solicitudes_con_estado():
    descartadas = registros.solicitudes_descartadas()
    filas = []
    for pk, fecha, usuario, datos in registros.solicitudes_soporte_registradas():
        clave = datos['catalogo']
        if clave not in CATALOGOS:
            continue
        etiqueta, modulo, uso, *_ = CATALOGOS[clave]
        opcion = datos['opcion']
        if existe_opcion(clave, opcion):
            estado = 'atendidas'
        elif pk in descartadas:
            estado = 'descartadas'
        else:
            estado = 'pendientes'
        filas.append({
            'id': pk, 'fecha': fecha, 'usuario': usuario, 'rol': nombre_rol(usuario), 'catalogo': clave, 'etiqueta': etiqueta,
            'modulo': MODULOS[modulo], 'uso': uso, 'opcion': f'{opcion} %' if clave == PORCENTAJE else opcion,
            'enviado': datos.get('enviado', True), 'estado': estado, 'motivo': descartadas.get(pk, ''),
            'agregar': reverse('catalogos') + '?' + urlencode({'catalogo': clave, 'nombre': opcion}),
        })
    return filas


def _avisar_respuesta(request, filas, aplicada, motivo=''):
    """Correo a quien pidió la opción (propietario o contador) cuando el administrador la aplica o la descarta.
    Un solo correo por persona y opción; no se avisa al propio administrador ni a cuentas desactivadas o sin correo."""
    avisados, fallidos, vistos = [], [], set()
    for f in filas:
        usuario = f['usuario']
        if usuario.pk == request.user.pk or not usuario.email_usuario or not usuario.is_active or (usuario.pk, f['opcion']) in vistos:
            continue
        vistos.add((usuario.pk, f['opcion']))
        if aplicada:
            ok = correo.aviso_solicitud_atendida(usuario, f['opcion'], f['etiqueta'], f['modulo'], f['uso'], f['fecha'])
        else:
            ok = correo.aviso_solicitud_descartada(usuario, f['opcion'], f['etiqueta'], f['modulo'], f['fecha'], motivo)
        (avisados if ok else fallidos).append(usuario.nombre_usuario)
    if avisados:
        messages.info(request, f'Se avisó por correo a {", ".join(avisados)}.')
    if fallidos:
        messages.warning(request, f'No se pudo avisar por correo a {", ".join(fallidos)}. {correo.ultimo_error()}')


def solicitudes_pendientes():
    return sum(1 for f in solicitudes_con_estado() if f['estado'] == 'pendientes')


@permiso_requerido('soporte.atender')
def solicitudes(request):
    filas = solicitudes_con_estado()
    conteo = {clave: sum(1 for f in filas if f['estado'] == clave) for clave, _ in ESTADOS_SOLICITUD}
    conteo['todas'] = len(filas)
    estado = request.GET.get('estado', 'pendientes')
    if estado not in conteo:
        estado = 'pendientes'
    visibles = filas if estado == 'todas' else [f for f in filas if f['estado'] == estado]
    return render(request, 'nucleo/solicitudes.html', {
        'filas': visibles, 'estado': estado, 'conteo': conteo,
        'pestanas': [{'clave': c, 'nombre': n, 'n': conteo[c]} for c, n in ESTADOS_SOLICITUD]})


@permiso_requerido('soporte.atender')
@require_POST
def solicitud_descartar(request, pk):
    fila = next((f for f in solicitudes_con_estado() if f['id'] == pk), None)
    if fila is None or fila['estado'] != 'pendientes':
        messages.error(request, 'La solicitud ya no está pendiente.')
    else:
        motivo = request.POST.get('motivo', '').strip()
        registros.registrar_descarte_solicitud(request.user, pk, motivo)
        messages.success(request, f'Solicitud «{fila["opcion"]}» descartada.')
        _avisar_respuesta(request, [fila], aplicada=False, motivo=motivo)
    return redirect(reverse('solicitudes') + '?estado=pendientes')


def _texto_intervalo(minutos):
    """360 -> 'Cada 6 horas'; 90 -> 'Cada 90 minutos'."""
    minutos = int(minutos or 0)
    if minutos >= 60 and minutos % 60 == 0:
        horas = minutos // 60
        return f'Cada {horas} hora' + ('s' if horas != 1 else '')
    return f'Cada {minutos} minutos'


@permiso_requerido('usuarios.gestionar')
@require_http_methods(['GET', 'POST'])
def correo_estado(request):
    """Página «Correo» del administrador: muestra si el envío está configurado y permite
    lanzar la revisión de contratos por vencer sin esperar al ciclo automático."""
    resultado = None
    destinos = _destinatarios_soporte()
    if request.method == 'POST':
        if not correo.activo():
            messages.error(request, correo.falta_configurar())
        elif request.POST.get('accion') == 'revisar':
            from apps.contratos import alertas
            enviados, errores, sin_correo = alertas.revisar()
            if not (enviados or errores or sin_correo):
                texto = 'Revisión terminada: no había avisos pendientes. Ningún contrato entró hoy en su plazo de alerta.'
            else:
                texto = (f'Revisión terminada: {enviados} aviso{"s" if enviados != 1 else ""} enviado{"s" if enviados != 1 else ""}'
                         + (f', {errores} con error' if errores else '')
                         + (f', {sin_correo} propietario{"s" if sin_correo != 1 else ""} sin correo o con la cuenta desactivada' if sin_correo else '')
                         + '.' + (f' {correo.ultimo_error()}' if errores else ''))
            resultado = {'ok': not errores, 'texto': texto}
    return render(request, 'nucleo/correo.html', {
        'activo': correo.activo(), 'remitente': settings.EMAIL_HOST_USER,
        'soporte': settings.SWGI_SOPORTE_CORREO, 'cada': settings.SWGI_ALERTAS_CADA_MINUTOS, 'resultado': resultado,
        'cada_texto': _texto_intervalo(settings.SWGI_ALERTAS_CADA_MINUTOS),
        'url_base': settings.SWGI_URL_BASE, 'ultimo_error': correo.ultimo_error(), 'falta': correo.falta_configurar(),
        'destinos': destinos, 'destinos_demo': [d for d in destinos if d.lower().endswith(DOMINIOS_DE_PRUEBA)]})
