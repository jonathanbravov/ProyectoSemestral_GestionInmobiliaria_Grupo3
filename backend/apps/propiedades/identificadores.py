"""Formato del número de predio y de la clave catastral (sin dependencias de Django, se prueba con pytest).

Los municipios del Ecuador no usan un único formato, así que se validan los límites que sí son comunes y oficiales:

* Código territorial del catastro (Registro Oficial n.º 90, 13/01/2014, art. 6): 12 dígitos locales (zona 2, sector 2, manzana 2,
  predio 3, propiedad horizontal 3) precedidos del código INEC de 6 dígitos (provincia, cantón y parroquia): hasta 18 dígitos.
* Sistema de edificaciones del INEC (ESED): la clave catastral admite hasta 25 caracteres y el número de predio hasta 20.

Por eso la clave catastral lleva de 6 a 25 dígitos (grupos separados con guion, punto o espacio, como «96-0013-001-57») y el número de
predio solo dígitos, hasta 20. Para cambiar un límite basta con editar FORMATOS.
"""
import json
import re

FORMATOS = {
    'predio': {
        'nombre': 'número de predio', 'min': 1, 'max': 20, 'separadores': False, 'ejemplo': '1234567',
        'patron': r'[0-9]{1,20}',
        'ayuda': 'Solo números (sin letras, espacios ni guiones), hasta 20 dígitos. Ejemplo: 1234567.',
    },
    'clave_catastral': {
        'nombre': 'clave catastral', 'min': 6, 'max': 25, 'separadores': True, 'ejemplo': '17-01-50-01-002-003',
        'patron': r'(?=(?:[^0-9]*[0-9]){6,25}$)[0-9]+(?:[ .\-][0-9]+)*',
        'ayuda': 'Solo números, de 6 a 25 dígitos; puedes separar grupos con guion, punto o espacio. Ejemplo: 17-01-50-01-002-003.',
    },
}
LARGO_MAXIMO = 50       # caracteres del campo: 25 dígitos con sus separadores (el valor se guarda con un prefijo en un VARCHAR(60))

_SEPARADOR = re.compile(r'[ .\-]')


def solo_digitos(valor):
    return re.sub(r'\D', '', valor or '')


def validar(tipo, valor):
    """Texto del error si el valor no tiene el formato del tipo (número de predio o clave catastral); None si es válido."""
    formato = FORMATOS.get(tipo)
    valor = (valor or '').strip()
    if not formato or not valor:
        return None
    nombre = formato['nombre']
    sin_separadores = _SEPARADOR.sub('', valor) if formato['separadores'] else valor
    if not sin_separadores.isascii() or not sin_separadores.isdigit():
        if formato['separadores']:
            return f'La {nombre} lleva solo números; puedes separar grupos con guion, punto o espacio.'
        return f'El {nombre} lleva solo números (sin letras, espacios ni guiones).'
    if formato['separadores'] and (re.search(r'[ .\-]{2,}', valor) or valor[0] in ' .-' or valor[-1] in ' .-'):
        return f'La {nombre} no puede empezar ni terminar con un separador ni llevar dos seguidos.'
    digitos = len(sin_separadores)
    articulo = 'La' if formato['separadores'] else 'El'
    if digitos > formato['max']:
        return f'{articulo} {nombre} tiene como máximo {formato["max"]} dígitos (escribiste {digitos}).'
    if digitos < formato['min']:
        return f'{articulo} {nombre} tiene al menos {formato["min"]} dígito{"s" if formato["min"] != 1 else ""} (escribiste {digitos}).'
    if not sin_separadores.strip('0'):
        return f'{articulo} {nombre} no puede ser solo ceros.'
    return None


def formatos_para_la_pantalla():
    """Lo que necesita el navegador para validar mientras se escribe (la misma tabla que usa el servidor)."""
    return json.dumps({k: {'pattern': f['patron'], 'maxlength': LARGO_MAXIMO, 'title': f['ayuda'], 'ejemplo': f['ejemplo']}
                       for k, f in FORMATOS.items()}, ensure_ascii=False)
