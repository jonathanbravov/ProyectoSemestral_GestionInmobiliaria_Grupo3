from django.conf import settings
from django.urls import include, path

urlpatterns = [
    path('', include('apps.nucleo.urls')),
    path('contratos/personas/', include('apps.personas.urls')),
    path('propiedades/', include('apps.propiedades.urls')),
    path('contratos/', include('apps.contratos.urls')),
    path('movimientos/', include('apps.movimientos.urls')),
    path('inventario/', include('apps.inventario.urls')),
]


handler403 = 'apps.nucleo.views.error_403'
handler404 = 'apps.nucleo.views.error_404'
