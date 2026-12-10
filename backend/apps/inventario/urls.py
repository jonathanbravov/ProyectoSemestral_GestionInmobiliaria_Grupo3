from django.urls import path

from . import views

app_name = 'inventario'
urlpatterns = [
    path('', views.lista, name='lista'),
    path('propiedad/<int:pk>/', views.propiedad, name='propiedad'),
    path('propiedad/<int:pk>/item/nuevo/', views.nuevo_item, name='nuevo_item'),
    path('propiedad/<int:pk>/acta/', views.acta, name='acta'),
    path('item/<int:pk>/', views.item, name='item'),
    path('item/<int:pk>/estado/', views.cambiar_estado, name='estado'),
    path('item/<int:pk>/reponer/', views.reponer, name='reponer'),
    path('item/<int:pk>/historial/', views.historial, name='historial'),
]
