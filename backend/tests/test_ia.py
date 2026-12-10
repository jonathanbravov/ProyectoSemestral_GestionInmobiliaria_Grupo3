"""Adaptador de IA (Gemini): se prueba con respuestas simuladas, sin internet ni clave real. No necesita Django."""
import base64
import datetime as dt
import io
import json
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
import requests

from apps.nucleo.servicios import ia


class Respuesta:
    def __init__(self, codigo=200, cuerpo=None):
        self.status_code, self._cuerpo = codigo, cuerpo

    def json(self):
        if self._cuerpo is None:
            raise ValueError('sin json')
        return self._cuerpo


def gemini(texto):
    """Cuerpo de respuesta de la API de Gemini con `texto` como contenido generado."""
    return {'candidates': [{'content': {'parts': [{'text': texto}]}}]}


DATOS_OK = {'importe': 53, 'fecha': '2026-11-30', 'numero': '165874998', 'descripcion': 'Transferencia a Maria Perez', 'confianza': 0.95}


@pytest.fixture
def cfg(monkeypatch):
    c = SimpleNamespace(IA_PROVEEDOR='gemini', GEMINI_API_KEY='clave-de-prueba', GEMINI_MODEL='gemini-2.5-flash',
                        GEMINI_URL='https://generativelanguage.googleapis.com/v1beta', IA_TIMEOUT=5, IA_URL='', IA_API_KEY='')
    monkeypatch.setattr(ia, '_ajustes', lambda: c)
    monkeypatch.setattr(ia.time, 'sleep', lambda s: None)
    return c


def simular(monkeypatch, *respuestas):
    llamadas = []
    cola = list(respuestas)

    def falso_post(url, **kw):
        llamadas.append((url, kw))
        r = cola.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(ia.requests, 'post', falso_post)
    return llamadas


def test_lee_una_foto_y_arma_bien_la_solicitud(cfg, monkeypatch):
    llamadas = simular(monkeypatch, Respuesta(200, gemini(json.dumps(DATOS_OK))))
    foto = b'\xff\xd8\xff\xe0 foto'
    d = ia.extraer_datos('captura.JPEG', foto)
    assert d == {'importe': D('53.00'), 'fecha': dt.date(2026, 11, 30), 'numero': '165874998',
                 'descripcion': 'Transferencia a Maria Perez', 'confianza': 0.95, 'origen': 'gemini',
                 'tipo_documento': None, 'sentido': None, 'categoria': None}
    url, kw = llamadas[0]
    assert url == 'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent'
    assert kw['headers']['x-goog-api-key'] == 'clave-de-prueba'             # la clave va en la cabecera, no en la URL
    partes = kw['json']['contents'][0]['parts']
    assert partes[0]['inline_data']['mime_type'] == 'image/jpeg'
    assert base64.b64decode(partes[0]['inline_data']['data']) == foto
    assert 'JSON' in partes[1]['text'] and kw['json']['generationConfig']['response_mime_type'] == 'application/json'
    assert kw['timeout'] == 5


@pytest.mark.parametrize('nombre,mime', [('a.pdf', 'application/pdf'), ('a.png', 'image/png'), ('a.jpg', 'image/jpeg'),
                                         ('a.jpeg', 'image/jpeg'), ('a.webp', 'image/webp')])
def test_tipos_de_archivo_admitidos(cfg, monkeypatch, nombre, mime):
    llamadas = simular(monkeypatch, Respuesta(200, gemini(json.dumps(DATOS_OK))))
    ia.extraer_datos(nombre, b'contenido')
    assert llamadas[0][1]['json']['contents'][0]['parts'][0]['inline_data']['mime_type'] == mime


def test_csv_y_xlsx_se_envian_como_texto(cfg, monkeypatch):
    from openpyxl import Workbook
    llamadas = simular(monkeypatch, Respuesta(200, gemini(json.dumps(DATOS_OK))), Respuesta(200, gemini(json.dumps(DATOS_OK))))
    ia.extraer_datos('informe.csv', 'plataforma,ingresos\nAirbnb,1000,50\n'.encode())
    libro = Workbook()
    libro.active.append(['plataforma', 'ingresos'])
    libro.active.append(['Booking', 1200])
    memoria = io.BytesIO()
    libro.save(memoria)
    ia.extraer_datos('informe.xlsx', memoria.getvalue())
    textos = [c[1]['json']['contents'][0]['parts'][0]['text'] for c in llamadas]
    assert 'Airbnb,1000,50' in textos[0] and 'Booking' in textos[1] and '1200' in textos[1]


def test_formato_no_soportado_no_llama_a_la_ia(cfg, monkeypatch):
    llamadas = simular(monkeypatch)
    assert ia.extraer_datos('nota.docx', b'x')['origen'] == 'manual' and llamadas == []


def test_modo_ninguno_y_modo_desconocido(cfg):
    cfg.IA_PROVEEDOR = 'ninguno'
    assert ia.extraer_datos('a.jpg', b'x')['origen'] == 'manual'
    cfg.IA_PROVEEDOR = 'otro'
    with pytest.raises(ia.IAError):
        ia.extraer_datos('a.jpg', b'x')


def test_sin_clave_no_hay_llamada_y_el_mensaje_dice_que_hacer(cfg, monkeypatch):
    cfg.GEMINI_API_KEY = ''
    llamadas = simular(monkeypatch)
    with pytest.raises(ia.IAError, match='aistudio.google.com/apikey'):
        ia.extraer_datos('a.jpg', b'x')
    assert llamadas == []


@pytest.mark.parametrize('respuesta,texto', [
    (Respuesta(429, {}), 'límite gratuito'),
    (Respuesta(400, {'error': {'message': 'API key not valid. Please pass a valid API key.'}}), 'clave de Gemini'),
    (Respuesta(403, {}), 'clave de Gemini'),
    (Respuesta(400, {'error': {'message': 'Request contains an invalid argument.'}}), 'rechazó el documento'),
    (Respuesta(404, {}), 'GEMINI_MODEL'),
    (Respuesta(500, {}), 'no está disponible'),
])
def test_errores_de_la_api_dan_mensajes_claros(cfg, monkeypatch, respuesta, texto):
    simular(monkeypatch, respuesta, respuesta)
    with pytest.raises(ia.IAError, match=texto):
        ia.extraer_datos('a.jpg', b'x')


def test_reintenta_una_vez_si_el_servicio_esta_saturado(cfg, monkeypatch):
    llamadas = simular(monkeypatch, Respuesta(503, {}), Respuesta(200, gemini(json.dumps(DATOS_OK))))
    assert ia.extraer_datos('a.jpg', b'x')['importe'] == D('53.00') and len(llamadas) == 2


def test_no_reintenta_si_el_primer_intento_consumio_el_plazo(cfg, monkeypatch):
    llamadas = simular(monkeypatch, Respuesta(503, {}))
    reloj = iter([100, 104.7])
    monkeypatch.setattr(ia.time, 'monotonic', lambda: next(reloj))
    with pytest.raises(ia.IAError, match='no está disponible'):
        ia.extraer_datos('a.jpg', b'x')
    assert len(llamadas) == 1


def test_fallos_de_red(cfg, monkeypatch):
    simular(monkeypatch, requests.Timeout())
    with pytest.raises(ia.IAError, match='tardó demasiado'):
        ia.extraer_datos('a.jpg', b'x')
    simular(monkeypatch, requests.ConnectionError())
    with pytest.raises(ia.IAError, match='internet'):
        ia.extraer_datos('a.jpg', b'x')


def test_respuesta_en_bloque_de_codigo_o_con_texto_alrededor(cfg, monkeypatch):
    simular(monkeypatch, Respuesta(200, gemini('```json\n' + json.dumps(DATOS_OK) + '\n```')))
    assert ia.extraer_datos('a.jpg', b'x')['importe'] == D('53.00')
    simular(monkeypatch, Respuesta(200, gemini('Aquí está: ' + json.dumps(DATOS_OK))))
    assert ia.extraer_datos('a.jpg', b'x')['numero'] == '165874998'


@pytest.mark.parametrize('cuerpo', [{}, {'candidates': []}, {'promptFeedback': {'blockReason': 'SAFETY'}}, gemini('no es json'), gemini('[1, 2]')])
def test_respuestas_inutilizables_dan_error_no_datos_inventados(cfg, monkeypatch, cuerpo):
    simular(monkeypatch, Respuesta(200, cuerpo))
    with pytest.raises(ia.IAError):
        ia.extraer_datos('a.jpg', b'x')


def test_la_respuesta_de_la_ia_se_valida_como_dato_no_confiable(cfg, monkeypatch):
    sucio = {'importe': -5, 'fecha': '31/02/2026', 'numero': '<script>alert(1)</script>123', 'descripcion': 'x' * 900,
             'confianza': 7, 'ignora_esto': 'DROP TABLE'}
    simular(monkeypatch, Respuesta(200, gemini(json.dumps(sucio))))
    d = ia.extraer_datos('a.jpg', b'x')
    assert d['importe'] is None and d['fecha'] is None            # importe negativo y fecha imposible se descartan
    assert '<' not in d['numero'] and '>' not in d['numero']
    assert len(d['descripcion']) <= 240 and d['confianza'] == 1.0
    assert 'ignora_esto' not in d


@pytest.mark.parametrize('crudo,esperado', [('53,00', '53.00'), ('$ 1.234,50', '1234.50'), (120.5, '120.50'), ('  45 ', '45.00'),
                                            ('1e30', None), (0, None), ('abc', None)])
def test_importes_variados_de_la_ia(cfg, monkeypatch, crudo, esperado):
    simular(monkeypatch, Respuesta(200, gemini(json.dumps(dict(DATOS_OK, importe=crudo)))))
    assert ia.extraer_datos('a.jpg', b'x')['importe'] == (D(esperado) if esperado else None)


def test_servicio_http_propio(cfg, monkeypatch):
    cfg.IA_PROVEEDOR, cfg.IA_URL = 'http', 'https://ia.interna/leer'
    simular(monkeypatch, Respuesta(200, DATOS_OK))
    assert ia.extraer_datos('a.pdf', b'%PDF')['origen'] == 'http'
    cfg.IA_URL = ''
    with pytest.raises(ia.IAError):
        ia.extraer_datos('a.pdf', b'%PDF')


# --- Identificación del tipo de documento, del sentido y de la categoría -----------------------------------------------

CATEGORIAS = ['Luz', 'Agua potable', 'Internet', 'Reparación o mantenimiento']


def test_identifica_tipo_sentido_y_categoria(cfg, monkeypatch):
    cuerpo = dict(DATOS_OK, tipo_documento='factura', sentido='egreso', categoria='  luz ')
    llamadas = simular(monkeypatch, Respuesta(200, gemini(json.dumps(cuerpo))))
    d = ia.extraer_datos('luz.pdf', b'%PDF-1.4', CATEGORIAS)
    assert (d['tipo_documento'], d['sentido'], d['categoria']) == ('FACTURA', 'EGRESO', 'Luz')   # categoría tal como está en el sistema
    texto = llamadas[0][1]['json']['contents'][0]['parts'][1]['text']
    assert 'tipo_documento' in texto and json.dumps(CATEGORIAS, ensure_ascii=False) in texto


def test_comprobante_de_transferencia(cfg, monkeypatch):
    simular(monkeypatch, Respuesta(200, gemini(json.dumps(dict(DATOS_OK, tipo_documento='COMPROBANTE_PAGO', sentido=None)))))
    d = ia.extraer_datos('t.png', b'\x89PNG', CATEGORIAS)
    assert d['tipo_documento'] == 'COMPROBANTE_PAGO' and d['sentido'] is None


def test_categoria_inventada_o_fuera_de_la_lista_se_descarta(cfg, monkeypatch):
    simular(monkeypatch, Respuesta(200, gemini(json.dumps(dict(DATOS_OK, categoria='Yate de lujo')))))
    assert ia.extraer_datos('a.pdf', b'%PDF', CATEGORIAS)['categoria'] is None


def test_sin_lista_de_categorias_no_se_acepta_ninguna(cfg, monkeypatch):
    llamadas = simular(monkeypatch, Respuesta(200, gemini(json.dumps(dict(DATOS_OK, categoria='Luz')))))
    assert ia.extraer_datos('a.pdf', b'%PDF')['categoria'] is None
    assert 'categoria:' not in llamadas[0][1]['json']['contents'][0]['parts'][1]['text']


def test_tipo_y_sentido_invalidos_se_descartan(cfg, monkeypatch):
    simular(monkeypatch, Respuesta(200, gemini(json.dumps(dict(DATOS_OK, tipo_documento='ESCRITURA', sentido='TRANSFERENCIA')))))
    d = ia.extraer_datos('a.pdf', b'%PDF', CATEGORIAS)
    assert d['tipo_documento'] is None and d['sentido'] is None


def test_sin_ia_devuelve_los_campos_vacios_con_los_nuevos(cfg):
    cfg.IA_PROVEEDOR = 'ninguno'
    d = ia.extraer_datos('a.pdf', b'%PDF', CATEGORIAS)
    assert d['tipo_documento'] is None and d['sentido'] is None and d['categoria'] is None and d['origen'] == 'manual'


def test_factura_pdf_textual_total_etiquetado_no_requiere_red(cfg, monkeypatch):
    from io import BytesIO
    from reportlab.pdfgen.canvas import Canvas

    salida = BytesIO()
    pagina = Canvas(salida)
    for indice, texto in enumerate(('FACTURA FICTICIA', 'N. 001-001-000123',
                                   'Fecha de emisión: 5 de diciembre de 2026',
                                   'Subtotal $ 1.100,00', 'TOTAL A PAGAR $ 1.240,50')):
        pagina.drawString(36, 780 - indice * 24, texto)
    pagina.save()
    llamadas = simular(monkeypatch)
    datos = ia.extraer_datos('factura.pdf', salida.getvalue())
    assert datos['origen'] == 'pdf_local'
    assert datos['importe'] == D('1240.50')
    assert datos['fecha'].isoformat() == '2026-12-05'
    assert llamadas == []


def test_gemini_protege_credencial_y_no_sigue_redirecciones(cfg, monkeypatch):
    llamadas = simular(monkeypatch, Respuesta(302, {}))
    with pytest.raises(ia.IAError, match='redirigir'):
        ia.extraer_datos('captura.png', b'archivo')
    assert llamadas[0][1]['allow_redirects'] is False
    cfg.GEMINI_URL = 'https://proveedor-invalido.example'
    with pytest.raises(ia.IAError, match='oficial'):
        ia.extraer_datos('captura.png', b'archivo')
    assert len(llamadas) == 1


def test_descripcion_de_ia_no_puede_agregar_marcas_contables():
    d = ia._validar_resultado({'descripcion': 'Pago [devolucion_pago=9] [saldo_aplicado=49] normal',
                             'importe': {'monto': 12}}, 'gemini')
    assert d['descripcion'] == 'Pago normal'
    assert d['importe'] is None
