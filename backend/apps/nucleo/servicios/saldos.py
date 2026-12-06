"""Saldos de las personas externas, derivados de los pagos ya registrados (sin tablas ni columnas nuevas)."""
from apps.nucleo.models import PagoComision, SaldoFavor

from . import calculos


def saldo_inquilino(inquilino, propiedades=None):
    """Saldo a favor del inquilino aún no aplicado, sumando todos sus contratos (solo pagos no anulados)."""
    total = calculos.CERO
    saldos = SaldoFavor.objects.filter(pago_arrendamiento__contrato_arrendamiento__inquilino=inquilino,
                                       pago_arrendamiento__movimiento__estado__nombre_estado='Activo')
    if propiedades is not None:
        saldos = saldos.filter(pago_arrendamiento__movimiento__propiedad_id__in=propiedades)
    for s in saldos:
        total += calculos.saldo_pendiente(s.importe_favor, s.importe_aplicado)
    return total


def saldo_administrador(administrador, propiedades=None):
    """Saldo del administrador: pagado - comisión, sobre sus comisiones pagadas (ver calculos.saldo_administrador)."""
    pagos = PagoComision.objects.filter(comision__contrato_administracion__administrador_externo=administrador,
                                        movimiento__estado__nombre_estado='Activo')
    if propiedades is not None:
        pagos = pagos.filter(movimiento__propiedad_id__in=propiedades)
    return calculos.saldo_administrador((p.importe_pago, p.comision.importe_comision) for p in pagos.select_related('comision'))
