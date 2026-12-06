import datetime

from django import forms
from django.utils.timezone import localdate

from apps.nucleo.models import AdministradorExterno, Inquilino
from apps.nucleo.permisos import externos_visibles, propiedades_visibles
from apps.nucleo.servicios import archivos, documentos as srv_documentos

from . import servicios

FECHA = forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')


class FormularioContratoBase(forms.Form):
    propiedad = forms.ModelChoiceField(label='Propiedad', queryset=None)
    fecha_firma = forms.DateField(label='Fecha de firma', widget=FECHA)
    fecha_inicio = forms.DateField(label='Fecha de inicio', widget=FECHA)
    fecha_fin = forms.DateField(label='Fecha de vencimiento', widget=FECHA)
    dias_alerta = forms.IntegerField(label='Días de anticipación de la alerta de vencimiento', required=False, min_value=1,
                                     help_text='Opcional. Si se deja vacío no se generará alerta (valor por defecto pendiente, PD-01).')
    archivo = forms.FileField(label='Contrato en PDF (máx. 10 MB)')
    confirmar_resumen = forms.BooleanField(widget=forms.HiddenInput, error_messages={'required': 'Revisa y confirma el resumen antes de registrar el contrato.'})
    tipo = None
    modalidad_requerida = None

    def __init__(self, *args, usuario, propiedad_fija=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.fields['propiedad'].queryset = propiedades_visibles(usuario).filter(
            estado__nombre_estado='Activa').order_by('nombre_propiedad')
        if propiedad_fija is not None:
            self.fields['propiedad'].queryset = self.fields['propiedad'].queryset.filter(pk=propiedad_fija.pk)
            self.fields['propiedad'].initial = propiedad_fija
            self.fields['propiedad'].disabled = True
        self.fields['archivo'].widget.attrs['accept'] = 'application/pdf,.pdf'
        self.fields['fecha_firma'].widget.attrs['max'] = localdate().isoformat()

    def clean_fecha_firma(self):
        firma = self.cleaned_data['fecha_firma']
        if firma > localdate():
            raise forms.ValidationError('La fecha de firma no puede ser futura.')
        return firma

    def clean_archivo(self):
        archivo = self.cleaned_data['archivo']
        if not archivo:
            return archivo
        errores = srv_documentos.validar_subida(archivo, archivos.EXT_CONTRATO, archivos.LIMITE_CONTRATO)
        if errores:
            raise forms.ValidationError(errores)   # RF-10 / RNF-06
        return archivo

    def clean(self):
        d = super().clean()
        ini, fin, firma = d.get('fecha_inicio'), d.get('fecha_fin'), d.get('fecha_firma')
        if ini and fin and fin <= ini:
            self.add_error('fecha_fin', 'La fecha de vencimiento debe ser posterior a la fecha de inicio.')
        if firma and ini and firma > ini:
            self.add_error('fecha_firma', 'La fecha de firma no puede ser posterior al inicio del contrato.')
        prop = d.get('propiedad')
        if prop and self.modalidad_requerida:
            actual = servicios.modalidad_actual(prop)
            if actual != self.modalidad_requerida:
                self.add_error('propiedad', f'Este contrato solo aplica a propiedades de renta {self.modalidad_requerida.lower()} '
                                            f'(modalidad actual: {actual or "sin modalidad"}).')
        return d


class FormularioArrendamiento(FormularioContratoBase):
    tipo = 'arrendamiento'
    modalidad_requerida = 'Tradicional'
    inquilino = forms.ModelChoiceField(label='Inquilino', queryset=Inquilino.objects.none(),
                                       help_text='Si no aparece, regístrelo en Contratos → Inquilinos y administradores.')
    garantia = forms.DecimalField(label='Garantía', max_digits=14, decimal_places=2, min_value=0)
    pago_mensual = forms.DecimalField(label='Canon mensual', max_digits=14, decimal_places=2, min_value=0.01)
    dia_pago = forms.IntegerField(label='Día de pago del canon (1-31)', min_value=1, max_value=31)
    field_order = ['propiedad', 'inquilino', 'fecha_firma', 'fecha_inicio', 'fecha_fin', 'garantia', 'pago_mensual',
                   'dia_pago', 'dias_alerta', 'archivo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['inquilino'].queryset = Inquilino.objects.filter(usuario_externo__in=externos_visibles(self.usuario)).select_related('usuario_externo__persona').order_by('usuario_externo__persona__nombre_persona')


class FormularioAdministracion(FormularioContratoBase):
    tipo = 'administracion'
    modalidad_requerida = 'Temporal'
    administrador = forms.ModelChoiceField(label='Administrador externo', queryset=AdministradorExterno.objects.none(),
                                           help_text='Si no aparece, regístrelo en Contratos → Inquilinos y administradores.')
    porcentaje_comision = forms.TypedChoiceField(label='Porcentaje de comisión', coerce=int,
                                                 choices=[(20, '20 %'), (25, '25 %'), (30, '30 %')])
    penalizacion = forms.DecimalField(label='Penalización por terminación anticipada sin justificación', required=False,
                                      max_digits=14, decimal_places=2, min_value=0,
                                      help_text='Opcional. Se usa para calcular la penalidad (RF-17); la fórmula exacta queda pendiente.')
    field_order = ['propiedad', 'administrador', 'porcentaje_comision', 'fecha_firma', 'fecha_inicio', 'fecha_fin',
                   'penalizacion', 'dias_alerta', 'archivo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['administrador'].queryset = AdministradorExterno.objects.filter(usuario_externo__in=externos_visibles(self.usuario)).select_related('usuario_externo__persona').order_by(
            'usuario_externo__persona__nombre_persona')

