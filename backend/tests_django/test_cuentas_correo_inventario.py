"""Panel del administrador, activación de cuentas, avisos por correo e inventario (incremento de diciembre)."""
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import reverse
from django.utils.timezone import localdate

from apps.contratos import alertas
from apps.inventario import servicios as inventario
from apps.nucleo import registros
from apps.nucleo.models import Rol, Usuario
from .base import BaseSWGI, CLAVE

CORREO = dict(SWGI_CORREO_ACTIVO=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
              DEFAULT_FROM_EMAIL='swgi@example.com', SWGI_URL_BASE='https://swgi.example.com')


class TestCuentasDelAdministrador(BaseSWGI):
    def test_el_admin_ve_su_panel_y_no_la_rentabilidad(self):
        self.entrar(self.admin)
        r = self.client.get('/')
        self.assertContains(r, 'Panel de administración')
        self.assertNotContains(r, 'Rentabilidad mensual')
        self.assertNotContains(r, reverse('movimientos:lista'))          # su menú no ofrece finanzas
        self.entrar(self.prop)
        self.assertContains(self.client.get('/'), 'Rentabilidad mensual')  # el propietario conserva su panel

    def test_desactivar_cierra_la_sesion_y_bloquea_el_acceso_hasta_reactivar(self):
        otro = Client()
        self.assertTrue(otro.login(username=self.prop.email_usuario, password=CLAVE))
        self.assertEqual(otro.get('/').status_code, 200)
        self.entrar(self.admin)
        url = reverse('usuario_estado', args=[self.prop.pk])
        self.assertRedirects(self.client.post(url, {'accion': 'desactivar', 'motivo': 'Prueba'}), reverse('usuarios_lista'))
        self.assertTrue(registros.cuenta_desactivada(self.prop.pk))
        self.assertEqual(otro.get('/').status_code, 302)                  # la sesión abierta dejó de valer
        nuevo = Client()
        r = nuevo.post(reverse('acceso'), {'identificador': self.prop.email_usuario, 'password': CLAVE})
        self.assertContains(r, 'Tu cuenta está desactivada')
        r = nuevo.post(reverse('acceso'), {'identificador': self.prop.email_usuario, 'password': 'otra-clave-123'})
        self.assertContains(r, 'Correo, usuario o contraseña incorrectos')         # sin pistas con una clave equivocada
        self.client.post(url, {'accion': 'activar'})
        self.assertFalse(registros.cuenta_desactivada(self.prop.pk))
        self.assertTrue(Client().login(username=self.prop.email_usuario, password=CLAVE))

    def test_protecciones_del_administrador(self):
        self.entrar(self.admin)
        self.client.post(reverse('usuario_estado', args=[self.admin.pk]), {'accion': 'desactivar'})
        self.assertFalse(registros.cuenta_desactivada(self.admin.pk))      # no puede desactivarse a sí mismo
        segundo = Usuario.objects.create_user('admin2@t.test', CLAVE, nombre_usuario='admin2', rol=self.admin.rol)
        self.client.post(reverse('usuario_estado', args=[segundo.pk]), {'accion': 'desactivar'})
        self.assertTrue(registros.cuenta_desactivada(segundo.pk))
        self.assertEqual(self.client.get(reverse('usuarios_lista')).status_code, 200)

    def test_solo_el_admin_cambia_estados(self):
        self.entrar(self.prop)
        r = self.client.post(reverse('usuario_estado', args=[self.cont.pk]), {'accion': 'desactivar'})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(registros.cuenta_desactivada(self.cont.pk))

    def test_listado_filtra_por_estado(self):
        registros.registrar_estado_cuenta(self.admin, self.cont.pk, False)
        self.entrar(self.admin)
        r = self.client.get(reverse('usuarios_lista'), {'estado': 'inactivos'})
        self.assertContains(r, self.cont.email_usuario)
        self.assertNotContains(r, self.prop.email_usuario)

    @override_settings(**CORREO)
    def test_aviso_de_cuenta_por_correo(self):
        self.entrar(self.admin)
        self.client.post(reverse('usuario_estado', args=[self.cont.pk]), {'accion': 'desactivar', 'motivo': 'Duplicada'})
        self.assertEqual(mail.outbox[-1].to, [self.cont.email_usuario])
        self.assertIn('Duplicada', mail.outbox[-1].body)


@override_settings(**CORREO)
class TestAvisosPorCorreo(BaseSWGI):
    def test_el_contador_recibe_aviso_al_ser_autorizado_y_al_perder_el_acceso(self):
        nuevo = Usuario.objects.create_user('nuevo@t.test', CLAVE, nombre_usuario='nuevo', rol=Rol.objects.get(nombre_roles='Contador/Asistente'))
        self.entrar(self.prop)
        self.client.post(reverse('gestion_contable'), {'email': nuevo.email_usuario})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['nuevo@t.test'])
        self.assertIn(self.prop.nombre_usuario, mail.outbox[0].body)
        self.assertTrue(any('text/html' in tipo for _, tipo in mail.outbox[0].alternatives))
        self.client.post(reverse('gestion_contable'), {'email': nuevo.email_usuario})
        self.assertEqual(len(mail.outbox), 1)                              # repetir la autorización no duplica el correo
        self.client.post(reverse('revocar_contador', args=[nuevo.pk]))
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[1].to, ['nuevo@t.test'])

    def test_la_autorizacion_no_falla_si_el_correo_no_sale(self):
        nuevo = Usuario.objects.create_user('nuevo@t.test', CLAVE, nombre_usuario='nuevo', rol=Rol.objects.get(nombre_roles='Contador/Asistente'))
        self.entrar(self.prop)
        with override_settings(SWGI_CORREO_ACTIVO=False):
            r = self.client.post(reverse('gestion_contable'), {'email': nuevo.email_usuario}, follow=True)
        self.assertContains(r, 'No se pudo enviar el aviso por correo')
        self.assertIn(nuevo.pk, registros.contadores_de_propietario(self.prop.pk))

    def _contrato_con_fin(self, dias):
        contrato = self.contrato_arr().contrato
        contrato.fecha_fin = localdate() + timedelta(days=dias)
        contrato.save(update_fields=['fecha_fin'])
        return contrato

    def test_propietario_recibe_un_aviso_por_etapa_cuando_los_dias_de_alerta_llegan_a_cero(self):
        contrato = self._contrato_con_fin(20)                              # alerta de 30 días
        self.assertEqual(alertas.revisar()[0], 1)
        self.assertEqual(alertas.revisar()[0], 0)                          # el mismo día no se repite
        contrato.fecha_fin = localdate() + timedelta(days=2)
        contrato.save(update_fields=['fecha_fin'])
        self.assertEqual(alertas.revisar()[0], 1)                          # etapa urgente (faltan 3 días o menos)
        contrato.fecha_fin = localdate()
        contrato.save(update_fields=['fecha_fin'])
        self.assertEqual(alertas.revisar()[0], 1)                          # el día del vencimiento
        self.assertEqual(alertas.revisar()[0], 0)
        self.assertEqual([m.to for m in mail.outbox], [[self.prop.email_usuario]] * 3)
        self.assertIn('vence hoy', mail.outbox[-1].body)

    def test_cuenta_desactivada_no_recibe_avisos_y_correo_caido_se_reintenta(self):
        self._contrato_con_fin(5)
        with override_settings(SWGI_CORREO_ACTIVO=False):
            self.assertEqual(alertas.revisar(), (0, 1, 0))                 # error: no se marca como enviado
        registros.registrar_estado_cuenta(self.admin, self.prop.pk, False)
        self.assertEqual(alertas.revisar(), (0, 0, 1))
        registros.registrar_estado_cuenta(self.admin, self.prop.pk, True)
        self.assertEqual(alertas.revisar(), (1, 0, 0))                     # se reintentó y salió

    def test_comando_manual(self):
        self._contrato_con_fin(5)
        call_command('enviar_alertas_contratos')
        call_command('enviar_alertas_contratos')
        self.assertEqual(len(mail.outbox), 1)

    def test_soporte_sin_correo_configurado_ofrece_gmail(self):
        self.entrar(self.prop)
        datos = {'modulo': 'inventario', 'catalogo': 'estado_item', 'opcion': 'En reparación'}
        with override_settings(SWGI_CORREO_ACTIVO=False, SWGI_SOPORTE_CORREO='soporte@example.com'):
            r = self.client.post(reverse('soporte'), datos)
        self.assertContains(r, 'https://mail.google.com/mail/?view=cm')
        self.assertContains(r, 'soporte%40example.com')
        self.assertEqual(len(mail.outbox), 0)

    def test_soporte_llega_a_los_administradores_si_no_hay_correo_de_soporte(self):
        self.entrar(self.prop)
        with override_settings(SWGI_SOPORTE_CORREO=''):
            self.client.post(reverse('soporte'), {'modulo': 'inventario', 'catalogo': 'estado_item', 'opcion': 'En reparación'})
        self.assertEqual(mail.outbox[0].to, [self.admin.email_usuario])

    def test_pagina_de_correo_no_tiene_boton_de_prueba(self):
        self.entrar(self.admin)
        pagina = self.client.get(reverse('correo'))
        self.assertContains(pagina, 'Estado del envío')
        self.assertNotContains(pagina, 'correo de prueba')
        self.assertNotContains(pagina, 'smtp.')
        self.client.post(reverse('correo'), {'accion': 'prueba'})
        self.assertEqual(len(mail.outbox), 0)
        self.entrar(self.prop)
        self.assertEqual(self.client.get(reverse('correo')).status_code, 403)


class TestInventarioYBotones(BaseSWGI):
    def _item(self, estado='Nuevo', cantidad=3, precio='10', nombre=None):
        hoy = localdate()
        return inventario.registrar_item(self.prop, self.depto, {
            'descripcion': nombre or f'Silla {estado}', 'categoria': self.cat('INVENTARIO', 'Mobiliario'), 'cantidad': cantidad,
            'valor_unitario': Decimal(precio), 'estado': inventario.estado(estado),
            'fecha_incorporacion': hoy, 'fecha_adquisicion': hoy - timedelta(days=2)})

    def test_resumen_separa_lo_danado_sin_cambiar_el_total_activo(self):
        self._item('Bueno', 2, '10')
        self._item('Dañado', 3, '10')
        r = inventario.resumen_valor(self.depto)
        self.assertEqual((r['total'], r['danado'], r['operativo']), (Decimal('50'), Decimal('30'), Decimal('20')))
        self.assertEqual(inventario.valor_total_activo(self.depto), Decimal('50'))   # RN-20 / RF-34 intactos

    def test_pantallas_de_inventario_y_baja_rapida(self):
        item = self._item('Dañado', 4, '5')
        self.entrar(self.prop)
        pagina = self.client.get(reverse('inventario:propiedad', args=[self.depto.pk]))
        self.assertContains(pagina, 'Dar de baja')
        self.assertContains(pagina, 'Dañado (aún sin dar de baja)')
        self.assertEqual(self.client.get(reverse('inventario:lista')).status_code, 200)
        form = self.client.get(reverse('inventario:estado', args=[item.pk]) + '?baja=1').context['form']
        self.assertEqual(form.initial['cantidad_baja'], 4)
        self.assertEqual(self.client.get(reverse('inventario:item', args=[item.pk])).status_code, 200)

    def test_listado_de_inventario_no_consulta_por_fila(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        url = reverse('inventario:propiedad', args=[self.depto.pk])
        self._item('Bueno', 1, '1')
        self.entrar(self.prop)
        with CaptureQueriesContext(connection) as pocas:
            self.client.get(url)
        for n in range(8):
            self._item('Bueno', 1, '1', nombre=f'Lámpara {n}')
        with CaptureQueriesContext(connection) as muchas:
            self.client.get(url)
        self.assertEqual(len(pocas), len(muchas))                          # el costo no crece con el número de ítems

    def test_botones_de_movimientos_compactos(self):
        from apps.movimientos.servicios import registrar_movimiento
        registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), localdate(), Decimal('20'))
        self.entrar(self.prop)
        pagina = self.client.get(reverse('movimientos:lista'))
        self.assertContains(pagina, 'btn btn-sm btn-outline-danger')
        self.assertContains(pagina, 'swgi-acciones')
