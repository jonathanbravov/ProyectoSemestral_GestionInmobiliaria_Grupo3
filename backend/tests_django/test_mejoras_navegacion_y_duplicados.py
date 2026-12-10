"""Duplicados (propiedades, ítems, facturas, recibos), reposición parcial, soporte del administrador y navegación."""
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils.timezone import localdate

from apps.inventario import servicios as inventario
from apps.movimientos import servicios as movimientos
from apps.nucleo.models import ItemInventario, MovimientoFinanciero
from apps.nucleo.servicios import documentos as srv_documentos

from .base import BaseSWGI


class TestItemsSinDuplicar(BaseSWGI):
    def datos(self, **cambios):
        hoy = localdate()
        return {'descripcion': 'Cama queen', 'categoria': self.cat('INVENTARIO', 'Mobiliario'), 'cantidad': 2,
                'valor_unitario': Decimal('300'), 'estado': inventario.estado('Nuevo'),
                'fecha_incorporacion': hoy, 'fecha_adquisicion': hoy - timedelta(days=1), **cambios}

    def test_mismo_item_suma_unidades(self):
        primero = inventario.registrar_item(self.prop, self.depto, self.datos())
        segundo = inventario.registrar_item(self.prop, self.depto, self.datos(descripcion='  CAMA   queen ', cantidad=3))
        self.assertTrue(segundo.sumado)
        self.assertEqual(primero.pk, segundo.pk)
        self.assertEqual(ItemInventario.objects.get(pk=primero.pk).cantidad, 5)
        self.assertEqual(ItemInventario.objects.filter(propiedad=self.depto).count(), 1)

    def test_mismo_nombre_con_otros_datos_pide_distinguirlo(self):
        inventario.registrar_item(self.prop, self.depto, self.datos())
        with self.assertRaisesMessage(inventario.ReglaInventario, 'precio unitario'):
            inventario.registrar_item(self.prop, self.depto, self.datos(valor_unitario=Decimal('250')))
        self.entrar(self.prop)
        r = self.client.post(reverse('inventario:nuevo_item', args=[self.depto.pk]), {
            'descripcion': 'Cama queen', 'categoria': self.cat('INVENTARIO', 'Mobiliario').pk, 'cantidad': 1,
            'valor_unitario': '250', 'estado': inventario.estado('Nuevo').pk,
            'fecha_adquisicion': localdate().isoformat(), 'fecha_incorporacion': localdate().isoformat()})
        self.assertContains(r, 'ponle un nombre que lo distinga')

    def test_reposicion_parcial_se_muestra_sin_confusion(self):
        bien = inventario.registrar_item(self.prop, self.depto, self.datos(cantidad=4))
        inventario.cambiar_estado(self.prop, bien, inventario.estado(inventario.BAJA), 'Rotas')
        with self.assertRaisesMessage(inventario.ReglaInventario, 'no se pueden reponer más'):
            inventario.reponer(self.prop, bien, self.datos(cantidad=5))
        inventario.reponer(self.prop, bien, self.datos(descripcion='Cama nueva', cantidad=2))
        self.entrar(self.prop)
        pagina = self.client.get(reverse('inventario:propiedad', args=[self.depto.pk]))
        self.assertContains(pagina, 'Reposición parcial')            # estado en palabras, no «2 de 4»
        self.assertContains(pagina, 'Faltan 2 por reponer')
        self.assertContains(pagina, 'swgi-unidad')                    # una marca por unidad: las repuestas llenas, las demás vacías
        self.assertNotContains(pagina, '<b>2 de 4</b>')
        self.assertNotContains(pagina, '>Historial</a>')     # el nombre ya abre la ficha: sin botones duplicados
        self.assertNotContains(pagina, '<th>Registro</th>')    # la fecha de registro se ve en la ficha del ítem

    def test_reposicion_se_suma_al_item_activo_igual(self):
        bien = inventario.registrar_item(self.prop, self.depto, self.datos(cantidad=6))
        baja = inventario.cambiar_estado(self.prop, bien, inventario.estado(inventario.BAJA), 'Rotas', cantidad_baja=2)
        repuesto = inventario.reponer(self.prop, baja, self.datos(estado=None, cantidad=2))
        self.assertEqual(repuesto.pk, bien.pk)
        self.assertEqual(ItemInventario.objects.get(pk=bien.pk).cantidad, 6)
        self.assertEqual(inventario.items_activos(self.depto).count(), 1)


class TestDocumentosSinDuplicar(BaseSWGI):
    def test_factura_con_el_mismo_numero_no_se_repite(self):
        luz = self.cat('EGRESO', 'Luz')
        hoy = localdate()
        movimientos.registrar_movimiento(self.prop, self.depto, 'EGRESO', luz, hoy, Decimal('20'), 'Luz', None,
                                         tipo_documento='FACTURA', numero_documento='001-001-123')
        self.assertIn('N.º 001-001-123', MovimientoFinanciero.objects.get().descripcion_movimiento)
        with self.assertRaisesMessage(movimientos.ReglaMovimiento, 'ya está registrada'):
            movimientos.registrar_movimiento(self.prop, self.casa, 'EGRESO', luz, hoy, Decimal('35'), 'Otra', None,
                                             tipo_documento='FACTURA', numero_documento='001-001-123')
        # Otro número sí se registra.
        movimientos.registrar_movimiento(self.prop, self.casa, 'EGRESO', luz, hoy, Decimal('35'), 'Otra', None,
                                         tipo_documento='FACTURA', numero_documento='001-001-124')
        self.assertEqual(MovimientoFinanciero.objects.count(), 2)

    def test_cobro_de_canon_repetido_no_genera_otro_recibo(self):
        contrato = self.contrato_arr()
        movimientos.registrar_pago_canon(self.prop, contrato, localdate(), Decimal('200'))
        with self.assertRaisesMessage(movimientos.ReglaMovimiento, 'ya está registrado con el recibo'):
            movimientos.registrar_pago_canon(self.prop, contrato, localdate(), Decimal('200'))


class TestSoporteDelAdministrador(BaseSWGI):
    @override_settings(SWGI_CORREO_ACTIVO=True, SWGI_SOPORTE_CORREO='soporte@example.com',
                       EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_resumen_de_solicitudes(self):
        self.entrar(self.prop)
        self.client.post(reverse('soporte'), {'modulo': 'inventario', 'catalogo': 'estado_item', 'opcion': 'En reparación'})
        self.client.post(reverse('soporte'), {'modulo': 'propiedades', 'catalogo': 'tipo_inmueble', 'opcion': 'Bodega'})
        self.assertEqual(len(mail.outbox), 2)
        self.entrar(self.admin)
        self.assertEqual(self.client.get(reverse('soporte')).status_code, 403)   # el administrador da soporte, no lo pide
        pagina = self.client.get(reverse('solicitudes'))
        self.assertContains(pagina, 'En reparación')
        self.assertContains(pagina, 'Bodega')
        self.assertEqual(pagina.context['conteo']['pendientes'], 2)
        # Agregar la opción la marca como atendida; descartar la otra la saca de pendientes.
        self.client.post(reverse('catalogos'), {'catalogo': 'tipo_inmueble', 'nombre': 'Bodega'})
        fila = next(f for f in pagina.context['filas'] if f['opcion'] == 'En reparación')
        self.client.post(reverse('solicitud_descartar', args=[fila['id']]), {'motivo': 'Usar «Regular»'})
        conteo = self.client.get(reverse('solicitudes')).context['conteo']
        self.assertEqual((conteo['pendientes'], conteo['atendidas'], conteo['descartadas']), (0, 1, 1))
        self.assertNotContains(self.client.get(reverse('inicio')), f'href="{reverse("soporte")}"')

    def test_catalogos_se_filtran_por_modulo(self):
        self.entrar(self.admin)
        pagina = self.client.get(reverse('catalogos') + '?modulo=inventario')
        self.assertContains(pagina, 'Estado de ítem de inventario')
        self.assertNotContains(pagina, 'id="catalogo-tipo_inmueble"')
        # El enlace del correo abre el módulo del catálogo pedido.
        pagina = self.client.get(reverse('catalogos') + '?catalogo=porcentaje_comision&nombre=15')
        self.assertEqual(pagina.context['modulo'], 'contratos')
        self.assertContains(pagina, 'Regresar al panel')


class TestNavegacion(BaseSWGI):
    def test_limpiar_solo_con_filtros_y_propiedad_enlazada(self):
        movimientos.registrar_movimiento(self.prop, self.depto, 'EGRESO', self.cat('EGRESO', 'Luz'), localdate(), Decimal('20'), 'Planilla')
        self.entrar(self.prop)
        lista = reverse('movimientos:lista')
        pagina = self.client.get(lista)
        self.assertNotContains(pagina, '>Limpiar</a>')
        self.assertNotContains(pagina, 'Consultar')
        self.assertContains(pagina, f'href="{reverse("propiedades:ficha", args=[self.depto.pk])}"')
        self.assertContains(self.client.get(lista + '?q=planilla'), 'Limpiar</a>')
        self.assertContains(self.client.get(lista + '?q=nada-que-ver'), 'Ningún movimiento coincide')
        contratos = reverse('contratos:lista')
        self.assertNotContains(self.client.get(contratos), 'Limpiar</a>')
        self.assertContains(self.client.get(contratos + '?estado=Vigente'), 'Limpiar</a>')

    def test_sin_textos_internos_y_perfil_con_numeros(self):
        self.entrar(self.prop)
        pagina = self.client.get(reverse('propiedades:lista'))
        self.assertNotContains(pagina, 'Incremento')
        self.client.logout()
        self.assertNotContains(self.client.get(reverse('acceso')), 'GRUPO 3')
        self.entrar(self.prop)
        r = self.client.post(reverse('perfil'), {'nombre': 'Laura', 'apellido': 'Mendoza', 'usuario': 'Laura M. 2026 #1', 'email': self.prop.email_usuario})
        self.assertEqual(r.status_code, 302)
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.nombre_usuario, 'Laura M. 2026 #1')

    def test_ficha_tiene_acciones_en_su_propia_fila(self):
        self.entrar(self.prop)
        pagina = self.client.get(reverse('propiedades:ficha', args=[self.depto.pk]))
        self.assertContains(pagina, 'class="swgi-ficha-cabecera"')
        self.assertContains(pagina, '<nav class="swgi-acciones-ficha"')


class TestCatalogosEditablesYAyudas(BaseSWGI):
    def test_admin_modifica_y_elimina_solo_opciones_libres(self):
        from apps.nucleo.models import Estado, TipoInmueble

        self.entrar(self.admin)
        casa = TipoInmueble.objects.get(nombre_tipo='Casa')
        editar_casa = reverse('catalogo_editar', args=['tipo_inmueble', casa.pk])
        borrar_casa = reverse('catalogo_eliminar', args=['tipo_inmueble', casa.pk])
        self.client.post(editar_casa, {'nombre': 'Casa unifamiliar'})
        self.client.post(borrar_casa)
        casa.refresh_from_db()
        self.assertEqual(casa.nombre_tipo, 'Casa')

        inactiva = Estado.objects.get(entidad_estados='PROPIEDAD', nombre_estado='Inactiva')
        editar = reverse('catalogo_editar', args=['estado_propiedad', inactiva.pk])
        borrar = reverse('catalogo_eliminar', args=['estado_propiedad', inactiva.pk])
        self.client.post(editar, {'nombre': 'Fuera de servicio'})
        inactiva.refresh_from_db()
        self.assertEqual(inactiva.nombre_estado, 'Fuera de servicio')
        self.entrar(self.prop)
        respuesta = self.client.get(reverse('propiedades:editar', args=[self.depto.pk]))
        self.assertContains(respuesta, 'Fuera de servicio')
        self.entrar(self.admin)
        self.client.post(borrar)
        self.assertFalse(Estado.objects.filter(pk=inactiva.pk).exists())

    def test_pagina_de_catalogos_explicita_el_uso_funcional(self):
        self.entrar(self.admin)
        pagina = self.client.get(reverse('catalogos') + '?modulo=inventario')
        self.assertContains(pagina, 'en uso por el sistema')
        self.assertContains(pagina, 'Dado de baja')

    def test_porcentaje_sin_uso_se_puede_editar_y_eliminar(self):
        from apps.nucleo.atencion import porcentajes_disponibles

        self.entrar(self.admin)
        anterior = reverse('catalogo_editar', args=['porcentaje_comision', '20'])
        self.assertEqual(self.client.post(anterior, {'nombre': '22.5'}).status_code, 302)
        self.assertNotIn(Decimal('20'), porcentajes_disponibles())
        self.assertIn(Decimal('22.5'), porcentajes_disponibles())
        borrar = reverse('catalogo_eliminar', args=['porcentaje_comision', '22.5'])
        self.assertEqual(self.client.post(borrar).status_code, 302)
        self.assertNotIn(Decimal('22.5'), porcentajes_disponibles())

    def test_ficha_enlaza_el_contrato_desde_su_tipo_y_editar_es_un_icono(self):
        c = self.contrato_arr()
        self.entrar(self.prop)
        pagina = self.client.get(reverse('propiedades:ficha', args=[self.depto.pk]))
        self.assertContains(pagina, f'href="{reverse("contratos:detalle", args=[c.contrato_id])}">Arrendamiento</a>')
        self.assertNotContains(pagina, '>Ver</a>')
        self.assertContains(pagina, 'aria-label="Editar propiedad"')
        self.assertNotContains(pagina, '✎')

    def test_acceso_conserva_su_diseno_y_panel_usa_atajos(self):
        self.assertContains(self.client.get(reverse('acceso')), 'class="swgi-acceso"')
        self.entrar(self.admin)
        panel = self.client.get(reverse('inicio'))
        self.assertContains(panel, 'class="swgi-atajo"')
        self.assertNotContains(panel, 'class="swgi-acceso"')
        correo = self.client.get(reverse('correo'))
        self.assertContains(correo, 'data-bs-toggle="tooltip"')
        self.assertNotContains(correo, 'Este botón hace esa misma revisión')


class TestMismaFacturaNoSeSubeDosVeces(BaseSWGI):
    """Un número de factura o de transacción, o el mismo archivo, se registra una sola vez por propietario (aunque sea otra propiedad)."""

    def setUp(self):
        super().setUp()
        self.luz = self.cat('EGRESO', 'Luz')
        self.hoy = localdate()

    def registrar(self, propiedad, numero, tipo='FACTURA', monto='20', documento=None):
        return movimientos.registrar_movimiento(self.prop, propiedad, 'EGRESO', self.luz, self.hoy, Decimal(monto), 'Servicio', documento,
                                                tipo_documento=tipo, numero_documento=numero)

    def test_mismo_numero_en_otra_propiedad_se_rechaza(self):
        self.registrar(self.depto, '001-001-000123')
        with self.assertRaisesMessage(movimientos.ReglaMovimiento, 'ya está registrada'):
            self.registrar(self.casa, '001-001-000123', monto='55')

    def test_el_numero_se_compara_sin_importar_formato(self):
        self.registrar(self.depto, 'FAC-0012')
        for variante in ('fac 12', 'FAC/12', ' fac-012 '):
            with self.assertRaises(movimientos.ReglaMovimiento, msg=variante):
                self.registrar(self.casa, variante, monto='77')

    def test_numero_de_transaccion_del_comprobante_tambien(self):
        self.registrar(self.depto, 'TRX-998877', tipo='COMPROBANTE_PAGO')
        with self.assertRaisesMessage(movimientos.ReglaMovimiento, 'ya está registrado'):
            self.registrar(self.casa, 'TRX-998877', tipo='COMPROBANTE_PAGO', monto='31')

    def test_mismo_numero_en_documento_de_otro_tipo_no_es_el_mismo_documento(self):
        archivo = SimpleUploadedFile('f.pdf', b'%PDF-1.7 factura uno')
        with srv_documentos.documento_guardado(self.depto, archivo, 'movimientos/facturas') as doc:
            self.registrar(self.depto, '445566', documento=doc)
        archivo2 = SimpleUploadedFile('c.pdf', b'%PDF-1.7 comprobante distinto')
        with srv_documentos.documento_guardado(self.casa, archivo2, 'movimientos/comprobantes') as doc2:
            self.registrar(self.casa, '445566', tipo='COMPROBANTE_PAGO', monto='9', documento=doc2)
        self.assertEqual(MovimientoFinanciero.objects.count(), 2)

    def test_un_movimiento_anulado_libera_el_numero(self):
        mov = self.registrar(self.depto, 'ANU-0001')
        movimientos.anular_movimiento(self.prop, mov, 'Error de digitación')
        self.registrar(self.casa, 'ANU-0001', monto='41')
        self.assertEqual(MovimientoFinanciero.objects.filter(estado__nombre_estado='Activo').count(), 1)

    def test_numero_de_otro_propietario_no_bloquea(self):
        self.registrar(self.depto, 'AJE-0001')
        otro = self.admin   # cualquier otro usuario con propiedad propia
        casa_ajena = type(self.casa).objects.create(estado=self.casa.estado, tipo_inmueble=self.casa.tipo_inmueble, usuario=otro,
                                                    nombre_propiedad='Ajena')
        self.assertIsNone(movimientos.documento_repetido(casa_ajena, 'FACTURA', 'AJE-0001'))

    def test_mismo_archivo_se_rechaza_aunque_no_tenga_numero(self):
        contenido = b'%PDF-1.7 mismo archivo exacto'
        with srv_documentos.documento_guardado(self.depto, SimpleUploadedFile('a.pdf', contenido), 'movimientos/facturas') as doc:
            self.registrar(self.depto, '', documento=doc)
        with srv_documentos.documento_guardado(self.casa, SimpleUploadedFile('b.pdf', contenido), 'movimientos/facturas') as doc2:
            with self.assertRaisesMessage(movimientos.ReglaMovimiento, 'Este mismo archivo ya está cargado'):
                self.registrar(self.casa, '', monto='13', documento=doc2)

    def test_la_subida_rechaza_el_archivo_repetido_antes_de_leerlo(self):
        contenido = b'%PDF-1.7 subida repetida'
        with srv_documentos.documento_guardado(self.depto, SimpleUploadedFile('a.pdf', contenido), 'movimientos/facturas') as doc:
            self.registrar(self.depto, '', documento=doc)
        self.entrar(self.prop)
        r = self.client.post(reverse('movimientos:nuevo') + f'?desde_propiedad={self.casa.pk}',
                             {'archivo': SimpleUploadedFile('otra.pdf', contenido)})
        self.assertContains(r, 'Este mismo archivo ya está cargado')
        self.assertNotIn('doc_pendiente', self.client.session)

    def test_la_subida_rechaza_el_numero_que_lee_la_ia(self):
        from unittest.mock import patch
        from apps.nucleo.servicios.ia import CAMPOS_VACIOS
        self.registrar(self.depto, 'IA-7788')
        self.entrar(self.prop)
        sugerencia = dict(CAMPOS_VACIOS, fecha=self.hoy, importe=Decimal('20'), sentido='EGRESO', tipo_documento='FACTURA',
                          numero='IA-7788', origen='gemini')
        with patch('apps.movimientos.views.ia.extraer_datos', return_value=sugerencia):
            r = self.client.post(reverse('movimientos:nuevo') + f'?desde_propiedad={self.casa.pk}',
                                 {'archivo': SimpleUploadedFile('x.pdf', b'%PDF-1.7 distinto')})
        self.assertContains(r, 'ya está registrada')
        self.assertNotIn('doc_pendiente', self.client.session)

    def test_validacion_en_tiempo_real(self):
        self.registrar(self.depto, 'VIVO-123')
        self.entrar(self.prop)
        url = reverse('movimientos:verificar_numero') + f'?desde_propiedad={self.casa.pk}'
        repetido = self.client.post(url, {'numero_documento': 'vivo 123', 'tipo_documento': 'FACTURA'}).json()['mensaje']
        self.assertIn('ya está registrada', repetido)
        libre = self.client.post(url, {'numero_documento': 'VIVO-124', 'tipo_documento': 'FACTURA'}).json()['mensaje']
        self.assertEqual(libre, '')


class TestOrigenDelInventario(BaseSWGI):
    def test_regresar_vuelve_a_la_pagina_de_origen(self):
        self.entrar(self.prop)
        desde_lista = self.client.get(reverse('inventario:propiedad', args=[self.depto.pk]) + '?desde=inventario')
        self.assertEqual(desde_lista.context['volver_url'], reverse('inventario:lista'))
        self.assertContains(desde_lista, 'Regresar al inventario')
        desde_ficha = self.client.get(reverse('inventario:propiedad', args=[self.depto.pk]))
        self.assertEqual(desde_ficha.context['volver_url'], reverse('propiedades:ficha', args=[self.depto.pk]))
        self.assertContains(desde_ficha, 'Regresar a la ficha')

    def test_el_origen_se_conserva_en_las_acciones(self):
        self.entrar(self.prop)
        r = self.client.get(reverse('inventario:nuevo_item', args=[self.depto.pk]) + '?desde=inventario')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['volver_url'], reverse('inventario:propiedad', args=[self.depto.pk]) + '?desde=inventario')

    def test_la_lista_enlaza_con_el_origen(self):
        self.entrar(self.prop)
        self.assertContains(self.client.get(reverse('inventario:lista')), '?desde=inventario')


class TestCatalogoFiltradoPorModulo(BaseSWGI):
    def test_el_formulario_solo_ofrece_los_catalogos_del_modulo(self):
        self.entrar(self.admin)
        r = self.client.get(reverse('catalogos') + '?modulo=propiedades')
        opciones = [k for k, _ in r.context['form'].fields['catalogo'].choices if k]
        self.assertEqual(sorted(opciones), ['estado_propiedad', 'tipo_inmueble'])
        r = self.client.get(reverse('catalogos') + '?modulo=inventario')
        opciones = [k for k, _ in r.context['form'].fields['catalogo'].choices if k]
        self.assertEqual(sorted(opciones), ['categoria_inventario', 'estado_item'])

    def test_modulo_con_un_solo_catalogo_lo_deja_elegido(self):
        self.entrar(self.admin)
        r = self.client.get(reverse('catalogos') + '?modulo=contratos')
        self.assertEqual(r.context['form'].initial.get('catalogo'), 'porcentaje_comision')

    def test_no_se_puede_agregar_en_un_catalogo_de_otro_modulo(self):
        self.entrar(self.admin)
        r = self.client.post(reverse('catalogos') + '?modulo=inventario', {'catalogo': 'tipo_inmueble', 'nombre': 'Bodega'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['form'].errors.get('catalogo'))

    def test_decoracion_de_casitas_presente(self):
        self.entrar(self.admin)
        self.assertContains(self.client.get(reverse('catalogos')), 'swgi-casitas')


class TestNumeroDeFacturaObligatorio(BaseSWGI):
    def datos(self, **cambios):
        return {'tipo': 'EGRESO', 'propiedad': self.depto.pk, 'categoria': self.cat('EGRESO', 'Luz').pk,
                'fecha_efectiva': localdate().isoformat(), 'monto': '12.00', 'descripcion': 'Luz', **cambios}

    def test_factura_y_recibo_exigen_el_numero(self):
        self.entrar(self.prop)
        for tipo in ('FACTURA', 'RECIBO'):
            r = self.client.post(reverse('movimientos:registrar'), self.datos(tipo_documento=tipo, numero_documento='  '))
            self.assertContains(r, 'Escribe el número de la factura o del recibo', msg_prefix=tipo)
        self.assertFalse(MovimientoFinanciero.objects.exists())

    def test_otros_documentos_no_lo_exigen(self):
        self.entrar(self.prop)
        r = self.client.post(reverse('movimientos:registrar'), self.datos(tipo_documento='OTRO'))
        self.assertEqual(r.status_code, 302)

    def test_la_pantalla_lo_marca_como_obligatorio_por_defecto(self):
        self.entrar(self.prop)
        r = self.client.get(reverse('movimientos:registrar'))
        self.assertTrue(r.context['form'].fields['numero_documento'].required)
        self.assertContains(r, 'N.º de factura o recibo *')
        self.assertContains(r, 'Registrar gasto o ingreso')


class TestFondoDeCasitasEnElAcceso(BaseSWGI):
    def test_acceso_y_registro_tienen_el_fondo_animado(self):
        for nombre in ('acceso', 'registro'):
            self.assertContains(self.client.get(reverse(nombre)), 'swgi-fondo-casas')
