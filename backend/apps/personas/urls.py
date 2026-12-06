from django.urls import path

from . import views

app_name = 'personas'
urlpatterns = [
    path('', views.lista, name='lista'),
    path('nueva/', views.formulario, name='nueva'),
    path('<int:pk>/editar/', views.formulario, name='editar'),
]
