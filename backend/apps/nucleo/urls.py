from django.urls import path

from . import views

urlpatterns = [
    path('perfil/', views.perfil, name='perfil'),
    path('gestion-contable/', views.gestion_contable, name='gestion_contable'),
    path('gestion-contable/seleccionar/<int:pk>/', views.seleccionar_propietario, name='seleccionar_propietario'),
    path('gestion-contable/revocar/<int:pk>/', views.revocar_contador, name='revocar_contador'),
    path('', views.inicio, name='inicio'),
    path('acceso/', views.acceso, name='acceso'),
    path('registro/', views.registro, name='registro'),
    path('salir/', views.salir, name='salir'),
    path('usuarios/', views.usuarios_lista, name='usuarios_lista'),
    path('usuarios/nuevo/', views.usuario_form, name='usuario_nuevo'),
    path('usuarios/<int:pk>/editar/', views.usuario_form, name='usuario_editar'),
    path('documentos/<int:pk>/descargar/', views.documento_descargar, name='documento_descargar'),
]
