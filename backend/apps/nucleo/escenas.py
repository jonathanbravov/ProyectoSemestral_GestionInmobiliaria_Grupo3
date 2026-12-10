"""Franjas decorativas que se deslizan (casitas, muebles, monedas, documentos…) según el módulo.

Son solo adorno: van marcadas como `aria-hidden`, se detienen al pasar el cursor, se apagan con «reducir movimiento»
y se ocultan en pantallas pequeñas para no recargar la interfaz. Todo el dibujo es SVG en línea (sin imágenes externas).
Este módulo no depende de Django, así que se puede probar con pytest.
"""
from html import escape

# Cada símbolo se dibuja en un cuadro de 72 × 60 y se pinta con cuatro variables CSS:
#   --c color principal · --t color oscuro/secundario · --p acento (puertas, bases) · --v cristal/luz/papel
C, T, P, V = ('style="fill:var(--%s)"' % n for n in ('c', 't', 'p', 'v'))
VB = 'style="fill:var(--v);stroke:var(--t);stroke-width:1.6;stroke-linejoin:round"'   # papel con borde para que se vea sobre el cielo claro
TRAZO_C = 'style="fill:none;stroke:var(--c);stroke-width:1.3"'
TRAZO_T = 'style="fill:none;stroke:var(--t);stroke-width:2;stroke-linecap:round;stroke-linejoin:round"'


def _ventanas(filas, columnas, x0, y0, paso_x, paso_y, ancho=8, alto=7):
    celdas = []
    for f in range(filas):
        for c in range(columnas):
            apagada = ' opacity=".55"' if (f * 3 + c * 2) % 5 == 0 else ''
            celdas.append(f'<rect x="{x0 + c * paso_x}" y="{y0 + f * paso_y}" width="{ancho}" height="{alto}" rx="1.2" {V}{apagada}/>')
    return ''.join(celdas)


SIMBOLOS = {
    # --- Propiedades ---
    'casa': (f'<rect x="49" y="9" width="7" height="14" rx="1" {T}/><path d="M3 31 36 6l33 25Z" {T}/>'
             f'<rect x="9" y="30" width="54" height="28" rx="2" {C}/><rect x="30" y="40" width="12" height="18" rx="2" {P}/>'
             f'<circle cx="39" cy="50" r="1.2" {V}/><rect x="13" y="37" width="12" height="11" rx="1.5" {V}/>'
             f'<path d="M19 37v11M13 42.5h12" {TRAZO_C}/><rect x="47" y="37" width="12" height="11" rx="1.5" {V}/>'
             f'<path d="M53 37v11M47 42.5h12" {TRAZO_C}/><circle cx="36" cy="21" r="4" {V}/>'),
    'edificio': (f'<rect x="14" y="4" width="44" height="54" rx="3" {C}/><rect x="11" y="2" width="50" height="6" rx="2" {T}/>'
                 + _ventanas(4, 3, 20, 13, 13, 10) + f'<rect x="30" y="46" width="12" height="12" rx="1.5" {P}/>'
                 f'<rect x="28" y="43" width="16" height="3" rx="1" {T}/>'),
    'moderna': (f'<rect x="6" y="31" width="60" height="27" rx="2" {C}/><rect x="14" y="13" width="36" height="19" rx="2" {T}/>'
                f'<rect x="4" y="28" width="64" height="4" rx="1" {T}/><rect x="18" y="18" width="28" height="9" rx="1" {V}/>'
                f'<rect x="12" y="38" width="24" height="14" rx="1" {V}/><rect x="44" y="38" width="10" height="20" rx="1.5" {P}/>'
                f'<rect x="57" y="40" width="6" height="9" rx="1" {V}/>'),
    'arbol': (f'<rect x="32" y="40" width="7" height="18" rx="2" {P}/><circle cx="35.5" cy="27" r="17" {C}/>'
              f'<circle cx="25" cy="35" r="10" {C}/><circle cx="46" cy="35" r="10" {C}/>'
              f'<circle cx="29" cy="22" r="5" {V} opacity=".28"/>'),
    # --- Inventario ---
    'cama': (f'<rect x="4" y="22" width="9" height="36" rx="2" {T}/><rect x="60" y="32" width="8" height="26" rx="2" {T}/>'
             f'<rect x="8" y="36" width="56" height="17" rx="3" {C}/><rect x="14" y="28" width="22" height="11" rx="5" {V}/>'
             f'<rect x="38" y="34" width="22" height="7" rx="2" {T} opacity=".45"/>'),
    'sofa': (f'<rect x="8" y="24" width="56" height="22" rx="7" {T}/><rect x="3" y="34" width="15" height="23" rx="6" {C}/>'
             f'<rect x="54" y="34" width="15" height="23" rx="6" {C}/><rect x="14" y="38" width="44" height="15" rx="4" {C}/>'
             f'<rect x="18" y="29" width="14" height="10" rx="4" {V} opacity=".8"/><rect x="12" y="55" width="5" height="4" {P}/>'
             f'<rect x="55" y="55" width="5" height="4" {P}/>'),
    'lampara': (f'<path d="M20 6h32l8 24H12Z" {C}/><rect x="34" y="30" width="4" height="22" {T}/>'
                f'<ellipse cx="36" cy="54" rx="13" ry="4" {T}/><ellipse cx="36" cy="22" rx="10" ry="5" {V} opacity=".55"/>'),
    'nevera': (f'<rect x="18" y="3" width="36" height="55" rx="5" {C}/><rect x="18" y="22" width="36" height="2.5" {T}/>'
               f'<rect x="46" y="9" width="3" height="10" rx="1.5" {V}/><rect x="46" y="28" width="3" height="15" rx="1.5" {V}/>'
               f'<rect x="22" y="56" width="6" height="3" {P}/><rect x="44" y="56" width="6" height="3" {P}/>'),
    'tv': (f'<rect x="5" y="10" width="62" height="38" rx="4" {T}/><rect x="9" y="14" width="54" height="30" rx="2" {V}/>'
           f'<path d="M14 40l12-13 9 8 11-14 12 19Z" {C} opacity=".7"/><rect x="29" y="48" width="14" height="4" {T}/>'
           f'<rect x="20" y="52" width="32" height="4" rx="2" {T}/>'),
    'caja': (f'<rect x="7" y="21" width="58" height="37" rx="2" {C}/><rect x="7" y="21" width="58" height="10" {T}/>'
             f'<rect x="29" y="21" width="14" height="15" {V}/><rect x="12" y="40" width="14" height="3" {V} opacity=".6"/>'),
    'planta': (f'<path d="M22 40h28l-4 18H26Z" {P}/><path d="M36 40C36 25 28 18 17 18c0 11 8 21 19 22Z" {C}/>'
               f'<path d="M36 40C36 22 44 13 57 13c0 13-8 23-21 27Z" {C}/><path d="M36 40V10" {TRAZO_T}/>'),
    # --- Movimientos y liquidaciones ---
    'moneda': (f'<circle cx="36" cy="30" r="25" {C}/><circle cx="36" cy="30" r="19" style="fill:none;stroke:var(--v);stroke-width:2"/>'
               f'<text x="36" y="40" text-anchor="middle" style="font:700 27px Inter,Arial,sans-serif;fill:var(--v)">$</text>'),
    'billete': (f'<rect x="4" y="15" width="64" height="33" rx="4" {C}/><circle cx="36" cy="31.5" r="10" {V}/>'
                f'<circle cx="13" cy="31.5" r="3" {V}/><circle cx="59" cy="31.5" r="3" {V}/>'
                f'<text x="36" y="36.5" text-anchor="middle" style="font:700 13px Inter,Arial,sans-serif;fill:var(--t)">$</text>'),
    'recibo': (f'<path d="M15 3h42v55l-7-5-7 5-7-5-7 5-7-5-7 5Z" {VB}/><rect x="21" y="12" width="30" height="3.5" rx="1" {C}/>'
               f'<rect x="21" y="21" width="22" height="3" rx="1" {T} opacity=".6"/><rect x="21" y="28" width="26" height="3" rx="1" {T} opacity=".6"/>'
               f'<rect x="21" y="35" width="18" height="3" rx="1" {T} opacity=".6"/><rect x="21" y="43" width="30" height="4" rx="1" {C}/>'),
    'grafico': (f'<rect x="7" y="38" width="13" height="20" rx="2" {C}/><rect x="25" y="27" width="13" height="31" rx="2" {C}/>'
                f'<rect x="43" y="15" width="13" height="43" rx="2" {C}/><path d="M8 30l17-12 14 6 24-18" {TRAZO_T}/>'
                f'<path d="M54 6h9v9" {TRAZO_T}/>'),
    'tarjeta': (f'<rect x="4" y="12" width="64" height="38" rx="5" {C}/><rect x="4" y="21" width="64" height="8" {T}/>'
                f'<rect x="10" y="37" width="20" height="4" rx="1.5" {V}/><rect x="50" y="36" width="12" height="8" rx="2" {V}/>'),
    # --- Contratos ---
    'documento': (f'<path d="M15 3h30l13 13v42H15Z" {VB}/><path d="M45 3v13h13Z" {T}/><rect x="21" y="22" width="30" height="3" rx="1" {C}/>'
                  f'<rect x="21" y="29" width="30" height="3" rx="1" {C}/><rect x="21" y="36" width="20" height="3" rx="1" {C}/>'
                  f'<path d="M22 50c4-8 6 2 10-3s4 3 9-2" {TRAZO_T}/>'),
    'llave': (f'<circle cx="19" cy="30" r="13" {C}/><circle cx="19" cy="30" r="5" {V}/><rect x="29" y="27" width="36" height="7" rx="2" {C}/>'
              f'<rect x="49" y="34" width="5" height="11" {C}/><rect x="58" y="34" width="5" height="8" {C}/>'),
    'sello': (f'<rect x="24" y="3" width="24" height="26" rx="9" {T}/><rect x="14" y="29" width="44" height="12" rx="3" {C}/>'
              f'<rect x="8" y="45" width="56" height="10" rx="2" {T}/><rect x="12" y="55" width="48" height="3" {P}/>'),
    'carpeta': (f'<path d="M6 14h22l6 7h32v35H6Z" {T}/><rect x="6" y="24" width="60" height="32" rx="3" {C}/>'
                f'<rect x="14" y="31" width="22" height="3" rx="1" {V} opacity=".8"/><rect x="14" y="38" width="30" height="3" rx="1" {V} opacity=".8"/>'),
    # --- Contador ---
    'calculadora': (f'<rect x="13" y="3" width="46" height="55" rx="6" {T}/><rect x="19" y="9" width="34" height="13" rx="2" {V}/>'
                    + ''.join(f'<rect x="{19 + c * 12}" y="{28 + f * 9}" width="9" height="6" rx="1.5" {C}/>' for f in range(3) for c in range(3))),
    'libro': (f'<rect x="9" y="6" width="54" height="48" rx="3" {C}/><rect x="9" y="6" width="9" height="48" rx="2" {T}/>'
              f'<rect x="24" y="15" width="31" height="4" rx="1" {V}/><rect x="24" y="24" width="31" height="3" rx="1" {V} opacity=".7"/>'
              f'<rect x="24" y="31" width="22" height="3" rx="1" {V} opacity=".7"/><rect x="9" y="54" width="54" height="4" rx="1" {P}/>'),
    # --- Administrador: usuarios, roles y correo ---
    'persona': (f'<circle cx="36" cy="19" r="11" {T}/><path d="M11 58c0-15 11-24 25-24s25 9 25 24Z" {C}/>'
                f'<path d="M29 35.5 36 46l7-10.5Z" {V}/>'),
    'escudo': (f'<path d="M36 3 62 12v18c0 15-11 24-26 29C21 54 10 45 10 30V12Z" {C}/><path d="M36 3 62 12v18c0 15-11 24-26 29Z" {T} opacity=".3"/>'
               f'<path d="M24 30l9 9 16-18" style="fill:none;stroke:var(--v);stroke-width:4.5;stroke-linecap:round;stroke-linejoin:round"/>'),
    'candado': (f'<path d="M22 28v-9a14 14 0 0 1 28 0v9" style="fill:none;stroke:var(--t);stroke-width:5.5"/>'
                f'<rect x="11" y="26" width="50" height="32" rx="5" {C}/><circle cx="36" cy="39" r="5" {V}/><rect x="34" y="41" width="4" height="10" rx="1.5" {V}/>'),
    'sobre': (f'<rect x="5" y="13" width="62" height="39" rx="4" {C}/>'
              f'<path d="M5 17l31 22 31-22" style="fill:none;stroke:var(--v);stroke-width:3.2;stroke-linejoin:round;stroke-linecap:round"/>'
              f'<circle cx="60" cy="14" r="8" {P}/><circle cx="60" cy="14" r="3" {V}/>'),
    'campana': (f'<path d="M36 7c-11 0-18 8-18 19v9l-6 9h48l-6-9v-9c0-11-7-19-18-19Z" {C}/><path d="M28 49a8 8 0 0 0 16 0Z" {T}/>'
                f'<circle cx="36" cy="5" r="3.5" {T}/><path d="M27 21c3-4 6-5 9-5" style="fill:none;stroke:var(--v);stroke-width:2.4;stroke-linecap:round"/>'),
    'avion': (f'<path d="M4 28 68 5 52 55 36 40 27 53 25 38Z" {C}/><path d="M25 38 68 5 36 40Z" {T}/><path d="M36 40 27 53 25 38Z" {P}/>'),
    'reloj': (f'<circle cx="36" cy="30" r="26" {C}/><circle cx="36" cy="30" r="20" {V}/><path d="M36 15v16l10 6" {TRAZO_T}/>'
              f'<circle cx="36" cy="30" r="2.4" {T}/>'),
}

PALETAS = {
    'claro': [
        dict(c='#2f8f84', t='#1d6a62', p='#0f4f49', v='#e6f6ff'),
        dict(c='#e8a03e', t='#b8691a', p='#7a4310', v='#fff3cf'),
        dict(c='#5b86b4', t='#3d5f8a', p='#25405f', v='#e4f1ff'),
        dict(c='#ecd6a8', t='#c0583b', p='#7b3a28', v='#e4f1ff'),
        dict(c='#d86d5a', t='#a84434', p='#6e2a21', v='#fff0e6'),
    ],
    'noche': [
        dict(c='#3aa597', t='#27786d', p='#164c45', v='#ffd98a'),
        dict(c='#e8a03e', t='#b8691a', p='#7a4310', v='#ffe7a8'),
        dict(c='#6f9bd0', t='#46709f', p='#2a4a6c', v='#ffd98a'),
        dict(c='#e9dcc0', t='#c0583b', p='#7b3a28', v='#ffd98a'),
    ],
    'lejos': [dict(c='#1f485c', t='#183a4b', p='#122e3c', v='#37697f')],
}
ARBOL = {'claro': dict(c='#5fae6e', t='#3f8a4f', p='#7a5233', v='#ffffff'), 'noche': dict(c='#2f7f6a', t='#1d5a4c', p='#4b3826', v='#ffffff'),
         'lejos': dict(c='#1a4254', t='#183a4b', p='#122e3c', v='#37697f')}

# Qué se dibuja en cada módulo (símbolo, altura en px). Pocas piezas y bien separadas: es adorno, no contenido.
ESCENAS = {
    'propiedades': [('casa', 50), ('edificio', 58), ('arbol', 44), ('moderna', 48), ('casa', 46), ('arbol', 40), ('edificio', 54), ('moderna', 50)],
    'inventario': [('cama', 46), ('lampara', 50), ('sofa', 44), ('planta', 48), ('tv', 42), ('nevera', 54), ('caja', 36), ('lampara', 46)],
    'movimientos': [('moneda', 44), ('recibo', 52), ('billete', 36), ('grafico', 48), ('moneda', 38), ('tarjeta', 40), ('recibo', 48), ('billete', 34)],
    'contratos': [('documento', 52), ('llave', 36), ('sello', 46), ('carpeta', 42), ('documento', 48), ('llave', 34), ('sello', 44), ('carpeta', 40)],
    'liquidaciones': [('libro', 48), ('calculadora', 52), ('recibo', 50), ('grafico', 46), ('moneda', 40), ('libro', 44), ('calculadora', 48), ('billete', 34)],
}
ESCENAS['contable'] = ESCENAS['liquidaciones']
ESCENAS['usuarios'] = [('persona', 46), ('escudo', 48), ('llave', 36), ('persona', 44), ('candado', 44), ('escudo', 46), ('persona', 48), ('llave', 34)]
ESCENAS['correo'] = [('sobre', 40), ('campana', 48), ('avion', 40), ('sobre', 38), ('reloj', 46), ('campana', 44), ('avion', 38), ('sobre', 42)]


def _estilo(paleta):
    return ';'.join(f'--{k}:{v}' for k, v in paleta.items())


def _pieza(nombre, altura, paleta):
    return (f'<svg style="height:{altura}px;{_estilo(paleta)}" viewBox="0 0 72 60" focusable="false">'
            f'<use href="#swgi-s-{nombre}"/></svg>')


def _definiciones(nombres):
    cuerpo = ''.join(f'<symbol id="swgi-s-{n}" viewBox="0 0 72 60">{SIMBOLOS[n]}</symbol>' for n in sorted(set(nombres)))
    return f'<svg width="0" height="0" style="position:absolute" focusable="false"><defs>{cuerpo}</defs></svg>'


def _fila(piezas, tono, giro=0):
    paletas = PALETAS[tono]
    salida = []
    for i, (nombre, altura) in enumerate(piezas):
        paleta = ARBOL[tono] if nombre == 'arbol' else paletas[(i + giro) % len(paletas)]
        salida.append(_pieza(nombre, altura, paleta))
    return ''.join(salida)


NUBE = ('<svg viewBox="0 0 60 24" focusable="false"><path d="M12 22a8 8 0 0 1 1-16 11 11 0 0 1 21-2 9 9 0 0 1 14 8 7 7 0 0 1-2 10Z" '
        'style="fill:#fff"/></svg>')


def _nubes(cantidad, ancho_base):
    posiciones = [(ancho_base, 6), (int(ancho_base * .72), 18), (int(ancho_base * 1.1), 3), (int(ancho_base * .8), 13), (int(ancho_base * .95), 9)]
    return ''.join(f'<span style="--w:{w}px;--t:{t}px">{NUBE}</span>' for w, t in posiciones[:cantidad])


def franja(escena):
    """Franja delgada para la parte alta de una pantalla de módulo. Devuelve '' si la escena no existe."""
    piezas = ESCENAS.get(escena)
    if not piezas:
        return ''
    grupo = _fila(piezas, 'claro')
    return (f'<div class="swgi-casitas" data-escena="{escape(escena)}" aria-hidden="true">'
            f'{_definiciones(n for n, _ in piezas)}'
            f'<div class="swgi-nubes"><div class="swgi-nubes-pista"><div>{_nubes(4, 40)}</div><div>{_nubes(4, 40)}</div></div></div>'
            f'<div class="swgi-casitas-pista"><div>{grupo}</div><div>{grupo}</div></div></div>')


def fondo_acceso():
    """Fondo del panel azul del acceso y del registro, con dos versiones que el navegador alterna según la hora local
    (de 6:00 a 17:59 día, el resto noche): de noche, cielo con luna y estrellas y ventanas encendidas; de día, cielo claro con sol
    y nubes. Dos filas de casas (una lejana y tenue, otra cercana y viva) y árboles se deslizan en ambas."""
    cerca = [('casa', 104), ('edificio', 150), ('arbol', 92), ('moderna', 100), ('casa', 118), ('arbol', 84), ('edificio', 132), ('casa', 96),
             ('moderna', 112), ('arbol', 90)]
    lejos = [('edificio', 96), ('casa', 70), ('moderna', 72), ('edificio', 110), ('casa', 66), ('arbol', 64), ('moderna', 76), ('edificio', 90)]
    nombres = [n for n, _ in cerca + lejos]
    return (f'<div class="swgi-fondo-casas" aria-hidden="true">{_definiciones(nombres)}'
            f'<div class="swgi-fondo-luna"></div><div class="swgi-fondo-sol"></div>'
            f'<div class="swgi-fondo-nubes"><div>{_nubes(5, 120)}</div><div>{_nubes(5, 120)}</div></div>'
            f'<div class="swgi-fondo-fila lejos"><div>{_fila(lejos, "lejos")}</div><div>{_fila(lejos, "lejos")}</div></div>'
            f'<div class="swgi-fondo-fila cerca de-noche"><div>{_fila(cerca, "noche")}</div><div>{_fila(cerca, "noche")}</div></div>'
            f'<div class="swgi-fondo-fila cerca de-dia"><div>{_fila(cerca, "claro")}</div><div>{_fila(cerca, "claro")}</div></div>'
            f'<div class="swgi-fondo-suelo"></div></div>')
