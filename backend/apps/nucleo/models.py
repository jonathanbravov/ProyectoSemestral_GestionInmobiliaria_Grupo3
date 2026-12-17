"""Modelos del SWGI.

Generado a partir del script SQL db/Modelo_Fisico_PostgreSQL_Inmobiliaria.sql (modelo físico de referencia).
Todos los modelos son managed=False: Django NO crea ni altera estas tablas; el esquema lo crea el script SQL
(en Docker, al iniciar la base de datos por primera vez). Si se cambia una tabla, se cambia el script y este archivo.

Convención: el campo de clave primaria se llama `id` (columna id_<tabla>); las claves foráneas se llaman como la
columna sin el prefijo `id_` (p. ej. columna id_rol -> campo `rol`, atributo `rol_id`).
"""
import datetime
from decimal import Decimal

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone


class Rol(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_rol')
    nombre_roles = models.CharField(max_length=50)
    descripcion_roles = models.CharField(max_length=200, null=True, blank=True)

    class Meta:
        db_table = 'roles'
        managed = False

    def __str__(self):
        return self.nombre_roles


class Persona(models.Model):
    """Tabla personas: datos de identidad (CI/RUC, correo, nombre, apellido) de usuarios y de personas externas."""
    id = models.AutoField(primary_key=True, db_column='id_persona')
    ci_ruc = models.CharField(max_length=20, null=True, blank=True)
    email = models.CharField(max_length=150, null=True, blank=True)
    nombre_persona = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100, null=True, blank=True)

    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    class Meta:
        db_table = 'personas'
        managed = False

    def __str__(self):
        return f'{self.nombre_persona} {self.apellido or ""}'.strip()


class UsuarioManager(BaseUserManager):
    def create_user(self, email, password=None, nombre_usuario=None, ci_ruc=None, nombre=None, apellido=None, **extra):
        """Crea la persona (correo, nombre y apellido) y el usuario que la referencia. El correo se guarda en minúsculas.

        `nombre_usuario` es el nombre de la cuenta (usuarios); `nombre` y `apellido` son los de la persona. Si no se
        indica `nombre`, la persona toma el nombre de usuario (compatibilidad con cuentas creadas por comandos)."""
        if not email:
            raise ValueError('El correo es obligatorio')
        email = self.normalize_email(email).lower()
        nombre_usuario = nombre_usuario or nombre or email.split('@')[0]
        persona = Persona.objects.create(email=email, ci_ruc=ci_ruc or None, nombre_persona=nombre or nombre_usuario,
                                         apellido=apellido or None)
        usuario = self.model(persona=persona, nombre_usuario=nombre_usuario, **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario


class Usuario(AbstractBaseUser):
    """Tabla usuarios. La contraseña se guarda como hash de Django en la columna `contrasena`.
    El correo (con el que se inicia sesión) vive en la tabla personas (relación 1:1)."""
    id = models.AutoField(primary_key=True, db_column='id_usuario')
    rol = models.ForeignKey('Rol', db_column='id_rol', on_delete=models.PROTECT, related_name='+')
    persona = models.OneToOneField('Persona', db_column='id_persona', on_delete=models.PROTECT, related_name='+')
    nombre_usuario = models.CharField(max_length=100)
    password = models.CharField(max_length=255, db_column='contrasena')
    last_login = None  # la tabla no tiene esa columna

    objects = UsuarioManager()
    USERNAME_FIELD = 'nombre_usuario'  # el inicio de sesión usa el correo mediante apps.nucleo.autenticacion.CorreoBackend
    REQUIRED_FIELDS = []

    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    motivo_desactivacion = models.CharField(max_length=200, null=True, blank=True)
    class Meta:
        db_table = 'usuarios'
        managed = False

    @property
    def is_active(self):
        """Una cuenta desactivada por el administrador no inicia sesión ni conserva la sesión abierta."""
        if self.pk is None:
            return True
        if not hasattr(self, '_swgi_activa'):
            from .permisos import ROLES
            from .registros import cuenta_desactivada
            # Solo los tres roles internos inician sesión (RF-42); una cuenta antigua de otro rol queda inactiva.
            self._swgi_activa = self.rol.nombre_roles in ROLES and not cuenta_desactivada(self.pk)
        return self._swgi_activa

    @property
    def email_usuario(self):
        return self.persona.email

    def __str__(self):
        return self.nombre_usuario

    def get_full_name(self):
        return self.nombre_usuario

    def get_short_name(self):
        return self.nombre_usuario



class AccionAuditoria(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_accion')
    auditoria = models.ForeignKey('Auditoria', db_column='id_auditoria', on_delete=models.PROTECT, related_name='+')
    accion = models.CharField(max_length=50)

    class Meta:
        db_table = 'accion_auditorias'
        managed = False

    def __str__(self):
        return f'AccionAuditoria {self.pk}'


class AdministradorExterno(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_administrador_externo')
    # La columna se llama id_usuario_externo en el modelo lógico y referencia a usuarios_externos.id_externo.
    usuario_externo = models.OneToOneField('UsuarioExterno', db_column='id_usuario_externo', on_delete=models.PROTECT, related_name='+')

    class Meta:
        db_table = 'administradores_externos'
        managed = False

    def __str__(self):
        return str(self.usuario_externo)


class Auditoria(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_auditoria')
    usuario = models.ForeignKey('Usuario', db_column='id_usuario', on_delete=models.PROTECT, related_name='+')
    descripcion_auditoria = models.TextField(null=True, blank=True)
    fecha_cambio = models.DateTimeField(default=timezone.now)

    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    tabla_afectada = models.CharField(max_length=80, null=True, blank=True)
    id_registro = models.IntegerField(null=True, blank=True)
    class Meta:
        db_table = 'auditorias'
        managed = False

    def __str__(self):
        return f'Auditoria {self.pk}'


class Categoria(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_categoria')
    nombre_categoria = models.CharField(max_length=80)
    descripcion_categoria = models.CharField(max_length=200, null=True, blank=True)
    entidad_categoria = models.CharField(max_length=20)

    class Meta:
        db_table = 'categorias'
        managed = False

    def __str__(self):
        return self.nombre_categoria


class Comision(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_comision')
    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+')
    informe = models.OneToOneField('InformeMensual', db_column='id_informe', on_delete=models.PROTECT, related_name='+')
    contrato_administracion = models.ForeignKey('ContratoAdministracion', db_column='id_contrato_administracion', on_delete=models.PROTECT, related_name='+')
    importe_comision = models.DecimalField(max_digits=14, decimal_places=2)
    importe_restante = models.DecimalField(max_digits=14, decimal_places=2)
    porcentaje_aplicado = models.DecimalField(max_digits=5, decimal_places=2)

    porcentaje = models.ForeignKey('PorcentajeComision', db_column='id_porcentaje', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    class Meta:
        db_table = 'comisiones'
        managed = False

    def __str__(self):
        return f'Comision {self.pk}'


class ContratoAdministracion(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_contrato_administracion')
    contrato = models.OneToOneField('Contrato', db_column='id_contrato', on_delete=models.PROTECT, related_name='+')
    administrador_externo = models.ForeignKey('AdministradorExterno', db_column='id_administrador_externo', on_delete=models.PROTECT, related_name='+')
    penalizacion = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    porcentaje_comision = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        db_table = 'contrato_administracion'
        managed = False

    def __str__(self):
        return f'ContratoAdministracion {self.pk}'


class ContratoArrendamiento(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_contrato_arrendamiento')
    contrato = models.OneToOneField('Contrato', db_column='id_contrato', on_delete=models.PROTECT, related_name='+')
    inquilino = models.ForeignKey('Inquilino', db_column='id_inquilino', on_delete=models.PROTECT, related_name='+')
    garantia = models.DecimalField(max_digits=14, decimal_places=2)
    pago_mensual = models.DecimalField(max_digits=14, decimal_places=2)
    dia_pago = models.SmallIntegerField()

    class Meta:
        db_table = 'contrato_arrendamiento'
        managed = False

    def __str__(self):
        return f'ContratoArrendamiento {self.pk}'


class Contrato(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_contrato')
    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+')
    documento = models.ForeignKey('Documento', db_column='id_documento', on_delete=models.PROTECT, related_name='+')
    contrato_renueva = models.ForeignKey('self', db_column='id_contrato_renueva', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    fecha_firma = models.DateField()
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    dias_alerta = models.IntegerField(null=True, blank=True)
    renueva = models.BooleanField(default=False)
    salida_justificada = models.BooleanField(null=True, blank=True)

    salida_justificada = models.BooleanField(null=True)
    fecha_salida = models.DateField(null=True)
    motivo_salida = models.TextField(null=True)
    penalidad_aplicada = models.DecimalField(max_digits=14, decimal_places=2, null=True)
    class Meta:
        db_table = 'contratos'
        managed = False

    def __str__(self):
        return f'Contrato {self.pk}'


class Documento(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_documento')
    propiedad = models.ForeignKey('Propiedad', db_column='id_propiedad', on_delete=models.PROTECT, related_name='+')
    fecha_carga = models.DateTimeField(default=timezone.now)
    ruta = models.CharField(max_length=500)
    tamano = models.BigIntegerField()

    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    numero_documento = models.CharField(max_length=50, null=True, blank=True)
    class Meta:
        db_table = 'documentos'
        managed = False

    def __str__(self):
        return f'Documento {self.pk}'


class Estado(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_estado')
    nombre_estado = models.CharField(max_length=50)
    entidad_estados = models.CharField(max_length=20)
    descripcion_estado = models.CharField(max_length=200, null=True, blank=True)

    class Meta:
        db_table = 'estados'
        managed = False

    def __str__(self):
        return self.nombre_estado


class FacturaAdministrador(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_factura')
    administrador_externo = models.ForeignKey('AdministradorExterno', db_column='id_administrador_externo', on_delete=models.PROTECT, related_name='+')
    documento = models.ForeignKey('Documento', db_column='id_documento', on_delete=models.PROTECT, related_name='+')
    numero_factura = models.CharField(max_length=50)
    fecha_emision = models.DateField()
    importe_facturas = models.DecimalField(max_digits=14, decimal_places=2)

    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    comision = models.ForeignKey('Comision', db_column='id_comision', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    class Meta:
        db_table = 'facturas_administrador'
        managed = False

    def __str__(self):
        return f'FacturaAdministrador {self.pk}'


class HistorialInventario(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_historial_inventario')
    item = models.ForeignKey('ItemInventario', db_column='id_item', on_delete=models.PROTECT, related_name='+')
    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+')
    usuario = models.ForeignKey('Usuario', db_column='id_usuario', on_delete=models.PROTECT, related_name='+')
    fecha_cambio = models.DateTimeField(default=timezone.now)
    observaciones_historial = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'historial_inventario'
        managed = False

    def __str__(self):
        return f'HistorialInventario {self.pk}'


class InformeMensual(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_informe')
    plataforma = models.ForeignKey('Plataforma', db_column='id_plataforma', on_delete=models.PROTECT, related_name='+')
    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+')
    periodo = models.ForeignKey('PeriodoMensual', db_column='id_periodo', on_delete=models.PROTECT, related_name='+')
    administrador_externo = models.ForeignKey('AdministradorExterno', db_column='id_administrador_externo', on_delete=models.PROTECT, related_name='+')
    documento = models.ForeignKey('Documento', db_column='id_documento', on_delete=models.PROTECT, related_name='+')
    propiedad = models.ForeignKey('Propiedad', db_column='id_propiedad', on_delete=models.PROTECT, related_name='+')
    fecha_generacion = models.DateField(default=datetime.date.today)
    ingresos_brutos = models.DecimalField(max_digits=14, decimal_places=2)

    movimiento = models.ForeignKey('MovimientoFinanciero', db_column='id_movimiento', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    class Meta:
        db_table = 'informes_mensuales'
        managed = False

    def __str__(self):
        return f'InformeMensual {self.pk}'


class Inquilino(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_inquilino')
    usuario_externo = models.OneToOneField('UsuarioExterno', db_column='id_externo', on_delete=models.PROTECT, related_name='+')

    class Meta:
        db_table = 'inquilinos'
        managed = False

    def __str__(self):
        return str(self.usuario_externo)


class ItemInventario(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_item')
    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+')
    propiedad = models.ForeignKey('Propiedad', db_column='id_propiedad', on_delete=models.PROTECT, related_name='+')
    categoria = models.ForeignKey('Categoria', db_column='id_categoria', on_delete=models.PROTECT, related_name='+')
    item_remplazo = models.ForeignKey('self', db_column='id_item_remplazo', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    descripcion_item = models.CharField(max_length=250)
    observaciones_item = models.TextField(null=True, blank=True)
    cantidad = models.IntegerField()
    valor_unitario = models.DecimalField(max_digits=14, decimal_places=2)
    fecha_registro = models.DateField(default=datetime.date.today)
    # Columna items_inventario.fecha_incorporacion (antes se guardaba como evento de auditoría).
    fecha_incorporacion = models.DateField(default=datetime.date.today)

    fecha_adquisicion = models.DateField(null=True, blank=True)
    item_origen = models.ForeignKey('self', db_column='id_item_origen', on_delete=models.PROTECT, related_name='+', null=True, blank=True)

    class Meta:
        db_table = 'items_inventario'
        managed = False

    def __str__(self):
        return self.descripcion_item


class ModalidadRenta(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_modalidad')
    nombre_modalidad = models.CharField(max_length=50)

    class Meta:
        db_table = 'modalidad_renta'
        managed = False

    def __str__(self):
        return self.nombre_modalidad


class MovimientoFinanciero(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_movimiento')
    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+')
    periodo = models.ForeignKey('PeriodoMensual', db_column='id_periodo', on_delete=models.PROTECT, related_name='+')
    propiedad = models.ForeignKey('Propiedad', db_column='id_propiedad', on_delete=models.PROTECT, related_name='+')
    categoria = models.ForeignKey('Categoria', db_column='id_categoria', on_delete=models.PROTECT, related_name='+')
    documento = models.ForeignKey('Documento', db_column='id_documento', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    tipo_movimiento = models.CharField(max_length=10)
    descripcion_movimiento = models.CharField(max_length=250, null=True, blank=True)
    fecha_efectiva = models.DateField()
    fecha_anulacion = models.DateTimeField(null=True, blank=True)
    motivo_anulacion = models.CharField(max_length=250, null=True, blank=True)
    monto = models.DecimalField(max_digits=14, decimal_places=2)

    usuario_anula = models.ForeignKey('Usuario', db_column='id_usuario_anula', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    class Meta:
        db_table = 'movimientos_financieros'
        managed = False

    def __str__(self):
        return f'MovimientoFinanciero {self.pk}'


class PagoArrendamiento(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_pago_arrendamiento')
    movimiento = models.OneToOneField('MovimientoFinanciero', db_column='id_movimiento', on_delete=models.PROTECT, related_name='+')
    contrato_arrendamiento = models.ForeignKey('ContratoArrendamiento', db_column='id_contrato_arrendamiento', on_delete=models.PROTECT, related_name='+')
    numero_recibo = models.CharField(max_length=30)
    fecha_pago = models.DateField()
    importe_pagado = models.DecimalField(max_digits=14, decimal_places=2)

    saldo_aplicado = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    reembolso = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    class Meta:
        db_table = 'pago_arrendamiento'
        managed = False

    def __str__(self):
        return f'PagoArrendamiento {self.pk}'


class PagoComision(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_pago_comision')
    movimiento = models.OneToOneField('MovimientoFinanciero', db_column='id_movimiento', null=True, on_delete=models.PROTECT, related_name='+')
    factura = models.OneToOneField('FacturaAdministrador', db_column='id_factura', on_delete=models.PROTECT, related_name='+')
    comision = models.OneToOneField('Comision', db_column='id_comision', on_delete=models.PROTECT, related_name='+')
    fecha_desembolso = models.DateField(null=True)
    importe_pago = models.DecimalField(max_digits=14, decimal_places=2)

    saldo_aplicado = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    class Meta:
        db_table = 'pago_comision'
        managed = False

    def __str__(self):
        return f'PagoComision {self.pk}'


class PeriodoMensual(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_periodo')
    anio = models.SmallIntegerField()
    mes = models.SmallIntegerField()

    class Meta:
        db_table = 'periodos_mensuales'
        managed = False

    def __str__(self):
        return f'{self.anio}-{self.mes:02d}'


class Plataforma(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_plataforma')
    nombre_plataforma = models.CharField(max_length=80)

    class Meta:
        db_table = 'plataformas'
        managed = False

    def __str__(self):
        return self.nombre_plataforma


class PropiedadModalidadRenta(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_propiedad_modalidad')
    modalidad = models.ForeignKey('ModalidadRenta', db_column='id_modalidad', on_delete=models.PROTECT, related_name='+')
    propiedad = models.ForeignKey('Propiedad', db_column='id_propiedad', on_delete=models.PROTECT, related_name='+')
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'propiedad_modalidad_renta'
        managed = False

    def __str__(self):
        return f'PropiedadModalidadRenta {self.pk}'


class Propiedad(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_propiedad')
    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+')
    tipo_inmueble = models.ForeignKey('TipoInmueble', db_column='id_tipo_inmueble', on_delete=models.PROTECT, related_name='+')
    usuario = models.ForeignKey('Usuario', db_column='id_usuario', on_delete=models.PROTECT, related_name='+')
    nombre_propiedad = models.CharField(max_length=120)
    descripcion_propiedad = models.TextField(null=True, blank=True)
    provincia = models.CharField(max_length=80, null=True, blank=True)
    ciudad = models.CharField(max_length=80, null=True, blank=True)
    parroquia = models.CharField(max_length=80, null=True, blank=True)
    calle_principal = models.CharField(max_length=120, null=True, blank=True)
    calle_secundaria = models.CharField(max_length=120, null=True, blank=True)
    direccion = models.CharField(max_length=250, null=True, blank=True)
    # Número de predio o clave catastral. Se guarda como 'PREDIO:<valor>' o 'CATASTRAL:<valor>'
    # para conservar cuál de las dos opciones eligió el usuario.
    identificador = models.CharField(max_length=60, null=True, blank=True)

    TIPOS_IDENTIFICADOR = {'predio': ('PREDIO', 'Número de predio'),
                           'clave_catastral': ('CATASTRAL', 'Clave catastral')}

    @staticmethod
    def componer_identificador(tipo, valor):
        valor = (valor or '').strip()
        if not valor or tipo not in Propiedad.TIPOS_IDENTIFICADOR:
            return None
        return f'{Propiedad.TIPOS_IDENTIFICADOR[tipo][0]}:{valor}'

    @property
    def tipo_identificador(self):
        """'predio', 'clave_catastral' o None."""
        prefijo = (self.identificador or '').split(':', 1)[0]
        for tipo, (codigo, _) in self.TIPOS_IDENTIFICADOR.items():
            if prefijo == codigo and ':' in (self.identificador or ''):
                return tipo
        return 'predio' if self.identificador else None

    @property
    def valor_identificador(self):
        texto = self.identificador or ''
        if self.tipo_identificador and ':' in texto and texto.split(':', 1)[0] in ('PREDIO', 'CATASTRAL'):
            return texto.split(':', 1)[1]
        return texto

    @property
    def etiqueta_identificador(self):
        tipo = self.tipo_identificador
        return self.TIPOS_IDENTIFICADOR[tipo][1] if tipo else 'Identificador'

    class Meta:
        db_table = 'propiedades'
        managed = False

    def __str__(self):
        return self.nombre_propiedad


class ResumenMensual(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_resumen')
    propiedad = models.ForeignKey('Propiedad', db_column='id_propiedad', on_delete=models.PROTECT, related_name='+')
    periodo = models.ForeignKey('PeriodoMensual', db_column='id_periodo', on_delete=models.PROTECT, related_name='+')
    total_ingresos = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    total_comisiones = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    total_egresos = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    utilidad_neta = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    ingresos_saldos = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))
    fecha_generacion = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'resumenes_mensuales'
        managed = False

    def __str__(self):
        return f'ResumenMensual {self.pk}'


class SaldoFavor(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_saldo')
    pago_arrendamiento = models.OneToOneField('PagoArrendamiento', db_column='id_pago_arrendamiento', null=True, on_delete=models.PROTECT, related_name='+')
    importe_favor = models.DecimalField(max_digits=14, decimal_places=2)
    importe_aplicado = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0'))

    pago_comision = models.ForeignKey('PagoComision', db_column='id_pago_comision', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    class Meta:
        db_table = 'saldos_favor'
        managed = False

    def __str__(self):
        return f'SaldoFavor {self.pk}'


class TelefonoUsuarioExterno(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_telefono')
    persona = models.ForeignKey('Persona', db_column='id_persona', on_delete=models.PROTECT, related_name='+')
    telefono = models.CharField(max_length=20)

    class Meta:
        db_table = 'telefonos_usuarios_externos'
        managed = False

    def __str__(self):
        return f'TelefonoUsuarioExterno {self.pk}'


class TipoInmueble(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_tipo_inmueble')
    nombre_tipo = models.CharField(max_length=50)
    descripcion_inmueble = models.CharField(max_length=200, null=True, blank=True)

    class Meta:
        db_table = 'tipos_inmueble'
        managed = False

    def __str__(self):
        return self.nombre_tipo


class UsuarioExterno(models.Model):
    """Persona externa (inquilino o administrador externo). Sus datos de identidad están en `persona` (1:1)."""
    id = models.AutoField(primary_key=True, db_column='id_externo')
    persona = models.OneToOneField('Persona', db_column='id_persona', on_delete=models.PROTECT, related_name='+')

    usuario_registro = models.ForeignKey('Usuario', db_column='id_usuario_registro', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    class Meta:
        db_table = 'usuarios_externos'
        managed = False

    def __str__(self):
        return str(self.persona)


class Visita(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_visita')
    usuario = models.ForeignKey('Usuario', db_column='id_usuario', on_delete=models.PROTECT, related_name='+')
    propiedad = models.ForeignKey('Propiedad', db_column='id_propiedad', on_delete=models.PROTECT, related_name='+')
    fecha_visita = models.DateField()
    observaciones_visitas = models.TextField(null=True, blank=True)

    es_cierre = models.BooleanField(default=False)
    class Meta:
        db_table = 'visitas'
        managed = False

    def __str__(self):
        return f'Visita {self.pk}'



class CierrePeriodo(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_cierre')
    periodo = models.ForeignKey('PeriodoMensual', db_column='id_periodo', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    propietario = models.ForeignKey('Usuario', db_column='id_propietario', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    usuario_cierre = models.ForeignKey('Usuario', db_column='id_usuario_cierre', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    fecha_cierre = models.DateField()

    class Meta:
        db_table = 'cierres_periodo'
        managed = False


class PorcentajeComision(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_porcentaje')
    porcentaje = models.DecimalField(max_digits=5, decimal_places=2)
    descripcion_porcentaje = models.TextField(null=True)
    fecha_vigencia_desde = models.DateField(default=datetime.date.today)
    fecha_vigencia_hasta = models.DateField(null=True)

    class Meta:
        db_table = 'porcentajes_comision'
        managed = False


class AccesoUsuario(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_acceso')
    otorga = models.ForeignKey('Usuario', db_column='id_usuario_otorga', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    recibe = models.ForeignKey('Usuario', db_column='id_usuario_recibe', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    fecha_otorgado = models.DateTimeField(default=timezone.now)
    fecha_revocado = models.DateTimeField(null=True)

    class Meta:
        db_table = 'accesos_usuario'
        managed = False


class Reposicion(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_reposicion')
    item = models.ForeignKey('ItemInventario', db_column='id_item', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    item_repone = models.ForeignKey('ItemInventario', db_column='id_item_repone', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    movimiento = models.ForeignKey('MovimientoFinanciero', db_column='id_movimiento', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    cantidad_repuesta = models.PositiveIntegerField()
    fecha_reposicion = models.DateTimeField(default=timezone.now)
    observaciones_reposicion = models.TextField(null=True)

    class Meta:
        db_table = 'reposiciones'
        managed = False


class Soporte(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_soporte')
    usuario_solicita = models.ForeignKey('Usuario', db_column='id_usuario_solicita', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    usuario_atiende = models.ForeignKey('Usuario', db_column='id_usuario_atiende', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    categoria = models.ForeignKey('Categoria', db_column='id_categoria', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    estado = models.ForeignKey('Estado', db_column='id_estado', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    asunto_soporte = models.TextField(null=True)
    descripcion_soporte = models.TextField(null=True)
    respuesta_soporte = models.TextField(null=True)
    fecha_solicitud = models.DateTimeField(default=timezone.now)
    fecha_resolucion = models.DateTimeField(null=True)
    catalogo_soporte = models.CharField(max_length=80,null=True)
    opcion_solicitada = models.CharField(max_length=50,null=True)
    correo_enviado = models.BooleanField(default=False)

    class Meta:
        db_table = 'soporte'
        managed = False


class Devolucion(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_devolucion')
    pago_arrendamiento = models.ForeignKey('PagoArrendamiento', db_column='id_pago_arrendamiento', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    pago_comision = models.ForeignKey('PagoComision', db_column='id_pago_comision', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    movimiento = models.ForeignKey('MovimientoFinanciero', db_column='id_movimiento', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    importe_devuelto = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    fecha_devolucion = models.DateField()
    motivo_devolucion = models.TextField(null=True)

    class Meta:
        db_table = 'devoluciones'
        managed = False


class AvisoContrato(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_aviso_contrato')
    contrato = models.ForeignKey('Contrato', db_column='id_contrato', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    etapa_aviso = models.CharField(max_length=50)
    fecha_envio = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'avisos_contrato'
        managed = False


class AplicacionSaldo(models.Model):
    id = models.AutoField(primary_key=True, db_column='id_aplicacion')
    saldo = models.ForeignKey('SaldoFavor', db_column='id_saldo', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    pago_arrendamiento = models.ForeignKey('PagoArrendamiento', db_column='id_pago_arrendamiento', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    pago_comision = models.ForeignKey('PagoComision', db_column='id_pago_comision', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    fecha_aplicacion = models.DateField()
    importe_aplicado = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        db_table = 'aplicaciones_saldo'
        managed = False
