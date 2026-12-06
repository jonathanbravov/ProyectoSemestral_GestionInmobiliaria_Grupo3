import re

from django import forms

RE_ID = re.compile(r'^[0-9]{5,20}$')


class FormularioPersona(forms.Form):
    ci_ruc = forms.CharField(label='Cédula / RUC', max_length=20, widget=forms.TextInput(attrs={'inputmode': 'numeric'}))
    nombre = forms.CharField(label='Nombre', max_length=100)
    apellido = forms.CharField(label='Apellido', max_length=100, required=False)
    email = forms.EmailField(label='Correo electrónico', max_length=150, required=False)
    es_inquilino = forms.BooleanField(label='Inquilino', required=False,
                                      help_text='Puede firmar contratos de arrendamiento y pagar el canon.')
    es_administrador = forms.BooleanField(label='Administrador externo', required=False,
                                          help_text='Puede administrar propiedades mediante un contrato de administración.')
    telefonos = forms.CharField(label='Teléfonos', required=False,
                                help_text='Uno por línea o separados por coma.',
                                widget=forms.Textarea(attrs={'rows': 2}))

    def __init__(self, *args, externo=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.externo = externo

    def clean(self):
        d = super().clean()
        if not d.get('es_inquilino') and not d.get('es_administrador'):
            raise forms.ValidationError('Marque al menos un tipo: inquilino o administrador externo.')
        return d

    def clean_ci_ruc(self):
        valor = self.cleaned_data['ci_ruc'].strip()
        if not RE_ID.match(valor):
            raise forms.ValidationError('Use entre 5 y 20 dígitos, sin letras ni guiones.')
        return valor

    def _nombre(self, campo):
        valor = ' '.join(self.cleaned_data[campo].split())
        if valor and not all(letra.isalpha() or letra == ' ' for letra in valor):
            raise forms.ValidationError('Usa solo letras y espacios.')
        return valor

    def clean_nombre(self):
        return self._nombre('nombre')

    def clean_apellido(self):
        return self._nombre('apellido')

    def clean_telefonos(self):
        partes = [t.strip() for t in re.split(r'[\n,;]+', self.cleaned_data.get('telefonos') or '') if t.strip()]
        for t in partes:
            if len(t) > 20 or not re.match(r'^[0-9+() -]{6,20}$', t):
                raise forms.ValidationError(f'Teléfono no válido: {t}')
        return list(dict.fromkeys(partes))   # sin repetidos, conserva el orden
