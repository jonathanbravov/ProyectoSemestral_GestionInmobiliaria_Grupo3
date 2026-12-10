"""Cálculos financieros del SWGI (sin dependencias de Django, para poder probarlos de forma aislada).

Todos los importes son Decimal con 2 decimales y redondeo half-up (RNF-02).
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

CENTAVO = Decimal('0.01')
CERO = Decimal('0.00')
PORCENTAJES_COMISION = (Decimal('20'), Decimal('25'), Decimal('30'))  # RN-01


def a_decimal(valor):
    """Convierte int/str/float/Decimal a Decimal sin errores de punto flotante."""
    if isinstance(valor, Decimal):
        return valor
    if valor is None or valor == '':
        return CERO
    try:
        return Decimal(str(valor).strip())
    except InvalidOperation as exc:
        raise ValueError(f'Importe no válido: {valor!r}') from exc


def redondear(valor):
    """Redondea a 2 decimales (half-up)."""
    return a_decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def formato_dinero(valor):
    """Presentación como en los prototipos: 4850 -> '$ 4.850,00' (punto para miles, coma para decimales)."""
    texto = f'{redondear(valor):,.2f}'
    return '$ ' + texto.replace(',', '\0').replace('.', ',').replace('\0', '.')


def porcentaje_permitido(porcentaje, permitidos=PORCENTAJES_COMISION):
    return a_decimal(porcentaje) in permitidos


def calcular_comision(ingreso_bruto, porcentaje, permitidos=PORCENTAJES_COMISION):
    """RF-28 / RN-01 / RN-07: comisión = ingreso bruto x porcentaje del contrato, sin descontar nada.

    Devuelve (comision, importe_restante). El porcentaje debe ser 20, 25 o 30, o uno de `permitidos`
    (los que el administrador del sistema habilitó; ver apps.nucleo.atencion.porcentajes_disponibles).
    """
    ingreso = a_decimal(ingreso_bruto)
    pct = a_decimal(porcentaje)
    if ingreso < 0:
        raise ValueError('El ingreso bruto no puede ser negativo.')
    if pct not in permitidos:
        texto = ', '.join(f'{p.normalize():f}' for p in sorted(permitidos))
        raise ValueError(f'El porcentaje de comisión debe ser uno de los habilitados: {texto} %.')
    comision = redondear(ingreso * pct / Decimal('100'))
    return comision, redondear(ingreso - comision)


def utilidad_neta(ingresos_brutos, comision, egresos_operativos):
    """RF-36 / RN-03: ingresos brutos - comisión - egresos operativos.

    `egresos_operativos` NO debe incluir el pago de la comisión (se descuenta una sola vez).
    """
    return redondear(a_decimal(ingresos_brutos) - a_decimal(comision) - a_decimal(egresos_operativos))


def valor_total_item(cantidad, valor_unitario):
    """RF-34: valor total derivado = cantidad x valor unitario (no se almacena)."""
    return redondear(Decimal(int(cantidad)) * a_decimal(valor_unitario))


def saldo_pendiente(importe_favor, importe_aplicado):
    """HU-12: saldo pendiente derivado = importe a favor - importe aplicado."""
    return redondear(a_decimal(importe_favor) - a_decimal(importe_aplicado))


def saldo_administrador(pagos):
    """Saldo del administrador derivado, sin columnas nuevas: suma de (importe pagado - comisión) de sus comisiones pagadas.
    Positivo = se le pagó de más (saldo a favor, se descuenta de la próxima comisión);
    negativo = se le pagó de menos (queda pendiente por pagarle). `pagos` = pares (importe_pagado, importe_comision)."""
    return redondear(sum((a_decimal(pagado) - a_decimal(comision) for pagado, comision in pagos), CERO))


def importe_esperado_comision(importe_comision, saldo):
    """Importe a pagar hoy por una comisión: la comisión menos el saldo a favor (o más lo que se le debe).
    Nunca menos de 0,01: `pago_comision` y `movimientos_financieros` exigen un importe mayor que cero."""
    esperado = redondear(a_decimal(importe_comision) - a_decimal(saldo))
    return max(esperado, Decimal('0.01'))


def distribuir_pago_canon(canon_pendiente, importe_pagado, saldo_disponible=CERO,
                          aplicar_saldo=False, aplicar_excedente=False):
    """RF-18: reparte un pago de canon.

    - canon_pendiente: lo que falta por cubrir del canon del mes.
    - importe_pagado: dinero recibido ahora (el único que se registra como ingreso).
    - saldo_disponible: saldo a favor del inquilino que aún no se ha aplicado.
    - aplicar_saldo: si se descuenta el saldo a favor del canon pendiente.
    - aplicar_excedente: si lo que sobre se guarda como nuevo saldo a favor.

    Devuelve un dict con: saldo_aplicado, excedente, saldo_nuevo, pendiente_final.
    Nunca duplica el ingreso: el saldo aplicado ya se registró como ingreso cuando se pagó.
    """
    canon = max(a_decimal(canon_pendiente), CERO)
    pagado = a_decimal(importe_pagado)
    if pagado <= 0:
        raise ValueError('El importe pagado debe ser mayor que cero.')
    saldo = max(a_decimal(saldo_disponible), CERO)
    falta = max(canon - pagado, CERO)
    aplicado = min(saldo, falta) if aplicar_saldo else CERO
    cubierto = pagado + aplicado
    excedente = max(cubierto - canon, CERO)
    return {
        'saldo_aplicado': redondear(aplicado),
        'excedente': redondear(excedente),
        'saldo_nuevo': redondear(excedente) if aplicar_excedente else CERO,
        'pendiente_final': redondear(max(canon - cubierto, CERO)),
    }


def penalidad_terminacion(salida_justificada, penalizacion_contrato):
    """RF-17 / RN-09: penalidad si el administrador termina antes de tiempo SIN justificación.

    La fórmula exacta depende de cada contrato (RN-09: «sujeto al contrato»); aquí se aplica la penalidad
    estipulada en el contrato de administración. Si la salida está justificada no hay penalidad.
    """
    if salida_justificada:
        return CERO
    return redondear(penalizacion_contrato or CERO)
