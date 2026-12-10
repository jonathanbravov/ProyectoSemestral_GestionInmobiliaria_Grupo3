from django.utils.timezone import localdate

from django import forms

from apps.nucleo.models import Categoria, Estado

FECHA = forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')


class FormularioItem(forms.Form):
    # items_inventario no tiene una columna «nombre»: descripcion_item guarda el nombre del bien.
    descripcion = forms.CharField(label='Nombre del ítem', max_length=250,
                                  help_text='Cómo se reconoce el bien, por ejemplo «Cama queen» o «Televisor 42" sala».')
    categoria = forms.ModelChoiceField(label='Categoría', queryset=Categoria.objects.none())
    cantidad = forms.IntegerField(label='Cantidad', min_value=1, initial=1)
    valor_unitario = forms.DecimalField(label='Precio unitario', max_digits=14, decimal_places=2, min_value=0)
    estado = forms.ModelChoiceField(label='Estado', queryset=Estado.objects.none(), required=False)
    fecha_adquisicion = forms.DateField(label='Fecha de adquisición', widget=FECHA,
                                        error_messages={'required': 'La fecha de adquisición es obligatoria.'})
    fecha_incorporacion = forms.DateField(label='Fecha de incorporación', widget=FECHA, initial=localdate)
    observaciones = forms.CharField(label='Observaciones', required=False, widget=forms.Textarea(attrs={'rows': 2}))

    def __init__(self, *args, con_estado=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['fecha_adquisicion'].widget.attrs['max'] = localdate().isoformat()
        self.fields['fecha_incorporacion'].widget.attrs['max'] = localdate().isoformat()
        self.fields['categoria'].queryset = Categoria.objects.filter(entidad_categoria='INVENTARIO').order_by('nombre_categoria')
        if con_estado:
            self.fields['estado'].queryset = Estado.objects.filter(entidad_estados='ITEM').exclude(
                nombre_estado='Dado de baja').order_by('id')
            self.fields['estado'].required = True
            self.fields['estado'].initial = Estado.objects.filter(entidad_estados='ITEM', nombre_estado='Nuevo').first()
        else:
            del self.fields['estado']

    def clean(self):
        d = super().clean()
        compra, incorporacion = d.get('fecha_adquisicion'), d.get('fecha_incorporacion')
        if compra and (compra > localdate() or (incorporacion and compra > incorporacion)):
            self.add_error('fecha_adquisicion', 'La adquisición debe ser hoy o antes de la incorporación.')
        return d

    def clean_fecha_incorporacion(self):
        fecha = self.cleaned_data['fecha_incorporacion']
        if fecha > localdate():
            raise forms.ValidationError('La incorporación no puede tener una fecha futura.')
        return fecha


class FormularioEstado(forms.Form):
    estado = forms.ModelChoiceField(label='Nuevo estado', queryset=Estado.objects.none())
    observaciones = forms.CharField(label='Observaciones', required=False, widget=forms.Textarea(attrs={'rows': 2}))

    cantidad_baja = forms.IntegerField(label='Unidades que se darán de baja', min_value=1, required=False)

    def __init__(self, *args, cantidad_activa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['estado'].queryset = Estado.objects.filter(entidad_estados='ITEM').order_by('id')
        self.fields['cantidad_baja'].widget.attrs['max'] = cantidad_activa
        self.fields['cantidad_baja'].help_text = f'Solo para la baja. Unidades activas: {cantidad_activa}.'
        self.cantidad_activa = cantidad_activa

    def clean(self):
        datos = super().clean()
        estado = datos.get('estado')
        cantidad = datos.get('cantidad_baja')
        if estado and estado.nombre_estado == 'Dado de baja':
            if cantidad is None and 'cantidad_baja' not in self.errors:
                self.add_error('cantidad_baja', 'Indica cuántas unidades se darán de baja.')
            elif cantidad is not None and cantidad > self.cantidad_activa:
                self.add_error('cantidad_baja', 'La cantidad supera las unidades activas.')
        return datos
