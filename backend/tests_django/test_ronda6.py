"""Administrador con propiedades a nombre de un propietario, escenas por módulo, ojo de contraseña y correo de soporte."""
from smtplib import SMTPAuthenticationError
from unittest.mock import patch

from django.core import mail
from django.test import override_settings
from django.urls import reverse

from apps.nucleo.models import Propiedad, Usuario

from .base import BaseSWGI


class TestAdministradorYPropiedades(BaseSWGI):
    def datos(self, **cambios):
        return {'nombre_propiedad': 'Bodega Norte', 'tipo_inmueble': self.depto.tipo_inmueble_id, 'modalidad': 1,
                'provincia': 'Pichincha', 'ciudad': 'Distrito Metropolitano De Quito', 'parroquia': 'Cumbayá',
                'tipo_identificador': 'predio', 'identificador': '3030303', 'propietario': self.prop.pk, **cambios}

    def test_el_admin_registra_la_propiedad_a_nombre_de_un_propietario(self):
        self.entrar(self.admin)
        pagina = self.client.get(reverse('propiedades:crear'))
        self.assertContains(pagina, 'Elige al propietario')
        r = self.client.post(reverse('propiedades:crear'), self.datos())
        self.assertEqual(r.status_code, 302)
        p = Propiedad.objects.get(nombre_propiedad='Bodega Norte')
        self.assertEqual(p.usuario_id, self.prop.pk)                       # queda a nombre del propietario, no del admin
        self.entrar(self.prop)
        self.assertContains(self.client.get(reverse('propiedades:lista')), 'Bodega Norte')

    def test_el_propietario_es_obligatorio_y_solo_se_ofrecen_propietarios_activos(self):
        self.entrar(self.admin)
        r = self.client.post(reverse('propiedades:crear'), self.datos(propietario=''))
        self.assertTrue(r.context['form'].errors.get('propietario'))
        r = self.client.post(reverse('propiedades:crear'), self.datos(propietario=self.cont.pk))     # un contador no es propietario
        self.assertTrue(r.context['form'].errors.get('propietario'))
        self.assertFalse(Propiedad.objects.filter(nombre_propiedad='Bodega Norte').exists())

    def test_nombre_repetido_del_mismo_propietario_se_rechaza(self):
        self.entrar(self.admin)
        r = self.client.post(reverse('propiedades:crear'), self.datos(nombre_propiedad='depto  TEST'))
        self.assertContains(r, 'Ese propietario ya tiene una propiedad llamada')

    def test_el_propietario_no_ve_el_campo_propietario(self):
        self.entrar(self.prop)
        self.assertNotContains(self.client.get(reverse('propiedades:crear')), 'Elige al propietario')

    def test_la_lista_del_admin_muestra_y_filtra_por_propietario(self):
        otro = Usuario.objects.create_user('otro@t.test', 'Clave-de-prueba-123', nombre_usuario='otro', rol=self.prop.rol,
                                           nombre='Pedro', apellido='Salazar')
        Propiedad.objects.create(estado=self.depto.estado, tipo_inmueble=self.depto.tipo_inmueble, usuario=otro, nombre_propiedad='Finca de Pedro')
        self.entrar(self.admin)
        pagina = self.client.get(reverse('propiedades:lista'))
        self.assertContains(pagina, '<th>Propietario</th>')
        self.assertContains(pagina, 'Finca de Pedro')
        self.assertContains(pagina, 'otro@t.test')
        por_select = self.client.get(reverse('propiedades:lista'), {'propietario': otro.pk})
        self.assertContains(por_select, 'Finca de Pedro')
        self.assertNotContains(por_select, 'Depto Test')
        por_texto = self.client.get(reverse('propiedades:lista'), {'q': 'pedro salazar'})      # nombre y apellido, en cualquier orden
        self.assertContains(por_texto, 'Finca de Pedro')
        self.assertNotContains(por_texto, 'Casa Test')
        por_correo = self.client.get(reverse('propiedades:lista'), {'q': 'prop@t.test'})
        self.assertContains(por_correo, 'Casa Test')
        self.assertNotContains(por_correo, 'Finca de Pedro')

    def test_propietario_y_contador_no_ven_la_columna_propietario(self):
        for usuario in (self.prop, self.cont):
            self.entrar(usuario)
            self.assertNotContains(self.client.get(reverse('propiedades:lista')), '<th>Propietario</th>')

    def test_el_admin_edita_y_cambia_modalidad_con_las_mismas_reglas(self):
        self.entrar(self.admin)
        r = self.client.post(reverse('propiedades:editar', args=[self.depto.pk]), {
            'nombre_propiedad': 'Depto Editado', 'tipo_inmueble': self.depto.tipo_inmueble_id, 'estado': self.depto.estado_id})
        self.assertEqual(r.status_code, 302)
        self.depto.refresh_from_db()
        self.assertEqual((self.depto.nombre_propiedad, self.depto.usuario_id), ('Depto Editado', self.prop.pk))   # el dueño no cambia
        r = self.client.post(reverse('propiedades:modalidad', args=[self.depto.pk]), {'modalidad': 2, 'accion': 'programar'})
        self.assertEqual(r.status_code, 302)
        r = self.client.post(reverse('propiedades:modalidad', args=[self.depto.pk]), {'modalidad': 2, 'accion': 'programar'})
        self.assertContains(r, 'Ya existe un cambio de modalidad programado')   # las mismas reglas que el propietario
        self.assertContains(self.client.get(reverse('propiedades:ficha', args=[self.depto.pk])), 'Propietario')

    def test_nadie_elimina_propiedades_ni_el_contador_las_modifica(self):
        resolver = [u.name for u in __import__('apps.propiedades.urls', fromlist=['urlpatterns']).urlpatterns]
        self.assertFalse([n for n in resolver if 'elimin' in (n or '') or 'borrar' in (n or '')])
        self.entrar(self.cont)
        self.assertEqual(self.client.get(reverse('propiedades:crear')).status_code, 403)
        self.assertEqual(self.client.get(reverse('propiedades:editar', args=[self.depto.pk])).status_code, 403)


class TestEscenasPorModulo(BaseSWGI):
    def test_cada_modulo_muestra_su_franja_una_sola_vez(self):
        casos = (('propiedades:lista', 'propiedades'), ('inventario:lista', 'inventario'), ('movimientos:lista', 'movimientos'),
                 ('contratos:lista', 'contratos'))
        self.entrar(self.prop)
        for nombre, escena in casos:
            pagina = self.client.get(reverse(nombre))
            self.assertContains(pagina, f'data-escena="{escena}"', count=1, msg_prefix=nombre)

    def test_el_contador_ve_la_franja_contable_al_elegir_propietario(self):
        self.client.logout()
        self.client.login(username=self.cont.email_usuario, password='Clave-de-prueba-123')
        self.assertContains(self.client.get(reverse('gestion_contable')), 'data-escena="contable"')

    def test_catalogos_cambia_la_escena_con_el_modulo(self):
        self.entrar(self.admin)
        self.assertContains(self.client.get(reverse('catalogos') + '?modulo=inventario'), 'data-escena="inventario"')
        self.assertContains(self.client.get(reverse('catalogos') + '?modulo=contratos'), 'data-escena="contratos"')


class TestOjoDeContrasena(BaseSWGI):
    def test_acceso_registro_y_perfil_cargan_el_script_del_ojo(self):
        self.assertContains(self.client.get(reverse('acceso')), 'js/ver-contrasena.js')
        self.assertContains(self.client.get(reverse('registro')), 'js/ver-contrasena.js')
        self.entrar(self.prop)
        self.assertContains(self.client.get(reverse('perfil')), 'js/ver-contrasena.js')


@override_settings(SWGI_SOPORTE_CORREO='soporte@example.com')
class TestCorreoDeSoporte(BaseSWGI):
    DATOS = {'modulo': 'inventario', 'catalogo': 'estado_item', 'opcion': 'En reparación'}

    @override_settings(SWGI_CORREO_ACTIVO=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_el_correo_lleva_los_datos_ordenados_y_el_boton_para_agregarla(self):
        self.entrar(self.prop)
        self.client.post(reverse('soporte'), self.DATOS)
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        for texto in ('Solicitante', 'Estado de ítem de inventario', 'En reparación', 'Agregar en Catálogos', '/catalogos/?catalogo=estado_item'):
            self.assertIn(texto, correo.body)
        self.assertIn('Agregar en Catálogos', correo.alternatives[0][0])
        self.assertEqual(correo.reply_to, [self.prop.email_usuario])

    @override_settings(SWGI_CORREO_ACTIVO=True, EMAIL_HOST_USER='soporte@example.com', EMAIL_HOST_PASSWORD='mala')
    def test_si_gmail_rechaza_la_clave_se_explica_el_motivo_y_queda_el_borrador(self):
        self.entrar(self.prop)
        with patch('django.core.mail.message.EmailMessage.send', side_effect=SMTPAuthenticationError(535, b'bad')):
            r = self.client.post(reverse('soporte'), self.DATOS)
        self.assertContains(r, 'Motivo: Gmail no aceptó la cuenta')
        self.assertContains(r, 'Abrir en Gmail')
        texto = r.context['respaldo']['gmail']
        self.assertIn('mail.google.com', texto)
        self.assertIn('Para+agregarla', texto)                               # el borrador de Gmail trae los pasos

    @override_settings(SWGI_CORREO_ACTIVO=False, EMAIL_HOST_USER='', EMAIL_HOST_PASSWORD='')
    def test_sin_configurar_dice_que_falta(self):
        self.entrar(self.prop)
        r = self.client.post(reverse('soporte'), self.DATOS)
        self.assertContains(r, 'El envío de correos todavía no está activado')

    def test_el_borrador_esta_escrito_en_primera_persona_con_los_pasos(self):
        self.entrar(self.prop)
        r = self.client.post(reverse('soporte'), self.DATOS)
        from urllib.parse import parse_qs, urlparse
        cuerpo = parse_qs(urlparse(r.context['respaldo']['gmail']).query)['body'][0]
        self.assertTrue(cuerpo.startswith('Hola, administrador de SWGI'))
        for texto in ('Opción nueva:', '1. Abre este enlace', '2. Revisa el texto', 'Gracias,'):
            self.assertIn(texto, cuerpo)

    @override_settings(SWGI_SOPORTE_CORREO='', SWGI_CORREO_ACTIVO=False)
    def test_la_pagina_correo_avisa_si_el_destino_es_de_demostracion(self):
        self.entrar(self.admin)
        r = self.client.get(reverse('correo'))
        self.assertContains(r, 'dirección de ejemplo')
        self.assertContains(r, 'Actualizar perfil')
        self.assertNotContains(r, 'SWGI_SOPORTE_CORREO</code> en el archivo')


class TestFormatoDePredioYClaveCatastral(BaseSWGI):
    def datos(self, **cambios):
        return {'nombre_propiedad': 'Lote formato', 'tipo_inmueble': self.depto.tipo_inmueble_id, 'modalidad': 1,
                'provincia': 'Pichincha', 'ciudad': 'Distrito Metropolitano De Quito', 'parroquia': 'Cumbayá',
                'tipo_identificador': 'predio', 'identificador': '1234567', **cambios}

    def test_el_navegador_tambien_avisa_de_solo_ceros(self):
        """La pantalla valida igual que el servidor: «000000» se marca mientras se escribe, no solo al guardar."""
        from pathlib import Path
        from django.conf import settings
        js = (Path(settings.FRONTEND_DIR) / 'static/js/validacion-formularios.js').read_text(encoding='utf-8')
        self.assertIn('no puede ser solo ceros', js)
        self.entrar(self.prop)
        self.assertContains(self.client.post(reverse('propiedades:crear'), self.datos(identificador='000000')), 'solo ceros')

    def test_numero_de_predio_solo_digitos_hasta_20(self):
        self.entrar(self.prop)
        url = reverse('propiedades:crear')
        for malo, texto in (('A-123', 'solo números'), ('12 34', 'solo números'), ('1' * 21, 'máximo 20')):
            r = self.client.post(url, self.datos(identificador=malo))
            self.assertContains(r, texto, msg_prefix=malo)
        self.assertEqual(self.client.post(url, self.datos(identificador='9' * 20)).status_code, 302)

    def test_clave_catastral_de_6_a_25_digitos_con_separadores(self):
        self.entrar(self.prop)
        url = reverse('propiedades:crear')
        base = self.datos(tipo_identificador='clave_catastral')
        self.assertContains(self.client.post(url, {**base, 'identificador': '12-34'}), 'al menos 6')
        self.assertContains(self.client.post(url, {**base, 'identificador': '1' * 26}), 'máximo 25')
        self.assertContains(self.client.post(url, {**base, 'identificador': '17-AB-123456'}), 'solo números')
        self.assertEqual(self.client.post(url, {**base, 'identificador': '96-0013-001-57-0-0'}).status_code, 302)

    def test_la_misma_clave_con_otro_formato_cuenta_como_repetida(self):
        self.entrar(self.prop)
        url = reverse('propiedades:crear')
        base = self.datos(tipo_identificador='clave_catastral', identificador='17-01-50-01-002-003')
        self.assertEqual(self.client.post(url, base).status_code, 302)
        r = self.client.post(url, {**base, 'nombre_propiedad': 'Otro lote', 'identificador': '17.01.50.01.002.003'})
        self.assertContains(r, 'Ya hay una propiedad')

    def test_la_pantalla_trae_el_formato_para_validar_mientras_se_escribe(self):
        self.entrar(self.prop)
        r = self.client.get(reverse('propiedades:crear'))
        self.assertContains(r, 'data-formatos=')
        self.assertContains(r, 'maxlength')

    def test_un_identificador_historico_no_bloquea_editar_otros_datos(self):
        Propiedad.objects.filter(pk=self.depto.pk).update(identificador='PREDIO:A-123')   # dato anterior al formato actual
        self.entrar(self.prop)
        url = reverse('propiedades:editar', args=[self.depto.pk])
        datos = {'nombre_propiedad': 'Depto Test', 'tipo_inmueble': self.depto.tipo_inmueble_id, 'estado': self.depto.estado_id,
                 'tipo_identificador': 'predio', 'identificador': 'A-123'}
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        r = self.client.post(url, {**datos, 'identificador': 'B-9'})                    # si lo cambia, sí debe cumplir el formato
        self.assertContains(r, 'solo números')


class TestIconosMasGrandes(BaseSWGI):
    def test_ficha_usa_iconos_de_22_px_para_editar_y_agregar(self):
        self.entrar(self.prop)
        pagina = self.client.get(reverse('propiedades:ficha', args=[self.depto.pk]))
        self.assertGreaterEqual(pagina.content.decode().count('width="22" height="22"'), 2)
