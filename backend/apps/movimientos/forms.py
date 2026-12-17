import re

from django import forms
from django.db.models import Q
from django.utils.timezone import localdate

from apps.nucleo.models import Categoria, ContratoArrendamiento, PagoArrendamiento
from apps.nucleo.permisos import propiedades_visibles
from apps.nucleo.servicios import archivos, documentos as srv_documentos, ia

from . import servicios

FECHA = forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')


class FechaEfectiva(forms.DateField):
    def clean(self, valor):
        fecha = super().clean(valor)
        if fecha and fecha > localdate():
            raise forms.ValidationError('La fecha del movimiento no puede ser posterior a hoy.')
        return fecha
EXT_COMPROBANTE = archivos.EXT_COMPROBANTE


def _validar_comprobante(archivo):
    errores = srv_documentos.validar_subida(archivo, EXT_COMPROBANTE, archivos.LIMITE_DOCUMENTO)
    if errores:
        raise forms.ValidationError(errores)
    return archivo


def _agregar_archivo(form, con_documento, requerido=False):
    """Si ya hay un documento cargado (pendiente) no se pide otro; si no, se ofrece adjuntarlo (opcional)."""
    if not con_documento:
        form.fields['archivo'] = forms.FileField(
            label='Documento (opcional): PDF o imagen, máx. 10 MB', required=requerido)


def _propiedades(usuario, propiedad=None):
    visibles = propiedades_visibles(usuario).filter(estado__nombre_estado='Activa').order_by('nombre_propiedad')
    return visibles.filter(pk=propiedad.pk) if propiedad else visibles


class _ConArchivo:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo, FechaEfectiva):
                campo.widget.attrs['max'] = localdate().isoformat()

    def clean_archivo(self):
        a = self.cleaned_data.get('archivo')
        return _validar_comprobante(a) if a else a


class FormularioPagoCanon(_ConArchivo, forms.Form):
    contrato = forms.ModelChoiceField(label='Contrato de arrendamiento', queryset=ContratoArrendamiento.objects.none())
    fecha_pago = FechaEfectiva(label='Fecha de pago', widget=FECHA, initial=localdate)
    importe_pagado = forms.DecimalField(label='Importe recibido', max_digits=14, decimal_places=2, min_value=0.01,
                                      error_messages={'min_value': 'El importe mínimo es $ 0,01.'})
    tratamiento = forms.ChoiceField(label='¿Qué hacer con el excedente?', required=False, choices=[
        ('', 'Selecciona una opción'), ('SALDO', 'Guardar como saldo a favor'), ('DEVOLUCION', 'Devolver al arrendatario'),
    ])

    def __init__(self, *args, usuario, con_documento=False, propiedad=None, **kwargs):
        super().__init__(*args, **kwargs)
        _agregar_archivo(self, con_documento)
        self.fields['contrato'].queryset = (ContratoArrendamiento.objects
                                            .select_related('contrato__estado', 'contrato__documento__propiedad',
                                                           'inquilino__usuario_externo__persona')
                                            .filter(contrato__documento__propiedad__in=_propiedades(usuario, propiedad),
                                                    contrato__estado__nombre_estado__in=['Vigente', 'Vencido'])
                                            .order_by('contrato__documento__propiedad__nombre_propiedad', '-contrato__fecha_inicio'))
        # Cada pago queda vinculado a UN contrato: la opción lo identifica por su número y su vigencia.
        self.fields['contrato'].label_from_instance = lambda c: (
            f'Contrato {c.contrato_id} · {c.contrato.documento.propiedad} — {c.inquilino.usuario_externo} '
            f'({c.contrato.fecha_inicio:%d/%m/%Y} al {c.contrato.fecha_fin:%d/%m/%Y}, canon {c.pago_mensual})')


TIPOS_NUMERO_OBLIGATORIO = ('FACTURA', 'RECIBO')


class FormularioMovimiento(_ConArchivo, forms.Form):
    """Ingreso o egreso general (RF-20, RF-21), con o sin documento. El canon y la devolución tienen su propio formulario."""
    tipo = forms.ChoiceField(label='Tipo de movimiento', choices=[('EGRESO', 'Egreso (gasto)'), ('INGRESO', 'Ingreso')], initial='EGRESO')
    propiedad = forms.ModelChoiceField(label='Propiedad', queryset=None)
    categoria = forms.ModelChoiceField(label='Categoría', queryset=Categoria.objects.none())
    fecha_efectiva = FechaEfectiva(label='Fecha', widget=FECHA, initial=localdate)
    monto = forms.DecimalField(label='Importe', max_digits=14, decimal_places=2, min_value=0.01,
                               error_messages={'min_value': 'El importe mínimo es $ 0,01.'})
    descripcion = forms.CharField(label='Descripción', max_length=250, required=False)
    tipo_documento = forms.ChoiceField(label='Tipo de documento', required=False, initial='FACTURA',
                                       choices=[(k, v) for k, v in ia.TIPOS_DOCUMENTO.items()])
    numero_documento = forms.CharField(label='N.º de factura o recibo', max_length=50, required=False,
                                       error_messages={'required': 'Escribe el número de la factura o del recibo.'},
                                       help_text='Obligatorio para facturas y recibos. SWGI no permite registrar dos veces el mismo número.')

    def __init__(self, *args, usuario, con_documento=False, propiedad=None, **kwargs):
        super().__init__(*args, **kwargs)
        solo_gasto = propiedad and propiedad.estado.nombre_estado == 'Inactiva'
        self.fields['propiedad'].queryset = (propiedades_visibles(usuario).filter(pk=propiedad.pk)
                                             if solo_gasto else _propiedades(usuario, propiedad))
        if propiedad:
            self.fields['propiedad'].initial = propiedad
            self.fields['propiedad'].disabled = True
        self.fields['categoria'].queryset = servicios.categorias_libres()
        if solo_gasto:
            self.initial['tipo'] = 'EGRESO'
            self.fields['tipo'].disabled = True
            self.fields['tipo'].choices = [('EGRESO', 'Egreso (gasto)')]
            self.fields['categoria'].queryset = self.fields['categoria'].queryset.filter(entidad_categoria='EGRESO')
            categoria = self.initial.get('categoria')
            if categoria and not self.fields['categoria'].queryset.filter(pk=getattr(categoria, 'pk', categoria)).exists():
                self.initial.pop('categoria')
        self.fields['categoria'].label_from_instance = lambda c: (
            f'{"Egreso" if c.entidad_categoria == "EGRESO" else "Ingreso"} · {c.nombre_categoria}')
        # El número es obligatorio cuando el documento es una factura o un recibo (en la pantalla se ajusta al cambiar el tipo).
        campo_tipo = self.fields['tipo_documento']
        elegido = self.data.get('tipo_documento') if self.is_bound else self.get_initial_for_field(campo_tipo, 'tipo_documento')
        self.fields['numero_documento'].required = elegido in TIPOS_NUMERO_OBLIGATORIO
        _agregar_archivo(self, con_documento)

    def clean_descripcion(self):
        return ia.limpiar_descripcion(self.cleaned_data['descripcion'])

    def clean(self):
        d = super().clean()
        cat, tipo = d.get('categoria'), d.get('tipo')
        if cat and tipo and cat.entidad_categoria != tipo:
            self.add_error('categoria', 'La categoría no corresponde al tipo de movimiento elegido.')
        numero = ''.join((d.get('numero_documento') or '').split())
        if numero and not re.fullmatch(r'[\w./-]+', numero):
            self.add_error('numero_documento', 'Usa solo letras, números, guiones, puntos o barras.')
        d['numero_documento'] = numero
        return d


class FormularioDevolucion(_ConArchivo, forms.Form):
    pago = forms.ModelChoiceField(label='Pago original', queryset=PagoArrendamiento.objects.none())
    fecha = FechaEfectiva(label='Fecha de la devolución', widget=FECHA, initial=localdate)
    observacion = forms.CharField(label='Observación', max_length=120, required=False)

    def __init__(self, *args, usuario, con_documento=False, propiedad=None, **kwargs):
        super().__init__(*args, **kwargs)
        _agregar_archivo(self, con_documento)
        self.fields['pago'].queryset = (PagoArrendamiento.objects
                                        .select_related('movimiento', 'contrato_arrendamiento__inquilino__usuario_externo__persona')
                                        .filter(movimiento__propiedad__in=_propiedades(usuario, propiedad),
                                                movimiento__estado__nombre_estado='Activo')
                                        .filter(Q(reembolso__gt=0) | Q(movimiento__descripcion_movimiento__contains='[reembolso_pendiente=')).order_by('-fecha_pago'))
        disponibles = [p.pk for p in self.fields['pago'].queryset if servicios.pendiente_devolucion(p) > 0]
        self.fields['pago'].queryset = self.fields['pago'].queryset.filter(pk__in=disponibles)
        self.fields['pago'].label_from_instance = lambda p: (
            f'{p.numero_recibo} — {p.contrato_arrendamiento.inquilino.usuario_externo} — {p.fecha_pago} — {p.importe_pagado}')


class FormularioAdjuntarDocumento(forms.Form):
    """Carga posterior del documento de un movimiento que se registró sin comprobante."""
    archivo = forms.FileField(label='Documento: PDF o imagen (PNG, JPG, JPEG, WEBP; máx. 10 MB)')
    tipo_documento = forms.ChoiceField(label='Tipo de documento', choices=[(k, v) for k, v in ia.TIPOS_DOCUMENTO.items()])
    numero_documento = forms.CharField(label='N.º de factura, recibo o comprobante', max_length=50, required=False,
                                       error_messages={'required': 'Escribe el número de la factura o del recibo.'},
                                       help_text='Obligatorio para facturas y recibos. SWGI no permite registrar dos veces el mismo número.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['archivo'].widget.attrs['accept'] = ','.join(f'.{e}' for e in EXT_COMPROBANTE)
        campo_tipo = self.fields['tipo_documento']
        elegido = self.data.get('tipo_documento') if self.is_bound else self.get_initial_for_field(campo_tipo, 'tipo_documento')
        self.fields['numero_documento'].required = elegido in TIPOS_NUMERO_OBLIGATORIO

    def clean_archivo(self):
        return _validar_comprobante(self.cleaned_data['archivo'])

    def clean_numero_documento(self):
        numero = ''.join((self.cleaned_data.get('numero_documento') or '').split())
        if numero and not re.fullmatch(r'[\w./-]+', numero):
            raise forms.ValidationError('Usa solo letras, números, guiones, puntos o barras.')
        return numero


class FormularioAnulacion(forms.Form):
    motivo = forms.CharField(label='Motivo de la anulación', max_length=250, widget=forms.Textarea(attrs={'rows': 3}))
    confirmar = forms.BooleanField(label='Confirmo que deseo anular este movimiento y excluirlo de los totales.')


class FormularioReactivacion(forms.Form):
    motivo = forms.CharField(label='Motivo de la reactivación', max_length=250, widget=forms.Textarea(attrs={'rows': 3}))
    confirmar = forms.BooleanField(label='Confirmo que deseo volver a incluir este movimiento en los totales.')


class FormularioCategoria(forms.Form):
    entidad = forms.ChoiceField(label='Tipo', choices=[('EGRESO', 'Egreso'), ('INGRESO', 'Ingreso'), ('INVENTARIO', 'Inventario (tipo de bien)')])
    nombre = forms.CharField(label='Nombre de la categoría', max_length=80)
    descripcion = forms.CharField(label='Descripción (opcional)', max_length=200, required=False)

    def clean(self):
        d = super().clean()
        if d.get('nombre') and d.get('entidad') and Categoria.objects.filter(
                entidad_categoria=d['entidad'], nombre_categoria__iexact=d['nombre'].strip()).exists():
            raise forms.ValidationError('Ya existe una categoría con ese nombre en ese tipo.')
        return d


class FormularioCategoriaEdicion(forms.Form):
    """Renombra una categoría. El tipo no se cambia para no descuadrar los movimientos o ítems que ya la usan."""
    nombre = forms.CharField(label='Nombre de la categoría', max_length=80)
    descripcion = forms.CharField(label='Descripción (opcional)', max_length=200, required=False)

    def __init__(self, *args, categoria, **kwargs):
        super().__init__(*args, **kwargs)
        self.categoria = categoria

    def clean_nombre(self):
        nombre = self.cleaned_data['nombre'].strip()
        if Categoria.objects.filter(entidad_categoria=self.categoria.entidad_categoria, nombre_categoria__iexact=nombre
                                    ).exclude(pk=self.categoria.pk).exists():
            raise forms.ValidationError('Ya existe otra categoría con ese nombre en ese tipo.')
        return nombre


class FormularioSubida(forms.Form):
    archivo = forms.FileField(label='Factura, comprobante o recibo: PDF, foto o captura (PNG, JPG, JPEG, WEBP; máx. 10 MB)')

    def clean_archivo(self):
        return _validar_comprobante(self.cleaned_data['archivo'])
