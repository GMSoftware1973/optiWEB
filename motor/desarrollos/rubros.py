"""Figuras de rubro para «Cartel con figura». La superficie del dibujo es el hueco de corte."""

from shapely import affinity

import idioma
from .senales import _C, _O, _P, _R, _S, _U, _i_cafe as _cafeteria


def _panaderia():
    pan = _R(9, 9, 91, 44, 17)
    hendiduras = _U(*(_S([(x-7, 7), (x+8, 46)], 5.5, "recta") for x in (32, 51, 70)))
    pan = pan.difference(hendiduras).buffer(-1.3).buffer(1.3)
    trigo = _U(_S([(50, 52), (50, 82)], 5.5), _S([(48, 64), (40, 70)], 7), _S([(52, 65), (60, 71)], 7),
              _S([(48, 74), (42, 81)], 7), _S([(52, 74), (59, 81)], 7), _O(50, 87, 4, 8))
    return _U(pan, trigo)


def _taller_mecanico():
    llave = _U(_S([(-29, 0), (31, 0)], 12), _C(-32, 0, 13), _C(31, 0, 11))
    llave = llave.difference(_P([(-49, -6), (-33, -5), (-27, 0), (-33, 5), (-49, 6)], 1.4))
    destornillador = _U(_R(-45, -7, -16, 7, 4), _R(-18, -4, 32, 4, 2),
                       _P([(29, -4), (38, -4.5), (44, -2.8), (44, 2.8), (38, 4.5), (29, 4)], 1))
    return _U(affinity.rotate(llave, 46, origin=(0, 0)), affinity.rotate(destornillador, -46, origin=(0, 0)))


# nombre de la figura (valor guardado, en español; se muestra traducido) → dibujo
DIBUJOS = dict(zip(idioma.marcas(["Panadería", "Cafetería", "Taller mecánico"]),
                   [_panaderia, _cafeteria, _taller_mecanico]))
