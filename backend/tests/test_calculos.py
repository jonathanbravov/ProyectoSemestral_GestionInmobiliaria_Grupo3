"""Pruebas de la lógica financiera (RF-17, RF-18, RF-28, RF-34, RF-36, RNF-02). No requieren Django ni base de datos."""
from decimal import Decimal as D

import pytest

from apps.nucleo.servicios import calculos as c


@pytest.mark.parametrize('bruto,pct,comision,restante', [
    ('1000', 20, '200.00', '800.00'),
    ('1000', 25, '250.00', '750.00'),
    ('1000', 30, '300.00', '700.00'),
    ('0', 25, '0.00', '0.00'),
    ('1234.56', 25, '308.64', '925.92'),
    ('333.33', 30, '100.00', '233.33'),      # 99.999 -> 100.00 (half-up)
])
def test_comision_porcentaje_del_contrato_sin_descuentos(bruto, pct, comision, restante):
    com, rest = c.calcular_comision(bruto, pct)
    assert com == D(comision) and rest == D(restante)
    assert com + rest == c.redondear(bruto)


@pytest.mark.parametrize('pct', [0, 10, 15, 19, 21, 24.99, 31, 50, 100])
def test_comision_rechaza_porcentajes_distintos_de_20_25_30(pct):
    with pytest.raises(ValueError):
        c.calcular_comision('1000', pct)


def test_comision_rechaza_ingreso_negativo():
    with pytest.raises(ValueError):
        c.calcular_comision('-1', 25)


def test_redondeo_half_up_con_diferencia_maxima_de_un_centavo():
    assert c.redondear('2.675') == D('2.68')
    assert c.redondear('0.005') == D('0.01')
    assert c.redondear(0.1 + 0.2) == D('0.30')       # sin errores de punto flotante


def test_utilidad_neta_ejemplo_del_resumen():
    # 1000 brutos, comisión 25 % = 250, egresos operativos 120 -> 630
    com, _ = c.calcular_comision('1000', 25)
    assert c.utilidad_neta('1000', com, '120') == D('630.00')


def test_valor_total_item_y_saldo():
    assert c.valor_total_item(3, '19.99') == D('59.97')
    assert c.saldo_pendiente('100', '35.50') == D('64.50')


class TestPagoCanon:
    def test_pago_completo(self):
        r = c.distribuir_pago_canon('450', '450')
        assert r == {'saldo_aplicado': D('0.00'), 'excedente': D('0.00'), 'saldo_nuevo': D('0.00'), 'pendiente_final': D('0.00')}

    def test_pago_parcial_deja_pendiente(self):
        r = c.distribuir_pago_canon('450', '200')
        assert r['pendiente_final'] == D('250.00') and r['excedente'] == 0

    def test_pago_superior_con_acuerdo_genera_saldo_a_favor(self):
        r = c.distribuir_pago_canon('450', '500', aplicar_excedente=True)
        assert r['excedente'] == D('50.00') and r['saldo_nuevo'] == D('50.00') and r['pendiente_final'] == 0

    def test_pago_superior_sin_acuerdo_no_crea_saldo(self):
        r = c.distribuir_pago_canon('450', '500', aplicar_excedente=False)
        assert r['excedente'] == D('50.00') and r['saldo_nuevo'] == 0

    def test_saldo_a_favor_se_descuenta_del_siguiente_canon(self):
        r = c.distribuir_pago_canon('450', '400', saldo_disponible='50', aplicar_saldo=True)
        assert r['saldo_aplicado'] == D('50.00') and r['pendiente_final'] == 0

    def test_saldo_no_se_aplica_si_no_se_pide(self):
        r = c.distribuir_pago_canon('450', '400', saldo_disponible='50', aplicar_saldo=False)
        assert r['saldo_aplicado'] == 0 and r['pendiente_final'] == D('50.00')

    def test_saldo_no_supera_lo_que_falta(self):
        r = c.distribuir_pago_canon('450', '440', saldo_disponible='50', aplicar_saldo=True)
        assert r['saldo_aplicado'] == D('10.00')

    def test_importe_cero_o_negativo_se_rechaza(self):
        for v in ('0', '-5'):
            with pytest.raises(ValueError):
                c.distribuir_pago_canon('450', v)


def test_penalidad_solo_si_la_salida_no_esta_justificada():
    assert c.penalidad_terminacion(True, '500') == D('0.00')
    assert c.penalidad_terminacion(False, '500') == D('500.00')
    assert c.penalidad_terminacion(False, None) == D('0.00')


def test_formato_dinero_como_en_los_prototipos():
    assert c.formato_dinero(D('4850')) == '$ 4.850,00'
    assert c.formato_dinero('53') == '$ 53,00'
    assert c.formato_dinero(D('1234567.895')) == '$ 1.234.567,90'
    assert c.formato_dinero(D('-30')) == '$ -30,00'
    assert c.formato_dinero(0) == '$ 0,00'


def test_saldo_del_administrador_es_pagado_menos_comision():
    assert c.saldo_administrador([]) == D('0.00')
    assert c.saldo_administrador([('260', '250')]) == D('10.00')                  # se le pagó de más: saldo a favor
    assert c.saldo_administrador([('200', '250'), ('300', '250')]) == D('0.00')   # lo pagado de menos se compensa después
    assert c.saldo_administrador([('230', '250')]) == D('-20.00')                 # pagado de menos: se le debe


def test_importe_esperado_de_la_comision_descuenta_el_saldo_a_favor():
    assert c.importe_esperado_comision('250', '0') == D('250.00')
    assert c.importe_esperado_comision('250', '10') == D('240.00')                # saldo a favor: se descuenta
    assert c.importe_esperado_comision('250', '-20') == D('270.00')               # se le debía: se suma
    assert c.importe_esperado_comision('250', '400') == D('0.01')                 # el saldo cubre todo: queda el mínimo registrable
