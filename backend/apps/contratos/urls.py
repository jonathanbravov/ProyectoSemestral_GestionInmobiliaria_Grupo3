from django.urls import path

from . import views

app_name = 'contratos'
urlpatterns = [
    path('', views.lista, name='lista'),
    path('nuevo/<str:tipo>/', views.crear, name='crear'),
    path('<int:pk>/', views.detalle, name='detalle'),
    path('<int:pk>/renovar/', views.renovar, name='renovar'),
]
