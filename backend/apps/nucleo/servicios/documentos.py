"""Almacenamiento de documentos en el volumen persistente (fuera de la base de datos)."""
import os
import uuid
from pathlib import Path

from django.conf import settings

from ..models import Documento
from . import archivos
from .archivos import etiqueta_tipo  # noqa: F401  (tipo del documento según su carpeta)


def _raiz():
    return Path(settings.MEDIA_ROOT).resolve()


def cabecera_y_tamano(archivo):
    cabecera = archivo.read(16)
    archivo.seek(0)
    return cabecera, archivo.size


def validar_subida(archivo, extensiones, limite):
    cabecera, tamano = cabecera_y_tamano(archivo)
    return archivos.validar_archivo(archivo.name, cabecera, tamano, extensiones, limite)


def guardar_documento(propiedad, archivo, carpeta):
    """Escribe el archivo y crea la fila en documentos. Debe llamarse DENTRO de una transacción."""
    destino_rel = Path(carpeta) / str(propiedad.pk) / f'{uuid.uuid4().hex}_{archivos.nombre_seguro(archivo.name)}'
    destino = _raiz() / destino_rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, 'wb') as salida:
        for trozo in archivo.chunks():
            salida.write(trozo)
    try:
        return Documento.objects.create(propiedad=propiedad, ruta=destino_rel.as_posix(), tamano=archivo.size)
    except Exception:
        destino.unlink(missing_ok=True)   # no dejar archivos huérfanos si falla la base de datos
        raise


def ruta_absoluta(documento):
    """Ruta en disco, garantizando que no salga de la carpeta de documentos."""
    ruta = (_raiz() / documento.ruta).resolve()
    if _raiz() not in ruta.parents:
        raise PermissionError('Ruta de documento no válida')
    return ruta


def nombre_descarga(documento):
    base = os.path.basename(documento.ruta)
    return base.split('_', 1)[1] if '_' in base else base


# --- Archivos temporales: un documento se procesa con IA y NO se registra hasta que el usuario lo confirma ---
import re as _re
import shutil as _shutil
import time as _time

_RE_TOKEN = _re.compile(r'^[0-9a-f]{32}$')


def _carpeta_temporal():
    return _raiz() / 'temporal'


def guardar_temporal(archivo):
    """Guarda el archivo subido sin crear ninguna fila en la base de datos. Devuelve (token, ruta)."""
    token = uuid.uuid4().hex
    carpeta = _carpeta_temporal()
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f'{token}__{archivos.nombre_seguro(archivo.name)}'
    with open(ruta, 'wb') as salida:
        for trozo in archivo.chunks():
            salida.write(trozo)
    return token, ruta


def ruta_temporal(token):
    if not _RE_TOKEN.match(token or ''):
        return None
    for ruta in _carpeta_temporal().glob(f'{token}__*'):
        return ruta
    return None


def descartar_temporal(token):
    ruta = ruta_temporal(token)
    if ruta:
        ruta.unlink(missing_ok=True)


def promover_temporal(token, propiedad, carpeta):
    """Convierte el temporal en un documento definitivo (fila en documentos + archivo en su carpeta)."""
    origen = ruta_temporal(token)
    if origen is None:
        raise FileNotFoundError('El archivo temporal ya no existe; vuelva a cargarlo.')
    nombre = origen.name.split('__', 1)[1]
    destino_rel = Path(carpeta) / str(propiedad.pk) / f'{uuid.uuid4().hex}_{nombre}'
    destino = _raiz() / destino_rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    _shutil.move(str(origen), str(destino))
    try:
        return Documento.objects.create(propiedad=propiedad, ruta=destino_rel.as_posix(), tamano=destino.stat().st_size)
    except Exception:
        _shutil.move(str(destino), str(origen))
        raise


def limpiar_temporales(horas=24):
    """Borra temporales con más de `horas` horas (comando limpiar_temporales)."""
    limite = _time.time() - horas * 3600
    borrados = 0
    carpeta = _carpeta_temporal()
    if carpeta.is_dir():
        for ruta in carpeta.iterdir():
            if ruta.is_file() and ruta.stat().st_mtime < limite:
                ruta.unlink(missing_ok=True)
                borrados += 1
    return borrados


# --- Gestores de contexto: no dejan archivos huérfanos si la operación de negocio falla -----------------------
from contextlib import contextmanager as _contextmanager


@_contextmanager
def documento_guardado(propiedad, archivo, carpeta):
    """Guarda `archivo` (si existe) y entrega el Documento; si el bloque falla, borra el archivo escrito."""
    if not archivo:
        yield None
        return
    doc = guardar_documento(propiedad, archivo, carpeta)
    try:
        yield doc
    except BaseException:
        ruta_absoluta(doc).unlink(missing_ok=True)
        raise


@_contextmanager
def promocion_temporal(token, propiedad, carpeta):
    """Convierte el temporal en documento definitivo; si el bloque falla, devuelve el archivo a temporales
    para que el usuario pueda corregir los datos sin volver a subirlo."""
    origen = ruta_temporal(token)
    doc = promover_temporal(token, propiedad, carpeta)
    try:
        yield doc
    except BaseException:
        if origen is not None:
            _shutil.move(str(ruta_absoluta(doc)), str(origen))
        raise
