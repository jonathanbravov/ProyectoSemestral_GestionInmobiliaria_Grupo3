"""Validación de archivos subidos (sin dependencias de Django).

RF-10 / RNF-06: los contratos deben ser PDF de hasta 10 MB.
PD-05 (pendiente): los formatos y límites de informes, facturas y comprobantes no están definidos en el SRS;
aquí se usa una propuesta (PDF, PNG, JPG/JPEG o WEBP para facturas y comprobantes; PDF, XLSX o CSV para informes; 10 MB).
"""
import os
import re

MB = 1024 * 1024
LIMITE_CONTRATO = 10 * MB
LIMITE_DOCUMENTO = 10 * MB  # propuesta, PD-05

FIRMAS = {
    'pdf': (b'%PDF-',),
    'png': (b'\x89PNG\r\n\x1a\n',),
    'jpg': (b'\xff\xd8\xff',),
    'jpeg': (b'\xff\xd8\xff',),
    'webp': (b'RIFF',),
    'xlsx': (b'PK\x03\x04',),
}
EXT_CONTRATO = ('pdf',)
EXT_COMPROBANTE = ('pdf', 'png', 'jpg', 'jpeg', 'webp')   # facturas y comprobantes, fotos o capturas (propuesta PD-05)
EXT_INFORME = ('pdf', 'xlsx', 'csv')               # informes mensuales (SRS §5.3)


def extension(nombre):
    return os.path.splitext(nombre or '')[1].lower().lstrip('.')


def nombre_seguro(nombre):
    """Deja solo letras, números, punto, guion y guion bajo."""
    base = os.path.basename(nombre or 'archivo')
    base = re.sub(r'[^A-Za-z0-9._-]+', '_', base).strip('._') or 'archivo'
    return base[:120]


def validar_archivo(nombre, cabecera, tamano, extensiones, limite):
    """Devuelve una lista de mensajes de error en español (vacía si el archivo es válido).

    `cabecera`: primeros bytes del archivo (al menos 16).
    """
    errores = []
    ext = extension(nombre)
    etiqueta = ', '.join(e.upper() for e in extensiones)
    if ext not in extensiones:
        errores.append(f'El archivo debe estar en formato {etiqueta}. Seleccione otro archivo.')
        return errores
    if tamano is None or tamano <= 0:
        errores.append('El archivo está vacío. Seleccione un archivo con contenido.')
        return errores
    if tamano > limite:
        errores.append(f'El archivo supera el tamaño máximo permitido de {limite // MB} MB. '
                       f'Reduzca el archivo o cargue uno más liviano.')
    if ext == 'csv':
        if b'\x00' in cabecera:
            errores.append('El archivo CSV no tiene un formato de texto válido.')
    else:
        firmas = FIRMAS.get(ext, ())
        if firmas and not any(cabecera.startswith(f) for f in firmas):
            errores.append(f'El contenido del archivo no corresponde a un {ext.upper()} válido.')
    return errores


def validar_contrato_pdf(nombre, cabecera, tamano):
    return validar_archivo(nombre, cabecera, tamano, EXT_CONTRATO, LIMITE_CONTRATO)


ETIQUETAS_CARPETA = {
    'movimientos/facturas': 'Factura', 'movimientos/comprobantes': 'Comprobante', 'movimientos/recibos': 'Recibo',
    'movimientos/otros': 'Otro documento', 'comprobantes': 'Comprobante', 'contratos': 'Contrato', 'informes': 'Informe mensual',
    'facturas': 'Factura del administrador',
}


def etiqueta_tipo(ruta):
    """Tipo del documento según la carpeta donde se guardó (la tabla documentos no tiene una columna de tipo)."""
    ruta = (ruta or '').replace('\\', '/')
    for carpeta, etiqueta in sorted(ETIQUETAS_CARPETA.items(), key=lambda x: -len(x[0])):
        if ruta.startswith(carpeta + '/'):
            return etiqueta
    return 'Documento'


def firma_numero(numero):
    """Forma comparable de un número de factura, recibo o transacción: sin guiones, puntos, barras ni espacios, en mayúsculas
    y sin ceros a la izquierda. «001-001-000000123» y «001001000000123» son el mismo número; «FAC-0012» y «FAC 12», también."""
    limpio = re.sub(r'[^0-9A-Za-z]', '', numero or '').upper()
    return re.sub(r'(?<=[A-Z])0+(?=[0-9])', '', limpio).lstrip('0')
