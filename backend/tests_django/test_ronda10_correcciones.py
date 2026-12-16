"""Ronda 10: correcciones del incremento 1.

1. Contratos de arrendamiento sin vigencias superpuestas en la misma propiedad (registro, renovación y modificación).
2. Cobro del canon calculado por contrato; resumen, mensaje y recibo coinciden.
3. «Adjuntar documento» a un movimiento ya registrado sin comprobante (no crea otro movimiento).
4. Texto de «Corrección inmediata» sin paréntesis y con ayuda visual.
5. Sin rol de cuenta «Administrador externo» (CR-07 retirado): solo los tres roles internos inician sesión.
"""
import datetime
import io
from decimal import Decimal as D

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from pypdf import PdfReader

from apps.contratos import servicios as sc
from apps.movimientos import servicios as srv_mov
from apps.nucleo.models import (AccionAuditoria, Auditoria, Contrato, ContratoArrendamiento, MovimientoFinanciero, PagoArrendamiento,
                                Rol, Usuario)

from .base import CLAVE, PDF, BaseSWGI, pdf

UN_DIA = datetime.timedelta(days=1)


class _ConContratos(BaseSWGI):
    URL = '/contratos/nuevo/arrendamiento/'

    def datos(self, inicio, fin, **extra):
        d = {'propiedad': self.depto.pk, 'inquilino': self.inquilino.pk, 'fecha_firma': inicio.isoformat(),
             'fecha_inicio': inicio.isoformat(), 'fecha_fin': fin.isoformat(), 'garantia': '450', 'pago_mensual': '450',
             'dia_pago': '5', 'archivo': pdf(), 'confirmar_resumen': 'true'}
        d.update(extra)
        return d

    def arr(self, inicio, fin, canon='450', anterior=None):
        c = sc.registrar_contrato('arrendamiento', self.depto, pdf(), {
            'fecha_firma': min(inicio, self.hoy), 'fecha_inicio': inicio, 'fecha_fin': fin, 'dias_alerta': 30,
            'inquilino': self.inquilino, 'garantia': D(canon), 'pago_mensual': D(canon), 'dia_pago': 5}, anterior=anterior)
        return ContratoArrendamiento.objects.get(contrato=c)


class TestContratosSinSuperposicion(_ConContratos):
    def test_formulario_rechaza_vigencia_superpuesta_con_mensaje_claro(self):
        vigente = self.contrato_arr()
        self.entrar(self.prop)
        inicio = self.hoy - datetime.timedelta(days=10)
        r = self.client.post(self.URL, self.datos(inicio, inicio + datetime.timedelta(days=200)))
        self.assertContains(r, sc.MENSAJE_SUPERPOSICION)
        self.assertContains(r, f'Contrato {vigente.contrato_id} (Vigente)')
        self.assertEqual(ContratoArrendamiento.objects.count(), 1)

    def test_rango_contiguo_si_se_permite(self):
        vigente = self.contrato_arr()
        self.entrar(self.prop)
        inicio = vigente.contrato.fecha_fin + UN_DIA
        r = self.client.post(self.URL, self.datos(self.hoy, inicio + datetime.timedelta(days=365), fecha_inicio=inicio.isoformat()))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(ContratoArrendamiento.objects.count(), 2)

    def test_servicio_valida_aunque_no_pase_por_el_formulario(self):
        self.contrato_arr()
        with self.assertRaisesMessage(ValidationError, sc.MENSAJE_SUPERPOSICION):
            self.arr(self.hoy, self.hoy + datetime.timedelta(days=30))
        self.assertEqual(ContratoArrendamiento.objects.count(), 1)

    def test_contrato_vencido_que_aun_se_cruza_bloquea(self):
        vencido = self.arr(self.hoy - datetime.timedelta(days=200), self.hoy - datetime.timedelta(days=20))
        sc.actualizar_estados(self.hoy)
        vencido.contrato.refresh_from_db()
        self.assertEqual(vencido.contrato.estado.nombre_estado, 'Vencido')
        with self.assertRaises(ValidationError):
            self.arr(self.hoy - datetime.timedelta(days=30), self.hoy + datetime.timedelta(days=300))
        self.arr(self.hoy - datetime.timedelta(days=19), self.hoy + datetime.timedelta(days=300))   # empieza al día siguiente: válido

    def test_renovacion_no_choca_con_el_contrato_que_reemplaza(self):
        actual = self.contrato_arr()
        self.entrar(self.prop)
        inicio = self.hoy + datetime.timedelta(days=10)       # modificación de condiciones a mitad de la vigencia
        r = self.client.post(f'/contratos/{actual.contrato_id}/renovar/',
                             self.datos(inicio, inicio + datetime.timedelta(days=365), fecha_firma=self.hoy.isoformat(), pago_mensual='500'))
        self.assertEqual(r.status_code, 302)
        actual.contrato.refresh_from_db()
        self.assertEqual(actual.contrato.estado.nombre_estado, 'Terminado')
        # El Terminado rige hasta el día anterior al nuevo: ese tramo sigue ocupado, el resto ya no cuenta como cruce.
        nuevo = Contrato.objects.get(contrato_renueva=actual.contrato)
        self.assertEqual(sc.arrendamiento_superpuesto(self.depto, self.hoy, inicio - UN_DIA, excluir=nuevo), actual.contrato)
        self.assertIsNone(sc.arrendamiento_superpuesto(self.depto, inicio, inicio + datetime.timedelta(days=30), excluir=nuevo))

    def test_renovacion_no_puede_cruzarse_con_otro_contrato(self):
        primero = self.arr(self.hoy - datetime.timedelta(days=100), self.hoy - datetime.timedelta(days=50))
        segundo = self.arr(self.hoy - datetime.timedelta(days=49), self.hoy + datetime.timedelta(days=300))
        self.entrar(self.prop)
        inicio = self.hoy - datetime.timedelta(days=60)       # vuelve a cubrir días del segundo contrato
        r = self.client.post(f'/contratos/{primero.contrato_id}/renovar/', self.datos(inicio, self.hoy + datetime.timedelta(days=400)))
        self.assertContains(r, sc.MENSAJE_SUPERPOSICION)
        self.assertContains(r, f'Contrato {segundo.contrato_id}')
        self.assertEqual(ContratoArrendamiento.objects.count(), 2)

    def test_el_formulario_entrega_los_rangos_para_avisar_en_el_navegador(self):
        vigente = self.contrato_arr()
        self.entrar(self.prop)
        r = self.client.get(self.URL)
        self.assertContains(r, 'id="rangos-ocupados"')
        self.assertContains(r, 'id="aviso-superposicion"')
        self.assertEqual(r.context['rangos_ocupados'][str(self.depto.pk)][0]['contrato'], vigente.contrato_id)


class TestCanonPorContrato(_ConContratos):
    def test_contrato_distinto_de_la_misma_propiedad_no_afecta_el_saldo(self):
        anterior = self.arr(self.hoy - datetime.timedelta(days=120), self.hoy - UN_DIA, canon='450')
        nuevo = self.arr(self.hoy, self.hoy + datetime.timedelta(days=365), canon='500')
        srv_mov.registrar_pago_canon(self.prop, anterior, self.hoy, D('450'))     # el mismo inquilino paga el contrato anterior
        self.assertEqual(srv_mov.resumen_canon(nuevo, self.hoy)['pendiente_antes'], D('500'))
        pago, reparto = srv_mov.registrar_pago_canon(self.prop, nuevo, self.hoy, D('200'))
        self.assertEqual(reparto['pendiente_final'], D('300.00'))
        self.assertEqual(pago.contrato_arrendamiento_id, nuevo.pk)
        self.assertEqual(srv_mov.detalle_recibo(pago)['pendiente'], D('300.00'))
        with self.assertRaisesMessage(srv_mov.ReglaMovimiento, 'ya está pagado'):
            srv_mov.resumen_canon(anterior, self.hoy)

    def test_pagos_previos_del_mismo_contrato_y_excedente(self):
        ca = self.contrato_arr('450')
        p1, r1 = srv_mov.registrar_pago_canon(self.prop, ca, self.hoy, D('200'))                     # parcial
        self.assertEqual(srv_mov.resumen_canon(ca, self.hoy)['pendiente_antes'], D('250.00'))         # toma el pago previo
        p2, r2 = srv_mov.registrar_pago_canon(self.prop, ca, self.hoy, D('300'), tratamiento='SALDO')  # completa con excedente
        self.assertEqual((r2['excedente'], r2['pendiente_final']), (D('50.00'), D('0.00')))
        for pago, antes, despues in ((p1, D('450.00'), D('250.00')), (p2, D('250.00'), D('0.00'))):
            d = srv_mov.detalle_recibo(pago)
            self.assertEqual((d['pendiente_antes'], d['pendiente']), (antes, despues))
        self.assertEqual(srv_mov.detalle_recibo(p2)['excedente_a_favor'], D('50.00'))

    def test_importe_minimo_se_muestra_con_coma(self):
        ca = self.contrato_arr('450')
        self.entrar(self.prop)
        r = self.client.post('/movimientos/pagos/nuevo/', {'contrato': ca.pk, 'fecha_pago': self.hoy.isoformat(), 'importe_pagado': '0'})
        self.assertContains(r, 'El importe mínimo es $ 0,01.')
        self.assertNotContains(r, 'mayor o igual a 0.01')

    def test_mensaje_pantalla_y_pdf_del_recibo_coinciden(self):
        ca = self.contrato_arr('450')
        self.entrar(self.prop)
        r = self.client.post('/movimientos/pagos/nuevo/', {'contrato': ca.pk, 'fecha_pago': self.hoy.isoformat(), 'importe_pagado': '120'},
                             follow=True)
        pago = PagoArrendamiento.objects.get()
        self.assertContains(r, f'Pendiente del canon del contrato {ca.contrato_id} después de este cobro: $ 330,00')
        self.assertContains(r, 'Pendiente del canon después de este cobro')
        self.assertContains(r, '$ 330,00')
        # INC-12: un solo formato de importes («$ 0,00», no «$ 0.00») en el recibo y en el mensaje.
        self.assertContains(r, '$ 0,00')
        self.assertNotContains(r, '$ 0.00')
        self.assertNotContains(r, '$ 330.00')
        self.assertContains(r, f'Contrato {ca.contrato_id}')
        contenido = self.client.get(reverse('movimientos:recibo', args=[pago.pk]) + '?pdf=1').content
        texto = ''.join(p.extract_text() for p in PdfReader(io.BytesIO(contenido)).pages)
        self.assertIn(f'Contrato {ca.contrato_id}', texto)
        self.assertIn('330,00', texto)
        self.assertIn('450,00', texto)
        self.assertIn(f'{self.hoy:%d/%m/%Y}', texto)         # INC-12: fecha dd/mm/aaaa, no ISO
        self.assertNotIn(self.hoy.isoformat(), texto)

    def test_previsualizacion_identifica_el_contrato(self):
        ca = self.contrato_arr('450')
        self.entrar(self.prop)
        r = self.client.get(reverse('movimientos:resumen_canon'), {'contrato': ca.pk, 'fecha': self.hoy.isoformat(), 'importe': '450'})
        self.assertEqual(r.json()['contrato_id'], ca.contrato_id)
        self.assertEqual(D(r.json()['pendiente_final']), D('0'))


class TestAdjuntarDocumento(BaseSWGI):
    def setUp(self):
        super().setUp()
        self.mov = srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), self.hoy, D('35'), 'Luz')
        self.url = reverse('movimientos:adjuntar_documento', args=[self.mov.pk])
        self.entrar(self.prop)

    def test_boton_solo_cuando_no_hay_documento(self):
        r = self.client.get(reverse('movimientos:lista'))
        self.assertContains(r, 'Adjuntar documento</a>', count=1)
        self.assertContains(r, f'href="{self.url}"')
        self.client.post(self.url, {'archivo': pdf('luz.pdf'), 'tipo_documento': 'COMPROBANTE_PAGO'})
        r = self.client.get(reverse('movimientos:lista'))
        self.assertNotContains(r, 'Adjuntar documento</a>')
        self.mov.refresh_from_db()
        self.assertContains(r, reverse('documento_descargar', args=[self.mov.documento_id]))

    def test_adjunta_sin_crear_otro_movimiento_y_deja_auditoria(self):
        antes = MovimientoFinanciero.objects.count()
        r = self.client.post(self.url, {'archivo': pdf('factura.pdf'), 'tipo_documento': 'FACTURA', 'numero_documento': '001-001-123'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(MovimientoFinanciero.objects.count(), antes)
        self.mov.refresh_from_db()
        self.assertIsNotNone(self.mov.documento_id)
        self.assertEqual(self.mov.monto, D('35.00'))
        self.assertTrue(self.mov.documento.ruta.startswith('movimientos/facturas/'))
        self.assertIn('N.º 001-001-123', self.mov.descripcion_movimiento)
        registro = Auditoria.objects.filter(descripcion_auditoria__contains=f'al movimiento {self.mov.pk}').get()
        self.assertEqual(AccionAuditoria.objects.get(auditoria=registro).accion, 'MODIFICAR')
        self.assertEqual(registro.usuario_id, self.prop.pk)

    def test_factura_exige_numero_y_no_se_repite_el_archivo(self):
        r = self.client.post(self.url, {'archivo': pdf(), 'tipo_documento': 'FACTURA'})
        self.assertContains(r, 'Escribe el número de la factura o del recibo.')
        otro = srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), self.hoy, D('40'), 'Luz 2')
        self.client.post(self.url, {'archivo': pdf(), 'tipo_documento': 'COMPROBANTE_PAGO'})
        r = self.client.post(reverse('movimientos:adjuntar_documento', args=[otro.pk]), {'archivo': pdf(), 'tipo_documento': 'COMPROBANTE_PAGO'})
        self.assertContains(r, 'Este mismo archivo ya está cargado')
        otro.refresh_from_db()
        self.assertIsNone(otro.documento_id)

    def test_rechaza_formato_no_permitido_y_movimiento_anulado(self):
        r = self.client.post(self.url, {'archivo': SimpleUploadedFile('a.docx', b'PK\x03\x04xx'), 'tipo_documento': 'OTRO'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['form'].errors.get('archivo'))
        srv_mov.anular_movimiento(self.prop, self.mov, 'Error')
        self.assertNotContains(self.client.get(reverse('movimientos:lista')), 'Adjuntar documento</a>')
        r = self.client.post(self.url, {'archivo': SimpleUploadedFile('b.pdf', PDF + b'1'), 'tipo_documento': 'OTRO'})
        self.assertContains(r, 'Solo se adjuntan documentos a movimientos activos.')

    def test_pago_de_canon_sin_comprobante_tambien_lo_admite(self):
        ca = self.contrato_arr()
        pago, _ = srv_mov.registrar_pago_canon(self.prop, ca, self.hoy, D('450'))
        url = reverse('movimientos:adjuntar_documento', args=[pago.movimiento_id])
        self.assertEqual(self.client.get(url).context['form'].initial['tipo_documento'], 'COMPROBANTE_PAGO')
        self.client.post(url, {'archivo': SimpleUploadedFile('t.pdf', PDF + b'2'), 'tipo_documento': 'COMPROBANTE_PAGO'})
        self.assertEqual(PagoArrendamiento.objects.count(), 1)
        self.assertIsNotNone(MovimientoFinanciero.objects.get(pk=pago.movimiento_id).documento_id)

    def test_contador_sin_permiso_de_otro_propietario_no_adjunta(self):
        ajeno = Usuario.objects.create_user('otro@t.test', CLAVE, nombre_usuario='otro', rol=Rol.objects.get(nombre_roles='Propietario'))
        self.entrar(ajeno)
        self.assertEqual(self.client.get(self.url).status_code, 404)


class TestCorreccionInmediata(BaseSWGI):
    def test_texto_sin_parentesis_y_con_nota_visual(self):
        self.entrar(self.prop)
        r = self.client.get(reverse('propiedades:modalidad', args=[self.depto.pk]))
        self.assertContains(r, 'Corrección inmediata de un error')
        self.assertNotContains(r, '(solo si no hay contratos ni movimientos)')
        self.assertContains(r, 'class="swgi-nota-opcion"')
        self.assertContains(r, 'Disponible solo cuando la propiedad no tenga contratos ni movimientos financieros.')


class TestRolAdministradorExterno(BaseSWGI):
    """CR-07 retirado: el administrador externo es un contacto sin cuenta (SRS RF-24, RF-42)."""

    def _rol_retirado(self):
        # Una base de una versión anterior puede conservar la fila del rol; aquí se simula.
        return Rol.objects.get_or_create(nombre_roles='Administrador externo',
                                         defaults={'descripcion_roles': 'Rol retirado'})[0]

    def test_el_modelo_fisico_solo_tiene_los_tres_roles_internos(self):
        self.assertSetEqual(set(Rol.objects.values_list('nombre_roles', flat=True)),
                            {'Propietario', 'Contador/Asistente', 'Administrador del sistema'})

    def test_selector_muestra_solo_los_tres_roles_que_inician_sesion(self):
        self._rol_retirado()
        self.entrar(self.admin)
        for url in (reverse('usuario_nuevo'), reverse('usuario_editar', args=[self.cont.pk]), reverse('usuarios_lista')):
            r = self.client.get(url)
            for rol in ('Propietario', 'Contador/Asistente', 'Administrador del sistema'):
                self.assertContains(r, f'>{rol}</option>')
            self.assertNotContains(r, '>Administrador externo</option>')

    def test_no_se_asigna_desde_crear_ni_editar_usuario(self):
        externo = self._rol_retirado()
        self.entrar(self.admin)
        r = self.client.post(reverse('usuario_nuevo'), {'nombre': 'Ana', 'apellido': 'Ruiz', 'usuario': 'ana.ruiz',
                                                       'email': 'ana@t.test', 'rol': externo.pk, 'password': CLAVE})
        self.assertTrue(r.context['form'].errors.get('rol'))
        self.assertFalse(Usuario.objects.filter(persona__email='ana@t.test').exists())
        r = self.client.post(reverse('usuario_editar', args=[self.cont.pk]), {
            'nombre': 'Conta', 'apellido': 'Dor', 'usuario': self.cont.nombre_usuario, 'email': self.cont.email_usuario, 'rol': externo.pk})
        self.assertTrue(r.context['form'].errors.get('rol'))
        self.cont.refresh_from_db()
        self.assertEqual(self.cont.rol.nombre_roles, 'Contador/Asistente')

    def test_crear_usuario_por_consola_rechaza_el_rol_retirado(self):
        from django.core.management.base import CommandError
        self._rol_retirado()     # la fila existe, como en una base antigua
        with self.assertRaises(CommandError):
            call_command('crear_usuario', 'ext2@t.test', 'Ext', 'Administrador externo', '--password', CLAVE,
                         stdout=io.StringIO())
        self.assertFalse(Usuario.objects.filter(persona__email='ext2@t.test').exists())

    def test_crear_usuario_por_consola_acepta_los_roles_internos(self):
        call_command('crear_usuario', 'cont2@t.test', 'Cont', 'Contador/Asistente', '--usuario', 'cont.dos',
                     '--password', CLAVE, stdout=io.StringIO())
        self.assertEqual(Usuario.objects.get(persona__email='cont2@t.test').rol.nombre_roles, 'Contador/Asistente')

    def test_cuenta_antigua_del_rol_no_inicia_sesion(self):
        u = Usuario.objects.create_user('ext@t.test', CLAVE, nombre_usuario='ext', rol=self._rol_retirado())
        self.assertFalse(Usuario.objects.get(pk=u.pk).is_active)
        r = self.client.post(reverse('acceso'), {'identificador': 'ext@t.test', 'password': CLAVE})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(self.client.get('/propiedades/').status_code, 302)
        # Una sesión abierta antes de la actualización tampoco sigue activa.
        self.client.force_login(u)
        self.assertEqual(self.client.get('/propiedades/').status_code, 302)

    def test_cuenta_antigua_no_aparece_en_usuarios_y_roles(self):
        Usuario.objects.create_user('ext@t.test', CLAVE, nombre_usuario='ext.antiguo', rol=self._rol_retirado())
        self.entrar(self.admin)
        self.assertNotContains(self.client.get(reverse('usuarios_lista')), 'ext.antiguo')

    def test_solo_el_administrador_del_sistema_gestiona_usuarios(self):
        self.entrar(self.prop)
        self.assertEqual(self.client.get(reverse('usuario_nuevo')).status_code, 403)

    def test_sincronizar_esquema_retira_el_rol_sin_uso(self):
        self._rol_retirado()
        call_command('sincronizar_esquema', stdout=io.StringIO())
        call_command('sincronizar_esquema', stdout=io.StringIO())     # repetible
        self.assertFalse(Rol.objects.filter(nombre_roles='Administrador externo').exists())

    def test_sincronizar_esquema_conserva_el_rol_si_hay_cuentas_antiguas(self):
        Usuario.objects.create_user('ext@t.test', CLAVE, rol=self._rol_retirado())
        call_command('sincronizar_esquema', stdout=io.StringIO())
        self.assertTrue(Rol.objects.filter(nombre_roles='Administrador externo').exists())

class TestAjustesFormulariosRonda10(BaseSWGI):
    def test_modalidad_excluye_la_vigente_e_incluye_las_del_catalogo(self):
        from apps.nucleo.models import ModalidadRenta
        nueva = ModalidadRenta.objects.create(nombre_modalidad='Mixta')
        actual = ModalidadRenta.objects.get(nombre_modalidad='Temporal')
        self.entrar(self.prop)
        url = reverse('propiedades:modalidad', args=[self.casa.pk])
        respuesta = self.client.get(url)
        opciones = respuesta.context['form'].fields['modalidad'].queryset
        self.assertSetEqual(set(opciones.values_list('nombre_modalidad', flat=True)), {'Tradicional', 'Mixta'})
        respuesta = self.client.post(url, {'modalidad': actual.pk, 'accion': 'corregir'})
        self.assertIn('modalidad', respuesta.context['form'].errors)
        self.assertEqual(self.client.post(url, {'modalidad': nueva.pk, 'accion': 'programar'}).status_code, 302)

    def test_cuenta_externa_aparece_para_otro_propietario_y_se_protege_su_perfil(self):
        from apps.nucleo.models import AdministradorExterno
        from apps.nucleo.registros import registrar_administrador_externo
        # El selector ya no ofrece este rol; se simula una cuenta registrada antes de quitarlo.
        rol = Rol.objects.get_or_create(nombre_roles='Administrador externo', defaults={'descripcion_roles': 'Rol retirado'})[0]
        email = 'externa@t.test'
        cuenta = Usuario.objects.create_user(email, CLAVE, nombre_usuario='luciaperez', nombre='Lucía', apellido='Pérez', rol=rol)
        registrar_administrador_externo(cuenta.persona_id)
        externo = AdministradorExterno.objects.get(usuario_externo__persona=cuenta.persona)
        otro = Usuario.objects.create_user('otro@t.test', CLAVE, rol=self.prop.rol)
        self.entrar(otro)
        url = reverse('contratos:crear', args=['administracion'])
        respuesta = self.client.get(url)
        opciones = respuesta.context['form'].fields['administrador'].queryset
        self.assertIn(externo, opciones)
        self.assertNotIn(self.adm_ext, opciones)
        self.assertEqual(self.client.get(reverse('personas:editar', args=[externo.usuario_externo_id])).status_code, 403)

    def test_sincronizacion_vincula_cuenta_externa_existente_sin_duplicar(self):
        from apps.nucleo.models import AdministradorExterno
        cuenta = Usuario.objects.create_user('previa@t.test', CLAVE,
                                            rol=Rol.objects.get_or_create(nombre_roles='Administrador externo', defaults={'descripcion_roles': 'Rol retirado'})[0])
        for _ in range(2):
            call_command('sincronizar_esquema', stdout=io.StringIO())
        self.assertEqual(AdministradorExterno.objects.filter(usuario_externo__persona=cuenta.persona).count(), 1)
