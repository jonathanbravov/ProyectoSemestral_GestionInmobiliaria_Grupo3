from apps.nucleo.models import CierrePeriodo, Devolucion

from unittest.mock import patch
"""Pruebas del Incremento 1 (ejecutar con: python manage.py test tests_django)."""
import datetime
from decimal import Decimal as D

from django.urls import reverse

from apps.contratos import servicios as srv_contratos
from apps.inventario import servicios as srv_inv
from apps.movimientos import servicios as srv_mov
from apps.nucleo.models import (Categoria, Contrato, MovimientoFinanciero, PagoArrendamiento, PeriodoMensual, SaldoFavor, Usuario)
from apps.nucleo.servicios.periodos import PeriodoCerrado, obtener_periodo
from apps.propiedades import servicios as srv_prop

from .base import BaseSWGI, CLAVE, pdf


class TestAcceso(BaseSWGI):
    def test_anonimo_es_redirigido_al_acceso(self):  # RNF-01 / RF-42
        for url in ('/propiedades/', '/contratos/', '/movimientos/', '/inventario/', '/'):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn('/acceso/', r['Location'])

    def test_login_valido_e_invalido(self):
        r = self.client.post('/acceso/', {'identificador': 'prop@t.test', 'password': 'incorrecta'})
        self.assertContains(r, 'incorrectos')
        r = self.client.post('/acceso/', {'identificador': 'prop@t.test', 'password': CLAVE})
        self.assertRedirects(r, '/', fetch_redirect_response=False)

    def test_permisos_por_rol(self):
        self.entrar(self.admin)
        self.assertEqual(self.client.get('/contratos/').status_code, 403)       # el admin del sistema no ve contratos
        self.assertEqual(self.client.get('/propiedades/').status_code, 200)     # pero sí consulta propiedades
        self.assertEqual(self.client.get('/usuarios/').status_code, 200)
        self.entrar(self.cont)
        self.assertEqual(self.client.get('/propiedades/nueva/').status_code, 403)   # el contador no modifica propiedades
        self.assertEqual(self.client.get('/usuarios/').status_code, 403)
        self.assertEqual(self.client.get('/movimientos/').status_code, 200)
        self.entrar(self.prop)
        self.assertEqual(self.client.get('/propiedades/nueva/').status_code, 200)

    def test_descarga_de_contrato_solo_autenticado_y_autorizado(self):  # RF-11
        ca = self.contrato_arr()
        url = reverse('documento_descargar', args=[ca.contrato.documento_id])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.entrar(self.admin)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.entrar(self.prop)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b''.join(r.streaming_content)[:5], b'%PDF-')

    def test_un_propietario_no_ve_propiedades_de_otro(self):
        otro = Usuario.objects.create_user('otro@t.test', CLAVE, nombre_usuario='otro', rol=self.prop.rol)
        self.entrar(otro)
        self.assertEqual(self.client.get(reverse('propiedades:ficha', args=[self.depto.pk])).status_code, 404)


class TestPropiedades(BaseSWGI):
    def test_registro_y_filtros(self):  # RF-01, RF-02
        self.entrar(self.prop)
        r = self.client.post('/propiedades/nueva/', {
            'nombre_propiedad': 'Local Nuevo', 'provincia': 'Pichincha', 'ciudad': 'Distrito Metropolitano De Quito',
            'parroquia': 'Cumbayá', 'tipo_identificador': 'predio', 'identificador': '12345', 'tipo_inmueble': 3, 'modalidad': 1, 'modalidad_desde': self.hoy.isoformat()})
        self.assertEqual(r.status_code, 302)
        r = self.client.get('/propiedades/?modalidad=2')
        self.assertContains(r, 'Casa Test')
        self.assertNotContains(r, 'Depto Test')
        r = self.client.get('/propiedades/?tipo=3')
        self.assertContains(r, 'Local Nuevo')
        self.assertNotContains(r, 'Casa Test')

    def test_cambio_de_modalidad_programado_y_una_sola_por_mes(self):  # RF-05, RF-06
        nueva = srv_prop.ModalidadRenta.objects.get(nombre_modalidad='Temporal')
        fila = srv_prop.programar_cambio(self.depto, nueva, self.hoy)
        self.assertEqual(fila.fecha_inicio.day, 1)
        self.assertGreater(fila.fecha_inicio, self.hoy)
        actual = srv_prop.fila_vigente(self.depto, self.hoy)
        self.assertEqual(actual.modalidad.nombre_modalidad, 'Tradicional')       # sigue rigiendo la anterior este mes
        self.assertEqual(srv_prop.fila_vigente(self.depto, fila.fecha_inicio).modalidad_id, nueva.pk)
        with self.assertRaises(srv_prop.ReglaModalidad):                         # no se puede programar otro encima
            srv_prop.programar_cambio(self.depto, srv_prop.ModalidadRenta.objects.get(nombre_modalidad='Tradicional'), self.hoy)
        self.assertEqual(srv_prop.historial(self.depto).count(), 2)               # el historial se conserva

    def test_correccion_inmediata_solo_sin_contratos_ni_movimientos(self):  # RF-04
        temporal = srv_prop.ModalidadRenta.objects.get(nombre_modalidad='Temporal')
        srv_prop.corregir_modalidad(self.depto, temporal, self.hoy)
        self.assertEqual(srv_prop.fila_vigente(self.depto, self.hoy).modalidad_id, temporal.pk)
        self.contrato_adm()                                                       # ahora la casa tiene contrato
        with self.assertRaises(srv_prop.ReglaModalidad):
            srv_prop.corregir_modalidad(self.casa, srv_prop.ModalidadRenta.objects.get(nombre_modalidad='Tradicional'), self.hoy)


class TestContratos(BaseSWGI):
    def datos(self, **extra):
        d = {'propiedad': self.depto.pk, 'inquilino': self.inquilino.pk, 'fecha_firma': '2026-01-01', 'fecha_inicio': '2026-01-01',
             'fecha_fin': '2027-01-01', 'garantia': '450', 'pago_mensual': '450', 'dia_pago': '5', 'archivo': pdf(), 'confirmar_resumen': 'true'}
        d.update(extra)
        return d

    def test_rechaza_archivo_que_no_es_pdf(self):  # RF-10
        self.entrar(self.prop)
        from django.core.files.uploadedfile import SimpleUploadedFile
        r = self.client.post('/contratos/nuevo/arrendamiento/', self.datos(archivo=SimpleUploadedFile('c.docx', b'PK\x03\x04xx')))
        self.assertContains(r, 'formato PDF')
        self.assertEqual(Contrato.objects.count(), 0)
        r = self.client.post('/contratos/nuevo/arrendamiento/', self.datos(archivo=SimpleUploadedFile('falso.pdf', b'no soy pdf')))
        self.assertContains(r, 'no corresponde')
        self.assertEqual(Contrato.objects.count(), 0)

    def test_registra_contrato_con_pdf_valido(self):  # RF-08
        self.entrar(self.prop)
        r = self.client.post('/contratos/nuevo/arrendamiento/', self.datos())
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        self.assertEqual(Contrato.objects.count(), 1)

    def test_porcentaje_de_comision_solo_20_25_30(self):  # RF-09 / RN-01
        self.entrar(self.prop)
        base = {'propiedad': self.casa.pk, 'administrador': self.adm_ext.pk, 'fecha_firma': '2026-01-01', 'fecha_inicio': '2026-01-01',
                'fecha_fin': '2027-01-01', 'confirmar_resumen': 'true'}
        r = self.client.post('/contratos/nuevo/administracion/', dict(base, porcentaje_comision='15', archivo=pdf()))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Contrato.objects.count(), 0)
        for pct in ('20', '25', '30'):
            r = self.client.post('/contratos/nuevo/administracion/', dict(base, porcentaje_comision=pct, archivo=pdf()))
            self.assertEqual(r.status_code, 302, pct)
        self.assertEqual(Contrato.objects.count(), 3)

    def test_administrador_habilita_otro_porcentaje_para_todos(self):  # RN-01 ampliable desde Catálogos
        from apps.nucleo.models import ContratoAdministracion
        self.entrar(self.admin)
        r = self.client.get('/catalogos/?catalogo=porcentaje_comision&nombre=15')
        self.assertContains(r, 'Datos tomados de la solicitud de soporte')
        self.assertEqual(self.client.post('/catalogos/', {'catalogo': 'porcentaje_comision', 'nombre': '15'}).status_code, 302)
        r = self.client.post('/catalogos/', {'catalogo': 'porcentaje_comision', 'nombre': '15,00'})
        self.assertContains(r, 'Esta opción ya existe')
        self.entrar(self.prop)
        base = {'propiedad': self.casa.pk, 'administrador': self.adm_ext.pk, 'fecha_firma': '2026-01-01', 'fecha_inicio': '2026-01-01',
                'fecha_fin': '2027-01-01', 'confirmar_resumen': 'true'}
        r = self.client.post('/contratos/nuevo/administracion/', dict(base, porcentaje_comision='15', archivo=pdf()))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(ContratoAdministracion.objects.get().porcentaje_comision, D('15'))
        # En uso: ya no se puede retirar del catálogo.
        self.entrar(self.admin)
        self.client.post('/catalogos/porcentaje_comision/15/eliminar/')
        self.assertContains(self.client.get('/catalogos/?modulo=contratos'), '15 %')

    def test_catalogo_del_administrador_aparece_para_todos(self):
        self.entrar(self.admin)
        self.client.post('/catalogos/', {'catalogo': 'tipo_inmueble', 'nombre': 'Bodega'})
        self.client.post('/catalogos/', {'catalogo': 'categoria_egreso', 'nombre': 'Seguridad privada'})
        self.entrar(self.prop)
        self.assertContains(self.client.get('/propiedades/nueva/'), 'Bodega')
        self.assertContains(self.client.get('/propiedades/'), 'Bodega')
        self.entrar(self.cont)
        self.assertContains(self.client.get(reverse('movimientos:registrar') + '?tipo=EGRESO'), 'Seguridad privada')

    def test_renovacion_crea_contrato_nuevo_y_termina_el_anterior(self):  # RF-14, RF-15
        ca = self.contrato_arr()
        anterior = ca.contrato
        nuevo = srv_contratos.registrar_contrato('arrendamiento', self.depto, pdf(), {
            'fecha_firma': self.hoy, 'fecha_inicio': self.hoy + datetime.timedelta(days=400), 'fecha_fin': self.hoy + datetime.timedelta(days=765),
            'dias_alerta': 30, 'inquilino': self.inquilino, 'garantia': D('450'), 'pago_mensual': D('480'), 'dia_pago': 5}, anterior=anterior)
        anterior.refresh_from_db()
        self.assertEqual(anterior.estado.nombre_estado, 'Terminado')
        self.assertEqual(nuevo.contrato_renueva_id, anterior.pk)
        self.assertTrue(anterior.documento.ruta)                                  # conserva su PDF
        ant, post = srv_contratos.cadena(anterior)
        self.assertEqual([c.pk for c in post], [nuevo.pk])

    def test_estado_vencido_y_alerta(self):  # RF-12, RF-13
        ca = self.contrato_arr()
        Contrato.objects.filter(pk=ca.contrato_id).update(fecha_fin=self.hoy - datetime.timedelta(days=1))
        srv_contratos.actualizar_estados(self.hoy)
        ca.contrato.refresh_from_db()
        self.assertEqual(ca.contrato.estado.nombre_estado, 'Vencido')


class TestMovimientos(BaseSWGI):
    def test_pago_parcial_completo_y_excedente_sin_duplicar_ingresos(self):  # RF-18
        ca = self.contrato_arr('450')
        p1, r1 = srv_mov.registrar_pago_canon(self.prop, ca, self.hoy, D('200'))
        self.assertEqual(r1['pendiente_final'], D('250.00'))
        p2, r2 = srv_mov.registrar_pago_canon(self.prop, ca, self.hoy, D('300'), aplicar_excedente=True)
        self.assertEqual(r2['excedente'], D('50.00'))
        self.assertEqual(SaldoFavor.objects.get(pago_arrendamiento=p2).importe_favor, D('50.00'))
        self.assertEqual(srv_mov.saldo_disponible(ca), D('50.00'))
        # el mes siguiente: el saldo se descuenta del canon, sin crear ingreso adicional
        siguiente = (self.hoy.replace(day=1) + datetime.timedelta(days=32)).replace(day=5)
        with patch('apps.movimientos.servicios.localdate', return_value=siguiente):
            p3, r3 = srv_mov.registrar_pago_canon(self.prop, ca, siguiente, D('400'), aplicar_saldo=True)
        self.assertEqual(r3['saldo_aplicado'], D('50.00'))
        self.assertEqual(r3['pendiente_final'], D('0.00'))
        self.assertEqual(srv_mov.saldo_disponible(ca), D('0.00'))
        ingresos = sum(m.monto for m in MovimientoFinanciero.objects.filter(tipo_movimiento='INGRESO'))
        self.assertEqual(ingresos, D('900.00'))                                   # 200 + 300 + 400: solo dinero recibido
        self.assertEqual(PagoArrendamiento.objects.count(), 3)

    def test_recibo_pdf(self):  # RF-19
        ca = self.contrato_arr()
        pago, _ = srv_mov.registrar_pago_canon(self.prop, ca, self.hoy, D('450'))
        self.entrar(self.prop)
        r = self.client.get(reverse('movimientos:recibo', args=[pago.pk]) + '?pdf=1')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))

    def test_egreso_duplicado_requiere_confirmacion(self):  # RF-20
        cat = self.cat('EGRESO', 'Luz')
        srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', cat, self.hoy, D('30'), 'Luz')
        with self.assertRaises(srv_mov.MovimientoDuplicado):
            srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', cat, self.hoy, D('30'), 'Luz')
        srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', cat, self.hoy, D('30'), 'Luz', permitir_duplicado=True)

    def test_devolucion_asociada_al_pago_original(self):  # RF-20
        ca = self.contrato_arr()
        pago, _ = srv_mov.registrar_pago_canon(self.prop, ca, self.hoy, D('500'), tratamiento='DEVOLUCION')
        dev = srv_mov.registrar_devolucion(self.prop, pago, self.hoy, D('50'))
        self.assertEqual(dev.tipo_movimiento, 'EGRESO')
        self.assertEqual(Devolucion.objects.get(movimiento=dev).pago_arrendamiento_id, pago.pk)
        with self.assertRaises(srv_mov.ReglaMovimiento):
            srv_mov.registrar_devolucion(self.prop, pago, self.hoy, D('500'))     # más de lo pagado

    def test_anulacion_registra_fecha_motivo_y_no_cuenta_en_totales(self):  # RF-23
        cat = self.cat('EGRESO', 'Luz')
        m = srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', cat, self.hoy, D('30'))
        with self.assertRaises(srv_mov.ReglaMovimiento):
            srv_mov.anular_movimiento(self.prop, m, '   ')                        # el motivo es obligatorio
        srv_mov.anular_movimiento(self.prop, m, 'Error de captura')
        m.refresh_from_db()
        self.assertEqual(m.estado.nombre_estado, 'Anulado')
        self.assertIsNotNone(m.fecha_anulacion)
        self.assertEqual(srv_mov.totales([m]), (D('0'), D('0')))

    def test_periodo_cerrado_bloquea_movimientos_y_anulaciones(self):  # RF-40 / RNF-03
        cat = self.cat('EGRESO', 'Luz')
        m = srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', cat, self.hoy, D('30'))
        CierrePeriodo.objects.create(periodo=obtener_periodo(self.hoy), propietario=self.prop, usuario_cierre=self.prop, fecha_cierre=self.hoy)
        with self.assertRaises(PeriodoCerrado):
            srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', cat, self.hoy, D('10'))
        with self.assertRaises(PeriodoCerrado):
            srv_mov.anular_movimiento(self.prop, m, 'tarde')

    def test_documento_pendiente_no_registra_nada_hasta_confirmar(self):  # RF-21
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.entrar(self.prop)
        r = self.client.post('/movimientos/nuevo/', {'archivo': SimpleUploadedFile('f.pdf', b'%PDF-1.4 total 10.00')})
        self.assertRedirects(r, '/movimientos/registrar/', fetch_redirect_response=False)
        self.assertEqual(MovimientoFinanciero.objects.count(), 0)
        r = self.client.post('/movimientos/registrar/', {
            'tipo': 'EGRESO', 'propiedad': self.depto.pk, 'categoria': self.cat('EGRESO', 'Luz').pk, 'tipo_documento': 'FACTURA',
            'numero_documento': 'FAC-000501', 'fecha_efectiva': self.hoy.isoformat(), 'monto': '10.00'})
        self.assertEqual(r.status_code, 302)
        m = MovimientoFinanciero.objects.get()
        self.assertTrue(m.documento.ruta.startswith('movimientos/facturas/'))      # el tipo de documento decide la carpeta

    def item(self, desc, cant, valor, estado='Nuevo', propiedad=None):
        from apps.nucleo.models import Estado
        return srv_inv.registrar_item(self.prop, propiedad or self.casa, {
            'descripcion': desc, 'categoria': self.cat('INVENTARIO', 'Mobiliario'), 'cantidad': cant, 'valor_unitario': D(valor),
            'estado': Estado.objects.get(entidad_estados='ITEM', nombre_estado=estado), 'fecha_registro': self.hoy,
            'fecha_adquisicion': self.hoy})

    def test_valor_total_excluye_dados_de_baja_y_la_reposicion_conserva_historial(self):  # RF-32..34
        from apps.nucleo.models import Estado
        a, b = self.item('Cama', 2, '300', propiedad=self.depto), self.item('TV', 1, '200', propiedad=self.depto)
        self.assertEqual(srv_inv.valor_total_activo(self.depto), D('800.00'))
        baja = Estado.objects.get(entidad_estados='ITEM', nombre_estado='Dado de baja')
        srv_inv.cambiar_estado(self.prop, b, baja, 'Se dañó')
        self.assertEqual(srv_inv.valor_total_activo(self.depto), D('600.00'))
        nuevo = srv_inv.reponer(self.prop, b, {'descripcion': 'TV nueva', 'categoria': b.categoria, 'cantidad': 1,
                                               'valor_unitario': D('250'), 'fecha_registro': self.hoy,
                                               'fecha_adquisicion': self.hoy})
        b.refresh_from_db()
        self.assertEqual(b.item_remplazo_id, nuevo.pk)
        self.assertEqual(srv_inv.valor_total_activo(self.depto), D('850.00'))
        self.assertEqual(srv_inv.items_baja(self.depto).count(), 1)                # el dado de baja se conserva
        with self.assertRaises(srv_inv.ReglaInventario):
            srv_inv.cambiar_estado(self.prop, b, Estado.objects.get(entidad_estados='ITEM', nombre_estado='Bueno'))

    def test_acta_solo_para_renta_temporal(self):  # RF-35
        self.item('Cama', 1, '100')
        self.entrar(self.prop)
        r = self.client.get(reverse('inventario:acta', args=[self.casa.pk]))
        self.assertEqual(r['Content-Type'], 'application/pdf')
        r = self.client.get(reverse('inventario:acta', args=[self.depto.pk]))
        self.assertEqual(r.status_code, 302)


class TestRegistro(BaseSWGI):
    DATOS = {'nombre': 'Ana', 'apellido': 'Torres', 'usuario': 'ana.torres', 'email': 'Ana@Nuevo.test', 'password': CLAVE, 'password2': CLAVE}

    def test_pantalla_de_registro_y_enlace_desde_el_acceso(self):
        self.assertContains(self.client.get('/registro/'), 'Crear cuenta')
        self.assertContains(self.client.get('/acceso/'), '/registro/')

    def test_registro_crea_propietario_abre_sesion_y_audita(self):
        r = self.client.post('/registro/', self.DATOS)
        self.assertRedirects(r, '/', fetch_redirect_response=False)
        u = Usuario.objects.get(persona__email='ana@nuevo.test')
        self.assertEqual((u.persona.nombre_persona, u.persona.apellido), ('Ana', 'Torres'))   # nombre y apellido, por separado, en personas
        self.assertEqual(u.nombre_usuario, 'ana.torres')                             # el nombre de usuario vive en usuarios
        self.assertEqual(u.rol.nombre_roles, 'Propietario')
        self.assertTrue(u.check_password(CLAVE))
        self.assertEqual(self.client.get('/').status_code, 200)                      # ya tiene sesión
        self.assertEqual(self.client.get('/propiedades/').status_code, 200)
        self.assertNotContains(self.client.get('/propiedades/'), 'Depto Test')       # no ve propiedades de otro propietario
        from apps.nucleo.models import Auditoria
        self.assertTrue(Auditoria.objects.filter(descripcion_auditoria__contains='ana@nuevo.test').exists())

    def test_correo_repetido_y_contrasenas_distintas(self):
        r = self.client.post('/registro/', dict(self.DATOS, email='prop@t.test'))
        self.assertContains(r, 'Ya existe una cuenta')
        r = self.client.post('/registro/', dict(self.DATOS, password2='otra-clave-123'))
        self.assertContains(r, 'no coinciden')
        r = self.client.post('/registro/', dict(self.DATOS, password='12345678', password2='12345678'))
        self.assertEqual(r.status_code, 200)                                         # contraseña rechazada por los validadores
        self.assertFalse(Usuario.objects.filter(persona__email='ana@nuevo.test').exists())

    def test_registro_desactivable(self):
        from django.test import override_settings
        with override_settings(REGISTRO_ABIERTO=False):
            self.assertEqual(self.client.get('/registro/').status_code, 404)
            self.assertNotContains(self.client.get('/acceso/'), '/registro/')

    def test_usuario_con_sesion_no_ve_el_registro(self):
        self.entrar(self.prop)
        self.assertRedirects(self.client.get('/registro/'), '/', fetch_redirect_response=False)


class TestPanel(BaseSWGI):
    def test_indicadores_filtros_y_grafico(self):  # PANT-01
        srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), self.hoy, D('30'))
        self.entrar(self.prop)
        r = self.client.get('/')
        self.assertContains(r, 'Rentabilidad mensual')
        for texto in ('Ingresos brutos', 'Egresos', 'Comisiones', 'Utilidad neta', '$ 30,00', 'Depto Test', 'Período abierto'):
            self.assertContains(r, texto)
        self.assertEqual(r.context['tot']['egresos'], D('30.00'))
        self.assertEqual(r.context['tot']['utilidad'], D('-30.00'))
        r = self.client.get('/', {'propiedad': self.casa.pk})                        # filtro por propiedad
        self.assertEqual(r.context['tot']['egresos'], D('0'))
        r = self.client.get('/', {'periodo': 'basura', 'propiedad': 'x'})            # parámetros inválidos: no falla
        self.assertEqual(r.status_code, 200)
        r = self.client.get('/', {'periodo': '2020-01'})
        self.assertContains(r, 'No hay movimientos registrados en Enero 2020')

    def test_el_panel_no_muestra_propiedades_de_otros_ni_finanzas_al_admin(self):
        otro = Usuario.objects.create_user('otro@t.test', CLAVE, nombre_usuario='otro', rol=self.prop.rol)
        srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), self.hoy, D('30'))
        self.entrar(otro)
        self.assertEqual(self.client.get('/').context['tot']['egresos'], D('0'))
        self.entrar(self.admin)
        panel = self.client.get('/')
        self.assertContains(panel, 'Panel de administración')
        self.assertNotContains(panel, 'Rentabilidad mensual')
        self.assertNotIn('tot', panel.context)


class TestVistaPrevia(BaseSWGI):
    def test_vista_previa_del_documento_pendiente(self):  # RF-21
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.assertEqual(self.client.get('/movimientos/documento/vista-previa/').status_code, 302)   # anónimo
        self.entrar(self.prop)
        self.assertEqual(self.client.get('/movimientos/documento/vista-previa/').status_code, 404)   # nada pendiente
        self.client.post('/movimientos/nuevo/', {'archivo': SimpleUploadedFile('foto.jpg', b'\xff\xd8\xff\xe0' + b'0' * 40)})
        r = self.client.get('/movimientos/documento/vista-previa/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'image/jpeg')
        self.assertContains(self.client.get('/movimientos/registrar/'), 'vista-previa')

    def _subir_con_ia(self, datos, nombre='captura.jpeg'):
        import json
        from unittest import mock
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        falsa = mock.Mock(status_code=200)
        falsa.json.return_value = {'candidates': [{'content': {'parts': [{'text': json.dumps(datos)}]}}]}
        with override_settings(IA_PROVEEDOR='gemini', GEMINI_API_KEY='clave-de-prueba'), mock.patch('requests.post', return_value=falsa) as post:
            r = self.client.post('/movimientos/nuevo/', {'archivo': SimpleUploadedFile(nombre, b'\xff\xd8\xff\xe0' + b'0' * 40)})
        return r, post

    def test_la_ia_identifica_tipo_y_categoria_y_el_usuario_confirma(self):  # RF-21 (respuesta de Gemini simulada)
        self.entrar(self.prop)
        r, post = self._subir_con_ia({'importe': 53, 'fecha': '2026-11-30', 'numero': '165874998', 'descripcion': 'Planilla de luz',
                                     'confianza': 0.9, 'tipo_documento': 'FACTURA', 'sentido': 'EGRESO', 'categoria': 'Luz'})
        self.assertRedirects(r, '/movimientos/registrar/', fetch_redirect_response=False)
        self.assertEqual(post.call_count, 1)
        self.assertIn('Luz', ''.join(x.get('text', '') for x in post.call_args.kwargs['json']['contents'][0]['parts']))   # se le dan las categorías disponibles
        self.assertEqual(MovimientoFinanciero.objects.count(), 0)                   # sugerir no registra nada
        r = self.client.get('/movimientos/registrar/')
        self.assertContains(r, 'identificado como <b>Factura</b>')
        self.assertContains(r, 'Datos sugeridos por la IA')
        self.assertContains(r, '53.00')
        self.assertEqual(r.context['form'].initial['categoria'], self.cat('EGRESO', 'Luz').pk)   # categoría preseleccionada

    def test_comprobante_de_ingreso_sugiere_el_cobro_de_canon(self):
        self.entrar(self.prop)
        self._subir_con_ia({'importe': 450, 'fecha': '2026-11-05', 'descripcion': 'Transferencia', 'confianza': 0.8,
                            'tipo_documento': 'COMPROBANTE_PAGO', 'sentido': 'INGRESO', 'categoria': None})
        self.assertContains(self.client.get('/movimientos/registrar/'), 'cobro de canon')

    def test_si_la_ia_falla_el_flujo_manual_sigue_disponible(self):
        from unittest import mock
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        import requests
        self.entrar(self.prop)
        with override_settings(IA_PROVEEDOR='gemini', GEMINI_API_KEY='x'), mock.patch('requests.post', side_effect=requests.ConnectionError):
            r = self.client.post('/movimientos/nuevo/', {'archivo': SimpleUploadedFile('captura.png', b'\x89PNG\r\n\x1a\n' + b'0' * 40)}, follow=True)
        self.assertContains(r, 'capture la información')
        self.assertContains(r, 'No se pudieron leer datos del documento')

    def test_acepta_jpeg_y_webp_en_la_carga(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.entrar(self.prop)
        for nombre, cuerpo in (('a.jpeg', b'\xff\xd8\xff\xe0' + b'0' * 20), ('b.webp', b'RIFF' + b'0' * 20)):
            r = self.client.post('/movimientos/nuevo/', {'archivo': SimpleUploadedFile(nombre, cuerpo)})
            self.assertRedirects(r, '/movimientos/registrar/', fetch_redirect_response=False)


class TestPersonas(BaseSWGI):
    """Modelo con la tabla personas: identidad (correo, nombre, CI/RUC) separada de usuarios y de personas externas."""

    def test_login_por_correo_sin_distinguir_mayusculas(self):
        r = self.client.post('/acceso/', {'identificador': 'PROP@T.TEST', 'password': CLAVE})
        self.assertRedirects(r, '/', fetch_redirect_response=False)

    def test_correo_y_nombre_del_usuario_viven_en_personas(self):
        self.assertEqual(self.prop.persona.email, 'prop@t.test')
        self.assertEqual(self.prop.email_usuario, 'prop@t.test')
        self.assertEqual(Usuario.objects.get(pk=self.prop.pk).persona_id, self.prop.persona_id)

    def test_admin_edita_usuario_y_se_actualiza_la_persona(self):
        from apps.nucleo.models import Persona
        self.entrar(self.admin)
        r = self.client.post(f'/usuarios/{self.cont.pk}/editar/', {
            'nombre': 'Carla', 'apellido': 'Nueva', 'usuario': 'carla.n', 'email': 'carla@t.test', 'rol': self.cont.rol_id, 'password': ''})
        self.assertRedirects(r, '/usuarios/', fetch_redirect_response=False)
        p = Persona.objects.get(pk=self.cont.persona_id)
        self.assertEqual((p.nombre_persona, p.apellido, p.email), ('Carla', 'Nueva', 'carla@t.test'))
        self.assertEqual(Usuario.objects.get(pk=self.cont.pk).nombre_usuario, 'carla.n')
        self.assertTrue(Usuario.objects.get(pk=self.cont.pk).check_password(CLAVE))   # contraseña sin cambios

    def test_correo_de_otro_usuario_no_se_puede_reutilizar(self):
        self.entrar(self.admin)
        r = self.client.post(f'/usuarios/{self.cont.pk}/editar/', {
            'nombre': 'Carlos', 'apellido': 'Vera', 'usuario': 'carlos.v', 'email': 'prop@t.test', 'rol': self.cont.rol_id, 'password': ''})
        self.assertContains(r, 'Ya existe un usuario con ese correo')

    def test_alta_de_persona_con_tipo_crea_persona_externo_e_inquilino_con_telefonos(self):
        from apps.nucleo.models import Inquilino, Persona, TelefonoUsuarioExterno, UsuarioExterno
        self.entrar(self.cont)
        r = self.client.post('/contratos/personas/nueva/', {
            'ci_ruc': '1799999999', 'nombre': 'Luis', 'apellido': 'Paz', 'email': 'luis@correo.test', 'telefonos': '0991234567\n022-345-6789',
            'es_inquilino': 'on'})
        self.assertRedirects(r, '/contratos/personas/', fetch_redirect_response=False)
        p = Persona.objects.get(ci_ruc='1799999999')
        self.assertTrue(Inquilino.objects.filter(usuario_externo__persona=p).exists())
        self.assertTrue(UsuarioExterno.objects.filter(persona=p).exists())
        self.assertEqual(set(TelefonoUsuarioExterno.objects.filter(persona=p).values_list('telefono', flat=True)),
                         {'0991234567', '0223456789'})
        r = self.client.get('/contratos/personas/')
        self.assertContains(r, 'Luis Paz')
        self.assertContains(r, 'Inquilino')

    def test_hay_que_elegir_al_menos_un_tipo(self):
        self.entrar(self.cont)
        r = self.client.post('/contratos/personas/nueva/', {'ci_ruc': '1766666666', 'nombre': 'Sin', 'apellido': 'Tipo'})
        self.assertContains(r, 'Marca un tipo')

    def test_telefonos_deben_tener_diez_digitos(self):
        self.entrar(self.cont)
        for numero in ('099123456', '09912345678', '09912345a7', '+593991234567'):
            r = self.client.post('/contratos/personas/nueva/', {'ci_ruc': '1755555555', 'nombre': 'Tel', 'telefonos': f'0991234567, {numero}',
                                                                 'es_inquilino': 'on'})
            self.assertContains(r, 'Cada teléfono debe tener exactamente 10 dígitos', msg_prefix=numero)

    def test_nueva_persona_solo_puede_tener_un_tipo(self):
        from apps.nucleo.models import Persona
        self.entrar(self.cont)
        r = self.client.post('/contratos/personas/nueva/', {'ci_ruc': '1744444444', 'nombre': 'Doble',
                                                             'es_inquilino': 'on', 'es_administrador': 'on'})
        self.assertContains(r, 'Elige solo un tipo')
        self.assertFalse(Persona.objects.filter(ci_ruc='1744444444').exists())

    def test_editar_no_agrega_un_segundo_tipo_y_conserva_los_registros_anteriores_con_ambos(self):
        from apps.nucleo.models import AdministradorExterno, Inquilino, Persona, UsuarioExterno
        self.entrar(self.cont)
        base = {'ci_ruc': '1788888888', 'nombre': 'Rosa', 'apellido': 'Gil', 'email': '', 'telefonos': ''}
        self.client.post('/contratos/personas/nueva/', {**base, 'es_inquilino': 'on'})
        ext = UsuarioExterno.objects.get(persona__ci_ruc='1788888888')
        r = self.client.post(f'/contratos/personas/{ext.pk}/editar/', {**base, 'es_inquilino': 'on', 'es_administrador': 'on'})
        self.assertContains(r, 'Elige solo un tipo')
        self.assertFalse(AdministradorExterno.objects.filter(usuario_externo=ext).exists())
        # Un registro anterior que ya tenía los dos tipos se puede seguir editando.
        AdministradorExterno.objects.create(usuario_externo=ext)
        r = self.client.post(f'/contratos/personas/{ext.pk}/editar/', {**base, 'nombre': 'Rosa María', 'es_inquilino': 'on', 'es_administrador': 'on'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Persona.objects.filter(ci_ruc='1788888888').count(), 1)
        self.assertEqual(UsuarioExterno.objects.filter(persona__ci_ruc='1788888888').count(), 1)
        self.assertTrue(Inquilino.objects.filter(usuario_externo=ext).exists())
        r = self.client.get('/contratos/personas/?tipo=administrador')
        self.assertContains(r, 'Rosa María Gil')
        self.assertNotContains(r, 'Inquilino Test')                                 # el filtro por tipo funciona

    def test_alta_duplicada_de_la_misma_cedula_pide_editar_la_existente(self):
        self.entrar(self.cont)
        r = self.client.post('/contratos/personas/nueva/', {'ci_ruc': '1111111111', 'nombre': 'Otro', 'es_inquilino': 'on'})
        self.assertContains(r, 'Esa persona ya está registrada')

    def test_no_se_quita_el_tipo_si_tiene_contratos(self):
        from apps.nucleo.models import Inquilino
        self.contrato_arr()
        self.entrar(self.cont)
        ext = self.inquilino.usuario_externo
        r = self.client.post(f'/contratos/personas/{ext.pk}/editar/', {'ci_ruc': '1111111111', 'nombre': 'Inquilino', 'apellido': 'Test',
                                                              'es_administrador': 'on'})   # se intenta quitar «inquilino»
        self.assertContains(r, 'No se puede quitar el tipo')
        self.assertTrue(Inquilino.objects.filter(pk=self.inquilino.pk).exists())

    def test_correo_de_externo_repetido_se_rechaza(self):
        self.entrar(self.cont)
        r = self.client.post('/contratos/personas/nueva/', {
            'ci_ruc': '1777777777', 'nombre': 'Ana', 'apellido': '', 'email': 'PROP@t.test', 'telefonos': '', 'es_inquilino': 'on'})
        self.assertContains(r, 'Ese correo ya está registrado')

    def test_inquilinos_y_administradores_viven_en_contratos_no_en_la_barra_lateral(self):
        self.entrar(self.cont)
        r = self.client.get('/contratos/')
        self.assertContains(r, 'Inquilinos y administradores')                      # pestaña dentro del módulo Contratos
        self.assertNotContains(r, '>Personas</a>')                                   # no es un módulo del menú lateral
        self.assertNotContains(r, '>Inquilinos</a>')
        self.assertEqual(self.client.get('/contratos/personas/').status_code, 200)
        self.assertEqual(self.client.get('/personas/').status_code, 404)


class TestFlujoMovimientos(BaseSWGI):
    """Flujo único de registro, categorías visibles y documentos con tipo."""

    def test_el_menu_de_registro_ofrece_un_solo_punto_de_entrada(self):
        self.entrar(self.prop)
        r = self.client.get('/movimientos/')
        self.assertContains(r, reverse('movimientos:nuevo'))
        self.assertContains(r, 'Registrar movimiento')
        self.assertNotContains(r, 'Nueva categoría')                                # las categorías viven en su propia pestaña
        r = self.client.get('/movimientos/nuevo/')
        for texto in ('Otro ingreso', 'Cobro de canon', 'Devolución de pago en exceso', 'Leer documento'):
            self.assertContains(r, texto)

    def test_el_formulario_general_no_ofrece_categorias_del_sistema(self):
        self.entrar(self.prop)
        self.entrar(self.prop)
        nombres = [c.nombre_categoria for c in self.client.get('/movimientos/registrar/').context['form'].fields['categoria'].queryset]
        self.assertIn('Luz', nombres)
        for reservada in ('Canon de arrendamiento', 'Devolución de pago en exceso', 'Comisión de administrador'):
            self.assertNotIn(reservada, nombres)

    def test_se_puede_registrar_un_ingreso_y_un_gasto_con_las_categorias_iniciales(self):
        self.entrar(self.prop)
        for tipo, cat in (('INGRESO', 'Otros ingresos'), ('EGRESO', 'Otros gastos')):
            r = self.client.post('/movimientos/registrar/', {
                'tipo': tipo, 'propiedad': self.depto.pk, 'categoria': self.cat(tipo, cat).pk,
                'fecha_efectiva': self.hoy.isoformat(), 'monto': '15.50', 'descripcion': 'prueba'})
            self.assertRedirects(r, '/movimientos/', fetch_redirect_response=False)
        self.assertEqual(MovimientoFinanciero.objects.count(), 2)

    def test_anular_un_movimiento_muestra_el_formulario_y_lo_anula(self):
        self.entrar(self.prop)
        m = srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), self.hoy, D('30'))
        self.assertContains(self.client.get(f'/movimientos/{m.pk}/anular/'), 'Motivo de la anulación')
        self.client.post(f'/movimientos/{m.pk}/anular/', {'motivo': 'error', 'confirmar': 'on'})
        m.refresh_from_db()
        self.assertEqual(m.estado.nombre_estado, 'Anulado')

    def test_la_categoria_debe_corresponder_al_tipo(self):
        self.entrar(self.prop)
        r = self.client.post('/movimientos/registrar/', {
            'tipo': 'INGRESO', 'propiedad': self.depto.pk, 'categoria': self.cat('EGRESO', 'Luz').pk,
            'fecha_efectiva': self.hoy.isoformat(), 'monto': '10'})
        self.assertContains(r, 'no corresponde al tipo de movimiento')
        self.assertEqual(MovimientoFinanciero.objects.count(), 0)

    def test_registro_manual_con_documento_opcional_y_columna_de_tipo(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.entrar(self.prop)
        self.client.post('/movimientos/registrar/', {
            'tipo': 'EGRESO', 'propiedad': self.depto.pk, 'categoria': self.cat('EGRESO', 'Internet').pk, 'tipo_documento': 'RECIBO',
            'numero_documento': 'REC-000777', 'fecha_efectiva': self.hoy.isoformat(), 'monto': '25', 'descripcion': 'Plan mensual',
            'archivo': SimpleUploadedFile('r.pdf', b'%PDF-1.4 recibo')})
        m = MovimientoFinanciero.objects.get()
        self.assertTrue(m.documento.ruta.startswith('movimientos/recibos/'))
        self.assertContains(self.client.get('/movimientos/'), 'Recibo')               # la lista muestra el tipo de documento

    def test_el_cobro_de_canon_acepta_el_documento_cargado(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        ca = self.contrato_arr('450')
        self.entrar(self.prop)
        self.client.post('/movimientos/nuevo/', {'archivo': SimpleUploadedFile('t.pdf', b'%PDF-1.4 transferencia 450.00')})
        self.assertContains(self.client.get('/movimientos/pagos/nuevo/'), 'Documento cargado')
        r = self.client.post('/movimientos/pagos/nuevo/', {'contrato': ca.pk, 'fecha_pago': self.hoy.isoformat(), 'importe_pagado': '450'})
        self.assertEqual(r.status_code, 302)
        m = MovimientoFinanciero.objects.get()
        self.assertTrue(m.documento.ruta.startswith('movimientos/comprobantes/'))
        self.assertNotIn('doc_pendiente', self.client.session)                        # el pendiente se consume una sola vez

    def test_descartar_el_documento_pendiente(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.entrar(self.prop)
        self.client.post('/movimientos/nuevo/', {'archivo': SimpleUploadedFile('t.pdf', b'%PDF-1.4 x')})
        self.assertIn('doc_pendiente', self.client.session)
        self.client.post('/movimientos/documento/descartar/')
        self.assertNotIn('doc_pendiente', self.client.session)

    def test_categorias_se_ven_con_su_uso_y_las_nuevas_aparecen_al_registrar(self):
        self.entrar(self.admin)
        r = self.client.get('/movimientos/categorias/')
        for texto in ('Luz', 'Canon de arrendamiento', 'Sistema', 'Mobiliario', 'Egresos', 'Ingresos'):
            self.assertContains(r, texto)
        self.client.post('/movimientos/categorias/', {'entidad': 'EGRESO', 'nombre': 'Jardinería', 'descripcion': 'Mantenimiento de áreas verdes'})
        self.assertContains(self.client.get('/movimientos/categorias/'), 'Jardinería')
        self.entrar(self.prop)
        nombres = [c.nombre_categoria for c in self.client.get('/movimientos/registrar/').context['form'].fields['categoria'].queryset]
        self.assertIn('Jardinería', nombres)

    def test_categoria_repetida_se_rechaza(self):
        self.entrar(self.admin)
        r = self.client.post('/movimientos/categorias/', {'entidad': 'EGRESO', 'nombre': 'luz'})
        self.assertContains(r, 'Ya existe una categoría')

    def test_categoria_en_uso_o_del_sistema_no_se_elimina_y_la_libre_si(self):
        self.entrar(self.admin)
        srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), self.hoy, D('30'))
        self.client.post(f'/movimientos/categorias/{self.cat("EGRESO", "Luz").pk}/eliminar/')
        self.assertTrue(Categoria.objects.filter(nombre_categoria='Luz').exists())                    # en uso
        # Una categoría del sistema que nadie usa sí se puede eliminar: el sistema la recrea sola cuando la necesita.
        self.client.post(f'/movimientos/categorias/{self.cat("INGRESO", "Canon de arrendamiento").pk}/eliminar/')
        self.assertFalse(Categoria.objects.filter(nombre_categoria='Canon de arrendamiento').exists())
        self.assertEqual(srv_mov.categoria_sistema('INGRESO', 'Canon de arrendamiento').nombre_categoria, 'Canon de arrendamiento')
        libre = Categoria.objects.create(entidad_categoria='EGRESO', nombre_categoria='Temporal')
        self.client.post(f'/movimientos/categorias/{libre.pk}/eliminar/')
        self.assertFalse(Categoria.objects.filter(pk=libre.pk).exists())

    def test_renombrar_categoria_y_bloqueo_de_las_del_sistema(self):
        self.entrar(self.admin)
        c = Categoria.objects.create(entidad_categoria='EGRESO', nombre_categoria='Seguridad')
        self.client.post(f'/movimientos/categorias/{c.pk}/editar/', {'nombre': 'Vigilancia', 'descripcion': ''})
        c.refresh_from_db()
        self.assertEqual(c.nombre_categoria, 'Vigilancia')
        # Una categoría del sistema sin uso se edita como las demás (se recrea cuando el sistema la necesita).
        self.assertEqual(self.client.get(f'/movimientos/categorias/{self.cat("INGRESO", "Canon de arrendamiento").pk}/editar/').status_code, 200)
        # Una categoría en uso no se edita.
        luz = self.cat('EGRESO', 'Luz')
        srv_mov.registrar_movimiento(self.prop, self.depto, 'EGRESO', luz, self.hoy, D('30'))
        r = self.client.get(f'/movimientos/categorias/{luz.pk}/editar/', follow=True)
        self.assertContains(r, 'La categoría está en uso y no se puede editar.')

    def test_solo_admin_gestiona_categorias(self):
        for usuario in (self.prop, self.cont):
            self.entrar(usuario)
            self.assertEqual(self.client.get('/movimientos/categorias/').status_code, 403)
            self.assertEqual(self.client.post('/movimientos/categorias/', {'entidad': 'EGRESO', 'nombre': 'X'}).status_code, 403)
        self.entrar(self.admin)
        self.assertEqual(self.client.get('/movimientos/categorias/').status_code, 200)
