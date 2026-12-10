import re

from django import forms

RE_ID = re.compile(r'(?:[0-9]{10}|[0-9]{10}001)')


class FormularioPersona(forms.Form):
    ci_ruc = forms.CharField(label='Cédula / RUC', max_length=13, widget=forms.TextInput(attrs={'inputmode': 'numeric', 'pattern': '(?:[0-9]{10}|[0-9]{10}001)', 'title': 'Cédula de 10 dígitos o RUC de 13 terminado en 001.'}))
    nombre = forms.CharField(label='Nombre', max_length=100)
    apellido = forms.CharField(label='Apellido', max_length=100, required=False)
    email = forms.EmailField(label='Correo electrónico', max_length=150, required=False)
    es_inquilino = forms.BooleanField(label='Inquilino', required=False,
                                      help_text='Puede firmar contratos de arrendamiento y pagar el canon.')
    es_administrador = forms.BooleanField(label='Administrador externo', required=False,
                                          help_text='Puede administrar propiedades mediante un contrato de administración.')
    telefonos = forms.CharField(label='Teléfonos', required=False,
                                help_text='Cada teléfono con 10 dígitos (por ejemplo, 0991234567). Uno por línea o separados por coma.',
                                widget=forms.Textarea(attrs={'rows': 2, 'inputmode': 'numeric'}))

    def __init__(self, *args, externo=None, tipo=None, ambos_previos=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.externo = externo
        self.tipo = tipo
        # Solo un registro anterior que ya tenía los dos tipos puede conservarlos; en altas y demás ediciones,
        # inquilino y administrador externo se excluyen.
        self.un_tipo = not ambos_previos
        for campo in ('nombre', 'apellido'):
            self.fields[campo].widget.attrs['data-letras'] = '1'
        if tipo:
            del self.fields['es_inquilino']
            del self.fields['es_administrador']
        elif self.un_tipo:
            for campo in ('es_inquilino', 'es_administrador'):
                self.fields[campo].widget.attrs['data-un-tipo'] = '1'

    def clean(self):
        d = super().clean()
        if self.tipo:
            d.update(es_inquilino=self.tipo == 'arrendamiento', es_administrador=self.tipo == 'administracion')
        if not d.get('es_inquilino') and not d.get('es_administrador'):
            raise forms.ValidationError('Marca un tipo: inquilino o administrador externo.')
        if self.un_tipo and d.get('es_inquilino') and d.get('es_administrador'):
            raise forms.ValidationError('Elige solo un tipo: inquilino o administrador externo, no los dos.')
        return d

    def clean_ci_ruc(self):
        valor = self.cleaned_data['ci_ruc'].strip()
        if not RE_ID.fullmatch(valor):
            raise forms.ValidationError('Usa una cédula de 10 dígitos o un RUC de 13 que termine en 001.')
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
        """Cada teléfono debe tener exactamente 10 dígitos. Se aceptan espacios o guiones al escribirlo y se
        guarda solo con los dígitos."""
        partes = [t.strip() for t in re.split(r'[\n,;]+', self.cleaned_data.get('telefonos') or '') if t.strip()]
        numeros = []
        for t in partes:
            digitos = re.sub(r'[\s-]', '', t)
            if not re.fullmatch(r'[0-9]{10}', digitos):
                raise forms.ValidationError(f'Cada teléfono debe tener exactamente 10 dígitos: {t}')
            numeros.append(digitos)
        return list(dict.fromkeys(numeros))   # sin repetidos, conserva el orden
