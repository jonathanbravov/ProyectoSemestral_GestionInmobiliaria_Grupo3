"""Alinea una base existente con el modelo físico vigente (se puede ejecutar varias veces).

- propiedades.identificador: número de predio o clave catastral elegido por el usuario.
- items_inventario.fecha_incorporacion: fecha de incorporación del bien.
- Rol «Administrador externo» (retirado, CR-07): se quita del catálogo `roles` si ninguna cuenta lo usa; las cuentas
  antiguas con ese rol no inician sesión y su persona queda como contacto administrador externo.
- Porcentaje de comisión: la base admite cualquier valor entre 0 y 100; la aplicación limita a 20, 25 y 30 %
  y a los porcentajes que habilite el administrador del sistema.

Si la columna ya existe (por ejemplo, porque se agregó a mano), no se toca su definición. Los datos que versiones
anteriores guardaban como eventos de auditoría se copian a las columnas solo cuando estas están vacías.
"""
from pathlib import Path

from apps.nucleo.adaptacion_modelo import trasladar_datos
from apps.nucleo.models import Usuario
from apps.nucleo.permisos import ROL_EXTERNO_RETIRADO
from apps.nucleo.registros import registrar_administrador_externo

from django.core.management.base import BaseCommand
from django.db import connection, transaction

from apps.nucleo.registros import catastro_propiedades, incorporaciones_registradas

RESTRICCIONES = (
    ('contrato_administracion', 'ck_contrato_admin_porcentaje', 'porcentaje_comision'),
    ('comisiones', 'ck_comisiones_porcentaje', 'porcentaje_aplicado'),
)


class Command(BaseCommand):
    help = 'Agrega las columnas identificador y fecha_incorporacion si faltan y migra los datos guardados en auditoría.'

    def _columnas(self, cursor, tabla):
        return {c.name for c in connection.introspection.get_table_description(cursor, tabla)}

    @transaction.atomic
    def handle(self, **options):
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(86033146)')
            backend = Path(__file__).resolve().parents[4]
            for directorio in (backend / 'db', backend.parent / 'db'):
                archivo = directorio / 'adaptacion_modelo_respaldo.sql'
                if archivo.is_file():
                    cursor.execute(archivo.read_text(encoding='utf-8-sig'))
                    break
            else:
                raise FileNotFoundError('adaptacion_modelo_respaldo.sql')

            # 1. Columnas del modelo físico actualizado.
            if 'identificador' not in self._columnas(cursor, 'propiedades'):
                cursor.execute('ALTER TABLE propiedades ADD COLUMN identificador VARCHAR(60)')
                self.stdout.write('Columna propiedades.identificador agregada.')
            if 'fecha_incorporacion' not in self._columnas(cursor, 'items_inventario'):
                cursor.execute('ALTER TABLE items_inventario ADD COLUMN fecha_incorporacion DATE')
                self.stdout.write('Columna items_inventario.fecha_incorporacion agregada.')

            # 1b. Rol de cuenta «Administrador externo» retirado (CR-07): se elimina del catálogo si ninguna cuenta lo usa.
            # Si una versión anterior creó cuentas con ese rol, la fila se conserva (clave foránea) y esas cuentas ya no
            # inician sesión (Usuario.is_active); su persona sigue como contacto administrador externo (paso 5).
            cursor.execute('DELETE FROM roles r WHERE r.nombre_roles = %s '
                           'AND NOT EXISTS (SELECT 1 FROM usuarios u WHERE u.id_rol = r.id_rol)', [ROL_EXTERNO_RETIRADO])
            if cursor.rowcount:
                self.stdout.write('Rol «Administrador externo» retirado del catálogo.')

            # 2. Identificadores guardados antes como eventos de auditoría.
            cursor.execute('SELECT id_propiedad FROM propiedades WHERE identificador IS NULL OR identificador = %s', [''])
            vacias = {fila[0] for fila in cursor.fetchall()}
            for pk, datos in catastro_propiedades().items():
                if pk not in vacias:
                    continue
                predio = (datos.get('predio') or '').strip()
                clave = (datos.get('clave_catastral') or '').strip()
                valor = f'PREDIO:{predio}' if predio else (f'CATASTRAL:{clave}' if clave else None)
                if valor:
                    cursor.execute('UPDATE propiedades SET identificador = %s WHERE id_propiedad = %s', [valor, pk])

            # 3. Fechas de incorporación guardadas antes como eventos. Una incorporación nunca es posterior al
            # registro: si la columna se agregó con DEFAULT CURRENT_DATE, las filas antiguas quedaron con la fecha
            # del cambio y se corrigen con el evento o, si no hay evento, con la fecha de registro.
            for pk, fecha in incorporaciones_registradas().items():
                cursor.execute(
                    'UPDATE items_inventario SET fecha_incorporacion = %s WHERE id_item = %s '
                    'AND (fecha_incorporacion IS NULL OR fecha_incorporacion > fecha_registro)', [fecha, pk])
            cursor.execute('UPDATE items_inventario SET fecha_incorporacion = fecha_registro '
                           'WHERE fecha_incorporacion IS NULL OR fecha_incorporacion > fecha_registro')
            cursor.execute('ALTER TABLE items_inventario ALTER COLUMN fecha_incorporacion SET DEFAULT CURRENT_DATE')
            cursor.execute('ALTER TABLE items_inventario ALTER COLUMN fecha_incorporacion SET NOT NULL')

            # 4. Porcentajes de comisión configurables por el administrador del sistema.
            for tabla, nombre, columna in RESTRICCIONES:
                cursor.execute('SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = %s', [nombre])
                fila = cursor.fetchone()
                if fila and '< (100' not in fila[0] and '< 100' not in fila[0]:
                    cursor.execute(f'ALTER TABLE {tabla} DROP CONSTRAINT {nombre}')
                    fila = None
                if not fila:
                    cursor.execute(f'ALTER TABLE {tabla} ADD CONSTRAINT {nombre} '
                                   f'CHECK ({columna} > 0 AND {columna} < 100)')


            # 5. Las cuentas externas creadas por versiones anteriores quedan como contactos administradores externos.
            for persona_id in Usuario.objects.filter(rol__nombre_roles=ROL_EXTERNO_RETIRADO).values_list('persona_id', flat=True):
                registrar_administrador_externo(persona_id)

            trasladar_datos()
