"""Control de acceso por rol (RF-11, RF-42, RNF-01).

Matriz basada en el SRS (§ roles): 
- Propietario: gestiona sus propiedades, contratos, movimientos y reportes.
- Contador/Asistente: carga comprobantes, facturas y contratos; NO modifica propiedades ni comisiones.
- Administrador del sistema: gestiona usuarios y roles, consulta todas las propiedades y puede registrarlas a nombre de un
  propietario, editarlas y cambiar su modalidad con las mismas reglas del propietario (nadie elimina propiedades).
- Administrador externo: rol de cuenta que asigna el Administrador del sistema desde Usuarios y roles. Sus permisos
  finales aún no están definidos: puede iniciar sesión y ver su inicio, pero no consulta propiedades, contratos ni
  movimientos hasta que se le asignen permisos en PERMISOS.

El contador trabaja con el propietario autorizado que seleccionó en la sesión.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

PROPIETARIO = 'Propietario'
CONTADOR = 'Contador/Asistente'
ADMIN = 'Administrador del sistema'
ADMIN_EXTERNO = 'Administrador externo'
# Roles que el Administrador del sistema puede asignar en crear/editar usuario (todos los del catálogo `roles`).
ROLES = (PROPIETARIO, CONTADOR, ADMIN, ADMIN_EXTERNO)

PERMISOS = {
    # clave: roles autorizados
    'propiedades.ver': {PROPIETARIO, CONTADOR, ADMIN},
    'propiedades.editar': {PROPIETARIO, ADMIN},
    'personas.ver': {PROPIETARIO, CONTADOR},
    'personas.editar': {PROPIETARIO, CONTADOR},
    'contratos.ver': {PROPIETARIO, CONTADOR},
    'contratos.cargar': {PROPIETARIO, CONTADOR},
    'movimientos.ver': {PROPIETARIO, CONTADOR},
    'movimientos.registrar': {PROPIETARIO, CONTADOR},
    'movimientos.anular': {PROPIETARIO, CONTADOR},
    'inventario.ver': {PROPIETARIO, CONTADOR},
    'inventario.editar': {PROPIETARIO, CONTADOR},
    'visitas.registrar': {PROPIETARIO},
    'plataformas.editar': {PROPIETARIO, CONTADOR},
    'terminaciones.registrar': {PROPIETARIO},
    'informes.cargar': {PROPIETARIO, CONTADOR},
    'comisiones.gestionar': {PROPIETARIO},           # el contador no modifica comisiones
    'reportes.ver': {PROPIETARIO, CONTADOR},
    'periodos.cerrar': {PROPIETARIO},
    'usuarios.gestionar': {ADMIN},
    'catalogos.gestionar': {ADMIN},
    'soporte.usar': {PROPIETARIO, CONTADOR},
    'soporte.atender': {ADMIN},
    'documentos.descargar': {PROPIETARIO, CONTADOR},
}


def nombre_rol(usuario):
    if not getattr(usuario, 'is_authenticated', False):
        return None
    return usuario.rol.nombre_roles


def tiene_permiso(usuario, clave):
    rol = nombre_rol(usuario)
    return rol is not None and rol in PERMISOS.get(clave, set())


def permiso_requerido(clave):
    """Decorador: no autenticado -> acceso; autenticado sin permiso -> 403 (RNF-01: se deniega el 100 %)."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not tiene_permiso(request.user, clave):
                raise PermissionDenied
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


def propiedades_visibles(usuario):
    """Propiedades que el usuario puede consultar."""
    from .models import Propiedad
    if nombre_rol(usuario) == PROPIETARIO:
        return Propiedad.objects.filter(usuario=usuario)
    if nombre_rol(usuario) == CONTADOR:
        return Propiedad.objects.filter(usuario_id=propietario_activo(usuario))
    if nombre_rol(usuario) == ADMIN:
        return Propiedad.objects.all()
    return Propiedad.objects.none()


def propietarios_autorizados(usuario):
    from .models import Usuario
    from .registros import propietarios_de_contador
    return Usuario.objects.filter(
        rol__nombre_roles=PROPIETARIO, pk__in=propietarios_de_contador(usuario.pk),
    ).select_related('persona').order_by('nombre_usuario', 'pk')


def propietario_activo(usuario):
    if nombre_rol(usuario) == PROPIETARIO:
        return usuario.pk
    return getattr(usuario, 'propietario_contable_id', None)


def ambito_contable(get_response):
    def middleware(request):
        if nombre_rol(request.user) == CONTADOR:
            pk = request.session.get('propietario_contable_id')
            if pk and propietarios_autorizados(request.user).filter(pk=pk).exists():
                request.user.propietario_contable_id = pk
            else:
                request.session.pop('propietario_contable_id', None)
        return get_response(request)
    return middleware


def externos_visibles(usuario):
    from django.db.models import Q
    from .models import AdministradorExterno, ContratoAdministracion, ContratoArrendamiento, Inquilino, UsuarioExterno
    from .registros import clasificar_externos
    propietario = propietario_activo(usuario)
    if not propietario:
        return UsuarioExterno.objects.none()
    propios, ajenos = clasificar_externos(propietario)
    propiedades = propiedades_visibles(usuario)
    contratos = ContratoArrendamiento.objects.filter(contrato__documento__propiedad__in=propiedades)
    administraciones = ContratoAdministracion.objects.filter(contrato__documento__propiedad__in=propiedades)
    asociados = (
        Q(pk__in=Inquilino.objects.filter(pk__in=contratos.values('inquilino_id')).values('usuario_externo_id')) |
        Q(pk__in=AdministradorExterno.objects.filter(pk__in=administraciones.values('administrador_externo_id')).values('usuario_externo_id'))
    )
    if nombre_rol(usuario) == PROPIETARIO:
        # Conserva el catálogo común de altas antiguas que no tienen titular.
        return UsuarioExterno.objects.exclude(pk__in=ajenos)
    return UsuarioExterno.objects.filter(Q(pk__in=propios) | asociados)


def propiedad_permitida(usuario, propiedad_id):
    """Devuelve la propiedad si el usuario puede verla; si no, lanza 404 (no revela si existe)."""
    from django.http import Http404
    try:
        return propiedades_visibles(usuario).select_related('estado', 'tipo_inmueble').get(pk=propiedad_id)
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de consulta equivale a "no existe para usted"
        raise Http404('Propiedad no encontrada') from exc
