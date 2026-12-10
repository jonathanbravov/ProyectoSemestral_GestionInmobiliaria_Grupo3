"""Envío de correos de SWGI (Gmail por SMTP) y avisos automáticos.

Un solo punto de salida: `enviar()` nunca lanza una excepción por un fallo del servidor de correo; devuelve True o
False y deja el motivo en `ultimo_error` para que el administrador lo vea en la página «Correo».
Los avisos (contrato por vencer, contador autorizado, cuenta activada o desactivada) usan una plantilla común con el
estilo de la aplicación y siempre llevan también la versión en texto plano.
"""
import logging
import socket
import ssl
from html import escape
from smtplib import (SMTPAuthenticationError, SMTPConnectError, SMTPDataError, SMTPException, SMTPRecipientsRefused,
                     SMTPSenderRefused, SMTPServerDisconnected)

from django.conf import settings
from django.core.mail import EmailMultiAlternatives

log = logging.getLogger('swgi.correo')
_estado = {'error': ''}


def activo():
    return bool(settings.SWGI_CORREO_ACTIVO)


def ultimo_error():
    return _estado['error']


def falta_configurar():
    """Aviso, en palabras del administrador, cuando el correo aún no está configurado (cadena vacía si está completo)."""
    if settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD:
        return ''
    return 'El envío de correos todavía no está activado. Sigue los pasos de «Cómo activar el correo» que aparecen más abajo.'


def explicar_error(exc):
    """Qué hacer ante un fallo al enviar, en palabras del usuario (sin datos técnicos ni secretos)."""
    if isinstance(exc, SMTPAuthenticationError):
        return ('Gmail no aceptó la cuenta. Crea una «contraseña de aplicación» nueva en esa cuenta de Gmail '
                '(requiere la verificación en dos pasos) y cámbiala en la configuración del servidor.')
    if isinstance(exc, SMTPSenderRefused):
        return 'Gmail no aceptó la cuenta que envía los correos. Revisa que sea una cuenta de Gmail activa.'
    if isinstance(exc, SMTPRecipientsRefused):
        return 'La dirección de destino no es válida. Revisa el correo de soporte o el correo del administrador.'
    if isinstance(exc, SMTPDataError):
        return 'Gmail rechazó el mensaje, quizá por el límite diario de envíos. Inténtalo de nuevo más tarde.'
    if isinstance(exc, ssl.SSLError):
        return 'No se pudo asegurar la conexión con Gmail. Desactiva el antivirus o proxy que revisa la conexión e inténtalo de nuevo.'
    if isinstance(exc, (socket.gaierror, socket.timeout, TimeoutError, ConnectionError, SMTPConnectError, SMTPServerDisconnected)):
        return 'No hay conexión con Gmail. Comprueba que el servidor tenga internet y que ningún cortafuegos bloquee el correo; luego inténtalo de nuevo.'
    return 'No se pudo enviar el correo. Revisa la conexión a internet y la cuenta de Gmail configurada.'


def enlace(ruta='/'):
    """Dirección absoluta para los correos; vacía si SWGI_URL_BASE no está configurada."""
    base = getattr(settings, 'SWGI_URL_BASE', '')
    return f'{base}{ruta}' if base else ''


def _html(titulo, lineas, detalle=None, boton=None, color='#087f75'):
    filas = ''.join(
        f'<tr><td style="padding:6px 0;color:#5d7480;font-size:13px;width:150px">{escape(k)}</td>'
        f'<td style="padding:6px 0;color:#15313d;font-size:14px;font-weight:600">{escape(str(v))}</td></tr>'
        for k, v in (detalle or []))
    parrafos = ''.join(f'<p style="margin:0 0 12px;font-size:15px;line-height:1.5;color:#15313d">{escape(t)}</p>' for t in lineas)
    cta = (f'<p style="margin:22px 0 0"><a href="{escape(boton[1])}" style="background:{color};color:#fff;text-decoration:none;'
           f'padding:11px 20px;border-radius:8px;font-weight:600;font-size:14px;display:inline-block">{escape(boton[0])}</a></p>'
           if boton and boton[1] else '')
    tabla = f'<table style="border-top:1px solid #dde6e8;margin:14px 0 0;width:100%">{filas}</table>' if filas else ''
    return (
        '<div style="background:#f4f7f8;padding:24px;font-family:Inter,Segoe UI,Arial,sans-serif">'
        '<div style="max-width:560px;margin:auto;background:#fff;border:1px solid #dde6e8;border-radius:12px;overflow:hidden">'
        f'<div style="background:#102d3b;color:#fff;padding:16px 24px;font-size:20px;font-weight:600">SWGI'
        f'<span style="font-size:11px;letter-spacing:.08em;margin-left:10px;color:#a9bec8;text-transform:uppercase">Gestión inmobiliaria</span></div>'
        f'<div style="padding:24px"><h2 style="margin:0 0 14px;font-size:19px;color:{color}">{escape(titulo)}</h2>{parrafos}{tabla}{cta}</div>'
        '<div style="padding:12px 24px;background:#fbfdfd;border-top:1px solid #dde6e8;font-size:12px;color:#5d7480">'
        'Mensaje automático de SWGI. Si no esperabas este correo, puedes ignorarlo.</div></div></div>')


def _texto(titulo, lineas, detalle=None, boton=None):
    partes = [titulo, '=' * len(titulo), '', *lineas]
    if detalle:
        partes += [''] + [f'{k}: {v}' for k, v in detalle]
    if boton and boton[1]:
        partes += ['', f'{boton[0]}: {boton[1]}']
    return '\n'.join(partes) + '\n\n— SWGI, gestión inmobiliaria'


def enviar(asunto, titulo, lineas, destinatarios, detalle=None, boton=None, color='#087f75', responder_a=None):
    """Envía un correo con versión HTML y de texto. Devuelve True si el servidor lo aceptó."""
    destinatarios = sorted({d.strip() for d in destinatarios if d and '@' in d})
    if not destinatarios:
        _estado['error'] = 'No hay un correo de destino.'
        return False
    if not activo():
        _estado['error'] = falta_configurar()
        log.warning('Correo no enviado: %s', _estado['error'])
        return False
    try:
        mensaje = EmailMultiAlternatives(f'SWGI | {asunto}', _texto(titulo, lineas, detalle, boton), to=destinatarios,
                                         reply_to=[responder_a] if responder_a else None)
        mensaje.attach_alternative(_html(titulo, lineas, detalle, boton, color), 'text/html')
        enviados = mensaje.send()
    except (SMTPException, OSError) as exc:
        _estado['error'] = explicar_error(exc)
        # En el registro queda el tipo de fallo y la respuesta del servidor (nunca la contraseña): docker compose logs backend
        log.warning('Fallo SMTP con %s:%s: %s: %s', settings.EMAIL_HOST, settings.EMAIL_PORT, type(exc).__name__, exc)
        return False
    if not enviados:
        _estado['error'] = 'El servidor de correo no confirmó el envío.'
        return False
    _estado['error'] = ''
    return True


# --- Avisos concretos ---------------------------------------------------------------------------------

def aviso_contador_autorizado(propietario, contador):
    return enviar(
        'Un propietario te dio acceso contable',
        'Tienes acceso contable a un propietario',
        [f'Hola {contador.nombre_usuario}, {propietario.nombre_usuario} te autorizó como contador/asistente en SWGI.',
         'Ya puedes entrar, elegir su espacio de trabajo y registrar o consultar sus movimientos, contratos e inventario '
         'según los permisos de tu rol.'],
        [contador.email_usuario],
        detalle=[('Propietario', propietario.nombre_usuario), ('Correo del propietario', propietario.email_usuario)],
        boton=('Elegir propietario', enlace('/gestion-contable/')), responder_a=propietario.email_usuario)


def aviso_contador_revocado(propietario, contador):
    return enviar(
        'Se retiró tu acceso contable',
        'Tu acceso contable fue retirado',
        [f'{propietario.nombre_usuario} retiró tu acceso como contador/asistente. Ya no verás su información en SWGI.'],
        [contador.email_usuario], color='#9a2b2b', responder_a=propietario.email_usuario)


def aviso_cuenta(usuario, activa, administrador, motivo=''):
    if activa:
        return enviar('Tu cuenta fue activada', 'Tu cuenta está activa',
                      [f'Hola {usuario.nombre_usuario}, el administrador reactivó tu cuenta. Ya puedes iniciar sesión.'],
                      [usuario.email_usuario], boton=('Iniciar sesión', enlace('/acceso/')))
    lineas = [f'Hola {usuario.nombre_usuario}, el administrador del sistema desactivó tu cuenta. No podrás iniciar sesión '
              'hasta que sea reactivada.']
    if motivo:
        lineas.append(f'Motivo indicado: {motivo}')
    return enviar('Tu cuenta fue desactivada', 'Tu cuenta fue desactivada', lineas, [usuario.email_usuario], color='#9a2b2b')


def aviso_solicitud_atendida(usuario, opcion, etiqueta, modulo, uso, fecha):
    """Respuesta a quien pidió una opción nueva (propietario o contador) cuando el administrador ya la agregó."""
    return enviar(
        'Tu solicitud fue aplicada', 'Tu solicitud fue aplicada',
        [f'Hola {usuario.nombre_usuario}, el administrador agregó la opción «{opcion}» que pediste.',
         f'Ya está disponible para ti y para todos los usuarios: {uso}.'],
        [usuario.email_usuario],
        detalle=[('Opción', opcion), ('Lista', f'{etiqueta} ({modulo})'), ('Pedida el', f'{fecha:%d/%m/%Y}')],
        boton=('Abrir SWGI', enlace('/')))


def aviso_solicitud_descartada(usuario, opcion, etiqueta, modulo, fecha, motivo=''):
    """Respuesta a quien pidió una opción nueva cuando el administrador decidió no agregarla."""
    lineas = [f'Hola {usuario.nombre_usuario}, el administrador revisó tu solicitud de la opción «{opcion}» y no la agregó por ahora.']
    if motivo:
        lineas.append(f'Motivo: {motivo}')
    lineas.append('Si todavía la necesitas, puedes enviar otra solicitud contando para qué la usarías.')
    return enviar(
        'Tu solicitud fue descartada', 'Tu solicitud fue descartada', lineas, [usuario.email_usuario],
        detalle=[('Opción', opcion), ('Lista', f'{etiqueta} ({modulo})'), ('Pedida el', f'{fecha:%d/%m/%Y}')],
        boton=('Enviar otra solicitud', enlace('/soporte/')), color='#9a2b2b')


ETAPAS = {
    'inicio': ('Tu contrato entra en su plazo de alerta', '#7a4a0a'),
    'urgente': ('Tu contrato vence en pocos días', '#b45309'),
    'vence_hoy': ('Tu contrato vence hoy', '#9a2b2b'),
}


def aviso_contrato(propietario, contrato, tipo, propiedad, contraparte, dias, etapa):
    titulo, color = ETAPAS[etapa]
    if dias <= 0:
        frase = 'vence hoy' if dias == 0 else f'venció hace {-dias} día(s)'
    else:
        frase = f'vence en {dias} día(s)'
    return enviar(
        titulo, titulo,
        [f'Hola {propietario.nombre_usuario}, el contrato de {tipo.lower()} N.º {contrato.pk} {frase}.',
         'Revísalo y decide si lo renuevas o lo das por terminado antes de la fecha de vencimiento.'],
        [propietario.email_usuario],
        detalle=[('Propiedad', propiedad), ('Contrato', f'{tipo} N.º {contrato.pk}'),
                 ('Contraparte', contraparte), ('Inicio', f'{contrato.fecha_inicio:%d/%m/%Y}'),
                 ('Vencimiento', f'{contrato.fecha_fin:%d/%m/%Y}'), ('Días restantes', max(dias, 0)),
                 ('Alerta configurada', f'{contrato.dias_alerta} días antes')],
        boton=('Ver contrato', enlace(f'/contratos/{contrato.pk}/')), color=color)
