"""Franjas decorativas por módulo: solo dibujo, sin Django."""
import re
import importlib.util
from pathlib import Path

ruta = Path(__file__).resolve().parents[1] / 'apps' / 'nucleo' / 'escenas.py'
spec = importlib.util.spec_from_file_location('escenas_prueba', ruta)
escenas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(escenas)


def test_cada_escena_define_los_simbolos_que_usa():
    for nombre in escenas.ESCENAS:
        html = escenas.franja(nombre)
        usados = set(re.findall(r'href="#swgi-s-([a-z]+)"', html))
        definidos = set(re.findall(r'<symbol id="swgi-s-([a-z]+)"', html))
        assert usados and usados <= definidos, nombre


def test_la_franja_es_decorativa_y_se_repite_igual_para_que_el_bucle_no_salte():
    html = escenas.franja('propiedades')
    assert 'aria-hidden="true"' in html
    pista = re.search(r'<div class="swgi-casitas-pista"><div>(.*?)</div><div>(.*?)</div></div>', html, re.S)
    assert pista and pista.group(1) == pista.group(2)


def test_escena_desconocida_no_dibuja_nada():
    assert escenas.franja('no-existe') == ''


def test_pocas_piezas_para_no_recargar():
    for nombre, piezas in escenas.ESCENAS.items():
        assert len(piezas) <= 8, nombre
        assert all(30 <= altura <= 60 for _, altura in piezas), nombre


def test_fondo_tiene_version_de_dia_y_de_noche_y_cada_fila_se_repite_igual():
    html = escenas.fondo_acceso()
    assert 'swgi-fondo-luna' in html and 'swgi-fondo-sol' in html and 'swgi-fondo-fila lejos' in html
    for version in ('de-noche', 'de-dia'):
        fila = re.search(r'swgi-fondo-fila cerca %s"><div>(.*?)</div><div>(.*?)</div></div>' % version, html, re.S)
        assert fila and fila.group(1) == fila.group(2), version      # dos grupos idénticos: el bucle no da saltos
    assert '#ffd98a' in html          # ventanas encendidas de la versión nocturna: contraste con el cielo oscuro


def test_escenas_del_administrador_existen_y_se_dibujan():
    for nombre in ('usuarios', 'correo'):
        html = escenas.franja(nombre)
        assert html.count('<use href=') == 2 * len(escenas.ESCENAS[nombre])      # cada pieza dos veces (bucle sin saltos)
        assert 'aria-hidden="true"' in html
        for simbolo, _ in escenas.ESCENAS[nombre]:
            assert f'id="swgi-s-{simbolo}"' in html
