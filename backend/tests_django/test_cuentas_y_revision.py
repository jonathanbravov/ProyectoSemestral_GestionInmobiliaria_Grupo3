from apps.nucleo.models import CierrePeriodo

from decimal import Decimal

from django.urls import reverse
from django.utils.timezone import localdate

from apps.movimientos.servicios import registrar_movimiento, totales
from apps.nucleo.models import AccionAuditoria, PeriodoMensual, Propiedad, Rol, Usuario
from apps.nucleo.registros import contadores_de_propietario, registrar_autorizacion
from apps.personas.forms import FormularioPersona
from .base import BaseSWGI, CLAVE


class TestCuentasYRevision(BaseSWGI):
    def test_datos_personales_y_selectores_por_nombre(self):
        form = FormularioPersona({'ci_ruc': '10AB-20', 'nombre': 'Ana2', 'es_inquilino': 'on'})
        self.assertFalse(form.is_valid())
        self.assertIn('ci_ruc', form.errors)
        self.assertIn('nombre', form.errors)
        form = FormularioPersona({'ci_ruc': '0012304567', 'nombre': 'María José', 'apellido': 'Peña', 'es_inquilino': 'on'})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['ci_ruc'], '0012304567')
        self.entrar(self.prop)
        self.assertContains(self.client.get(reverse('contratos:crear', args=['arrendamiento'])), 'Inquilino Test')
        self.assertContains(self.client.get(reverse('contratos:crear', args=['administracion'])), 'Admin Externo')

    def test_anulacion_y_reactivacion_con_confirmacion(self):
        self.entrar(self.prop)
        mov = registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), localdate(), Decimal('20'))
        anular = reverse('movimientos:anular', args=[mov.pk])
        reactivar = reverse('movimientos:reactivar', args=[mov.pk])
        self.client.post(anular, {'motivo': 'Prueba'})
        mov.refresh_from_db()
        self.assertEqual(mov.estado.nombre_estado, 'Activo')
        self.client.post(anular, {'motivo': 'Prueba', 'confirmar': 'on'})
        mov.refresh_from_db()
        self.assertEqual(totales([mov]), (0, 0))
        self.assertContains(self.client.get(reverse('movimientos:lista')), reactivar)
        self.client.post(reactivar, {'motivo': 'Confirmado'})
        mov.refresh_from_db()
        self.assertEqual(mov.estado.nombre_estado, 'Anulado')
        self.client.post(reactivar, {'motivo': 'Confirmado', 'confirmar': 'on'})
        mov.refresh_from_db()
        self.assertEqual(totales([mov]), (0, Decimal('20')))
        self.assertTrue(AccionAuditoria.objects.filter(accion='REACTIVAR').exists())
        self.client.post(anular, {'motivo': 'Prueba', 'confirmar': 'on'})
        CierrePeriodo.objects.create(periodo_id=mov.periodo_id, propietario=self.prop, usuario_cierre=self.prop, fecha_cierre=localdate())
        self.assertContains(self.client.post(reactivar, {'motivo': 'Prueba', 'confirmar': 'on'}), 'está cerrado')

    def test_contador_se_registra_y_cambia_entre_propietarios_autorizados(self):
        passwd = 'Frase-ficticia-para-test-2026!'
        email = 'asistente.nueva@t.test'
        acceso = reverse('gestion_contable')
        self.assertRedirects(self.client.post(reverse('registro'), {
            'nombre': 'Asistente', 'apellido': 'Nueva', 'usuario': 'asistente.nueva', 'email': email, 'rol': 'Contador/Asistente',
            'password': passwd, 'password2': passwd,
        }), acceso)
        cont = Usuario.objects.get(persona__email=email)
        ficha = reverse('propiedades:ficha', args=[self.depto.pk])
        self.assertEqual(self.client.get(ficha).status_code, 404)
        self.assertEqual(self.client.post(reverse('seleccionar_propietario', args=[self.prop.pk])).status_code, 404)
        self.entrar(self.prop)
        self.client.post(acceso, {'email': email})
        self.assertIn(cont.pk, contadores_de_propietario(self.prop.pk))
        segundo = Usuario.objects.create_user('segundo@t.test', CLAVE, rol=Rol.objects.get(nombre_roles='Propietario'))
        otra = Propiedad.objects.create(usuario=segundo, estado=self.depto.estado, tipo_inmueble=self.depto.tipo_inmueble,
                                        nombre_propiedad='Exclusiva segundo')
        self.entrar(segundo)
        self.client.post(acceso, {'email': email})
        self.client.logout()
        self.assertTrue(self.client.login(username=email, password=passwd))
        self.client.post(reverse('seleccionar_propietario', args=[self.prop.pk]))
        self.assertEqual(self.client.get(ficha).status_code, 200)
        segunda_ficha = reverse('propiedades:ficha', args=[otra.pk])
        self.assertEqual(self.client.get(segunda_ficha).status_code, 404)
        self.client.post(reverse('seleccionar_propietario', args=[segundo.pk]))
        self.assertEqual(self.client.get(ficha).status_code, 404)
        self.assertEqual(self.client.get(segunda_ficha).status_code, 200)
        registrar_autorizacion(segundo, cont.pk, False)
        self.assertEqual(self.client.get(segunda_ficha).status_code, 404)

    def test_cada_rol_edita_su_perfil_y_protege_el_cambio_de_correo(self):
        for usuario in (self.prop, self.cont, self.admin):
            with self.subTest(usuario=usuario):
                self.entrar(usuario)
                url = reverse('perfil')
                email = f'editado{usuario.pk}@t.test'
                datos = {'nombre': 'Nombre', 'apellido': 'Revisado', 'usuario': f'revisado{usuario.pk}', 'email': email}
                self.assertContains(self.client.post(url, datos), 'Escribe tu contraseña actual')
                self.assertRedirects(self.client.post(url, dict(datos, actual=CLAVE)), url)
                usuario.persona.refresh_from_db()
                self.assertEqual(usuario.persona.email, email)
                self.assertEqual(str(usuario.persona), 'Nombre Revisado')
