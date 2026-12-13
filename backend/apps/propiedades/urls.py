from django.urls import path

from . import views

app_name = 'propiedades'
urlpatterns = [
    path('', views.lista, name='lista'),
    path('verificar-catastro/', views.verificar_catastro, name='verificar_catastro'),
    path('<int:pk>/verificar-catastro/', views.verificar_catastro, name='verificar_catastro_edicion'),
    path('nueva/', views.crear, name='crear'),
    path('<int:pk>/', views.ficha, name='ficha'),
    path('<int:pk>/activar/', views.activar, name='activar'),
    path('<int:pk>/editar/', views.editar, name='editar'),
    path('<int:pk>/modalidad/', views.cambiar_modalidad, name='modalidad'),
    path('<int:pk>/modalidad/cancelar/', views.cancelar_cambio, name='cancelar_cambio'),
]
