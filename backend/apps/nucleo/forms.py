from django import forms
from django.conf import settings
from django.contrib.auth.password_validation import validate_password

from . import correo_real
from .autenticacion import nombre_usuario_ocupado, normalizar_usuario
from .models import Persona, Rol
from .permisos import ADMIN, CONTADOR, PROPIETARIO

USUARIO_AYUDA = 'Con este nombre también puedes iniciar sesión (además de tu correo). No puede llevar «@».'
USUARIO_OCUPADO = 'Ese nombre de usuario ya está en uso. Elige otro.'


def limpiar_nombre_persona(valor, etiqueta):
    """Nombre o apellido de la persona (se guardan por separado, no como nombre completo): solo letras y espacios."""
    valor = ' '.join((valor or '').split())
    if not valor:
        raise forms.ValidationError(f'Escribe tu {etiqueta}.')
    if not all(letra.isalpha() or letra == ' ' for letra in valor):
        raise forms.ValidationError('Usa solo letras y espacios.')
    return valor


def limpiar_usuario(valor, excluir_pk=None):
    valor = normalizar_usuario(valor)
    if len(valor) < 3:
        raise forms.ValidationError('El nombre de usuario debe tener al menos 3 caracteres.')
    if '@' in valor:
        raise forms.ValidationError('El nombre de usuario no puede llevar «@» (así se distingue del correo).')
    if nombre_usuario_ocupado(valor, excluir_pk):
        raise forms.ValidationError(USUARIO_OCUPADO)
    return valor


def limpiar_correo(valor, actual=None):
    """Correo en minúsculas y comprobado (forma, no temporal, dominio que existe). Si no cambió respecto al guardado no se vuelve a revisar."""
    correo = (valor or '').strip().lower()
    if actual is not None and correo == (actual or '').strip().lower():
        return correo
    problema = correo_real.revisar(correo, dns=settings.SWGI_VERIFICAR_CORREO)
    if problema:
        raise forms.ValidationError(problema)
    return correo


def marcar_campos(form, **atributos):
    """Atributos HTML por campo; el navegador los usa para validar mientras se escribe (validacion-formularios.js)."""
    for nombre, attrs in atributos.items():
        if nombre in form.fields:
            form.fields[nombre].widget.attrs.update(attrs)


def validar_en_vivo():
    from django.urls import reverse
    return reverse('validar_cuenta')


class FormularioAcceso(forms.Form):
    identificador = forms.CharField(label='Correo o nombre de usuario', max_length=150,
                                    widget=forms.TextInput(attrs={'autocomplete': 'username', 'autocapitalize': 'none', 'spellcheck': 'false'}))
    password = forms.CharField(label='Contraseña', widget=forms.PasswordInput)


class FormularioRegistro(forms.Form):
    rol = forms.ChoiceField(label='Tipo de cuenta', choices=[('Propietario', 'Propietario'),
                          ('Contador/Asistente', 'Contador/asistente')], required=False, initial='Propietario')
    nombre = forms.CharField(label='Nombre', max_length=100)
    apellido = forms.CharField(label='Apellido', max_length=100)
    usuario = forms.CharField(label='Nombre de usuario', max_length=100, help_text=USUARIO_AYUDA)
    email = forms.EmailField(label='Correo electrónico', max_length=150)
    password = forms.CharField(label='Contraseña', widget=forms.PasswordInput,
                               help_text='Mínimo 8 caracteres; no use solo números ni una contraseña común.')
    password2 = forms.CharField(label='Repita la contraseña', widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        marcar_campos(self, nombre={'data-letras': '1', 'autocomplete': 'given-name'}, apellido={'data-letras': '1', 'autocomplete': 'family-name'},
                      usuario={'data-regla': 'usuario', 'data-validar-url': validar_en_vivo(), 'autocomplete': 'username'},
                      email={'data-regla': 'email', 'data-validar-url': validar_en_vivo(), 'autocomplete': 'email'},
                      password={'data-regla': 'clave', 'autocomplete': 'new-password'},
                      password2={'data-igual': 'password', 'autocomplete': 'new-password'})

    def clean_nombre(self):
        return limpiar_nombre_persona(self.cleaned_data['nombre'], 'nombre')

    def clean_apellido(self):
        return limpiar_nombre_persona(self.cleaned_data['apellido'], 'apellido')

    def clean_usuario(self):
        return limpiar_usuario(self.cleaned_data['usuario'])

    def clean_email(self):
        email = limpiar_correo(self.cleaned_data['email'])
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
    apellido = forms.CharField(label='Apellido', max_length=100)
    usuario = forms.CharField(label='Nombre de usuario', max_length=100, help_text=USUARIO_AYUDA)
    email = forms.EmailField(label='Correo electrónico', max_length=150)
    rol = forms.ModelChoiceField(label='Rol', queryset=Rol.objects.none())
    password = forms.CharField(label='Contraseña', widget=forms.PasswordInput, required=False,
                               help_text='Mínimo 8 caracteres. En edición, déjela vacía para no cambiarla.')

    def __init__(self, *args, usuario=None, bloquear_rol=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        # Solo los roles que inician sesión: Propietario, Contador/Asistente y Administrador del sistema.
        self.fields['rol'].queryset = Rol.objects.filter(nombre_roles__in=(PROPIETARIO, CONTADOR, ADMIN)).order_by('id')
        if bloquear_rol:
            self.fields['rol'].disabled = True
            self.fields['rol'].help_text = 'No puedes cambiar tu propio rol.'
        if usuario is None:
            self.fields['password'].required = True
        marcar_campos(self, nombre={'data-letras': '1'}, apellido={'data-letras': '1'}, usuario={'data-regla': 'usuario'},
                      email={'data-regla': 'email'}, password={'data-regla': 'clave', 'autocomplete': 'new-password'})

    def clean_nombre(self):
        return limpiar_nombre_persona(self.cleaned_data['nombre'], 'nombre')

    def clean_apellido(self):
        return limpiar_nombre_persona(self.cleaned_data['apellido'], 'apellido')

    def clean_usuario(self):
        return limpiar_usuario(self.cleaned_data['usuario'], self.usuario.pk if self.usuario else None)

    def clean_email(self):
        email = limpiar_correo(self.cleaned_data['email'], self.usuario.email_usuario if self.usuario else None)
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
    # El nombre y el apellido de la persona se guardan por separado (tabla personas); el nombre de usuario es el de la cuenta.
    nombre = forms.CharField(label='Nombre', max_length=100)
    apellido = forms.CharField(label='Apellido', max_length=100)
    usuario = forms.CharField(label='Nombre de usuario', max_length=100, help_text=USUARIO_AYUDA)
    email = forms.EmailField(label='Correo electrónico', max_length=150)
    actual = forms.CharField(label='Contraseña actual', widget=forms.PasswordInput, required=False)
    nueva = forms.CharField(label='Nueva contraseña (opcional)', widget=forms.PasswordInput, required=False)
    repetir = forms.CharField(label='Repite la nueva contraseña', widget=forms.PasswordInput, required=False)

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        marcar_campos(self, nombre={'data-letras': '1', 'autocomplete': 'given-name'}, apellido={'data-letras': '1', 'autocomplete': 'family-name'},
                      usuario={'data-regla': 'usuario', 'data-validar-url': validar_en_vivo(), 'autocomplete': 'username'},
                      email={'data-regla': 'email', 'data-validar-url': validar_en_vivo(), 'autocomplete': 'email',
                             'data-original': (usuario.email_usuario or '').lower()},
                      actual={'data-actual': '1', 'autocomplete': 'current-password'},
                      nueva={'data-regla': 'clave', 'autocomplete': 'new-password'},
                      repetir={'data-igual': 'nueva', 'autocomplete': 'new-password'})

    def clean_nombre(self):
        return limpiar_nombre_persona(self.cleaned_data['nombre'], 'nombre')

    def clean_apellido(self):
        return limpiar_nombre_persona(self.cleaned_data['apellido'], 'apellido')

    def clean_usuario(self):
        return limpiar_usuario(self.cleaned_data['usuario'], self.usuario.pk)

    def clean_email(self):
        email = limpiar_correo(self.cleaned_data['email'], self.usuario.email_usuario)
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
