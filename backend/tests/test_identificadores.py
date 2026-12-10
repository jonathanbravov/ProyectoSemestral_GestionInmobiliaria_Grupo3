"""Formato del número de predio y de la clave catastral."""
import importlib.util
import re
from pathlib import Path

ruta = Path(__file__).resolve().parents[1] / 'apps' / 'propiedades' / 'identificadores.py'
spec = importlib.util.spec_from_file_location('identificadores_prueba', ruta)
ident = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ident)


def test_numero_de_predio_solo_digitos_hasta_20():
    for bueno in ('1', '1234567', '9' * 20):
        assert ident.validar('predio', bueno) is None, bueno
    assert 'máximo 20' in ident.validar('predio', '1' * 21)
    for malo in ('A-123', '12 34', '12-34', '12a', '１２３'):
        assert 'solo números' in ident.validar('predio', malo), malo
    assert 'solo ceros' in ident.validar('predio', '0000')


def test_clave_catastral_de_6_a_25_digitos_con_separadores():
    for buena in ('200707', '78-90-01-1', '96-0013-001-57-0-0', '17.01.50.01.002.003', '170150010020030001', '1' * 25,
                  '170150 010 020 030'):
        assert ident.validar('clave_catastral', buena) is None, buena
    assert 'máximo 25' in ident.validar('clave_catastral', '1' * 26)
    assert 'al menos 6' in ident.validar('clave_catastral', '12-34')
    assert 'solo números' in ident.validar('clave_catastral', '17-AB-123456')
    assert 'separador' in ident.validar('clave_catastral', '12--3456')
    assert 'separador' in ident.validar('clave_catastral', '-123456')
    assert 'solo ceros' in ident.validar('clave_catastral', '00-0000')


def test_la_clave_nacional_de_18_digitos_es_valida():
    # 6 del código INEC + 12 del código territorial local (Registro Oficial n.º 90, 2014)
    assert ident.validar('clave_catastral', '170150' + '010203' + '004' + '000') is None


def test_vacio_o_tipo_desconocido_no_se_valida_aqui():
    assert ident.validar('predio', '') is None
    assert ident.validar(None, 'abc') is None


def test_el_patron_del_navegador_coincide_con_el_del_servidor():
    for tipo, muestras in {'predio': ['1234567', 'A1', '1' * 21, '12 3'],
                           'clave_catastral': ['96-0013-001-57', '12-34', '1' * 26, '12--3456', '17-AB-123456', '200707']}.items():
        patron = re.compile(ident.FORMATOS[tipo]['patron'])
        for m in muestras:
            assert (patron.fullmatch(m) is not None) == (ident.validar(tipo, m) is None or 'solo ceros' in (ident.validar(tipo, m) or '')), (tipo, m)


def test_pantalla_recibe_los_dos_formatos():
    import json
    datos = json.loads(ident.formatos_para_la_pantalla())
    assert set(datos) == {'predio', 'clave_catastral'} and datos['predio']['maxlength'] == ident.LARGO_MAXIMO
