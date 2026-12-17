from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import Client
from django.urls import reverse
from django.utils.timezone import localdate

from apps.inventario import servicios as inventario
from apps.contratos.forms import FormularioAdministracion, FormularioArrendamiento
from apps.nucleo.models import Estado, MovimientoFinanciero
from apps.nucleo.servicios.ia import CAMPOS_VACIOS

from .base import BaseSWGI, pdf


class TestPropiedadInactiva(BaseSWGI):
    def test_orden_de_contratos(self):
        arr = list(FormularioArrendamiento(usuario=self.prop).fields)
        adm = list(FormularioAdministracion(usuario=self.prop).fields)
        self.assertEqual(arr[0], 'fecha_inicio')
        self.assertEqual(adm[0], 'fecha_inicio')
        self.assertLess(arr.index('pago_mensual'), arr.index('garantia'))

    def test_bloquea_formularios_y_permite_activar_desde_ficha(self):
        p = self.depto
        p.estado = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Inactiva')
        p.save(update_fields=['estado'])
        ficha = reverse('propiedades:ficha', args=[p.pk])
        activar = reverse('propiedades:activar', args=[p.pk])
        inventario = reverse('inventario:propiedad', args=[p.pk])
        consulta = f'?desde_propiedad={p.pk}'
        lista_mov = reverse('movimientos:lista') + consulta
        urls = [
            reverse('contratos:crear', args=['arrendamiento']) + f'?propiedad={p.pk}',
            reverse('inventario:nuevo_item', args=[p.pk]),
            reverse('propiedades:modalidad', args=[p.pk]),
        ]

        self.entrar(self.prop)
        self.assertContains(self.client.get(ficha), 'Activar propiedad')
        self.assertNotContains(self.client.get(ficha), 'Añadir contrato')
        self.assertNotContains(self.client.get(inventario), 'Nuevo ítem')
        self.assertContains(self.client.get(lista_mov), 'Registrar movimiento')
        contratos = reverse('contratos:lista') + consulta
        self.assertContains(self.client.get(ficha), contratos)
        listado = self.client.get(contratos)
        self.assertContains(listado, 'Propiedad inactiva')
        self.assertContains(listado, f'<a href="{ficha}">su ficha</a>', html=True)
        self.assertContains(self.client.get(ficha), 'data-aviso-bloqueo="Activa la propiedad para cambiar su modalidad de renta."')
        self.assertNotContains(listado, reverse('contratos:crear', args=['arrendamiento']))
        for url in urls:
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), ficha, fetch_redirect_response=False)
                self.assertRedirects(self.client.post(url), ficha, fetch_redirect_response=False)

        self.entrar(self.cont)
        self.assertNotContains(self.client.get(ficha), 'Activar propiedad')
        self.assertEqual(self.client.post(activar).status_code, 403)
        self.entrar(self.prop)
        self.assertEqual(self.client.get(activar).status_code, 405)
        cliente_csrf = Client(enforce_csrf_checks=True)
        cliente_csrf.force_login(self.prop)
        self.assertEqual(cliente_csrf.post(activar).status_code, 403)
        self.assertRedirects(self.client.post(activar), ficha)
        p.refresh_from_db()
        self.assertEqual(p.estado.nombre_estado, 'Activa')
        self.assertContains(self.client.get(ficha), 'Añadir contrato')
        self.assertContains(self.client.get(inventario), 'Nuevo ítem')
        self.assertContains(self.client.get(lista_mov), 'Registrar movimiento')


    def test_gasto_manualmente_y_por_ia_con_tipo_fijo(self):
        p = self.depto
        p.estado = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Inactiva')
        p.save(update_fields=['estado'])
        self.entrar(self.prop)
        consulta = f'?desde_propiedad={p.pk}'
        nuevo = reverse('movimientos:nuevo') + consulta
        registrar = reverse('movimientos:registrar') + consulta
        self.assertContains(self.client.get(nuevo), 'Activa la propiedad para registrar ingresos.')
        for vista in ('pago_canon', 'devolucion'):
            url = reverse(f'movimientos:{vista}') + consulta
            self.assertRedirects(self.client.post(url), nuevo, fetch_redirect_response=False)
        respuesta = self.client.get(registrar + '&tipo=INGRESO')
        self.assertContains(respuesta, 'Registrar gasto</h1>')
        self.assertContains(respuesta, 'Propiedad inactiva')
        self.assertTrue(respuesta.context['form'].fields['tipo'].disabled)
        cat = self.cat('EGRESO', 'Luz')
        datos = {'tipo': 'INGRESO', 'categoria': cat.pk, 'fecha_efectiva': self.hoy.isoformat(),
                 'monto': '21.00', 'descripcion': 'Gasto manual', 'tipo_documento': 'OTRO'}
        self.assertEqual(self.client.post(registrar, datos).status_code, 302)
        sugerencia = dict(CAMPOS_VACIOS, fecha=self.hoy, importe=Decimal('25.00'), sentido='INGRESO', origen='gemini')
        with patch('apps.movimientos.views.ia.extraer_datos', return_value=sugerencia):
            self.assertRedirects(self.client.post(nuevo, {'archivo': pdf()}), registrar, fetch_redirect_response=False)
        pendiente = self.client.session['doc_pendiente']
        self.assertEqual(pendiente['sentido'], 'EGRESO')
        datos.update(monto='25.00', descripcion='Gasto con documento', documento_pendiente=pendiente['token'])
        self.assertEqual(self.client.post(registrar, datos).status_code, 302)
        self.assertEqual(list(MovimientoFinanciero.objects.filter(propiedad=p).values_list('tipo_movimiento', flat=True)),
                         ['EGRESO', 'EGRESO'])

    def test_inventario_no_cambia_de_estado_ni_da_de_baja_con_la_propiedad_inactiva(self):
        """INC-13 / CR-13: RN-05 excluye cambios de estado y bajas mientras la propiedad está inactiva."""
        hoy = localdate()
        item = inventario.registrar_item(self.prop, self.depto, {
            'descripcion': 'Silla de prueba', 'categoria': self.cat('INVENTARIO', 'Mobiliario'), 'cantidad': 3,
            'valor_unitario': Decimal('10'), 'estado': inventario.estado('Bueno'),
            'fecha_incorporacion': hoy, 'fecha_adquisicion': hoy - timedelta(days=2)})
        p = self.depto
        p.estado = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Inactiva')
        p.save(update_fields=['estado'])
        ficha = reverse('propiedades:ficha', args=[p.pk])
        url = reverse('inventario:estado', args=[item.pk])
        self.entrar(self.prop)
        # La pantalla no ofrece los botones de estado ni de baja.
        self.assertNotContains(self.client.get(reverse('inventario:propiedad', args=[p.pk])), url)
        # Tampoco en la ficha del ítem.
        ficha_item = reverse('inventario:item', args=[item.pk])
        self.assertNotContains(self.client.get(ficha_item), url)
        # Ni por GET ni por POST directo: se redirige a la ficha y no se guarda nada.
        self.assertRedirects(self.client.get(url), ficha, fetch_redirect_response=False)
        regular = inventario.estado('Regular')
        baja = inventario.estado(inventario.BAJA)
        self.assertRedirects(self.client.post(url, {'estado': regular.pk, 'observaciones': ''}), ficha, fetch_redirect_response=False)
        self.assertRedirects(self.client.post(url, {'estado': baja.pk, 'cantidad_baja': 1, 'observaciones': ''}),
                             ficha, fetch_redirect_response=False)
        item.refresh_from_db()
        self.assertEqual((item.estado.nombre_estado, item.cantidad), ('Bueno', 3))
        # La capa de servicio también lo rechaza.
        with self.assertRaises(inventario.ReglaInventario):
            inventario.cambiar_estado(self.prop, item, regular)
        # Al activar la propiedad, el cambio vuelve a estar permitido.
        p.estado = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Activa')
        p.save(update_fields=['estado'])
        self.assertContains(self.client.get(ficha_item), url)
        inventario.cambiar_estado(self.prop, item, regular)
        item.refresh_from_db()
        self.assertEqual(item.estado.nombre_estado, 'Regular')

