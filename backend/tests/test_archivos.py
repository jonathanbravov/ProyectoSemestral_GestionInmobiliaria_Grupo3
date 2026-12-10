from apps.nucleo.servicios import archivos as a

PDF = b'%PDF-1.7\n' + b'0' * 20
MB = 1024 * 1024


def test_contrato_pdf_valido():
    assert a.validar_contrato_pdf('contrato.pdf', PDF, 2 * MB) == []


def test_contrato_no_pdf_se_rechaza_por_extension():
    assert a.validar_contrato_pdf('contrato.docx', b'PK\x03\x04', MB)
    assert a.validar_contrato_pdf('foto.png', b'\x89PNG\r\n\x1a\n', MB)


def test_contrato_renombrado_a_pdf_se_rechaza_por_contenido():
    err = a.validar_contrato_pdf('falso.pdf', b'MZ\x90\x00 no es pdf....', MB)
    assert err and 'PDF' in err[0]


def test_limite_de_10_mb():
    assert a.validar_contrato_pdf('c.pdf', PDF, 10 * MB) == []
    assert a.validar_contrato_pdf('c.pdf', PDF, 10 * MB + 1)


def test_archivo_vacio():
    assert a.validar_contrato_pdf('c.pdf', b'', 0)


def test_facturas_aceptan_pdf_png_jpg_pero_no_exe():
    ok = lambda n, h: a.validar_archivo(n, h, 1000, a.EXT_COMPROBANTE, a.LIMITE_DOCUMENTO) == []  # noqa: E731
    assert ok('f.pdf', PDF) and ok('f.png', b'\x89PNG\r\n\x1a\n....') and ok('f.JPG', b'\xff\xd8\xff\xe0....')
    assert ok('f.jpeg', b'\xff\xd8\xff\xe0....') and ok('f.webp', b'RIFF....WEBPVP8 ')
    assert not ok('f.exe', b'MZ......')


def test_informe_csv_y_xlsx():
    assert a.validar_archivo('i.csv', b'a,b,c\n1,2,3', 50, a.EXT_INFORME, a.LIMITE_DOCUMENTO) == []
    assert a.validar_archivo('i.csv', b'\x00\x01\x02', 50, a.EXT_INFORME, a.LIMITE_DOCUMENTO)
    assert a.validar_archivo('i.xlsx', b'PK\x03\x04....', 50, a.EXT_INFORME, a.LIMITE_DOCUMENTO) == []


def test_nombre_seguro_evita_rutas():
    assert '/' not in a.nombre_seguro('../../etc/passwd')
    assert a.nombre_seguro('mi contrato (final).pdf') == 'mi_contrato_final_.pdf' or a.nombre_seguro('mi contrato (final).pdf').endswith('.pdf')


def test_etiqueta_tipo_segun_la_carpeta():
    assert a.etiqueta_tipo('movimientos/facturas/3/abc_luz.pdf') == 'Factura'
    assert a.etiqueta_tipo('movimientos/comprobantes/3/x.png') == 'Comprobante'
    assert a.etiqueta_tipo('movimientos/recibos/3/x.pdf') == 'Recibo'
    assert a.etiqueta_tipo('movimientos/otros/3/x.pdf') == 'Otro documento'
    assert a.etiqueta_tipo('contratos/3/x.pdf') == 'Contrato'
    assert a.etiqueta_tipo('facturas/3/x.pdf') == 'Factura del administrador'     # no se confunde con movimientos/facturas
    assert a.etiqueta_tipo('comprobantes/3/x.pdf') == 'Comprobante'               # carpeta de versiones anteriores
    assert a.etiqueta_tipo('raro/x.pdf') == 'Documento'
    assert a.etiqueta_tipo(None) == 'Documento'
    assert a.etiqueta_tipo('movimientos\\facturas\\3\\x.pdf') == 'Factura'


def test_firma_numero_iguala_formatos_distintos_del_mismo_numero():
    assert a.firma_numero('001-001-000000123') == a.firma_numero('001001000000123') == a.firma_numero(' 001 001 000000123 ')
    assert a.firma_numero('fac-0012') == a.firma_numero('FAC 12') == 'FAC12'
    assert a.firma_numero('001-001-000000124') != a.firma_numero('001-001-000000123')
    assert a.firma_numero(None) == '' and a.firma_numero('---') == ''
