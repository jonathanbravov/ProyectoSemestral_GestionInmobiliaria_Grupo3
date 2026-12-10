"""Comprobación de que un correo es verdadero (sin dependencias de Django, se prueba con pytest).

Qué se comprueba, en este orden:
1. Que tenga forma de correo (nombre@dominio.ext, sin espacios, puntos dobles ni guiones al borde).
2. Que no sea de un servicio de correo temporal (mailinator, yopmail…).
3. Que el dominio no sea un error de tecleo frecuente (gmial.com → gmail.com).
4. Que el dominio exista y pueda recibir correo: registro MX en el DNS o, si no tiene, una dirección (A/AAAA).

Con esto se descartan direcciones inventadas o mal escritas. Lo que NO puede saber ningún sistema sin enviar un mensaje es si el
buzón concreto existe (usuario@gmail.com con un usuario cualquiera); para eso haría falta un enlace de confirmación por correo.
Si el DNS no responde (sin internet, tiempo agotado) no se bloquea a la persona: solo se rechaza cuando el DNS dice que no existe.
"""
import re
import socket
import time

DESECHABLES = {
    'mailinator.com', 'guerrillamail.com', 'guerrillamail.net', 'sharklasers.com', '10minutemail.com', '10minutemail.net',
    'tempmail.com', 'temp-mail.org', 'tempmail.net', 'yopmail.com', 'yopmail.net', 'trashmail.com', 'getnada.com', 'dispostable.com',
    'maildrop.cc', 'throwawaymail.com', 'fakeinbox.com', 'mintemail.com', 'mohmal.com', 'emailondeck.com', 'spamgourmet.com',
    'tempail.com', 'burnermail.io', 'moakt.com', 'mytemp.email', 'tmpmail.org', 'discard.email', 'trash-mail.com',
}

ERRORES_DE_TECLEO = {
    'gmial.com': 'gmail.com', 'gmal.com': 'gmail.com', 'gamil.com': 'gmail.com', 'gnail.com': 'gmail.com', 'gmai.com': 'gmail.com',
    'gmaill.com': 'gmail.com', 'gmail.con': 'gmail.com', 'gmail.cm': 'gmail.com', 'gmail.comm': 'gmail.com', 'gmail.om': 'gmail.com',
    'hotmial.com': 'hotmail.com', 'hotmal.com': 'hotmail.com', 'hotmai.com': 'hotmail.com', 'hotmail.con': 'hotmail.com',
    'hotmail.cm': 'hotmail.com', 'outlok.com': 'outlook.com', 'outlook.con': 'outlook.com', 'outloo.com': 'outlook.com',
    'yahooo.com': 'yahoo.com', 'yaho.com': 'yahoo.com', 'yahoo.con': 'yahoo.com', 'yahoo.cm': 'yahoo.com',
    'icloud.con': 'icloud.com', 'iclod.com': 'icloud.com',
}

MENSAJE_FORMATO = 'Escribe un correo válido, por ejemplo nombre@gmail.com.'

_LOCAL = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+")
_ETIQUETA = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_TLD = re.compile(r'(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})')

_memoria = {}          # dominio -> (resultado, momento): evita repetir la consulta mientras se escribe
_VIGENCIA = 600


def _dominio_ascii(dominio):
    try:
        return dominio.encode('idna').decode('ascii').lower()
    except UnicodeError:
        return None


def separar(correo):
    """(local, dominio) si el texto tiene forma de correo; None si no."""
    correo = (correo or '').strip()
    if correo.count('@') != 1 or len(correo) > 254:
        return None
    local, dominio = correo.split('@')
    if not local or len(local) > 64 or not _LOCAL.fullmatch(local) or local[0] == '.' or local[-1] == '.' or '..' in local:
        return None
    dominio = _dominio_ascii(dominio)
    if not dominio:
        return None
    etiquetas = dominio.split('.')
    if len(etiquetas) < 2 or not all(_ETIQUETA.fullmatch(e) for e in etiquetas) or not _TLD.fullmatch(etiquetas[-1]):
        return None
    return local, dominio


def _buscar(dominio):
    """Consulta directa al DNS: 'existe', 'no_existe' o 'desconocido'."""
    try:
        import dns.exception
        import dns.resolver
    except ImportError:
        try:
            socket.getaddrinfo(dominio, None)
            return 'existe'
        except socket.gaierror as error:
            return 'no_existe' if error.errno in (socket.EAI_NONAME, getattr(socket, 'EAI_NODATA', socket.EAI_NONAME)) else 'desconocido'
        except OSError:
            return 'desconocido'
    resolvedor = dns.resolver.Resolver()
    resolvedor.timeout, resolvedor.lifetime = 2, 4
    try:
        for registro in resolvedor.resolve(dominio, 'MX'):
            if str(registro.exchange).rstrip('.'):
                return 'existe'
        return 'no_existe'                      # MX nulo («.»): el dominio declara que no recibe correo
    except dns.resolver.NXDOMAIN:
        return 'no_existe'
    except dns.resolver.NoAnswer:
        pass                                    # sin MX: un servidor con dirección también puede recibir (RFC 5321)
    except dns.exception.DNSException:
        return 'desconocido'
    for tipo in ('A', 'AAAA'):
        try:
            resolvedor.resolve(dominio, tipo)
            return 'existe'
        except dns.resolver.NXDOMAIN:
            return 'no_existe'
        except dns.resolver.NoAnswer:
            continue
        except dns.exception.DNSException:
            return 'desconocido'
    return 'no_existe'


_red = {'ok': None, 'hasta': 0}
SITIOS_DE_REFERENCIA = ('google.com', 'cloudflare.com')


def _dns_responde(ahora=time.monotonic):
    """¿El servidor puede resolver nombres de internet? Se comprueba con sitios que siempre existen, para no tomar una red caída
    por «el dominio no existe»."""
    if _red['ok'] is None or ahora() > _red['hasta']:
        _red['ok'] = any(_buscar(sitio) == 'existe' for sitio in SITIOS_DE_REFERENCIA)
        _red['hasta'] = ahora() + 60
    return _red['ok']


def consultar_dns(dominio):
    """'existe', 'no_existe' o 'desconocido' (el DNS no respondió: no se castiga a la persona)."""
    resultado = _buscar(dominio)
    if resultado == 'no_existe' and not _dns_responde():
        return 'desconocido'
    return resultado


def revisar(correo, *, dns=True, consultar=None, ahora=time.monotonic):
    """Texto del problema del correo (en palabras de quien lo escribe) o None si parece verdadero."""
    partes = separar(correo)
    if not partes:
        return MENSAJE_FORMATO
    dominio = partes[1]
    if dominio in DESECHABLES:
        return 'Usa tu correo personal: los correos temporales no están permitidos.'
    if dominio in ERRORES_DE_TECLEO:
        return f'El dominio «{dominio}» parece mal escrito. ¿Quisiste decir {ERRORES_DE_TECLEO[dominio]}?'
    if not dns:
        return None
    guardado = _memoria.get(dominio)
    if guardado and ahora() - guardado[1] < _VIGENCIA:
        resultado = guardado[0]
    else:
        resultado = (consultar or consultar_dns)(dominio)
        if resultado != 'desconocido':
            _memoria[dominio] = (resultado, ahora())
    if resultado == 'no_existe':
        return f'El dominio «{dominio}» no existe o no recibe correos. Revisa que esté bien escrito.'
    return None
