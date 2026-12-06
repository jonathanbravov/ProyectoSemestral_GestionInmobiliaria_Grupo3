"""Puente de solo lectura sobre instalaciones de la versión ampliada."""
from django.core.management.base import BaseCommand
from django.db import connection, transaction

from apps.nucleo.models import Usuario
from apps.nucleo.registros import (
    importar_autorizacion, registrar_metadatos_item, registrar_titular_externo,
    tiene_metadatos_item, titular_externo,
)


class Command(BaseCommand):
    help = 'Importa las relaciones y metadatos de versiones anteriores sin modificar el esquema.'

    @transaction.atomic
    def handle(self, **options):
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(86033145)')
            tablas = set(connection.introspection.table_names(cursor))
            if 'vinculos_contables' in tablas:
                cursor.execute('SELECT propietario_id, contador_id FROM vinculos_contables ORDER BY id')
                for propietario, contador in cursor.fetchall():
                    importar_autorizacion(Usuario.objects.get(pk=propietario), contador)

            externas = {c.name for c in connection.introspection.get_table_description(cursor, 'usuarios_externos')}
            if 'propietario_registro_id' in externas:
                cursor.execute("""
                    SELECT id_externo, propietario_registro_id
                    FROM usuarios_externos WHERE propietario_registro_id IS NOT NULL
                """)
                for externo, propietario in cursor.fetchall():
                    if titular_externo(externo) is None:
                        actor = Usuario.objects.get(pk=propietario)
                        registrar_titular_externo(actor, externo, propietario)

            inventario = {c.name for c in connection.introspection.get_table_description(cursor, 'items_inventario')}
            if {'fecha_incorporacion', 'id_item_origen'} <= inventario:
                cursor.execute("""
                    SELECT i.id_item, i.fecha_incorporacion, i.id_item_origen, p.id_usuario
                    FROM items_inventario i JOIN propiedades p ON p.id_propiedad = i.id_propiedad
                    WHERE (i.fecha_incorporacion IS NOT NULL AND i.fecha_incorporacion <> i.fecha_registro)
                       OR i.id_item_origen IS NOT NULL
                """)
                for item, fecha, origen, propietario in cursor.fetchall():
                    if not tiene_metadatos_item(item):
                        registrar_metadatos_item(Usuario.objects.get(pk=propietario), item, fecha, origen)
