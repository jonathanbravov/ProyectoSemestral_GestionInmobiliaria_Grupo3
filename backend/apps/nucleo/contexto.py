import datetime

from django.conf import settings

from .permisos import ADMIN, CONTADOR, PERMISOS, nombre_rol, propietarios_autorizados
from .servicios import fechas


TITULOS_SECCION = {
    '': 'Rentabilidad mensual', 'propiedades': 'Propiedades', 'contratos': 'Contratos', 'movimientos': 'Movimientos financieros',
    'liquidaciones': 'Liquidaciones mensuales', 'informes': 'Liquidaciones mensuales', 'inventario': 'Inventario valorizado',
    'plataformas': 'Plataformas',
    'visitas': 'Visitas', 'terminaciones': 'Terminación de contratos', 'reportes': 'Reportes', 'periodos': 'Cierre de períodos',
    'usuarios': 'Usuarios y roles', 'documentos': 'Documentos', 'catalogos': 'Catálogos', 'soporte': 'Soporte', 'correo': 'Correo y avisos',
    'solicitudes': 'Solicitudes de soporte', 'perfil': 'Actualizar perfil',
}


def swgi(request):
    """Variables disponibles en todas las plantillas: incremento, módulos activos, permisos, sección del menú y mes actual."""
    activas = {a.split('.')[-1] for a in settings.INSTALLED_APPS if a.startswith('apps.')}
    rol = nombre_rol(request.user) if hasattr(request, 'user') else None
    permisos = {c.replace('.', '_'): (rol in roles) for c, roles in PERMISOS.items()} if rol else {}
    hoy = datetime.date.today()
    ruta = (getattr(request, 'path', '') or '/').strip('/').split('/')[0]
    activo = getattr(request.user, 'propietario_contable_id', None) if rol == CONTADOR else None
    seleccionado = propietarios_autorizados(request.user).filter(pk=activo).first() if activo else None
    pendientes = 0
    if rol == ADMIN:
        from .atencion import solicitudes_pendientes
        pendientes = solicitudes_pendientes()
    return {'propietario_contable': seleccionado, 'solicitudes_pendientes': pendientes, 'INCREMENTO': settings.INCREMENTO, 'mods': activas, 'rol_actual': rol, 'perm': permisos,
            'registro_abierto': settings.REGISTRO_ABIERTO, 'seccion': ruta,
            'titulo_seccion': 'Panel de administración' if (rol == ADMIN and not ruta) else TITULOS_SECCION.get(ruta, ''),
            'mes_actual_texto': fechas.nombre_periodo(hoy.year, hoy.month)}
