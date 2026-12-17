import datetime
from decimal import Decimal

from django import forms
from django.db.models import Q
from django.utils.timezone import localdate

from apps.nucleo.models import AdministradorExterno, Inquilino, Usuario
from apps.nucleo.permisos import ROL_EXTERNO_RETIRADO, ROLES, externos_visibles, propiedades_visibles, propietario_activo
from apps.nucleo.registros import cuentas_desactivadas
from apps.nucleo.servicios import archivos, documentos as srv_documentos

from . import servicios

FECHA = forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')


class FormularioContratoBase(forms.Form):
    propiedad = forms.ModelChoiceField(label='Propiedad', queryset=None)
    fecha_firma = forms.DateField(label='Fecha de firma', widget=FECHA)
    fecha_inicio = forms.DateField(label='Fecha de inicio', widget=FECHA)
    fecha_fin = forms.DateField(label='Fecha de vencimiento', widget=FECHA)
    dias_alerta = forms.IntegerField(label='Días de anticipación de la alerta de vencimiento', required=False, min_value=1)
    archivo = forms.FileField(label='Contrato en PDF (máx. 10 MB)')
    confirmar_resumen = forms.BooleanField(widget=forms.HiddenInput, error_messages={'required': 'Revisa y confirma el resumen antes de registrar el contrato.'})
    tipo = None
    modalidad_requerida = None

    def __init__(self, *args, usuario, propiedad_fija=None, reemplaza=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.reemplaza = reemplaza      # contrato que se renueva o modifica (no cuenta como cruce de vigencia)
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
        if prop and ini and fin and fin > ini and self.tipo == 'arrendamiento':
            try:
                servicios.exigir_sin_superposicion(prop, ini, fin, excluir=self.reemplaza)
            except forms.ValidationError as error:
                self.add_error('fecha_inicio', error)
        return d

    def rangos_ocupados(self):
        """Vigencias de arrendamiento ya registradas por propiedad, para avisar del cruce en el navegador antes de enviar."""
        if self.tipo != 'arrendamiento':
            return {}
        rangos = servicios.rangos_arrendamiento(self.fields['propiedad'].queryset.values('pk'), excluir=self.reemplaza)
        return {str(pk): [{'inicio': ini.isoformat(), 'fin': fin.isoformat(), 'contrato': c.pk, 'estado': c.estado.nombre_estado}
                          for ini, fin, c in filas] for pk, filas in rangos.items()}


class FormularioArrendamiento(FormularioContratoBase):
    tipo = 'arrendamiento'
    modalidad_requerida = 'Tradicional'
    inquilino = forms.ModelChoiceField(label='Inquilino', queryset=Inquilino.objects.none())
    garantia = forms.DecimalField(label='Garantía', max_digits=14, decimal_places=2, min_value=0)
    pago_mensual = forms.DecimalField(label='Canon mensual', max_digits=14, decimal_places=2, min_value=0.01,
                                    error_messages={'min_value': 'El canon mínimo es $ 0,01.'})
    dia_pago = forms.IntegerField(label='Día de pago del canon (1-31)', min_value=1, max_value=31)
    field_order = ['fecha_inicio', 'propiedad', 'inquilino', 'fecha_firma', 'fecha_fin', 'pago_mensual', 'garantia',
                   'dia_pago', 'dias_alerta', 'archivo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['inquilino'].queryset = Inquilino.objects.filter(usuario_externo__in=externos_visibles(self.usuario)).select_related('usuario_externo__persona').order_by('usuario_externo__persona__nombre_persona')


class FormularioAdministracion(FormularioContratoBase):
    tipo = 'administracion'
    modalidad_requerida = 'Temporal'
    administrador = forms.ModelChoiceField(label='Administrador externo', queryset=AdministradorExterno.objects.none())
    # RN-01: 20, 25 y 30 %, más los porcentajes que habilite el administrador del sistema en Catálogos.
    porcentaje_comision = forms.TypedChoiceField(label='Porcentaje de comisión', coerce=Decimal, choices=[])
    penalizacion = forms.DecimalField(label='Penalización por terminación anticipada sin justificación', required=False,
                                      max_digits=14, decimal_places=2, min_value=0)
    field_order = ['fecha_inicio', 'propiedad', 'administrador', 'porcentaje_comision', 'fecha_firma', 'fecha_fin',
                   'penalizacion', 'dias_alerta', 'archivo']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.nucleo.atencion import porcentajes_disponibles, texto_porcentaje
        self.fields['porcentaje_comision'].choices = [('', '---------')] + [
            (texto_porcentaje(p), f'{texto_porcentaje(p)} %') for p in porcentajes_disponibles()]
        self.fields['porcentaje_comision'].help_text = '¿Necesitas otro porcentaje? Solicítalo al administrador del sistema desde Soporte.'
        if propietario_activo(self.usuario):
            personas_con_cuenta = Usuario.objects.filter(rol__nombre_roles__in=ROLES).values('persona_id')
            # Administradores externos que una versión anterior registró con cuenta (rol retirado, CR-07): siguen
            # disponibles como contactos de contrato, aunque su cuenta ya no inicia sesión.
            administradores_activos = Usuario.objects.filter(rol__nombre_roles=ROL_EXTERNO_RETIRADO).exclude(
                pk__in=cuentas_desactivadas()).values('persona_id')
            locales = Q(usuario_externo__in=externos_visibles(self.usuario)) & ~Q(
                usuario_externo__persona_id__in=personas_con_cuenta)
            self.fields['administrador'].queryset = (AdministradorExterno.objects.filter(
                locales | Q(usuario_externo__persona_id__in=administradores_activos))
                .select_related('usuario_externo__persona').order_by('usuario_externo__persona__nombre_persona'))

