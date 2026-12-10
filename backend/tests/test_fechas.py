import datetime as dt

from apps.nucleo.servicios import fechas as f


def test_cambio_de_modalidad_rige_desde_el_primer_dia_del_mes_siguiente():
    assert f.primer_dia_mes_siguiente(dt.date(2026, 12, 3)) == dt.date(2027, 1, 1)
    assert f.primer_dia_mes_siguiente(dt.date(2026, 2, 28)) == dt.date(2026, 3, 1)
    assert f.primer_dia_mes_siguiente(dt.date(2028, 2, 10)) == dt.date(2028, 3, 1)   # bisiesto


def test_ultimo_dia_del_mes():
    assert f.ultimo_dia_mes(dt.date(2028, 2, 1)) == dt.date(2028, 2, 29)
    assert f.ultimo_dia_mes(dt.date(2026, 12, 15)) == dt.date(2026, 12, 31)


def test_alerta_de_vencimiento():
    hoy = dt.date(2026, 12, 3)
    assert f.alerta_vencimiento(dt.date(2026, 12, 20), 30, hoy)
    assert f.alerta_vencimiento(dt.date(2027, 1, 2), 30, hoy)          # justo 30 días
    assert not f.alerta_vencimiento(dt.date(2027, 1, 3), 30, hoy)      # 31 días
    assert not f.alerta_vencimiento(dt.date(2026, 12, 20), None, hoy)  # sin anticipación definida -> sin alerta
    assert not f.alerta_vencimiento(dt.date(2026, 12, 1), 30, hoy)     # ya venció


def test_estado_por_vigencia():
    hoy = dt.date(2026, 12, 3)
    assert f.estado_por_vigencia(dt.date(2026, 12, 3), hoy) == 'Vigente'
    assert f.estado_por_vigencia(dt.date(2026, 12, 2), hoy) == 'Vencido'
    assert f.estado_por_vigencia(dt.date(2030, 1, 1), hoy, terminado=True) == 'Terminado'


def test_etapas_del_aviso_por_correo_al_propietario():
    hoy = dt.date(2026, 12, 8)
    en = lambda dias, alerta: f.etapas_de_aviso(hoy + dt.timedelta(days=dias), alerta, hoy)  # noqa: E731
    assert en(40, 30) == []                                   # aún fuera del plazo de alerta
    assert en(30, 30) == ['inicio']                           # justo al entrar al plazo
    assert en(10, 30) == ['inicio']
    assert en(3, 30) == ['inicio', 'urgente']                 # días de alerta próximos a cero
    assert en(1, 30) == ['inicio', 'urgente']
    assert en(0, 30) == ['inicio', 'urgente', 'vence_hoy']    # el día del vencimiento
    assert en(-1, 30) == []                                   # ya venció: no se avisa más
    assert en(2, 3) == ['inicio']                             # alerta corta: no hay etapa «urgente» aparte
    assert en(0, 3) == ['inicio', 'vence_hoy']
    assert en(5, None) == [] and en(5, 0) == []               # sin anticipación definida
