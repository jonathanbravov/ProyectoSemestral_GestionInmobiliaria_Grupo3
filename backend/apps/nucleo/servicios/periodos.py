"""Períodos mensuales y cierre (RF-40, RNF-03). La acción de cerrar vive en el Incremento 2 (app reportes);
la verificación de período cerrado se usa desde el Incremento 1 para bloquear movimientos."""
from ..models import CierrePeriodo, PeriodoMensual


class PeriodoCerrado(Exception):
    pass


def obtener_periodo(fecha):
    periodo, _ = PeriodoMensual.objects.get_or_create(anio=fecha.year, mes=fecha.month)
    return periodo


def fecha_de_cierre(periodo, propietario_id):
    if periodo is None:
        return None
    return (CierrePeriodo.objects.filter(periodo=periodo, propietario_id=propietario_id)
            .values_list('fecha_cierre', flat=True).first())


def esta_cerrado(periodo, propietario_id=None):
    return fecha_de_cierre(periodo, propietario_id) is not None


def exigir_periodo_abierto(periodo, propietario_id=None):
    if esta_cerrado(periodo, propietario_id):
        raise PeriodoCerrado(
            f'El período {periodo} está cerrado: no se permite crear, modificar ni anular movimientos.')
