"""Cotejo del esquema físico (MER-01) contra los modelos de Django.

Compara, tabla por tabla, las columnas que declaran los modelos con ``managed = False``
(``db_table`` y ``db_column``) con las que existen en la base conectada
(``information_schema.columns`` del esquema ``public``). Lo usa el RV (CV-01) para
dejar evidencia repetible del cotejo en PostgreSQL 16 o 17.

Uso:
    python manage.py cotejar_esquema            # informe legible; sale con código 1 si hay diferencias
    python manage.py cotejar_esquema --json     # mismo resultado en JSON
"""
import json

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

# Tablas propias de Django que no forman parte del modelo físico del SRS.
TABLAS_DJANGO = {'django_migrations', 'django_session', 'django_content_type',
                 'auth_group', 'auth_group_permissions', 'auth_permission'}


class Command(BaseCommand):
    help = 'Coteja las tablas y columnas de los modelos (managed=False) con la base de datos conectada.'

    def add_arguments(self, parser):
        parser.add_argument('--json', action='store_true', help='Imprime el resultado en JSON.')

    def handle(self, *args, **opciones):
        modelos = {}
        for modelo in apps.get_models():
            if modelo._meta.managed or modelo._meta.proxy:
                continue
            columnas = {c.column for c in modelo._meta.local_fields if c.column}
            modelos.setdefault(modelo._meta.db_table, set()).update(columnas)

        with connection.cursor() as cur:
            cur.execute("""SELECT table_name, column_name FROM information_schema.columns
                           WHERE table_schema = 'public' ORDER BY table_name, ordinal_position""")
            base = {}
            for tabla, columna in cur.fetchall():
                base.setdefault(tabla, set()).add(columna)
            cur.execute('SHOW server_version')
            version = cur.fetchone()[0]

        tablas_base = {t for t in base if t not in TABLAS_DJANGO}
        resultado = {
            'servidor': version,
            'tablas_modelo': len(modelos),
            'tablas_base': len(tablas_base),
            'columnas_modelo': sum(len(c) for c in modelos.values()),
            'columnas_base': sum(len(base[t]) for t in tablas_base),
            'tablas_sin_modelo': sorted(tablas_base - set(modelos)),
            'tablas_sin_base': sorted(set(modelos) - set(base)),
            'columnas_sin_base': {t: sorted(c - base.get(t, set())) for t, c in sorted(modelos.items())
                                  if t in base and c - base[t]},
            'columnas_sin_modelo': {t: sorted(base[t] - c) for t, c in sorted(modelos.items())
                                    if t in base and base[t] - c},
        }
        diferencias = any(resultado[k] for k in ('tablas_sin_modelo', 'tablas_sin_base',
                                                  'columnas_sin_base', 'columnas_sin_modelo'))
        resultado['diferencias'] = diferencias

        if opciones['json']:
            self.stdout.write(json.dumps(resultado, ensure_ascii=False, indent=2))
        else:
            self.stdout.write(f"PostgreSQL {version}")
            self.stdout.write(f"Tablas: {resultado['tablas_modelo']} en modelos, {resultado['tablas_base']} en la base "
                              f"(sin contar las {len(TABLAS_DJANGO)} tablas internas de Django).")
            self.stdout.write(f"Columnas: {resultado['columnas_modelo']} en modelos, {resultado['columnas_base']} en la base.")
            for clave, titulo in (('tablas_sin_modelo', 'Tablas de la base sin modelo'),
                                  ('tablas_sin_base', 'Modelos sin tabla en la base'),
                                  ('columnas_sin_base', 'Columnas del modelo que faltan en la base'),
                                  ('columnas_sin_modelo', 'Columnas de la base sin campo en el modelo')):
                self.stdout.write(f"{titulo}: {resultado[clave] or 'ninguna'}")
            self.stdout.write('Resultado: ' + ('CON DIFERENCIAS' if diferencias else 'sin diferencias'))
        if diferencias:
            raise CommandError('El esquema no coincide con los modelos.', returncode=1)
