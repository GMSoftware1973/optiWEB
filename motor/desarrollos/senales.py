"""Íconos para carteles (señalética): baños, prohibiciones, salida y seguridad, comercio y varios.

Cada ícono es un dibujo propio (no copia de ningún juego de pictogramas), hecho con figuras simples en una caja de
unos 100 × 100 y pensado para plasma: trazos gruesos, sin detalles chicos y con aire entre las partes. Las señales de
prohibición son íconos fijos (círculo y barra ya dibujados con su figura: decisión de Max, para no retocar nada).

Dos modos:
  - Calado: el dibujo queda hueco en la chapa. Las islas (el centro del círculo de prohibido, el interior de la taza…)
    se sostienen con puentes, con el mismo motor de Letras (`letras.con_puentes`). Sin marco sale solo el DXF (como
    Letras sin marco); con marco es la chapa del cartel entera (las 9 formas de Letras + agujeros), para el nesting.
  - Silueta: el dibujo sale como pieza suelta. Las partes separadas (la cabeza del cuerpo, el humo del cigarrillo…) se
    unen solas con una unión recta en el punto más cercano (`unir_partes`), así sale una sola pieza.

En la DEMO solo «Baños» (DEMO_GENERADORES de nesting.py); el resto es PRO.
"""
import math

from shapely import affinity

import idioma
import tema as TEMA
from .base import Generador, Param, PiezaGen, fmt, C_LINEA
from .letras import (AGUJEROS, DETALLE, ISLA_DOS, MARCOS, PUENTE_MIN, TRAZO_MIN, agujeros_marco, con_puentes, forma_marco,
                     _poligonos)

RED = 48               # segmentos por cuarto de círculo en el dibujo (al exportar se pasan a arcos: con 48 la cuerda
                       # se aparta del arco menos de 0,01 mm en un ícono de 300 mm)


# ------------------------------------------------------------------ figuras simples (unidades del dibujo, y arriba)
def _C(x, y, r):
    from shapely.geometry import Point
    return Point(x, y).buffer(r, quad_segs=RED)


def _O(x, y, rx, ry, giro=0.0):
    """Óvalo de rx × ry girado «giro» grados, hecho con dos medios círculos y dos rectas (no elipse: así al exportar
    sale con arcos exactos, como todo lo demás)."""
    r, m = min(rx, ry), max(rx, ry) - min(rx, ry)
    if m < 1e-9:
        return _C(x, y, r)
    a = math.radians(giro + (90 if ry > rx else 0))
    return _S([(x - m * math.cos(a), y - m * math.sin(a)), (x + m * math.cos(a), y + m * math.sin(a))], 2 * r)


def _R(x0, y0, x1, y1, r=0.0):
    """Rectángulo con esquinas redondeadas de radio r."""
    from shapely.geometry import LineString, box
    b = box(x0, y0, x1, y1)
    m = min(x1 - x0, y1 - y0) / 2
    if r <= 0:
        return b
    if r >= m - 1e-6:                                    # punta redonda entera (cápsula)
        if x1 - x0 >= y1 - y0:
            eje = [(x0 + m, (y0 + y1) / 2), (x1 - m, (y0 + y1) / 2)]
        else:
            eje = [((x0 + x1) / 2, y0 + m), ((x0 + x1) / 2, y1 - m)]
        if math.dist(*eje) < 1e-9:
            return _C(eje[0][0], eje[0][1], m)
        return LineString(eje).buffer(m, quad_segs=RED)
    return b.buffer(-r, join_style=2).buffer(r, quad_segs=RED)


def _P(pts, r=0.0):
    from shapely.geometry import Polygon
    p = Polygon(pts).buffer(0)
    return p if r <= 0 else p.buffer(-r, join_style=2).buffer(r, quad_segs=RED)


def _S(pts, w, punta="redonda"):
    """Trazo de ancho w por los puntos (punta redonda o recta)."""
    from shapely.geometry import LineString
    return LineString(pts).buffer(w / 2, quad_segs=RED, cap_style=1 if punta == "redonda" else 2, join_style=1)


def _arco_pts(cx, cy, r, a0, a1, n=48):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _U(*g):
    from shapely.ops import unary_union
    return unary_union([x for x in g if x is not None and not x.is_empty]).buffer(0)


def _anillo(x, y, R, r):
    return _C(x, y, R).difference(_C(x, y, r))


def _mover(g, dx=0.0, dy=0.0, k=1.0, giro=0.0, centro=(50, 50)):
    from shapely import affinity
    if giro:
        g = affinity.rotate(g, giro, origin=centro)
    if k != 1.0:
        g = affinity.scale(g, k, k, origin=centro)
    return affinity.translate(g, dx, dy)


def _flecha(cola, punta, w, largo_cab, ancho_cab):
    """Flecha recta de cola a punta: palo de ancho w + cabeza triangular."""
    dx, dy = punta[0] - cola[0], punta[1] - cola[1]
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    base = (punta[0] - ux * largo_cab, punta[1] - uy * largo_cab)
    palo = _S([cola, (base[0] + ux * 2, base[1] + uy * 2)], w, "recta")
    cab = _P([punta, (base[0] - uy * ancho_cab / 2, base[1] + ux * ancho_cab / 2),
              (base[0] + uy * ancho_cab / 2, base[1] - ux * ancho_cab / 2)])
    return _U(palo, cab)


# ------------------------------------------------------------------ pictogramas
def _figura(falda=False):
    y = 53 if falda else 46
    hombros = _S([(30, y), (30, 62), (40, 70), (60, 70), (70, 62), (70, y)], 8)
    piernas = _U(_S([(44.5, 43), (44.5, 12)], 8), _S([(55.5, 43), (55.5, 12)], 8))
    cuerpo = _P([(44, 71), (56, 71), (68, 36), (32, 36)], 2) if falda else _R(41, 37, 59, 74, 5)
    return _U(_C(50, 87, 8), hombros, piernas, cuerpo)


def _hombre():
    return _figura()


def _mujer():
    return _figura(falda=True)


def _caminante():
    cuerpo = _S([(56, 74), (47, 53)], 13)
    brazo_a = _S([(53, 69), (38, 59), (28, 65)], 7)
    brazo_b = _S([(56, 70), (68, 64), (75, 72)], 7)
    piernas = _U(_S([(47, 53), (36, 27), (25, 17)], 9), _S([(47, 53), (62, 37), (62, 16)], 10))
    return _U(_C(61, 86, 7), cuerpo, brazo_a, brazo_b, piernas)


def _prohibido(motivo, escala=0.72):
    marco = _C(50, 50, 48).difference(_C(50, 50, 39))
    barra = _S([(23, 77), (77, 23)], 8).intersection(_C(50, 50, 43))
    figura = affinity.scale(motivo, escala, escala, origin=(50, 50)).intersection(_C(50, 50, 33))
    figura = figura.difference(barra.buffer(4.4)).buffer(-1.7).buffer(1.7)
    return _U(marco, barra, *[p for p in _poligonos(figura) if p.area >= 14])


def _triangulo(f):
    borde = _P([(50, 96), (7, 17), (93, 17)], 5)
    return _U(borde.difference(borde.buffer(-8)), f)


def _i_hombre_mujer():
    return _U(_mover(_hombre(), dx=-30), _mover(_mujer(), dx=30), _R(47.5, 7, 52.5, 96, 2.5))


def _i_accesible():
    rueda = _S(_arco_pts(37, 33, 23, 96, 335), 8)
    persona = _S([(46, 66), (50, 45), (68, 45), (77, 25), (88, 25)], 8.5)
    brazo = _S([(46, 61), (55, 55), (67, 55)], 6.5)
    return _U(_C(47, 83, 8), rueda, persona, brazo)


def _i_cambiador():
    adulto = _U(_C(24, 84, 7), _S([(23, 69), (23, 41), (21, 13)], 9), _S([(24, 42), (31, 13)], 7),
               _S([(23, 64), (37, 52), (49, 52)], 7))
    bebe = _U(_C(68, 61, 6), _O(80, 47, 10, 5, -12))
    mesa = _U(_R(46, 27, 91, 35, 3), _R(62, 14, 72, 31, 3), _R(48, 9, 86, 17, 3))
    return _U(adulto, bebe, mesa)


def _i_estacionamiento():
    return _U(_R(27, 16, 42, 86, 3), _R(27, 49, 75, 86, 12).difference(_R(43, 60, 63, 75, 5)))


def _i_estacionar():
    return _prohibido(_i_estacionamiento())


def _i_fumar():
    return _prohibido(_U(_R(18, 42, 78, 51, 2.5), _S([(68, 57), (72, 61), (71, 66), (67, 71), (69, 76)], 4.8)), 1)


def _i_paso():
    return _prohibido(_caminante())


def _pata():
    palma = _P([(24, 25), (31, 45), (48, 58), (60, 56), (75, 38), (76, 22), (62, 18), (50, 24), (37, 18)], 6)
    return _U(palma, _O(21, 60, 6, 9, 20), _O(39, 74, 6, 10, 10), _O(61, 74, 6, 10, -10), _O(79, 60, 6, 9, -20))


def _i_no_mascotas():
    return _prohibido(_pata())


def _corriendo():
    return _U(_C(48, 80, 7), _S([(44, 64), (35, 47)], 11),
                 _S([(37, 49), (51, 44), (61, 29)], 8),
                 _S([(35, 48), (23, 35), (12, 39)], 8),
                 _S([(44, 63), (55, 56), (63, 63)], 6.5),
                 _S([(43, 64), (30, 66), (24, 58)], 6.5))


def _i_salida():
    puerta = _S([(64, 87), (90, 87), (90, 13), (63, 13)], 7.5)
    return _U(_corriendo(), puerta)


def _flecha_redondeada(a=(10, 50), b=(90, 50)):
    f = _flecha(a, b, 15, 29, 39)
    return f.buffer(-1.8, join_style=2).buffer(1.8)


def _i_flecha():
    return _flecha_redondeada()


def _i_flecha_45():
    return _flecha_redondeada((22, 22), (78, 78))


def _i_flecha_curva():
    cola = _S([(18, 20), (18, 40), (23, 56), (36, 66), (53, 67)], 14)
    return _U(cola, _flecha_redondeada((46, 67), (88, 67)))


def _i_extintor():
    return _U(_R(29, 14, 62, 63, 12), _R(39, 56, 52, 78, 4), _S([(33, 77), (53, 77), (64, 84)], 7),
                 _S([(48, 70), (68, 68), (77, 56), (78, 44)], 7))


def _i_primeros_auxilios():
    return _U(_R(40, 14, 60, 86), _R(14, 40, 86, 60)).buffer(-3, join_style=2).buffer(3)


def _i_reunion():
    persona = _U(_C(50, 77, 10), _R(33, 42, 67, 60, 8), _R(39, 21, 61, 50, 6))
    persona = affinity.scale(persona, 0.43, 0.43, origin=(50, 50))
    flechas = [_flecha(a, b, 6.5, 10, 15) for a, b in (((7, 89), (28, 70)), ((93, 89), (72, 70)),
                                                           ((7, 11), (28, 30)), ((93, 11), (72, 30)))]
    return _U(affinity.translate(persona, -10.5), affinity.translate(persona, 10.5), *flechas)


def _i_electrico():
    borde = _P([(50, 96), (4, 12), (96, 12)], 6)
    rayo = _P([(48, 59), (55, 59), (51, 49), (60, 49), (44, 29), (47, 42), (38, 42)], .8)
    anillo = borde.difference(borde.buffer(-8))
    return _U(anillo, rayo)


def _i_atencion():
    return _triangulo(_U(_R(47, 44, 53, 61, 2.5), _C(50, 36, 3)))


def _i_bar():
    return _U(_P([(18, 80), (82, 80), (55, 49), (45, 49)], 3), _R(46, 20, 54, 55, 3), _R(29, 16, 71, 23, 3))


def _i_cerveza():
    return _U(_R(23, 17, 66, 73, 8), _C(67, 49, 16).difference(_C(67, 49, 8)), _C(32, 73, 9), _C(47, 76, 10), _C(59, 71, 8))


def _vapor(x, y, ancho=5.8):
    return _S([(x+2.7*math.sin(2*math.pi*t/24), y+t) for t in range(25)], ancho)


def _i_cafe():
    cuerpo = _R(21, 29, 68, 60, 12).union(_R(21, 46, 68, 60, 3))
    asa = _C(69, 47, 14).difference(_C(69, 47, 7))
    cuerpo = _U(cuerpo, asa)
    plato = _R(12, 17, 85, 23, 3)
    vapores = [_vapor(x, 67) for x in (37, 52)]
    return _U(cuerpo, plato, *vapores)


def _i_restaurante():
    tenedor = _U(_R(23, 52, 51, 60, 4), _S([(37, 17), (37, 56)], 8), *[_S([(x, 56), (x, 78)], 5) for x in (25, 37, 49)])
    cuchillo = _U(_P([(69, 82), (76, 75), (80, 52), (69, 49)], 1.8), _R(69, 15, 77, 62, 3))
    return _U(tenedor, cuchillo)


def _i_parrilla():
    return _U(_P([(14, 55), (86, 55), (78, 40), (61, 33), (39, 33), (22, 40)], 3),
                 _S([(40, 41), (28, 20)], 7), _S([(60, 41), (72, 20)], 7),
                 *[_S([(x, 66), (x+3, 72), (x, 81)], 5) for x in (37, 51, 65)])


def _i_wifi():
    return _U(*[_S(_arco_pts(50, 24, r, 43, 137), 7.5) for r in (24, 39, 54)], _C(50, 25, 5))


def _i_escalera():
    escalones = _P([(11, 10), (92, 10), (92, 54), (72, 54), (72, 42), (52, 42),
                   (52, 30), (32, 30), (32, 18), (11, 18)], 1.5)
    persona = _U(_C(56, 93, 6.6), _S([(52, 78), (47, 62)], 10),
                _S([(47, 62), (42, 53), (41, 38), (46, 38)], 7),
                _S([(48, 63), (62, 61), (61, 50), (66, 50)], 7),
                _S([(51, 77), (43, 68), (35, 64)], 6),
                _S([(53, 76), (61, 69), (70, 73)], 6))
    return _U(escalones, persona)


def _i_ascensor():
    borde = _R(31, 11, 88, 89, 6).difference(_R(39, 19, 80, 81, 4))
    persona = affinity.translate(affinity.scale(_figura(), 0.57, 0.57, origin=(50, 50)), 9.5, 0)
    return _U(borde, persona, _P([(6, 61), (26, 61), (16, 74)], 1.4), _P([(6, 39), (26, 39), (16, 26)], 1.4))


# figura de Crear pieza → {nombre del ícono: dibujo}. Nombres = valores guardados (en español), se muestran traducidos
GRUPOS = idioma.marcas({
    "Baños": {"Hombre": _hombre, "Mujer": _mujer, "Hombre y mujer": _i_hombre_mujer,
              "Accesible": _i_accesible, "Cambiador de bebé": _i_cambiador},
    "Prohibiciones": {"Prohibido estacionar": _i_estacionar, "Prohibido fumar": _i_fumar,
                      "Prohibido el paso": _i_paso, "No mascotas": _i_no_mascotas},
    "Salida y seguridad": {"Salida": _i_salida, "Flecha": _i_flecha, "Flecha a 45°": _i_flecha_45,
                           "Flecha curva": _i_flecha_curva, "Extintor": _i_extintor,
                           "Primeros auxilios": _i_primeros_auxilios, "Punto de reunión": _i_reunion,
                           "Riesgo eléctrico": _i_electrico, "Atención": _i_atencion},
    "Comercio y gastronomía": {"Bar": _i_bar, "Cerveza": _i_cerveza, "Café": _i_cafe, "Restaurante": _i_restaurante,
                               "Parrilla": _i_parrilla, "WiFi": _i_wifi, "Estacionamiento": _i_estacionamiento},
    "Varios": {"Mascotas": _pata, "Escalera": _i_escalera, "Ascensor": _i_ascensor},
})
_CACHE = {}


def dibujo(nombre):
    """Superficie del ícono (shapely, unidades del dibujo) llevada a (0, 0)."""
    from shapely import affinity
    if nombre not in _CACHE:
        fn = next(g[nombre] for g in GRUPOS.values() if nombre in g)
        G = fn()
        x0, y0, _, _ = G.bounds
        _CACHE[nombre] = affinity.translate(G, -x0, -y0)
    return _CACHE[nombre]


def verificar_calado(poligonos, sin_puente, chapa=None):
    """Impide entregar contornos que dejen acero suelto después del corte."""
    from shapely.geometry import box

    huecos = _U(*poligonos)
    if chapa is None and not huecos.is_empty:
        chapa = box(*huecos.bounds).buffer(1)
    if (sin_puente or huecos.is_empty or chapa.difference(huecos).geom_type != "Polygon"
            or any(p.interiors for p in poligonos)):
        raise ValueError(idioma.trad("El calado deja islas sueltas. Ajustá el tamaño o el ancho de los puentes."))


def calado_pictograma(G, nombre, ancho, modo, espejo="Normal", giro="0°", chapa=None):
    """Da preferencia a los puentes dibujados para el aro o el triángulo, con el ancho final en mm."""
    from shapely.geometry import Polygon

    ejes = []
    if nombre in GRUPOS["Prohibiciones"] or nombre == "Riesgo eléctrico":
        componentes = _poligonos(G)
        marco = max(componentes, key=lambda p: len(p.interiors))
        islas = [Polygon(r) for r in marco.interiors]
        dos = modo == "2" or (modo == "Automático" and all(
            min(i.bounds[2] - i.bounds[0], i.bounds[3] - i.bounds[1]) >= ISLA_DOS * ancho for i in islas))
        if nombre in GRUPOS["Prohibiciones"]:
            # Los puentes salen hacia el aro. La diagonal se mantiene entera.
            for ang in ((15, 75, 195, 255) if dos else (45, 225)):
                a = math.radians(ang)
                x, y = math.cos(a), math.sin(a)
                ejes.append(((63 * x, 63 * y), (95 * x, 95 * y)))
        else:
            ejes = [((x, -101), (x, -54)) for x in ((-28, 28) if dos else (0,))]

    if ejes:
        x0, y0, x1, y1 = G.bounds
        # Las posiciones del diseño están referidas al centro de una muestra de 180 mm.
        escala = max(x1 - x0, y1 - y0) / 180
        puentes = _U(*[_S([(x * escala, y * escala) for x, y in eje], ancho + 0.002, "recta") for eje in ejes])
        if espejo == "Espejado":
            puentes = affinity.scale(puentes, -1, 1, origin=(0, 0))
        puentes = affinity.rotate(puentes, -int(str(giro).rstrip("°")), origin=(0, 0))
        puentes = affinity.translate(puentes, (x0 + x1) / 2, (y0 + y1) / 2)
        if (not any(puentes.intersects(p) for p in componentes if p is not marco)
                and len(_poligonos(puentes.intersection(marco))) == len(ejes)):
            partes = _poligonos(G.difference(puentes))
            if partes and all(not p.interiors for p in partes):
                verificar_calado(partes, 0, chapa)
                return partes, len(ejes)

    # Si la tira preferida no entra con las medidas elegidas, se buscan puentes en el resto del contorno.
    partes, n, sin = con_puentes(G, ancho, modo)
    verificar_calado(partes, sin, chapa)
    return partes, n


def unir_partes(G, w):
    """Silueta: une las partes separadas del dibujo a la más grande con una unión recta de ancho w en el punto más
    cercano (también lo que queda dentro de un hueco, como el rayo dentro del triángulo). Devuelve (pieza, uniones)."""
    from shapely.geometry import LineString
    from shapely.ops import nearest_points, unary_union
    partes = sorted(_poligonos(G), key=lambda q: -q.area)
    if not partes:
        return None, 0
    pieza, resto, n = partes[0], partes[1:], 0
    # distancia de cada parte que falta a la pieza: al sumar q y su unión, la distancia a la pieza nueva es la menor
    # entre la que tenía, la distancia a q y la distancia a la unión (no se mide de nuevo contra toda la pieza, que
    # crece: con un logo de 180 partes era lo más lento)
    dist = [pieza.distance(q) for q in resto]
    while resto:
        d, k = min((dist[k], k) for k in range(len(resto)))
        q = resto.pop(k)
        dist.pop(k)
        a, b = nearest_points(pieza, q)
        recto = _union_recta(pieza, q, d)
        if recto is not None:                            # derecha (vertical u horizontal) si no es mucho más larga
            a, b = recto
            d = a.distance(b)
        if d < 1e-6:
            puente = a.buffer(w / 2, quad_segs=8)
        else:
            ux, uy = (b.x - a.x) / d, (b.y - a.y) / d
            e = w / 2 + 0.5                              # entra un poco en cada parte
            puente = LineString([(a.x - ux * e, a.y - uy * e), (b.x + ux * e, b.y + uy * e)]).buffer(w / 2,
                                                                                                    cap_style=2)
        pieza = unary_union([pieza, q, puente])          # sin buffer(0) en cada vuelta (lento con muchas partes)
        if pieza.geom_type != "Polygon":                 # no debería pasar: se sigue con la parte más grande
            otras = sorted(_poligonos(pieza), key=lambda g: -g.area)
            pieza, resto = otras[0], resto + otras[1:]
            dist = [pieza.distance(r) for r in resto]
        else:
            dist = [min(dist[i], r.distance(q), r.distance(puente)) for i, r in enumerate(resto)]
        n += 1
    return (pieza.buffer(0) if n else pieza), n      # una sola limpieza al final, como hacía _U


def _union_recta(pieza, q, d):
    """Unión vertical u horizontal por el centro de la parte q hasta la pieza, si no pasa de 1,5 × la distancia
    mínima d (queda más prolija: la cabeza sobre el cuerpo, el punto del WiFi debajo de los arcos). (a, b) o None."""
    from shapely.geometry import LineString, Point
    c = q.centroid                                       # la línea pasa por el centro de la parte (aunque caiga afuera)
    U = pieza.union(q)
    x0, y0, x1, y1 = U.bounds
    L = (x1 - x0) + (y1 - y0) + 10
    mejor = None
    for linea in (LineString([(c.x, y0 - L), (c.x, y1 + L)]), LineString([(x0 - L, c.y), (x1 + L, c.y)])):
        hueco = linea.difference(U)
        for g in getattr(hueco, "geoms", [hueco]):
            if g.geom_type != "LineString" or g.length < 1e-9:
                continue
            e1, e2 = Point(g.coords[0]), Point(g.coords[-1])
            for a, b in ((e1, e2), (e2, e1)):
                if pieza.distance(a) < 1e-6 and q.distance(b) < 1e-6 and g.length <= 1.5 * d + 1e-6:
                    if mejor is None or g.length < mejor[0] - 1e-6:
                        mejor = (g.length, a, b)
    return None if mejor is None else (mejor[1], mejor[2])


def _fino(G, t):
    """Superficie de G más angosta que t (apertura morfológica)."""
    return G.difference(G.buffer(-t / 2, join_style=2).buffer(t / 2, join_style=2))


def _transformar(G, espejo, giro):
    from shapely import affinity
    x0, y0, x1, y1 = G.bounds
    c = ((x0 + x1) / 2, (y0 + y1) / 2)
    if espejo == "Espejado":
        G = affinity.scale(G, -1, 1, origin=c)
    g = int(str(giro).rstrip("°") or 0)
    if g:
        G = affinity.rotate(G, -g, origin=c)             # giro horario, como se lee en pantalla
    x0, y0, _, _ = G.bounds
    return affinity.translate(G, -x0, -y0)


def _con_marco(c):
    return c.get("modo", "Calado") == "Calado" and c.get("marco", "Ninguno") != "Ninguno"


def _params(nombres):
    return [
        Param("icono", "Ícono", nombres[0], unidad="", tipo="iconos", opciones=nombres, grupo="Ícono",
              ayuda="El dibujo. Cada ícono está pensado para plasma: trazos gruesos y aire entre las partes."),
        Param("modo", "Modo", "Calado", unidad="", tipo="opcion", opciones=["Calado", "Silueta"], grupo="Ícono",
              ayuda=("Calado = el dibujo queda hueco en la chapa (las islas, con puentes). Silueta = el dibujo sale "
                     "como pieza suelta (las partes separadas se unen solas).")),
        Param("tam", "Tamaño", 300, minimo=20, maximo=20000, grupo="Ícono", junto=True,
              visible=lambda c: not _con_marco(c),
              ayuda="Medida del lado más largo del ícono (ancho o alto, el mayor). El otro sale proporcional."),
        Param("espejo", "Espejo", "Normal", unidad="", tipo="opcion", opciones=["Normal", "Espejado"], grupo="Ícono",
              ayuda="Espejado = el dibujo dado vuelta de izquierda a derecha (una flecha que apunte al otro lado)."),
        Param("giro", "Giro", "0°", unidad="", tipo="opcion", opciones=["0°", "90°", "180°", "270°"], grupo="Ícono", junto=True,
              ayuda="Gira el dibujo en sentido horario (por ejemplo, una flecha hacia arriba o hacia abajo)."),
        # ---- Marco (solo calado)
        Param("marco", "Forma", "Ninguno", unidad="", tipo="iconos", opciones=MARCOS, grupo="Marco",
              visible=lambda c: c.get("modo", "Calado") == "Calado",
              ayuda=("Ninguno = solo el dibujo calado, en DXF (la chapa la armás en el CAD). Con una forma = la chapa "
                     "del cartel entera con el ícono calado, lista para el nesting.")),
        Param("marco_ancho", "Ancho", 300, minimo=50, maximo=20000, grupo="Marco", visible=_con_marco,
              etiqueta_si=lambda c: idioma.marca("Diámetro") if c.get("marco") == "Círculo" else idioma.marca("Ancho"),
              ayuda="Ancho total del cartel (en el círculo, el diámetro)."),
        Param("marco_alto", "Alto", 300, minimo=50, maximo=20000, grupo="Marco", junto=True,
              visible=lambda c: _con_marco(c) and c.get("marco") != "Círculo",
              ayuda="Alto total del cartel."),
        Param("margen", "Margen", 20, minimo=0, maximo=1000, grupo="Marco", junto=True, visible=_con_marco,
              ayuda="Distancia mínima entre el borde del cartel y el ícono."),
        Param("detalle", "Detalle", 0, minimo=0, maximo=5000, grupo="Marco", junto=True,
              etiqueta_si=lambda c: DETALLE.get(c.get("marco"), idioma.marca("Detalle")),
              visible=lambda c: _con_marco(c) and c.get("marco") not in ("Círculo", "Óvalo"),
              ayuda=("Depende de la forma, igual que en Letras para cartel: radio de las esquinas, tamaño del chaflán, "
                     "alto del arco, etc. Salvo en el rectángulo, 0 = un tamaño automático.")),
        Param("agujeros", "Agujeros", "Ninguno", junto=True, unidad="", tipo="opcion", opciones=AGUJEROS,
              grupo="Marco", visible=_con_marco,
              ayuda="Ninguno, 2 arriba (para colgar) o 4 (uno cerca de cada esquina)."),
        Param("diam_ag", "Ø agujero", 8, minimo=1, maximo=200, grupo="Marco", junto=True,
              visible=lambda c: _con_marco(c) and c.get("agujeros", "Ninguno") != "Ninguno",
              ayuda="Diámetro de los agujeros de fijación."),
        Param("dist_ag", "Al borde", 15, minimo=1, maximo=1000, grupo="Marco", junto=True,
              visible=lambda c: _con_marco(c) and c.get("agujeros", "Ninguno") != "Ninguno",
              ayuda="Del centro del agujero al borde del cartel."),
        Param("tam_m", "Tamaño", 100, unidad="%", minimo=10, maximo=100, tipo="deslizador", grupo="Marco",
              visible=_con_marco,
              ayuda="100 % = lo más grande que entra en el cartel con el margen; al lado se ve la medida en mm."),
        # ---- Puentes / uniones
        Param("puente", "Ancho", 0, minimo=0, maximo=100, grupo="Puentes",
              etiqueta_si=lambda c: (idioma.marca("Uniones") if c.get("modo") == "Silueta" else idioma.marca("Ancho")),
              ayuda=("Calado: ancho de los puentes que sostienen las islas (0 = 1,5 × espesor, mínimo 3 mm). "
                     "Silueta: ancho de las uniones entre partes separadas (0 = 2 × espesor, mínimo 5 mm).")),
        Param("n_puentes", "Por isla", "Automático", unidad="", tipo="opcion", grupo="Puentes", junto=True,
              opciones=["Automático", "1", "2"], visible=lambda c: c.get("modo", "Calado") == "Calado",
              ayuda="Automático = 2 puentes en las islas grandes y 1 en las chicas. O fijo 1 o 2."),
    ]


class Iconos(Generador):
    """Una figura del catálogo por grupo de íconos (así la DEMO puede tener solo «Baños»)."""
    categoria = "Íconos"
    usa_espesor = True
    solo_exportar = True             # calado sin marco: solo DXF (ver solo_exportar_si)
    prefijo = "Ícono"                # nombre de la pieza («Ícono Hombre»); Logo usa «Logo»
    panel_derecho = ("Marco",)       # Crear pieza: el marco arriba de la vista previa (también Logo)
    compacto = True
    valida_separacion_final = False

    def _factor_escala(self, v, ancho, alto, maximo=None):
        if maximo is not None:
            return maximo * v["tam_m"] / 100
        return v["tam"] / max(ancho, alto)

    def _ajustar_calado(self, v, espesor, G, marco=None, agujeros=()):
        return G

    def _despues_de_escalar(self, G, v):
        """Gancho con el dibujo ya en mm (Logo: quita manchas chicas y avisa la resolución). Acá no hace nada."""
        return G

    def __init__(self, id_, grupo, descripcion):
        self.id, self.nombre, self.grupo = id_, grupo, grupo
        self.descripcion = descripcion
        self.nombres = list(GRUPOS[grupo])
        self.params = _params(self.nombres)
        self.notas, self.extra, self.bloqueo = [], {}, None

    def solo_exportar_si(self, crudo):
        return crudo.get("modo", "Calado") == "Calado" and crudo.get("marco", "Ninguno") == "Ninguno"

    def resumen(self, v):
        if _con_marco(v):
            alto = v["marco_ancho"] if v["marco"] == "Círculo" else v["marco_alto"]
            return f"{idioma.trad_var(v['icono'])} {idioma.trad_var(v['marco'])} {fmt(v['marco_ancho'])} × {fmt(alto)}"
        return (f"{idioma.trad_var(v['icono'])} {fmt(v['tam'])} mm"
                + (idioma.trad(" silueta") if v["modo"] == "Silueta" else ""))

    def _dibujo(self, v):
        if v["icono"] not in self.nombres:
            raise ValueError(idioma.trad("Elegí un ícono."))
        return _transformar(dibujo(v["icono"]), v["espejo"], v["giro"])

    def generar(self, v, espesor):
        from shapely import affinity
        self.notas, self.extra, self.bloqueo = [], {}, None
        G0 = self._dibujo(v)
        if _con_marco(v):
            return self._en_marco(v, espesor, G0)
        x0, y0, x1, y1 = G0.bounds
        s = self._factor_escala(v, x1 - x0, y1 - y0)
        G = self._despues_de_escalar(affinity.scale(G0, s, s, origin=(0, 0)), v)
        if v["modo"] == "Silueta":
            return self._silueta(v, espesor, G)
        G = self._ajustar_calado(v, espesor, G)
        p = PiezaGen(f"{idioma.trad_var(self.prefijo)} {idioma.trad_var(v['icono'])}")
        n_p, wp = self._calar(v, espesor, G, p)
        gx0, gy0, gx1, gy1 = G.bounds
        self._notas_calado(v, espesor, G, n_p, wp, f"{fmt(gx1 - gx0)} × {fmt(gy1 - gy0)} mm")
        return [p]

    # ---- calado
    def _calar(self, v, espesor, G, p, chapa=None):
        """Agrega a la pieza los contornos del dibujo con puentes en las islas. Devuelve (puentes, ancho)."""
        wp = v["puente"] if v["puente"] > 0 else max(1.5 * espesor, PUENTE_MIN)
        if self.grupo in GRUPOS:
            polis, n_p = calado_pictograma(G, v["icono"], wp, v["n_puentes"], v["espejo"], v["giro"], chapa)
            sin = 0
        else:                                           # Logo comparte el generador y conserva sus avisos
            polis, n_p, sin = con_puentes(G, wp, v["n_puentes"])
        for q in sorted(polis, key=lambda q: (q.bounds[0], q.bounds[1])):
            p.poly([(round(x, 4), round(y, 4)) for x, y in list(q.exterior.coords)[:-1]])
            for r in q.interiors:
                p.poly([(round(x, 4), round(y, 4)) for x, y in list(r.coords)[:-1]])
        self._sin = sin
        return n_p, wp

    def _notas_calado(self, v, espesor, G, n_p, wp, medida):
        self.notas.append(f"{idioma.trad_var(v['icono'])} · {medida} · "
                          + (idioma.trad_n("{n} puente de {w} mm", "{n} puentes de {w} mm", n_p, w=fmt(wp)) if n_p
                             else idioma.trad("sin islas (no lleva puentes)")))
        if self._sin:
            self.notas.append(idioma.trad("⚠ {sin} isla(s) quedaron sin puente: revisalas en el CAD.", sin=self._sin))
        t_hueco = max(espesor, TRAZO_MIN)
        if _fino(G, t_hueco).area > 0.02 * G.area:
            self.notas.append(idioma.trad("⚠ Hay partes del dibujo de menos de {t_hueco} mm: la plasma puede no resolverlas. Agrandá el ícono.", t_hueco=fmt(t_hueco)))
        if not self.valida_separacion_final:
            from shapely.geometry import box
            nervio = max(2 * espesor, 5.0)
            x0, y0, x1, y1 = G.bounds
            chapa = box(x0 - 2 * nervio, y0 - 2 * nervio, x1 + 2 * nervio, y1 + 2 * nervio).difference(G)
            if _fino(chapa, 0.95 * nervio).area > 0.01 * G.area:
                self.notas.append(idioma.trad("⚠ La chapa entre partes del dibujo queda de menos de {nervio} mm (2 × espesor, mínimo 5): puede deformarse o cortarse. Agrandá el ícono.", nervio=fmt(nervio)))
        if wp < espesor:
            self.notas.append(idioma.trad("⚠ El puente ({wp} mm) es más fino que la chapa ({espesor} mm): puede deformarse o cortarse.", wp=fmt(wp), espesor=fmt(espesor)))

    # ---- silueta
    def _silueta(self, v, espesor, G):
        nervio = max(2 * espesor, 5.0)
        wu = v["puente"] if v["puente"] > 0 else nervio
        pieza, n = unir_partes(G, wu)
        p = PiezaGen(f"{idioma.trad_var(self.prefijo)} {idioma.trad_var(v['icono'])}")
        p.poly([(round(x, 4), round(y, 4)) for x, y in list(pieza.exterior.coords)[:-1]])
        for r in pieza.interiors:
            p.poly([(round(x, 4), round(y, 4)) for x, y in list(r.coords)[:-1]])
        x0, y0, x1, y1 = pieza.bounds
        txt = idioma.trad("{icono} · {a} × {b} mm · silueta", icono=idioma.trad_var(v['icono']), a=fmt(x1 - x0),
                          b=fmt(y1 - y0))
        if n:
            txt += " · " + idioma.trad_n("{n} unión de {w} mm", "{n} uniones de {w} mm", n, w=fmt(wu))
        self.notas.append(txt)
        if not self.valida_separacion_final and _fino(pieza, 0.95 * nervio).area > 0.01 * pieza.area:
            self.notas.append(idioma.trad("⚠ Hay partes de la pieza de menos de {nervio} mm (2 × espesor, mínimo 5): pueden deformarse o cortarse. Agrandá el ícono.", nervio=fmt(nervio)))
        from shapely.geometry import Polygon
        t_hueco = max(espesor, TRAZO_MIN)
        huecos = [Polygon(r) for r in pieza.interiors]
        if any(_fino(h, t_hueco).area > 0.02 * h.area for h in huecos):
            self.notas.append(idioma.trad("⚠ Hay huecos de menos de {t_hueco} mm: la plasma puede no resolverlos.", t_hueco=fmt(t_hueco)))
        if wu < espesor:
            self.notas.append(idioma.trad("⚠ La unión ({wu} mm) es más fina que la chapa ({espesor} mm).", wu=fmt(wu), espesor=fmt(espesor)))
        return [p]

    # ---- cartel con marco
    def _en_marco(self, v, espesor, G0):
        from shapely import affinity
        from shapely.geometry import Point
        from shapely.prepared import prep
        W = v["marco_ancho"]
        H = W if v["marco"] == "Círculo" else v["marco_alto"]
        F = forma_marco(v["marco"], W, H, v["detalle"])
        if not F.is_valid or F.is_empty:
            raise ValueError(idioma.trad("Con esas medidas el marco no se puede armar: revisá el tamaño del detalle."))
        centros = agujeros_marco(F, v["agujeros"], v["diam_ag"], v["dist_ag"])
        A = F.buffer(-v["margen"])
        for c in centros:
            A = A.difference(Point(c).buffer(v["diam_ag"] / 2 + max(v["margen"], 3)))
        if A.is_empty:
            raise ValueError(idioma.trad("No queda lugar para el ícono: bajá el margen o los agujeros."))
        if A.geom_type != "Polygon":
            A = max(A.geoms, key=lambda g: g.area)
        PA = prep(A)
        ax0, ay0, ax1, ay1 = A.bounds
        cx, cy = (ax0 + ax1) / 2, (ay0 + ay1) / 2
        gx, gy = G0.bounds[2], G0.bounds[3]

        def puesto(k):
            return affinity.translate(affinity.scale(G0, k, k, origin=(0, 0)), cx - gx * k / 2, cy - gy * k / 2)

        hi = min((ax1 - ax0) / gx, (ay1 - ay0) / gy)
        lo = 0.0
        if PA.contains(puesto(hi)):
            lo = hi
        else:
            for _ in range(30):
                m = (lo + hi) / 2
                if PA.contains(puesto(m)):
                    lo = m
                else:
                    hi = m
        if lo <= 0:
            raise ValueError(idioma.trad("El ícono no entra en el marco: bajá el margen."))
        k = self._factor_escala(v, gx, gy, lo)
        G = self._despues_de_escalar(puesto(k), v)
        self.extra["tam_m"] = f"{fmt(max(gx, gy) * k)} mm"
        p = PiezaGen(idioma.trad("Cartel {icono}", icono=idioma.trad_var(v['icono'])))
        p.poly([(round(x, 4), round(y, 4)) for x, y in list(F.exterior.coords)[:-1]])
        for c in centros:
            p.circle(round(c[0], 4), round(c[1], 4), v["diam_ag"] / 2)
        agujeros = [_C(*c, v["diam_ag"] / 2) for c in centros]
        chapa = F.difference(_U(*agujeros)) if agujeros else F
        G = self._ajustar_calado(v, espesor, G, F, agujeros)
        n_p, wp = self._calar(v, espesor, G, p, chapa)
        self._notas_calado(v, espesor, G, n_p, wp, idioma.trad("marco {W} × {H} mm, ícono {a} × {b} mm", W=fmt(W),
                                                               H=fmt(H), a=fmt(gx * k), b=fmt(gy * k)))
        if any(Point(c).buffer(v["diam_ag"] / 2).intersects(G) for c in centros):
            self.notas.append(idioma.trad("⚠ Un agujero pisa el ícono."))
        return [p]

    # ---- dibujos de la interfaz
    def icono_opcion(self, clave, opcion, cv, w, h):
        if clave == "icono":
            dibujar(cv, dibujo(opcion), w, h)
            return
        if opcion == "Ninguno":
            dibujar(cv, dibujo(self.nombres[0]), w, h, pad=8)
            return
        from .letras import Letras
        Letras().icono_opcion(clave, opcion, cv, w, h)

    def icono(self, cv, w, h):
        dibujar(cv, dibujo(self.nombres[0]), w, h)


def dibujar(cv, G, w, h, pad=4, color=C_LINEA, fondo=TEMA.MINIATURA_FONDO):
    """Dibuja la superficie G (shapely) centrada en un tk.Canvas de w × h: relleno oscuro, huecos del color de fondo."""
    x0, y0, x1, y1 = G.bounds
    k = min((w - 2 * pad) / max(x1 - x0, 1e-9), (h - 2 * pad) / max(y1 - y0, 1e-9))
    ox, oy = (w - (x1 - x0) * k) / 2, (h - (y1 - y0) * k) / 2

    def pts(cs):
        return [c for x, y in cs for c in (ox + (x - x0) * k, h - oy - (y - y0) * k)]

    for q in _poligonos(G):
        cv.create_polygon(*pts(q.exterior.coords), fill=color, outline="")
        for r in q.interiors:
            cv.create_polygon(*pts(r.coords), fill=fondo, outline="")


GENERADORES = [
    Iconos("iconos_banos", "Baños",
           "Íconos de baño (hombre, mujer, los dos, accesible y cambiador de bebé), calados en la chapa o como "
           "pieza suelta, con o sin el cartel alrededor."),
    Iconos("iconos_prohibicion", "Prohibiciones",
           "Señales de prohibición ya armadas (círculo y barra con su figura): estacionar, fumar, paso y mascotas."),
    Iconos("iconos_seguridad", "Salida y seguridad",
           "Salida, flechas, extintor, primeros auxilios, punto de reunión, riesgo eléctrico y atención."),
    Iconos("iconos_comercio", "Comercio y gastronomía",
           "Bar, cerveza, café, restaurante, parrilla, WiFi y estacionamiento."),
    Iconos("iconos_varios", "Varios", "Mascotas, escalera y ascensor."),
]
