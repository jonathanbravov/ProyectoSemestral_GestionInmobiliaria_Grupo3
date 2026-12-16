"""Ronda 8: correo verdadero al crear cuenta, validación en tiempo real, respuesta por correo a las solicitudes,
escenas del administrador, un solo ojo, fondo de día/noche y correo sin datos técnicos."""
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.test import override_settings
from django.urls import reverse

from apps.nucleo import correo_real, registros
from apps.nucleo.models import Persona

from .base import CLAVE, BaseSWGI

MAIL = dict(SWGI_CORREO_ACTIVO=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


def estatico(ruta):
    return (Path(settings.FRONTEND_DIR) / 'static' / ruta).read_text(encoding='utf-8')


class TestCorreoVerdadero(BaseSWGI):
    DATOS = {'rol': 'Propietario', 'nombre': 'Maria', 'apellido': 'Pena', 'usuario': 'maria.pena', 'email': 'maria@nuevo.test',
             'password': CLAVE, 'password2': CLAVE}

    @override_settings(SWGI_VERIFICAR_CORREO=True)
    def test_registro_rechaza_un_dominio_que_no_existe(self):
        with patch.object(correo_real, 'consultar_dns', return_value='no_existe'):
            r = self.client.post(reverse('registro'), {**self.DATOS, 'email': 'maria@dominio-inventado.com'})
        self.assertContains(r, 'no existe o no recibe correos')
        self.assertFalse(Persona.objects.filter(email='maria@dominio-inventado.com').exists())

    @override_settings(SWGI_VERIFICAR_CORREO=True)
    def test_registro_acepta_un_dominio_que_recibe_correo(self):
        correo_real._memoria.clear()
        with patch.object(correo_real, 'consultar_dns', return_value='existe'):
            r = self.client.post(reverse('registro'), {**self.DATOS, 'email': 'maria@gmail.com'})
        self.assertEqual(r.status_code, 302)

    def test_registro_rechaza_temporales_y_errores_de_tecleo(self):
        for correo, texto in (('x@mailinator.com', 'temporales'), ('x@gmial.com', 'gmail.com'), ('x@gmail', 'dirección de correo electrónico válida')):
            r = self.client.post(reverse('registro'), {**self.DATOS, 'email': correo})
            self.assertContains(r, texto, msg_prefix=correo)

    @override_settings(SWGI_VERIFICAR_CORREO=True)
    def test_el_perfil_no_vuelve_a_revisar_un_correo_que_no_cambio(self):
        self.entrar(self.prop)
        with patch.object(correo_real, 'consultar_dns', return_value='no_existe') as dns:
            r = self.client.post(reverse('perfil'), {'nombre': 'Ana', 'apellido': 'Gil', 'usuario': 'prop', 'email': self.prop.email_usuario})
        self.assertEqual(r.status_code, 302)
        dns.assert_not_called()

    @override_settings(SWGI_VERIFICAR_CORREO=True)
    def test_el_perfil_revisa_el_correo_nuevo(self):
        self.entrar(self.prop)
        with patch.object(correo_real, 'consultar_dns', return_value='no_existe'):
            r = self.client.post(reverse('perfil'), {'nombre': 'Ana', 'apellido': 'Gil', 'usuario': 'prop', 'email': 'nuevo@falso-falso.com',
                                                     'actual': CLAVE})
        self.assertContains(r, 'no existe o no recibe correos')


class TestValidacionEnVivo(BaseSWGI):
    def consulta(self, campo, valor):
        return self.client.post(reverse('validar_cuenta'), {'campo': campo, 'valor': valor}).json()['error']

    def test_usuario_ocupado_corto_y_con_arroba(self):
        self.assertIn('ya está en uso', self.consulta('usuario', 'PROP'))
        self.assertIn('al menos 3', self.consulta('usuario', 'ab'))
        self.assertIn('@', self.consulta('usuario', 'a@bc'))
        self.assertEqual(self.consulta('usuario', 'usuario.libre'), '')

    def test_correo_repetido_o_mal_escrito(self):
        self.assertIn('Ya existe una cuenta', self.consulta('email', 'PROP@t.test'))
        self.assertIn('gmail.com', self.consulta('email', 'x@gmial.com'))
        self.assertEqual(self.consulta('email', 'libre@t.test'), '')

    def test_el_propio_usuario_no_choca_consigo_mismo(self):
        self.entrar(self.prop)
        self.assertEqual(self.consulta('usuario', 'prop'), '')
        self.assertEqual(self.consulta('email', self.prop.email_usuario), '')
        self.assertIn('Ya existe una cuenta', self.consulta('email', self.cont.email_usuario))

    def test_campo_desconocido_y_metodo_get(self):
        self.assertEqual(self.client.post(reverse('validar_cuenta'), {'campo': 'otro', 'valor': 'x'}).status_code, 400)
        self.assertEqual(self.client.get(reverse('validar_cuenta')).status_code, 405)

    def test_limite_de_consultas_por_direccion(self):
        from django.core.cache import cache
        cache.clear()
        for _ in range(60):
            self.client.post(reverse('validar_cuenta'), {'campo': 'usuario', 'valor': 'abc'})
        r = self.client.post(reverse('validar_cuenta'), {'campo': 'usuario', 'valor': 'abc'})
        self.assertEqual(r.status_code, 429)
        cache.clear()

    def test_las_paginas_marcan_los_campos_para_validar_mientras_se_escribe(self):
        registro = self.client.get(reverse('registro'))
        for atributo in ('data-letras="1"', 'data-regla="usuario"', 'data-regla="email"', 'data-regla="clave"', 'data-igual="password"',
                         f'data-validar-url="{reverse("validar_cuenta")}"', 'js/validacion-formularios.js'):
            self.assertContains(registro, atributo)
        self.entrar(self.prop)
        perfil = self.client.get(reverse('perfil'))
        for atributo in ('data-letras="1"', 'data-actual="1"', 'data-igual="nueva"', f'data-original="{self.prop.email_usuario}"'):
            self.assertContains(perfil, atributo)

    def test_el_script_trae_las_reglas_de_las_cuentas(self):
        js = estatico('js/validacion-formularios.js')
        for texto in ('Esta contraseña es demasiado corta', 'Las contraseñas no coinciden.', 'Escribe tu contraseña actual',
                      'al menos 3 caracteres', 'Escribe un correo válido'):
            self.assertIn(texto, js)


class TestIdentificadorAntiguoNoSeMarca(BaseSWGI):
    def test_la_edicion_conserva_un_identificador_antiguo_en_el_navegador(self):
        from apps.nucleo.models import Propiedad
        self.depto.identificador = Propiedad.componer_identificador('predio', 'PRE-001')
        self.depto.save()
        self.entrar(self.prop)
        pagina = self.client.get(reverse('propiedades:editar', args=[self.depto.pk]))
        self.assertContains(pagina, 'data-original="PRE-001"')
        self.assertContains(pagina, 'data-tipo-original="predio"')
        self.assertNotContains(pagina, ' pattern=')       # el formato lo aplica el script (data-patron), no el atributo nativo

    def test_la_pagina_de_crear_no_trae_valor_original(self):
        self.entrar(self.prop)
        self.assertNotContains(self.client.get(reverse('propiedades:crear')), 'data-original')


class TestRespuestaPorCorreoALasSolicitudes(BaseSWGI):
    DATOS = {'modulo': 'inventario', 'catalogo': 'estado_item', 'opcion': 'En reparación'}

    def pedir(self):
        registros.registrar_solicitud_soporte(self.prop, self.DATOS['catalogo'], self.DATOS['opcion'], True)

    @override_settings(**MAIL)
    def test_al_agregar_la_opcion_se_avisa_a_quien_la_pidio(self):
        self.pedir()
        self.entrar(self.admin)
        r = self.client.post(reverse('catalogos') + '?modulo=inventario', {'catalogo': 'estado_item', 'nombre': 'En reparación'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, [self.prop.email_usuario])
        self.assertIn('Tu solicitud fue aplicada', correo.subject)
        self.assertIn('En reparación', correo.body)

    @override_settings(**MAIL)
    def test_al_descartar_se_avisa_con_el_motivo(self):
        self.pedir()
        pk = [f['id'] for f in __import__('apps.nucleo.atencion', fromlist=['x']).solicitudes_con_estado()][0]
        self.entrar(self.admin)
        self.client.post(reverse('solicitud_descartar', args=[pk]), {'motivo': 'Ya existe una opción parecida'})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.prop.email_usuario])
        self.assertIn('descartada', mail.outbox[0].subject)
        self.assertIn('Ya existe una opción parecida', mail.outbox[0].body)

    @override_settings(**MAIL)
    def test_no_se_avisa_dos_veces_ni_a_quien_no_pidio_nada(self):
        self.entrar(self.admin)
        self.client.post(reverse('catalogos') + '?modulo=inventario', {'catalogo': 'estado_item', 'nombre': 'Otra opción'})
        self.assertEqual(len(mail.outbox), 0)
        self.pedir()
        self.client.post(reverse('catalogos') + '?modulo=inventario', {'catalogo': 'estado_item', 'nombre': 'En reparación'})
        self.client.post(reverse('catalogos') + '?modulo=inventario', {'catalogo': 'estado_item', 'nombre': 'En reparación'})   # repetida: no avisa otra vez
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(SWGI_CORREO_ACTIVO=False)
    def test_si_el_correo_no_esta_activo_la_accion_se_hace_igual_y_se_avisa_al_admin(self):
        self.pedir()
        self.entrar(self.admin)
        r = self.client.post(reverse('catalogos') + '?modulo=inventario', {'catalogo': 'estado_item', 'nombre': 'En reparación'}, follow=True)
        self.assertContains(r, 'agregada')
        self.assertContains(r, 'No se pudo avisar por correo')


class TestCorreoSinDatosTecnicosNiPrueba(BaseSWGI):
    def test_mensajes_en_palabras_del_usuario(self):
        from smtplib import SMTPAuthenticationError
        from apps.nucleo.servicios import correo
        texto = correo.explicar_error(SMTPAuthenticationError(535, b'x'))
        self.assertIn('contraseña de aplicación', texto)
        for tecnico in ('smtp.gmail.com', '587', 'SMTP_USUARIO', '.env', 'docker'):
            self.assertNotIn(tecnico, texto)
        with override_settings(EMAIL_HOST_USER='', EMAIL_HOST_PASSWORD=''):
            self.assertNotIn('.env', correo.falta_configurar())

    @override_settings(SWGI_SOPORTE_CORREO='', SWGI_CORREO_ACTIVO=True)
    def test_la_pagina_no_muestra_servidor_ni_boton_de_prueba(self):
        self.entrar(self.admin)
        pagina = self.client.get(reverse('correo'))
        self.assertNotContains(pagina, 'Servidor')
        self.assertNotContains(pagina, 'correo de prueba')
        self.assertContains(pagina, 'data-escena="correo"')


class TestEscenasDelAdministradorYAcceso(BaseSWGI):
    def test_usuarios_y_correo_tienen_su_animacion(self):
        self.entrar(self.admin)
        self.assertContains(self.client.get(reverse('usuarios_lista')), 'data-escena="usuarios"', count=1)
        self.assertContains(self.client.get(reverse('correo')), 'data-escena="correo"', count=1)

    def test_el_acceso_tiene_fondo_de_dia_y_de_noche(self):
        pagina = self.client.get(reverse('acceso'))
        for texto in ('swgi-fondo-sol', 'swgi-fondo-luna', 'de-dia', 'de-noche', 'js/momento-del-dia.js'):
            self.assertContains(pagina, texto)
        js = estatico('js/momento-del-dia.js')
        self.assertIn("'dia' : 'noche'", js)
        self.assertIn('data-momento="dia"', estatico('css/swgi.css'))

    def test_un_solo_ojo_se_oculta_el_del_navegador(self):
        self.assertIn('::-ms-reveal', estatico('css/swgi.css'))


class TestCatalogoSinCandado(BaseSWGI):
    def test_una_categoria_del_sistema_sin_uso_se_edita_y_se_elimina_como_las_demas(self):
        from apps.nucleo.models import Categoria
        self.entrar(self.admin)
        comision = Categoria.objects.get(entidad_categoria='EGRESO', nombre_categoria='Comisión de administrador')
        pagina = self.client.get(reverse('catalogos') + '?modulo=movimientos')
        self.assertNotContains(pagina, 'Opción del sistema')
        self.assertContains(pagina, reverse('catalogo_eliminar', args=['categoria_egreso', comision.pk]))
        self.assertContains(pagina, reverse('catalogo_editar', args=['categoria_egreso', comision.pk]))
        self.client.post(reverse('catalogo_eliminar', args=['categoria_egreso', comision.pk]))
        self.assertFalse(Categoria.objects.filter(pk=comision.pk).exists())
        # Abrir pantallas no la hace reaparecer; el sistema la recrea solo cuando la usa.
        self.client.get(reverse('movimientos:categorias'))
        self.assertFalse(Categoria.objects.filter(entidad_categoria='EGRESO', nombre_categoria='Comisión de administrador').exists())

    def test_si_esta_en_uso_queda_la_x_gris_y_no_se_elimina(self):
        from apps.movimientos import servicios as srv_mov
        from apps.nucleo.models import Categoria
        luz = Categoria.objects.get(entidad_categoria='EGRESO', nombre_categoria='Luz')
        srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', luz, self.hoy, __import__('decimal').Decimal('30'))
        self.entrar(self.admin)
        self.client.post(reverse('catalogo_eliminar', args=['categoria_egreso', luz.pk]))
        self.assertTrue(Categoria.objects.filter(pk=luz.pk).exists())
        pagina = self.client.get(reverse('catalogos') + '?modulo=movimientos')
        self.assertContains(pagina, 'swgi-opcion-bloqueada')

    def test_los_estados_que_el_codigo_busca_por_nombre_siguen_protegidos_sin_candado(self):
        from apps.nucleo.models import Estado
        activa = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Activa')
        self.entrar(self.admin)
        self.client.post(reverse('catalogo_eliminar', args=['estado_propiedad', activa.pk]))
        self.assertTrue(Estado.objects.filter(pk=activa.pk).exists())
        pagina = self.client.get(reverse('catalogos') + '?modulo=propiedades')
        self.assertNotContains(pagina, 'aria-label="Opción del sistema"')
        self.assertContains(pagina, 'swgi-opcion-bloqueada')       # la misma X gris que las opciones en uso


class TestSeguirReponiendoHastaCompletar(BaseSWGI):
    def datos(self, **cambios):
        from datetime import timedelta
        from decimal import Decimal
        from django.utils.timezone import localdate
        from apps.inventario import servicios as inventario
        hoy = localdate()
        return {'descripcion': 'Cama queen', 'categoria': self.cat('INVENTARIO', 'Mobiliario'), 'cantidad': 2, 'valor_unitario': Decimal('300'),
                'estado': inventario.estado('Nuevo'), 'fecha_incorporacion': hoy, 'fecha_adquisicion': hoy - timedelta(days=1), **cambios}

    def baja(self, cantidad=4):
        from apps.inventario import servicios as inventario
        bien = inventario.registrar_item(self.prop, self.depto, self.datos(cantidad=cantidad))
        inventario.cambiar_estado(self.prop, bien, inventario.estado(inventario.BAJA), 'Rotas')
        return bien

    def test_se_puede_reponer_en_varias_veces_hasta_completar(self):
        from apps.inventario import servicios as inventario
        from apps.nucleo import registros
        bien = self.baja(4)
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva A', cantidad=1))
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva B', cantidad=2))      # segunda reposición: antes se rechazaba
        bien.refresh_from_db()
        self.assertEqual(registros.cantidades_repuestas()[bien.pk], 3)
        self.assertEqual(registros.ultimas_repuestas()[bien.pk], 2)
        self.assertEqual(inventario.unidades_faltantes(bien), 1)
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva C', cantidad=1))
        bien.refresh_from_db()
        self.assertEqual(inventario.unidades_faltantes(bien), 0)
        with self.assertRaisesMessage(inventario.ReglaInventario, 'ya está repuesto por completo'):
            inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva D', cantidad=1))

    def test_no_se_pasa_del_maximo_que_falta(self):
        from apps.inventario import servicios as inventario
        bien = self.baja(4)
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva A', cantidad=3))
        bien.refresh_from_db()
        with self.assertRaisesMessage(inventario.ReglaInventario, 'solo faltan 1'):
            inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva B', cantidad=2))

    def test_la_tabla_ofrece_seguir_reponiendo_hasta_que_se_complete(self):
        from apps.inventario import servicios as inventario
        bien = self.baja(4)
        self.entrar(self.prop)
        url = reverse('inventario:propiedad', args=[self.depto.pk])
        self.assertContains(self.client.get(url), reverse('inventario:reponer', args=[bien.pk]))
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva A', cantidad=1))
        pagina = self.client.get(url)
        self.assertContains(pagina, 'Seguir reponiendo')
        self.assertContains(pagina, 'Faltan 3 por reponer')
        inventario.reponer(self.prop, ItemInventario_pk(bien), self.datos(descripcion='Cama nueva B', cantidad=3))
        pagina = self.client.get(url)
        self.assertNotContains(pagina, 'Seguir reponiendo')
        self.assertNotContains(pagina, reverse('inventario:reponer', args=[bien.pk]))
        self.assertContains(pagina, 'Repuesto')

    def test_el_formulario_propone_las_unidades_que_faltan(self):
        from apps.inventario import servicios as inventario
        bien = self.baja(5)
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva A', cantidad=2))
        self.entrar(self.prop)
        r = self.client.get(reverse('inventario:reponer', args=[bien.pk]))
        self.assertEqual(r.context['form'].initial['cantidad'], 3)
        self.assertContains(r, 'Ya repusiste 2; faltan 3')
        r = self.client.post(reverse('inventario:reponer', args=[bien.pk]), {
            'descripcion': 'Cama nueva B', 'categoria': self.cat('INVENTARIO', 'Mobiliario').pk, 'cantidad': 4, 'valor_unitario': '300',
            'fecha_adquisicion': self.hoy.isoformat(), 'fecha_incorporacion': self.hoy.isoformat()})
        self.assertContains(r, 'Solo faltan 3 unidades por reponer')

    def test_si_ya_esta_completa_el_formulario_redirige(self):
        from apps.inventario import servicios as inventario
        bien = self.baja(2)
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva A', cantidad=2))
        self.entrar(self.prop)
        r = self.client.get(reverse('inventario:reponer', args=[bien.pk]))
        self.assertRedirects(r, reverse('inventario:propiedad', args=[self.depto.pk]), fetch_redirect_response=False)

    def test_la_ficha_lista_las_reposiciones_anteriores(self):
        from apps.inventario import servicios as inventario
        bien = self.baja(4)
        primero = inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva A', cantidad=1))
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva B', cantidad=2))
        self.entrar(self.prop)
        ficha = self.client.get(reverse('inventario:item', args=[bien.pk]))
        self.assertContains(ficha, 'Seguir reponiendo')
        self.assertContains(ficha, '1 unidad antes con')
        self.assertContains(ficha, 'Cama nueva A')
        antes = self.client.get(reverse('inventario:item', args=[primero.pk]))
        self.assertContains(antes, 'Repone a')           # el primer ítem repuesto sigue enlazado a la baja que repuso


def ItemInventario_pk(bien):
    from apps.nucleo.models import ItemInventario
    return ItemInventario.objects.get(pk=bien.pk)
