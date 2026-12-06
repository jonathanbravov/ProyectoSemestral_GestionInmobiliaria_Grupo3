"""Ejecutor de pruebas: crea la base de datos de prueba y carga el script SQL del modelo físico.

Los modelos son `managed=False`, así que Django no crea sus tablas; aquí se cargan desde db/*.sql (igual que en
producción), de modo que las pruebas ejecutan contra el MISMO esquema, con sus restricciones y catálogos.
"""
from pathlib import Path

from django.db import connections
from django.test.runner import DiscoverRunner

SQL = 'Modelo_Fisico_PostgreSQL_Inmobiliaria.sql'


def _buscar_sql():
    base = Path(__file__).resolve().parent.parent
    for carpeta in (base / 'db', base.parent / 'db'):
        if (carpeta / SQL).is_file():
            return carpeta / SQL
    raise FileNotFoundError(f'No se encontró {SQL} (se buscó en backend/db y en ../db).')


class EsquemaSQLRunner(DiscoverRunner):
    def setup_databases(self, **kwargs):
        config = super().setup_databases(**kwargs)
        sql = _buscar_sql().read_text(encoding='utf-8')
        for alias in connections:
            with connections[alias].cursor() as cursor:
                cursor.execute(sql)
        return config
