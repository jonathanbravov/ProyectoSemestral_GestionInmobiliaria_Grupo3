#!/bin/sh
set -e
# Crea las tablas internas de Django (sesiones y permisos). Las tablas del negocio las crea el script SQL en el contenedor db.
python manage.py migrate --noinput
python manage.py sincronizar_esquema
python manage.py importar_metadatos_anteriores
python manage.py collectstatic --noinput
# Avisos por correo de contratos próximos a vencer: se revisan cada SWGI_ALERTAS_CADA_MINUTOS (por defecto 360).
if [ "${SWGI_AVISOS_AUTOMATICOS:-1}" = "1" ] && [ "${SWGI_ALERTAS_CADA_MINUTOS:-360}" != "0" ]; then
  python manage.py enviar_alertas_contratos --cada "${SWGI_ALERTAS_CADA_MINUTOS:-360}" &
fi
# 2 workers: suficiente para el uso previsto y respeta el límite de memoria (RAM <= 700 MB en total).
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 90 --access-logfile -
