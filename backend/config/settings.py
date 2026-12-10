"""Configuración del SWGI. Todo lo sensible se lee de variables de entorno (ver .env.example)."""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR.parent / 'frontend'


def env(nombre, defecto=None):
    return os.environ.get(nombre, defecto)


def secreto(nombre):
    archivo = env(nombre + '_FILE')
    return Path(archivo).read_text(encoding='utf-8').strip() if archivo else env(nombre, '')


SECRET_KEY = env('DJANGO_SECRET_KEY', 'inseguro-solo-para-desarrollo-cambiar-en-produccion')
DEBUG = env('DJANGO_DEBUG', '0') == '1'
ALLOWED_HOSTS = [h.strip() for h in env('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,backend').split(',') if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()]

# --- Incrementos -----------------------------------------------------------------------------------
# I1 = entrega parcial (RF de Incremento 1). I2 = entrega final (RF de Incremento 2).
# Las apps de I2 solo se activan si SWGI_INCREMENTO >= 2 Y la carpeta existe (el paquete del Incremento 1
# no la incluye).
INCREMENTO = int(env('SWGI_INCREMENTO', '1'))
APPS_I1 = ['apps.nucleo', 'apps.personas', 'apps.propiedades', 'apps.contratos',
           'apps.movimientos', 'apps.inventario']
APPS_I2 = ['apps.visitas', 'apps.plataformas', 'apps.terminaciones', 'apps.liquidaciones', 'apps.reportes']
APPS_I2_ACTIVAS = [a for a in APPS_I2 if INCREMENTO >= 2 and (BASE_DIR / a.replace('.', '/')).is_dir()]

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
] + APPS_I1 + APPS_I2_ACTIVAS

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'apps.nucleo.permisos.ambito_contable',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'

TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [FRONTEND_DIR / 'templates'],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
        'apps.nucleo.contexto.swgi',
    ]},
}]

DATABASES = {'default': {
    'ENGINE': 'django.db.backends.postgresql',
    'NAME': env('DB_NAME', 'inmobiliaria'),
    'USER': env('DB_USER', 'swgi'),
    'PASSWORD': env('DB_PASSWORD', 'swgi'),
    'HOST': env('DB_HOST', 'db'),
    'PORT': env('DB_PORT', '5432'),
    'CONN_MAX_AGE': 60,
    'OPTIONS': {'connect_timeout': 5},     # si la base no responde, falla a los 5 s con un mensaje claro en vez de quedarse colgado
}}

AUTH_USER_MODEL = 'nucleo.Usuario'
# El inicio de sesión es por correo (personas.email); nombre_usuario no es único, por eso se silencia el aviso auth.W004.
AUTHENTICATION_BACKENDS = ['apps.nucleo.autenticacion.CorreoBackend']
SILENCED_SYSTEM_CHECKS = ['auth.W004']
LOGIN_URL = '/acceso/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/acceso/'
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

LANGUAGE_CODE = 'es'
TIME_ZONE = 'America/Guayaquil'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [FRONTEND_DIR / 'static']
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}

# Documentos (contratos, informes, facturas, comprobantes): volumen persistente FUERA de la base de datos.
MEDIA_ROOT = Path(env('DOCUMENTOS_DIR', str(BASE_DIR / 'documentos')))
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024

# Sesión y cookies (RNF-01, RNF-12)
SESSION_COOKIE_AGE = int(env('SESSION_SEGUNDOS', str(8 * 3600)))
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
if env('DJANGO_HTTPS', '0') == '1':
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
X_FRAME_OPTIONS = 'DENY'

# Lectura de documentos con IA (EXT-01). El DADS dejó el proveedor sin definir; se usa la API gratuita de Google Gemini, que lee
# PDF, fotos y capturas (PNG, JPG, JPEG, WEBP). 'ninguno' = el usuario captura todo a mano; 'http' = servicio propio (IA_URL).
# En todos los casos el usuario revisa y confirma antes de registrar. La clave gratuita se crea en https://aistudio.google.com/apikey
IA_PROVEEDOR = env('IA_PROVEEDOR', 'gemini')       # gemini | ninguno | http
GEMINI_API_KEY = secreto('GEMINI_API_KEY')
GEMINI_MODEL = env('GEMINI_MODEL', 'gemini-3.5-flash')
GEMINI_URL = env('GEMINI_URL', 'https://generativelanguage.googleapis.com/v1beta')
IA_URL = env('IA_URL', '')
IA_API_KEY = secreto('IA_API_KEY')
IA_TIMEOUT = int(env('IA_TIMEOUT', '45'))

# Registro de usuarios desde la plataforma (pantalla /registro/). Crea siempre el rol «Propietario».
# Poner SWGI_REGISTRO_ABIERTO=0 para desactivarlo (solo el Administrador del sistema crearía usuarios).
REGISTRO_ABIERTO = env('SWGI_REGISTRO_ABIERTO', '1') == '1'

LOGGING = {
    'version': 1, 'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': env('LOG_LEVEL', 'INFO')},
}

# Las pruebas crean la base de datos de prueba cargando el script SQL (los modelos son managed=False).
TEST_RUNNER = 'config.runner.EsquemaSQLRunner'


# Correo saliente mediante SMTP (Gmail).
EMAIL_HOST = env('SMTP_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(env('SMTP_PORT', '587'))
EMAIL_USE_TLS = True
EMAIL_HOST_USER = env('SMTP_USUARIO', '')
# Google muestra la contraseña de aplicación en grupos separados por espacios: se quitan para que la autenticación no falle.
EMAIL_HOST_PASSWORD = ''.join(secreto('SMTP_CLAVE').split())
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER
EMAIL_TIMEOUT = 12
SWGI_CORREO_ACTIVO = bool(EMAIL_HOST_USER and EMAIL_HOST_PASSWORD)
# Al crear cuentas se comprueba que el dominio del correo exista y reciba correo (DNS). En las pruebas no se consulta internet.
SWGI_VERIFICAR_CORREO = env('SWGI_VERIFICAR_CORREO', '1') == '1' and 'test' not in sys.argv and 'pytest' not in sys.modules
SWGI_SOPORTE_CORREO = env('SWGI_SOPORTE_CORREO', '')
SWGI_SOPORTE_TELEFONO = env('SWGI_SOPORTE_TELEFONO', '')
# Dirección pública del sistema (para los enlaces de los correos) y cada cuánto se revisan los avisos de contratos.
SWGI_URL_BASE = env('SWGI_URL_BASE', '').rstrip('/')
SWGI_ALERTAS_CADA_MINUTOS = int(env('SWGI_ALERTAS_CADA_MINUTOS', '360') or 360)
