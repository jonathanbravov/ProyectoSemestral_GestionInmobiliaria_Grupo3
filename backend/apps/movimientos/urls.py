from django.urls import path

from . import views

app_name = 'movimientos'
urlpatterns = [
    path('', views.lista, name='lista'),
    path('nuevo/', views.nuevo, name='nuevo'),
    path('numero/verificar/', views.verificar_numero, name='verificar_numero'),
    path('registrar/', views.registrar, name='registrar'),
    path('pagos/resumen/', views.previsualizar_canon, name='resumen_canon'),
    path('pagos/nuevo/', views.pago_canon, name='pago_canon'),
    path('pagos/<int:pk>/recibo/', views.recibo, name='recibo'),
    path('devoluciones/nueva/', views.devolucion, name='devolucion'),
    path('<int:pk>/adjuntar/', views.adjuntar_documento, name='adjuntar_documento'),
    path('<int:pk>/anular/', views.anular, name='anular'),
    path('<int:pk>/reactivar/', views.anular, {'reactivar': True}, name='reactivar'),
    path('categorias/', views.categorias, name='categorias'),
    path('categorias/<int:pk>/editar/', views.categoria_editar, name='categoria_editar'),
    path('categorias/<int:pk>/eliminar/', views.categoria_eliminar, name='categoria_eliminar'),
    path('documento/vista-previa/', views.documento_vista_previa, name='documento_vista_previa'),
    path('documento/reintentar/', views.documento_reintentar, name='documento_reintentar'),
    path('documento/descartar/', views.documento_descartar, name='documento_descartar'),
]
