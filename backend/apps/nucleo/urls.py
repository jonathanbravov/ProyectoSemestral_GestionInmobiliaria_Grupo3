from django.urls import path

from . import atencion, views

urlpatterns = [
    path('soporte/', atencion.soporte, name='soporte'),
    path('catalogos/', atencion.catalogos, name='catalogos'),
    path('catalogos/<str:clave>/<str:pk>/editar/', atencion.catalogo_editar, name='catalogo_editar'),
    path('catalogos/<str:clave>/<str:valor>/eliminar/', atencion.catalogo_eliminar, name='catalogo_eliminar'),
    path('solicitudes/', atencion.solicitudes, name='solicitudes'),
    path('solicitudes/<int:pk>/descartar/', atencion.solicitud_descartar, name='solicitud_descartar'),
    path('correo/', atencion.correo_estado, name='correo'),
    path('perfil/', views.perfil, name='perfil'),
    path('gestion-contable/', views.gestion_contable, name='gestion_contable'),
    path('gestion-contable/seleccionar/<int:pk>/', views.seleccionar_propietario, name='seleccionar_propietario'),
    path('gestion-contable/revocar/<int:pk>/', views.revocar_contador, name='revocar_contador'),
    path('', views.inicio, name='inicio'),
    path('acceso/', views.acceso, name='acceso'),
    path('registro/', views.registro, name='registro'),
    path('cuenta/validar/', views.validar_cuenta, name='validar_cuenta'),
    path('salir/', views.salir, name='salir'),
    path('usuarios/', views.usuarios_lista, name='usuarios_lista'),
    path('usuarios/nuevo/', views.usuario_form, name='usuario_nuevo'),
    path('usuarios/<int:pk>/estado/', views.usuario_estado, name='usuario_estado'),
    path('usuarios/<int:pk>/editar/', views.usuario_form, name='usuario_editar'),
    path('documentos/<int:pk>/descargar/', views.documento_descargar, name='documento_descargar'),
]
