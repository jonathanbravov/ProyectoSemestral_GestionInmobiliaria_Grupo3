"""Períodos mensuales y cierre (RF-40, RNF-03). La acción de cerrar vive en el Incremento 2 (app reportes);
la verificación de período cerrado se usa desde el Incremento 1 para bloquear movimientos."""
from ..models import PeriodoMensual


class PeriodoCerrado(Exception):
    pass


def obtener_periodo(fecha):
    periodo, _ = PeriodoMensual.objects.get_or_create(anio=fecha.year, mes=fecha.month)
    return periodo


def esta_cerrado(periodo):
    return periodo.fecha_cierre is not None


def exigir_periodo_abierto(periodo):
    if esta_cerrado(periodo):
        raise PeriodoCerrado(
            f'El período {periodo} está cerrado: no se permite crear, modificar ni anular movimientos.')
