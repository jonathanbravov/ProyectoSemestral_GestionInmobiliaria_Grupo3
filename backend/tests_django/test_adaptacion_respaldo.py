"""Verifica la migración al modelo Respaldo sin inferir relaciones históricas."""
import io
from decimal import Decimal

from django.core.management import call_command
from django.db import connection

from apps.movimientos import servicios as movimientos
from apps.nucleo import registros
from apps.nucleo.models import CierrePeriodo, Devolucion, Estado, MovimientoFinanciero, Usuario
from apps.nucleo.servicios.periodos import PeriodoCerrado, obtener_periodo

from .base import BaseSWGI, CLAVE


class TestAdaptacionRespaldo(BaseSWGI):
    def test_cierre_por_propietario_separa_dos_portafolios(self):
        periodo = obtener_periodo(self.hoy)
        otro = Usuario.objects.create_user('otro-cierre@t.test', CLAVE, rol=self.prop.rol)
        self.casa.usuario = otro
        self.casa.save(update_fields=['usuario'])
        CierrePeriodo.objects.create(periodo=periodo, propietario=self.prop, usuario_cierre=self.prop,
                                    fecha_cierre=self.hoy)
        cat = self.cat('EGRESO', 'Luz')
        with self.assertRaises(PeriodoCerrado):
            movimientos.registrar_movimiento(self.prop, self.depto, 'EGRESO', cat, self.hoy, Decimal('25'))
        egreso = movimientos.registrar_movimiento(otro, self.casa, 'EGRESO', cat, self.hoy, Decimal('25'))
        self.assertEqual(egreso.propiedad_id, self.casa.pk)

    def test_conserva_cierre_global_y_devolucion_historica_al_actualizar(self):
        contrato = self.contrato_arr()
        pago, _ = movimientos.registrar_pago_canon(self.prop, contrato, self.hoy, Decimal('500'),
                                                   tratamiento='DEVOLUCION')
        pago.reembolso = 0
        pago.save(update_fields=['reembolso'])
        MovimientoFinanciero.objects.filter(pk=pago.movimiento_id).update(
            descripcion_movimiento='Canon [reembolso_pendiente=50.00]')
        egreso = movimientos.registrar_movimiento(
            self.prop, self.depto, 'EGRESO', movimientos.categoria_sistema('EGRESO', movimientos.CAT_DEVOLUCION),
            self.hoy, Decimal('50'), f'Devolución histórica [devolucion_pago={pago.pk}]')
        registros._guardar(self.admin, registros.CUENTA_DESACTIVAR, 'cuenta', self.cont.pk, {'motivo': 'Prueba'})
        with connection.cursor() as cursor:
            cursor.execute('ALTER TABLE periodos_mensuales ADD COLUMN fecha_cierre date')
            cursor.execute('UPDATE periodos_mensuales SET fecha_cierre=%s WHERE id_periodo=%s',
                           [self.hoy, pago.movimiento.periodo_id])
        for _ in range(2):
            call_command('sincronizar_esquema', stdout=io.StringIO())
        pago.refresh_from_db()
        self.assertEqual(pago.reembolso, Decimal('50'))
        self.assertEqual(Devolucion.objects.get(movimiento=egreso).pago_arrendamiento_id, pago.pk)
        self.assertEqual(movimientos.pendiente_devolucion(pago), Decimal('0'))
        cierre = CierrePeriodo.objects.get(periodo_id=pago.movimiento.periodo_id, propietario=self.prop)
        self.assertEqual(cierre.fecha_cierre, self.hoy)
        self.assertIsNone(cierre.usuario_cierre_id)
        self.assertEqual(Usuario.objects.get(pk=self.cont.pk).estado, Estado.objects.get(
            entidad_estados='USUARIO', nombre_estado='Inactiva'))
