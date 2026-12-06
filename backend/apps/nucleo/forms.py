from django import forms
from django.contrib.auth.password_validation import validate_password

from .models import Persona, Rol


class FormularioAcceso(forms.Form):
    email = forms.EmailField(label='Correo electrónico', max_length=150)
    password = forms.CharField(label='Contraseña', widget=forms.PasswordInput)


class FormularioRegistro(forms.Form):
    rol = forms.ChoiceField(label='Tipo de cuenta', choices=[('Propietario', 'Propietario'),
                          ('Contador/Asistente', 'Contador/asistente')], required=False, initial='Propietario')
    nombre = forms.CharField(label='Nombre completo', max_length=100)
    email = forms.EmailField(label='Correo electrónico', max_length=150)
    password = forms.CharField(label='Contraseña', widget=forms.PasswordInput,
                               help_text='Mínimo 8 caracteres; no use solo números ni una contraseña común.')
    password2 = forms.CharField(label='Repita la contraseña', widget=forms.PasswordInput)

    def clean_nombre(self):
        nombre = ' '.join(self.cleaned_data['nombre'].split())
        if len(nombre) < 3:
            raise forms.ValidationError('Escriba su nombre completo.')
        return nombre

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if Persona.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Ya existe una cuenta con ese correo. Inicie sesión o use otro correo.')
        return email

    def clean(self):
        datos = super().clean()
        p1, p2 = datos.get('password'), datos.get('password2')
        if p1:
            try:
                validate_password(p1)
            except forms.ValidationError as e:
                self.add_error('password', e)
            else:
                if p2 is not None and p1 != p2:
                    self.add_error('password2', 'Las contraseñas no coinciden.')
        return datos


class FormularioUsuario(forms.Form):
    nombre = forms.CharField(label='Nombre', max_length=100)
    email = forms.EmailField(label='Correo electrónico', max_length=150)
    rol = forms.ModelChoiceField(label='Rol', queryset=Rol.objects.none())
    password = forms.CharField(label='Contraseña', widget=forms.PasswordInput, required=False,
                               help_text='Mínimo 8 caracteres. En edición, déjela vacía para no cambiarla.')

    def __init__(self, *args, usuario=None, bloquear_rol=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.fields['rol'].queryset = Rol.objects.order_by('id')
        if bloquear_rol:
            self.fields['rol'].disabled = True
            self.fields['rol'].help_text = 'No puedes cambiar tu propio rol.'
        if usuario is None:
            self.fields['password'].required = True

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        repetido = Persona.objects.filter(email__iexact=email)
        if self.usuario:
            repetido = repetido.exclude(pk=self.usuario.persona_id)
        if repetido.exists():
            raise forms.ValidationError('Ya existe un usuario con ese correo.')
        return email

    def clean_password(self):
        valor = self.cleaned_data.get('password')
        if valor:
            validate_password(valor)
        return valor


class FormularioPerfil(forms.Form):
    nombre = forms.CharField(label='Nombre completo', max_length=100)
    email = forms.EmailField(label='Correo electrónico', max_length=150)
    actual = forms.CharField(label='Contraseña actual', widget=forms.PasswordInput, required=False)
    nueva = forms.CharField(label='Nueva contraseña (opcional)', widget=forms.PasswordInput, required=False)
    repetir = forms.CharField(label='Repite la nueva contraseña', widget=forms.PasswordInput, required=False)

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if Persona.objects.filter(email__iexact=email).exclude(pk=self.usuario.persona_id).exists():
            raise forms.ValidationError('Ya existe una cuenta con ese correo.')
        return email

    def clean(self):
        datos = super().clean()
        nueva = datos.get('nueva')
        email = datos.get('email')
        if (nueva or (email and email != self.usuario.email_usuario)) and not self.usuario.check_password(datos.get('actual', '')):
            self.add_error('actual', 'Escribe tu contraseña actual para cambiar el correo o la contraseña.')
        if nueva:
            try:
                validate_password(nueva, self.usuario)
            except forms.ValidationError as error:
                self.add_error('nueva', error)
            if nueva != datos.get('repetir'):
                self.add_error('repetir', 'Las contraseñas no coinciden.')
        elif datos.get('repetir'):
            self.add_error('nueva', 'Escribe la nueva contraseña.')
        return datos


class FormularioVinculo(forms.Form):
    email = forms.EmailField(label='Correo del contador o asistente', max_length=150)
