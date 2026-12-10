import pytest

from apps.nucleo import correo_real as cr


def fake(resultado):
    llamadas = []

    def consultar(dominio):
        llamadas.append(dominio)
        return resultado
    consultar.llamadas = llamadas
    return consultar


@pytest.fixture(autouse=True)
def limpiar():
    cr._memoria.clear()


@pytest.mark.parametrize('correo', ['ana@gmail.com', 'ana.perez+swgi@correo.ec', "o'neil@empresa.com.ec", 'a@b.co', 'x_y-z@sub.dominio.org',
                                    'ana@bücher.de'])
def test_formatos_validos(correo):
    assert cr.revisar(correo, dns=False) is None


@pytest.mark.parametrize('correo', ['', 'ana', 'ana@', '@gmail.com', 'ana@gmail', 'ana@gmail.', 'ana@.com', 'ana@@gmail.com', 'a b@gmail.com',
                                    'ana..p@gmail.com', '.ana@gmail.com', 'ana.@gmail.com', 'ana@-gmail.com', 'ana@gmail-.com', 'ana@gmail.c',
                                    'ana@gmail.123', 'ana@gm ail.com', 'ana@gmail..com', 'a' * 65 + '@gmail.com', 'ana@' + 'a' * 64 + '.com'])
def test_formatos_invalidos(correo):
    assert cr.revisar(correo, dns=False) == cr.MENSAJE_FORMATO


def test_desechables_y_errores_de_tecleo():
    assert 'temporales' in cr.revisar('x@mailinator.com', dns=False)
    assert 'gmail.com' in cr.revisar('ana@gmial.com', dns=False)
    assert 'hotmail.com' in cr.revisar('ana@hotmail.con', dns=False)


def test_dominio_que_no_existe_se_rechaza():
    assert 'no existe' in cr.revisar('ana@dominioinventado123.com', consultar=fake('no_existe'))


def test_dominio_que_existe_se_acepta():
    assert cr.revisar('ana@gmail.com', consultar=fake('existe')) is None


def test_si_el_dns_no_responde_no_se_bloquea():
    assert cr.revisar('ana@empresa.ec', consultar=fake('desconocido')) is None


def test_se_consulta_una_sola_vez_por_dominio_y_el_desconocido_no_se_guarda():
    f = fake('existe')
    cr.revisar('a@gmail.com', consultar=f)
    cr.revisar('b@gmail.com', consultar=f)
    assert f.llamadas == ['gmail.com']
    g = fake('desconocido')
    cr.revisar('a@otro.ec', consultar=g)
    cr.revisar('b@otro.ec', consultar=g)
    assert g.llamadas == ['otro.ec', 'otro.ec']


def test_la_memoria_caduca():
    f = fake('existe')
    cr.revisar('a@gmail.com', consultar=f, ahora=lambda: 0)
    cr.revisar('a@gmail.com', consultar=f, ahora=lambda: cr._VIGENCIA + 1)
    assert len(f.llamadas) == 2


def test_sin_verificar_dns_no_se_consulta():
    f = fake('no_existe')
    assert cr.revisar('ana@lo-que-sea.com', dns=False, consultar=f) is None
    assert f.llamadas == []


def test_sin_internet_no_se_toma_por_dominio_inexistente(monkeypatch):
    monkeypatch.setattr(cr, '_buscar', lambda dominio: 'no_existe')
    cr._red.update(ok=None, hasta=0)
    assert cr.consultar_dns('gmail.com') == 'desconocido'


def test_con_internet_un_dominio_inexistente_se_confirma(monkeypatch):
    monkeypatch.setattr(cr, '_buscar', lambda dominio: 'existe' if dominio in cr.SITIOS_DE_REFERENCIA else 'no_existe')
    cr._red.update(ok=None, hasta=0)
    assert cr.consultar_dns('dominioinventado123.com') == 'no_existe'
