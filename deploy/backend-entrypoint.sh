#!/bin/sh
set -e
# Crea las tablas internas de Django (sesiones y permisos). Las tablas del negocio las crea el script SQL en el contenedor db.
python manage.py migrate --noinput
python manage.py importar_metadatos_anteriores
python manage.py collectstatic --noinput
# 2 workers: suficiente para el uso previsto y respeta el límite de memoria (RAM <= 700 MB en total).
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 90 --access-logfile -
