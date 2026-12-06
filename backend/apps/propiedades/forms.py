from django.utils.timezone import localdate

from django import forms

from apps.nucleo.models import Estado, ModalidadRenta, Propiedad, TipoInmueble


class FormularioPropiedad(forms.ModelForm):
    modalidad = forms.ModelChoiceField(label='Modalidad de renta', queryset=ModalidadRenta.objects.none(), required=False)
    modalidad_desde = forms.DateField(label='Modalidad vigente desde', required=False, initial=localdate,
                                      widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))

    class Meta:
        model = Propiedad
        fields = ['nombre_propiedad', 'tipo_inmueble', 'estado', 'descripcion_propiedad', 'provincia', 'ciudad',
                  'parroquia', 'calle_principal', 'calle_secundaria', 'direccion']
        labels = {'nombre_propiedad': 'Nombre de la propiedad', 'tipo_inmueble': 'Tipo de inmueble', 'estado': 'Estado',
                  'descripcion_propiedad': 'Descripción', 'provincia': 'Provincia', 'ciudad': 'Ciudad',
                  'parroquia': 'Parroquia', 'calle_principal': 'Calle principal', 'calle_secundaria': 'Calle secundaria',
                  'direccion': 'Referencia / dirección'}
        widgets = {'descripcion_propiedad': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, creando=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.creando = creando
        self.fields['tipo_inmueble'].queryset = TipoInmueble.objects.order_by('id')
        self.fields['estado'].queryset = Estado.objects.filter(entidad_estados='PROPIEDAD').order_by('id')
        if creando:
            self.fields['estado'].required = False
            self.fields['modalidad_desde'].widget.attrs['max'] = localdate().isoformat()
            self.fields['modalidad'].required = True
            self.fields['modalidad'].queryset = ModalidadRenta.objects.order_by('id')
        else:
            del self.fields['modalidad']
            del self.fields['modalidad_desde']

    def clean_modalidad_desde(self):
        fecha = self.cleaned_data['modalidad_desde']
        if fecha and fecha > localdate():
            raise forms.ValidationError('La modalidad inicial no puede empezar en el futuro. Usa el cambio programado cuando corresponda.')
        return fecha

    def clean(self):
        datos = super().clean()
        if self.creando and not datos.get('modalidad_desde'):
            datos['modalidad_desde'] = localdate()
        return datos


class FormularioCambioModalidad(forms.Form):
    ACCIONES = [('programar', 'Cambio ordinario: rige desde el primer día del mes siguiente'),
                ('corregir', 'Corrección inmediata de un error (solo si no hay contratos ni movimientos)')]
    modalidad = forms.ModelChoiceField(label='Nueva modalidad', queryset=ModalidadRenta.objects.none())
    accion = forms.ChoiceField(label='Tipo de cambio', choices=ACCIONES, widget=forms.RadioSelect, initial='programar')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['modalidad'].queryset = ModalidadRenta.objects.order_by('id')
