"""Registro con nombre, apellido y nombre de usuario; inicio de sesión por correo o por nombre de usuario."""
from django.test import Client
from django.urls import reverse

from apps.nucleo.models import Persona, Usuario

from .base import CLAVE, BaseSWGI


class TestRegistroConNombreApellidoUsuario(BaseSWGI):
    DATOS = {'nombre': 'María José', 'apellido': 'Peña', 'usuario': 'maria.pena', 'email': 'maria@nuevo.test',
             'password': CLAVE, 'password2': CLAVE, 'rol': 'Propietario'}

    def test_la_pantalla_pide_los_tres_campos(self):
        r = self.client.get(reverse('registro'))
        for campo in ('id_nombre', 'id_apellido', 'id_usuario'):
            self.assertContains(r, f'id="{campo}"')

    def test_nombre_y_apellido_se_guardan_por_separado(self):
        self.assertEqual(self.client.post(reverse('registro'), self.DATOS).status_code, 302)
        u = Usuario.objects.get(persona__email='maria@nuevo.test')
        self.assertEqual((u.persona.nombre_persona, u.persona.apellido), ('María José', 'Peña'))
        self.assertEqual(u.nombre_usuario, 'maria.pena')

    def test_nombre_y_apellido_son_obligatorios_y_solo_letras(self):
        for campo in ('nombre', 'apellido'):
            r = self.client.post(reverse('registro'), {**self.DATOS, campo: ''})
            self.assertTrue(r.context['form'].errors.get(campo), campo)
            r = self.client.post(reverse('registro'), {**self.DATOS, campo: 'Ana2'})
            self.assertContains(r, 'solo letras')
        self.assertFalse(Usuario.objects.filter(persona__email='maria@nuevo.test').exists())

    def test_nombre_de_usuario_unico_sin_distinguir_mayusculas(self):
        self.client.post(reverse('registro'), self.DATOS)
        self.client.logout()
        r = self.client.post(reverse('registro'), {**self.DATOS, 'usuario': 'MARIA.Pena', 'email': 'otra@nuevo.test'})
        self.assertContains(r, 'ya está en uso')
        self.assertFalse(Persona.objects.filter(email='otra@nuevo.test').exists())

    def test_nombre_de_usuario_no_lleva_arroba_ni_es_muy_corto(self):
        for malo in ('a@b', 'ab', '  '):
            r = self.client.post(reverse('registro'), {**self.DATOS, 'usuario': malo})
            self.assertTrue(r.context['form'].errors.get('usuario'), malo)

    def test_admin_crea_usuario_con_los_tres_campos(self):
        self.entrar(self.admin)
        r = self.client.post(reverse('usuario_nuevo'), {
            'nombre': 'Rosa', 'apellido': 'Gil', 'usuario': 'rosa.gil', 'email': 'rosa@t.test', 'rol': self.cont.rol_id, 'password': CLAVE})
        self.assertEqual(r.status_code, 302)
        u = Usuario.objects.get(persona__email='rosa@t.test')
        self.assertEqual((u.persona.nombre_persona, u.persona.apellido, u.nombre_usuario), ('Rosa', 'Gil', 'rosa.gil'))
        repetido = self.client.post(reverse('usuario_nuevo'), {
            'nombre': 'Rosa', 'apellido': 'Gil', 'usuario': 'ROSA.GIL', 'email': 'rosa2@t.test', 'rol': self.cont.rol_id, 'password': CLAVE})
        self.assertContains(repetido, 'ya está en uso')

    def test_perfil_edita_nombre_apellido_y_usuario_sin_chocar_con_el_propio(self):
        self.entrar(self.prop)
        datos = {'nombre': 'Laura', 'apellido': 'Mendoza', 'usuario': 'prop', 'email': self.prop.email_usuario}
        self.assertEqual(self.client.post(reverse('perfil'), datos).status_code, 302)   # su propio nombre no cuenta como repetido
        self.assertContains(self.client.post(reverse('perfil'), {**datos, 'usuario': 'CONT'}), 'ya está en uso')
        self.prop.persona.refresh_from_db()
        self.assertEqual((self.prop.persona.nombre_persona, self.prop.persona.apellido), ('Laura', 'Mendoza'))


class TestInicioDeSesionPorCorreoOUsuario(BaseSWGI):
    def entrar_con(self, identificador, clave=CLAVE, cliente=None):
        return (cliente or Client()).post(reverse('acceso'), {'identificador': identificador, 'password': clave})

    def test_entra_con_correo_o_con_nombre_de_usuario(self):
        for identificador in ('prop@t.test', 'PROP@T.TEST', 'prop', 'PROP', '  prop  '):
            cliente = Client()
            r = self.entrar_con(identificador, cliente=cliente)
            self.assertEqual(r.status_code, 302, identificador)
            self.assertEqual(cliente.get('/').status_code, 200, identificador)

    def test_clave_incorrecta_no_entra_por_ninguna_via(self):
        for identificador in ('prop@t.test', 'prop'):
            self.assertContains(self.entrar_con(identificador, 'mala-clave-123'), 'incorrectos')

    def test_usuario_inexistente(self):
        self.assertContains(self.entrar_con('nadie'), 'incorrectos')

    def test_nombre_de_usuario_repetido_en_cuentas_antiguas_solo_entra_con_correo(self):
        Usuario.objects.filter(pk=self.cont.pk).update(nombre_usuario='prop')      # dato heredado: dos cuentas con el mismo nombre
        self.assertContains(self.entrar_con('prop'), 'incorrectos')                 # ambiguo: no se adivina de quién es
        self.assertEqual(self.entrar_con('prop@t.test').status_code, 302)
        self.assertEqual(self.entrar_con('cont@t.test').status_code, 302)

    def test_cuenta_desactivada_avisa_tambien_por_nombre_de_usuario(self):
        self.entrar(self.admin)
        self.client.post(reverse('usuario_estado', args=[self.prop.pk]), {'accion': 'desactivar', 'motivo': 'Prueba'})
        self.assertContains(self.entrar_con('prop'), 'Tu cuenta está desactivada')

    def test_la_pantalla_lo_explica(self):
        r = self.client.get(reverse('acceso'))
        self.assertContains(r, 'Correo o nombre de usuario')
        self.assertContains(r, 'id="id_identificador"')
