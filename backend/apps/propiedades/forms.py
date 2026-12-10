
from django.utils.timezone import localdate

from . import identificadores
from .territorio import ECUADOR

from django import forms

from apps.nucleo.models import Estado, ModalidadRenta, Propiedad, TipoInmueble, Usuario
from apps.nucleo.permisos import PROPIETARIO
from apps.nucleo.registros import cuentas_desactivadas

# Campos de dirección que no pueden repetir el mismo texto (sin distinguir mayúsculas y minúsculas).
CAMPOS_DIRECCION = (('calle_principal', 'la calle principal'), ('calle_secundaria', 'la calle secundaria'),
                    ('direccion', 'la referencia'))


def normalizar_texto(valor):
    """'  Av.  Amazonas ' -> 'av. amazonas' (ignora mayúsculas, minúsculas y espacios repetidos)."""
    return ' '.join((valor or '').split()).casefold()


class FormularioPropiedad(forms.ModelForm):
    tipo_identificador = forms.ChoiceField(
        label='Identificador del predio', widget=forms.RadioSelect, required=False,
        choices=[(clave, etiqueta) for clave, (_, etiqueta) in Propiedad.TIPOS_IDENTIFICADOR.items()],
        help_text='Primero elige si registrarás el número de predio o la clave catastral.')
    identificador = forms.CharField(label='Número de predio o clave catastral', required=False, max_length=identificadores.LARGO_MAXIMO)
    modalidad = forms.ModelChoiceField(label='Modalidad de renta', queryset=ModalidadRenta.objects.none(), required=False)
    modalidad_desde = forms.DateField(label='Modalidad vigente desde', required=False, initial=localdate,
                                      widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    propietario = forms.ModelChoiceField(label='Propietario', queryset=Usuario.objects.none(), required=False,
                                         help_text='La propiedad queda a nombre de este propietario; el administrador no la elimina ni la reasigna después.')

    class Meta:
        model = Propiedad
        fields = ['nombre_propiedad', 'tipo_inmueble', 'estado', 'descripcion_propiedad', 'provincia', 'ciudad',
                  'parroquia', 'calle_principal', 'calle_secundaria', 'direccion']
        labels = {'nombre_propiedad': 'Nombre de la propiedad', 'tipo_inmueble': 'Tipo de inmueble', 'estado': 'Estado',
                  'descripcion_propiedad': 'Descripción', 'provincia': 'Provincia', 'ciudad': 'Ciudad / cantón',
                  'parroquia': 'Parroquia', 'calle_principal': 'Calle principal', 'calle_secundaria': 'Calle secundaria',
                  'direccion': 'Referencia'}
        widgets = {'descripcion_propiedad': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, creando=False, con_propietario=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.creando = creando
        self.field_order = ['propietario', *self.Meta.fields, 'tipo_identificador', 'identificador', 'modalidad', 'modalidad_desde']
        if not self.is_bound and self.instance.pk and self.instance.identificador:
            self.initial.setdefault('tipo_identificador', self.instance.tipo_identificador)
            self.initial.setdefault('identificador', self.instance.valor_identificador)
        self.order_fields(self.field_order)
        provincia = self.data.get('provincia') if self.is_bound else self.initial.get('provincia')
        ciudad = self.data.get('ciudad') if self.is_bound else self.initial.get('ciudad')
        opciones = {'provincia': ECUADOR, 'ciudad': ECUADOR.get(provincia, {}),
                    'parroquia': ECUADOR.get(provincia, {}).get(ciudad, ())}
        for nombre, valores in opciones.items():
            vigente = getattr(self.instance, nombre, None)
            validos = sorted(valores)
            if self.instance.pk and vigente and vigente not in validos:
                validos.append(vigente)
            campo = self.fields[nombre]
            campo.widget = forms.Select(choices=[('', '---------'), *((v, v) for v in validos)],
                                        attrs={'data-territorio': nombre})
        # El formato depende del tipo elegido (número de predio o clave catastral): el navegador lo aplica al cambiar el tipo
        # con la misma tabla que usa el servidor (identificadores.FORMATOS).
        tipo_actual = self.data.get('tipo_identificador') if self.is_bound else self.initial.get('tipo_identificador')
        self.fields['identificador'].widget.attrs.update({'data-identificador': '1', 'inputmode': 'numeric', 'autocomplete': 'off',
                                                          'data-formatos': identificadores.formatos_para_la_pantalla()})
        if tipo_actual in identificadores.FORMATOS:
            formato = identificadores.FORMATOS[tipo_actual]
            self.fields['identificador'].widget.attrs.update({'data-patron': formato['patron'], 'title': formato['ayuda']})
        if self.instance.pk and self.instance.identificador:
            # Un identificador antiguo que no se toca se conserva (igual que en el servidor): el navegador no lo marca como error.
            self.fields['identificador'].widget.attrs.update({'data-original': self.instance.valor_identificador,
                                                              'data-tipo-original': self.instance.tipo_identificador})
        for nombre, _ in CAMPOS_DIRECCION:
            self.fields[nombre].widget.attrs['data-distinto'] = 'direccion'
        if creando:
            self.fields['tipo_identificador'].required = True
            self.fields['identificador'].required = True
            self.fields['provincia'].required = True
            self.fields['ciudad'].required = True
            self.fields['parroquia'].required = True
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
        if creando and con_propietario:
            # El administrador registra la propiedad a nombre de un propietario con cuenta activa.
            self.fields['propietario'].required = True
            self.fields['propietario'].queryset = (Usuario.objects.select_related('persona').filter(rol__nombre_roles=PROPIETARIO)
                                                   .exclude(pk__in=cuentas_desactivadas()).order_by('persona__nombre_persona', 'persona__apellido', 'pk'))
            self.fields['propietario'].label_from_instance = lambda u: f'{u.persona} — {u.persona.email}'
            self.fields['propietario'].empty_label = 'Elige al propietario…'
        else:
            del self.fields['propietario']

    def clean_modalidad_desde(self):
        fecha = self.cleaned_data['modalidad_desde']
        if fecha and fecha > localdate():
            raise forms.ValidationError('La modalidad inicial no puede empezar en el futuro. Usa el cambio programado cuando corresponda.')
        return fecha

    def clean(self):
        datos = super().clean()
        provincia, ciudad, parroquia = (datos.get(k) for k in ('provincia', 'ciudad', 'parroquia'))
        ubicacion = (provincia, ciudad, parroquia)
        anterior = tuple(getattr(self.instance, k) or '' for k in ('provincia', 'ciudad', 'parroquia'))
        # Los registros históricos se pueden editar conservando su ubicación previa.
        if ubicacion != anterior or self.creando:
            if provincia and provincia not in ECUADOR:
                self.add_error('provincia', 'Selecciona una provincia de Ecuador.')
            if ciudad and ciudad not in ECUADOR.get(provincia, {}):
                self.add_error('ciudad', 'Selecciona un cantón de esta provincia.')
            if parroquia and parroquia not in ECUADOR.get(provincia, {}).get(ciudad, ()):
                self.add_error('parroquia', 'Selecciona una parroquia de este cantón.')
            if not self.creando and any(ubicacion) and not all(ubicacion):
                self.add_error(None, 'Selecciona provincia, cantón y parroquia.')
        tipo, valor = datos.get('tipo_identificador'), (datos.get('identificador') or '').strip()
        datos['identificador'] = valor
        if valor and not tipo and 'tipo_identificador' not in self.errors:
            self.add_error('tipo_identificador', 'Elige si el valor es un número de predio o una clave catastral.')
        if tipo and not valor and 'identificador' not in self.errors:
            etiqueta = Propiedad.TIPOS_IDENTIFICADOR[tipo][1].lower()
            self.add_error('identificador', f'Ingresa el {etiqueta}.' if tipo == 'predio' else f'Ingresa la {etiqueta}.')
        # Un identificador histórico que no se toca se conserva aunque no cumpla el formato actual.
        sin_cambios = bool(self.instance.pk and tipo == self.instance.tipo_identificador and valor == self.instance.valor_identificador)
        error_formato = None if sin_cambios else identificadores.validar(tipo, valor)
        if error_formato and 'identificador' not in self.errors:
            self.add_error('identificador', error_formato)
        # Calle principal, calle secundaria y referencia no pueden tener el mismo texto.
        vistos = {}
        for nombre, etiqueta in CAMPOS_DIRECCION:
            texto = normalizar_texto(datos.get(nombre))
            if not texto:
                continue
            if texto in vistos:
                self.add_error(nombre, f'No puede ser igual a {vistos[texto]}.')
            else:
                vistos[texto] = etiqueta
        if self.creando and not datos.get('modalidad_desde'):
            datos['modalidad_desde'] = localdate()
        return datos

    def save(self, commit=True):
        propiedad = super().save(commit=False)
        datos = self.cleaned_data
        propiedad.identificador = Propiedad.componer_identificador(datos.get('tipo_identificador'), datos.get('identificador'))
        if commit:
            propiedad.save()
        return propiedad


class FormularioCambioModalidad(forms.Form):
    ACCIONES = [('programar', 'Cambio ordinario: rige desde el primer día del mes siguiente'),
                ('corregir', 'Corrección inmediata de un error')]
    # Condición que se muestra bajo la opción, resaltada con un ícono de información (ver nucleo/_campos.html).
    NOTAS_ACCIONES = {'corregir': 'Disponible solo cuando la propiedad no tenga contratos ni movimientos financieros.'}
    modalidad = forms.ModelChoiceField(label='Nueva modalidad', queryset=ModalidadRenta.objects.none())
    accion = forms.ChoiceField(label='Tipo de cambio', choices=ACCIONES, widget=forms.RadioSelect, initial='programar')

    def __init__(self, *args, modalidad_actual=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['modalidad'].queryset = ModalidadRenta.objects.exclude(pk=modalidad_actual).order_by('id')
        self.fields['accion'].notas = self.NOTAS_ACCIONES
