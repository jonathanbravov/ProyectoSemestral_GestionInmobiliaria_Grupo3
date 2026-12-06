"""Cálculo de la rentabilidad mensual por propiedad (RF-36). Lo usan el panel principal y los reportes."""
from django.db.models import Sum

from ..models import Comision, MovimientoFinanciero, PeriodoMensual
from . import calculos

CAT_COMISION = 'Comisión de administrador'
CERO = calculos.CERO


def calcular(anio, mes, propiedades):
    """utilidad neta = ingresos brutos - comisión del período - egresos operativos (sin repetir la comisión)."""
    propiedades = list(propiedades)
    ids = [p.pk for p in propiedades]
    periodo = PeriodoMensual.objects.filter(anio=anio, mes=mes).first()
    ingresos, egresos, comisiones = {}, {}, {}
    if periodo:
        for m in (MovimientoFinanciero.objects.filter(periodo=periodo, propiedad_id__in=ids, estado__nombre_estado='Activo')
                  .values('propiedad_id', 'tipo_movimiento', 'categoria__nombre_categoria').annotate(t=Sum('monto'))):
            if m['tipo_movimiento'] == 'INGRESO':
                ingresos[m['propiedad_id']] = ingresos.get(m['propiedad_id'], CERO) + m['t']
            elif m['categoria__nombre_categoria'] != CAT_COMISION:      # evita descontar dos veces la comisión
                egresos[m['propiedad_id']] = egresos.get(m['propiedad_id'], CERO) + m['t']
        for c in (Comision.objects.filter(informe__periodo=periodo, informe__propiedad_id__in=ids)
                  .values('informe__propiedad_id').annotate(t=Sum('importe_comision'))):
            comisiones[c['informe__propiedad_id']] = c['t']
    filas = []
    for p in propiedades:
        ing, com, egr = ingresos.get(p.pk, CERO), comisiones.get(p.pk, CERO), egresos.get(p.pk, CERO)
        filas.append({'propiedad': p, 'ingresos': ing, 'comision': com, 'egresos': egr,
                      'utilidad': calculos.utilidad_neta(ing, com, egr)})
    tot = {k: sum((f[k] for f in filas), CERO) for k in ('ingresos', 'comision', 'egresos', 'utilidad')}
    return filas, tot, periodo
