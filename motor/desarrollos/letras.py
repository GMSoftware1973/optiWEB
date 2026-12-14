"""Letras para calar en chapa (cartel): una línea de texto → contornos de corte con puentes.

El usuario da el texto, la fuente y el ANCHO total en mm; el programa busca el tamaño de letra. Cada isla
(el centro de la O, A, B, D, P, R, 0, 4, 6, 8, 9, la «e», etc.) queda unida a la chapa con puentes, así no se
cae al calar el texto. Sale solo como DXF (el cartel se arma en el CAD): una letra con puentes cortada como pieza
suelta saldría partida, por eso esta figura no se agrega al nesting.

Fuentes: 6 de licencia libre (SIL OFL 1.1) en la carpeta fuentes/ (licencias al lado de cada .ttf).
Montserrat ExtraBold es una instancia estática (peso 800) de la Montserrat variable de Google Fonts.
"""
import math
import os
import sys
from functools import lru_cache

import idioma
import tema as TEMA
from .base import Generador, Param, PiezaGen, fmt, C_CUERPO, C_LINEA

FUENTES = {                                   # nombre en pantalla → archivo en fuentes/
    "Anton": "Anton-Regular.ttf",
    "Bebas Neue": "BebasNeue-Regular.ttf",
    "Archivo Black": "ArchivoBlack-Regular.ttf",
    "Montserrat ExtraBold": "Montserrat-ExtraBold.ttf",
    "Alfa Slab One": "AlfaSlabOne-Regular.ttf",
    "Pacifico": "Pacifico-Regular.ttf",
}
SEG_MM = 1.0           # largo máximo de cada tramo al aproximar las curvas (después se pasan a arcos al exportar)
PUENTE_MIN = 3.0       # puente automático: 1,5 × espesor, nunca menos de esto (mm)
TRAZO_MIN = 3.0        # aviso si hay partes del trazo más finas que max(espesor, esto) (mm)
ISLA_DOS = 6.0         # «Automático»: 2 puentes si la isla mide al menos esto × el ancho del puente en los dos sentidos
TOL = 1e-4             # mm


def carpeta_fuentes():
    """fuentes/ junto al programa (o dentro del ejecutable compilado)."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "fuentes")


@lru_cache(maxsize=None)
def _fuente(nombre):
    from fontTools.ttLib import TTFont
    ruta = os.path.join(carpeta_fuentes(), FUENTES[nombre])
    if not os.path.exists(ruta):
        raise ValueError(idioma.trad("No se encuentra la fuente «{nombre}» ({v1}).", nombre=nombre, v1=FUENTES[nombre]))
    f = TTFont(ruta)
    alto_may = getattr(f["OS/2"], "sCapHeight", 0) or 0
    return f, f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm, f["hmtx"], alto_may


def _pen(gs, paso):
    """Pen que aproxima las curvas con tramos de largo ≤ paso (unidades de la fuente). anillos = contornos cerrados."""
    from fontTools.pens.basePen import BasePen

    class Pen(BasePen):
        def __init__(self):
            super().__init__(gs)
            self.anillos, self.act = [], None

        def _moveTo(self, p):
            self.act = [p]

        def _lineTo(self, p):
            self.act.append(p)

        def _curveToOne(self, p1, p2, p3):
            p0 = self._getCurrentPoint()
            n = max(2, min(200, math.ceil((math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3)) / paso)))
            for i in range(1, n + 1):
                t = i / n
                a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
                self.act.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                                 a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))

        def _qCurveToOne(self, p1, p2):
            p0 = self._getCurrentPoint()
            n = max(2, min(200, math.ceil((math.dist(p0, p1) + math.dist(p1, p2)) / paso)))
            for i in range(1, n + 1):
                t = i / n
                a, b, c = (1 - t) ** 2, 2 * t * (1 - t), t * t
                self.act.append((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]))

        def _closePath(self):
            if self.act and len(self.act) >= 3:
                self.anillos.append(self.act)
            self.act = None

        def _endPath(self):                          # contorno abierto: no encierra nada
            self.act = None

    return Pen()


def _contornos(texto, fuente, paso, espaciado):
    """Anillos del texto en unidades de la fuente (las letras una al lado de la otra, con su avance + espaciado)
    y los caracteres que la fuente no tiene."""
    _, gs, cmap, upem, hmtx, _ = _fuente(fuente)
    x, anillos, faltan = 0.0, [], []
    for ch in texto:
        gn = cmap.get(ord(ch))
        if gn is None:
            if not ch.isspace():
                faltan.append(ch)
            gn = cmap.get(32)
            x += (hmtx[gn][0] if gn else upem * 0.3) + espaciado
            continue
        pen = _pen(gs, paso)
        gs[gn].draw(pen)
        anillos += [[(px + x, py) for px, py in r] for r in pen.anillos]
        x += hmtx[gn][0] + espaciado
    return anillos, faltan


def _vueltas(anillo, xy, caja):
    """Número de vueltas de un anillo alrededor del punto (regla de relleno «distinto de cero» de TrueType)."""
    x, y = xy
    if not (caja[0] <= x <= caja[2] and caja[1] <= y <= caja[3]):
        return 0
    w, n = 0, len(anillo)
    for i in range(n):
        x1, y1 = anillo[i]
        x2, y2 = anillo[(i + 1) % n]
        if y1 <= y:
            if y2 > y and (x2 - x1) * (y - y1) - (x - x1) * (y2 - y1) > 0:
                w += 1
        elif y2 <= y and (x2 - x1) * (y - y1) - (x - x1) * (y2 - y1) < 0:
            w -= 1
    return w


def _relleno(anillos):
    """Superficie de las letras: caras de todos los contornos cruzados entre sí con vueltas ≠ 0. Resuelve los
    contornos que se pisan (fuentes variables, letras enlazadas como en Pacifico) igual que la fuente."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    if not anillos:
        return None
    lineas = unary_union([LineString(list(r) + [r[0]]) for r in anillos])
    cajas = [(min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r))
             for r in anillos]
    llenas = []
    for cara in polygonize(lineas):
        if cara.area <= 0:
            continue
        q = cara.representative_point()
        if sum(_vueltas(r, (q.x, q.y), c) for r, c in zip(anillos, cajas)) != 0:
            llenas.append(cara)
    if not llenas:
        return None
    return unary_union(llenas).buffer(0)


def _poligonos(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon" and not p.is_empty]


DIRS = ((0, 1), (0, -1), (1, 0), (-1, 0))


def _candidatos(P, w):
    """Puentes posibles de cada isla (hueco de P): por cada dirección (arriba, abajo, derecha, izquierda) y
    3 posiciones a lo ancho del hueco, el pedazo de trazo que cruza una tira de ancho w desde el borde del hueco.
    Devuelve [(costo, isla, destino, region, dir)]; destino 0 = afuera de la letra, j = otra isla."""
    from shapely.geometry import LineString, Point, Polygon
    huecos = [Polygon(r) for r in P.interiors]
    x0, y0, x1, y1 = P.bounds
    L = 2 * ((x1 - x0) + (y1 - y0)) + 10
    out = []
    for h, H in enumerate(huecos, 1):
        hx0, hy0, hx1, hy1 = H.bounds
        for d in DIRS:
            for f in (0.3, 0.5, 0.7):
                if d[0] == 0:
                    x = hx0 + f * (hx1 - hx0)
                    linea = LineString([(x, hy0 - 1), (x, hy1 + 1)])
                else:
                    y = hy0 + f * (hy1 - hy0)
                    linea = LineString([(hx0 - 1, y), (hx1 + 1, y)])
                s = linea.intersection(H)
                segs = [g for g in getattr(s, "geoms", [s]) if g.geom_type == "LineString" and g.length > TOL]
                if not segs:
                    continue
                seg = max(segs, key=lambda g: g.length)
                # punto del borde del hueco en la dirección d (el extremo de ese tramo del lado de d)
                (ax, ay), (bx, by) = seg.coords[0], seg.coords[-1]
                a = (ax, ay) if (ax - bx) * d[0] + (ay - by) * d[1] > 0 else (bx, by)
                atras = min(w, seg.length / 2)               # la tira arranca un poco adentro del hueco
                ini = (a[0] - d[0] * atras, a[1] - d[1] * atras)
                tira = LineString([ini, (a[0] + d[0] * L, a[1] + d[1] * L)]).buffer(w / 2, cap_style=2)
                partes = _poligonos(tira.intersection(P))
                pa = Point(a)
                toca = [g for g in partes if g.distance(pa) < 1e-3]
                if not toca:
                    continue
                reg = toca[0]
                # salida: el punto más lejano de la región sobre el eje de la tira
                eje = LineString([a, (a[0] + d[0] * L, a[1] + d[1] * L)]).intersection(reg)
                tramos = [g for g in getattr(eje, "geoms", [eje]) if g.geom_type == "LineString"]
                if not tramos:
                    continue
                tr = min(tramos, key=lambda g: g.distance(pa))
                b = max((Point(c) for c in tr.coords), key=lambda q: q.distance(pa))
                largo = b.distance(pa)
                if P.exterior.distance(b) < 1e-3:
                    destino = 0
                else:
                    cerca = [(Polygon(r).exterior.distance(b), j) for j, r in enumerate(P.interiors, 1) if j != h]
                    if not cerca or min(cerca)[0] > 1e-3:
                        continue
                    destino = min(cerca)[1]
                costo = largo * (1.0 if d[0] == 0 else 1.1)  # a igual trazo, puentes verticales (estilo stencil)
                out.append((costo, h, destino, reg, d))
    return out, huecos


def _elegir(cands, huecos, w, modo):
    """Puentes que dejan cada isla unida a la chapa: árbol de costo mínimo (islas + afuera), y si corresponde un
    segundo puente por isla del lado opuesto. Devuelve (regiones, islas sin puente)."""
    padre = list(range(len(huecos) + 1))

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    elegidos = []
    for c in sorted(cands, key=lambda c: c[0]):
        ra, rb = raiz(c[1]), raiz(c[2])
        if ra != rb:
            padre[ra] = rb
            elegidos.append(c)
    sueltas = [h for h in range(1, len(huecos) + 1) if raiz(h) != raiz(0)]
    extra = []
    for h, H in enumerate(huecos, 1):
        hx0, hy0, hx1, hy1 = H.bounds
        dos = modo == "2" or (modo == "Automático" and min(hx1 - hx0, hy1 - hy0) >= ISLA_DOS * w)
        if not dos:
            continue
        propias = [c for c in elegidos if c[1] == h] + [(c[0], c[2], c[1], c[3], (-c[4][0], -c[4][1]))
                                                         for c in elegidos if c[2] == h]
        if not propias or len(propias) >= 2:
            continue
        d0 = propias[0][4]
        mias = [c for c in cands if c[1] == h]
        opuesto = [c for c in mias if c[4] == (-d0[0], -d0[1])]
        otro = opuesto or [c for c in mias if c[4] != d0]
        if otro:
            extra.append(min(otro, key=lambda c: c[0]))
    return [c[3] for c in elegidos + extra], sueltas


def con_puentes(G, w, modo="Automático"):
    """G (superficie de las letras, mm) → (polígonos sin islas, cantidad de puentes, islas que no se pudieron unir)."""
    from shapely.ops import unary_union
    salida, n_puentes, sin_puente = [], 0, 0
    pendientes = _poligonos(G)
    for _ in range(4):                               # por si una isla queda dentro de otra (se repasa)
        siguientes = []
        for P in pendientes:
            if not P.interiors:
                salida.append(P)
                continue
            cands, huecos = _candidatos(P, w)
            regiones, sueltas = _elegir(cands, huecos, w, modo)
            if not regiones:
                sin_puente += len(huecos)
                salida.append(P)
                continue
            n_puentes += len(regiones)
            R = P.difference(unary_union([r.buffer(0.001, join_style=2) for r in regiones]))
            siguientes += [q for q in _poligonos(R) if q.area > 0.05]
        pendientes = siguientes
        if not pendientes:
            break
    for P in pendientes:                             # lo que quedó sin resolver después de las pasadas
        sin_puente += len(P.interiors)
        salida.append(P)
    return salida, n_puentes, sin_puente


def _texto_limpio(t):
    return " ".join(str(t).split())


# ------------------------------------------------------------------ marco del cartel
# opciones = valores guardados (en español); se muestran traducidas (idioma.marcas / trad_var)
MARCOS = idioma.marcas(["Ninguno", "Rectángulo", "Esquinas invertidas", "Esquinas en chaflán", "Arco arriba", "Ticket",
                        "Hexágono alargado", "Escudo", "Círculo", "Óvalo"])
AGUJEROS = idioma.marcas(["Ninguno", "2 arriba (para colgar)", "4"])
def _G_LINEA1(c):
    """Título de la sección del texto: «Texto» sin marco, «Línea 1» con marco (la misma función en sus campos)."""
    return idioma.marca("Texto") if c.get("marco", "Ninguno") == "Ninguno" else idioma.marca("Línea 1")


DETALLE = idioma.marcas({                            # rótulo del «tamaño del detalle» según la forma
    # rótulos cortos (23-nov, pedido de Max): el «0 = automático / vivas» lo explica la ayuda
    "Rectángulo": "Radio",
    "Esquinas invertidas": "Radio",
    "Esquinas en chaflán": "Chaflán",
    "Arco arriba": "Alto del arco",
    "Ticket": "Curva de los lados",
    "Hexágono alargado": "Largo de las puntas",
    "Escudo": "Alto de la punta",
})
GAP_LINEAS = 0.3       # separación entre la línea 1 y la 2: 0,3 × el alto de la línea más baja
FONDOS = idioma.marcas(["Liso", "Calado"])


def _calado(c):
    """Fondo calado (solo con marco): se ven los datos del patrón."""
    return c.get("marco", "Ninguno") != "Ninguno" and c.get("fondo", "Liso") == "Calado"


def _cal_org(c):
    return _calado(c) and c.get("patron", "Orgánico") == "Orgánico"


def _cal_geo(c):
    return _calado(c) and c.get("patron", "Orgánico") == "Geométrico"


def _bezier(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def forma_marco(marco, W, H, d=0.0):
    """Contorno del cartel (shapely Polygon) con la esquina inferior izquierda en (0, 0), W × H (círculo: Ø W).
    d = «tamaño del detalle» (mm); 0 = automático. Cada forma lo usa a su manera (ver DETALLE)."""
    from shapely.geometry import Point, Polygon, box
    from shapely.ops import unary_union
    from shapely import affinity
    m = min(W, H)
    if marco == "Rectángulo":                        # d = radio de las esquinas (0 = esquinas vivas)
        r = min(d, m / 2 - 0.01)
        R = box(0, 0, W, H)
        return R if r <= 0 else R.buffer(-r, join_style=2).buffer(r, quad_segs=16)
    if marco == "Esquinas invertidas":               # d = radio de la esquina hacia adentro
        r = min(d or 0.12 * m, m / 2 - 0.01)
        return box(0, 0, W, H).difference(unary_union([Point(x, y).buffer(r, quad_segs=16)
                                                       for x in (0, W) for y in (0, H)]))
    if marco == "Esquinas en chaflán":               # d = tamaño del corte a 45°
        c = min(d or 0.12 * m, m / 2 - 0.01)
        return Polygon([(c, 0), (W - c, 0), (W, c), (W, H - c), (W - c, H), (c, H), (0, H - c), (0, c)])
    if marco == "Arco arriba":                       # d = alto del arco (0 = medio círculo si entra)
        f = min(d or min(W / 2, 0.45 * H), H - 0.01)
        arco = [(W / 2 + W / 2 * math.cos(math.pi * i / 64), H - f + f * math.sin(math.pi * i / 64))
                for i in range(65)]
        return Polygon([(0, 0), (W, 0)] + arco)
    if marco == "Ticket":                            # d = profundidad de los lados curvos hacia adentro
        p = min(d or 0.06 * W, W / 4)
        izq = [(p * math.sin(math.pi * i / 32), H - H * i / 32) for i in range(33)]
        der = [(W - p * math.sin(math.pi * i / 32), H * i / 32) for i in range(33)]
        return Polygon(der + izq).buffer(0)
    if marco == "Hexágono alargado":                 # d = largo de las puntas de los costados
        p = min(d or 0.29 * H, W / 2 - 0.01)
        return Polygon([(p, 0), (W - p, 0), (W, H / 2), (W - p, H), (p, H), (0, H / 2)])
    if marco == "Escudo":                            # d = alto de la parte curva hasta la punta
        c = min(d or 0.5 * H, H - 0.01)
        # la curva llega a la punta inclinada (no horizontal), así el escudo termina en punta
        izq = _bezier((0, c), (0, 0.45 * c), (0.28 * W, 0.22 * c), (W / 2, 0))
        der = [(W - x, y) for x, y in reversed(izq)]
        return Polygon([(0, H)] + izq + der[1:] + [(W, H)])
    if marco == "Círculo":
        return Point(W / 2, W / 2).buffer(W / 2, quad_segs=64)
    if marco == "Óvalo":
        elipse = affinity.scale(Point(0, 0).buffer(1, quad_segs=64), W / 2, H / 2, origin=(0, 0))
        return affinity.translate(elipse, W / 2, H / 2)
    raise ValueError(idioma.trad("Marco desconocido: {marco}", marco=marco))


def agujeros_marco(F, tipo, diam, dist):
    """Centros de los agujeros de fijación: los vértices de la caja del cartel (los 2 de arriba o los 4) llevados
    al punto más cercano del contorno metido «dist» hacia adentro (en el círculo quedan a 45°)."""
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    if tipo == "Ninguno":
        return []
    x0, y0, x1, y1 = F.bounds
    adentro = F.buffer(-dist)
    if adentro.is_empty:
        raise ValueError(idioma.trad("Los agujeros no entran: bajá la distancia al borde."))
    borde = adentro.exterior if adentro.geom_type == "Polygon" else max(adentro.geoms, key=lambda g: g.area).exterior
    esquinas = [(x0, y1), (x1, y1)] + ([(x0, y0), (x1, y0)] if tipo == "4" else [])
    out = []
    for e in esquinas:
        q = nearest_points(borde, Point(e))[0]
        out.append((q.x, q.y))
    for c in out:
        if not F.buffer(-0.5).contains(Point(c).buffer(diam / 2)):
            raise ValueError(idioma.trad("Los agujeros no entran en el marco: achicá el diámetro o cambiá la distancia."))
    return out


def _cajas(lineas, s, gap):
    """Tamaños (ancho, alto) en mm de las líneas a la escala s (lista, una por línea)."""
    return [(w * k, h * k) for (w, h), k in zip(lineas, s)]


def ubicar(A, xc, tams, gap):
    """Base del bloque de líneas (y de abajo de la última) para que todas las cajas, centradas en xc y apiladas
    (la 1.ª arriba) con «gap» entre ellas, entren en A. Devuelve y o None. Prueba 120 alturas y se queda con el
    medio del tramo más largo que entra (centrado en lo que se puede)."""
    from shapely.geometry import box
    from shapely.prepared import prep
    PA = prep(A)
    _, ay0, _, ay1 = A.bounds
    alto = sum(h for _, h in tams) + gap * (len(tams) - 1)
    if alto > ay1 - ay0:
        return None
    n = 120
    buenos = []
    for i in range(n + 1):
        yb = ay0 + (ay1 - ay0 - alto) * i / n
        y, ok = yb + alto, True
        for w, h in tams:                            # de arriba hacia abajo
            if not PA.contains(box(xc - w / 2, y - h, xc + w / 2, y)):
                ok = False
                break
            y -= h + gap
        buenos.append(yb if ok else None)
    tramos, act = [], []
    for b in buenos:
        if b is None:
            if act:
                tramos.append(act)
            act = []
        else:
            act.append(b)
    if act:
        tramos.append(act)
    if not tramos:
        return None
    t = max(tramos, key=len)
    return (t[0] + t[-1]) / 2


def escala_max(A, xc, lineas, i, otras=None):
    """Escala (mm por unidad de la fuente) más grande con la que la línea i entra sola en A."""
    w, h = lineas[i]
    _, ay0, _, ay1 = A.bounds
    ax0, _, ax1, _ = A.bounds
    hi = min((ax1 - ax0) / w, (ay1 - ay0) / h)
    lo = 0.0
    if ubicar(A, xc, [(w * hi, h * hi)], 0) is not None:
        return hi
    for _ in range(30):
        m = (lo + hi) / 2
        if ubicar(A, xc, [(w * m, h * m)], 0) is not None:
            lo = m
        else:
            hi = m
    return lo


class Letras(Generador):
    datos_en_pie = True               # Crear pieza muestra sus datos (alto de letra / huecos, peso) debajo de la vista
    panel_derecho = ("Marco",)        # Crear pieza: el marco arriba de la vista previa
    compacto = True                   # rótulo al lado del texto y de los deslizadores
    id = "letras"
    nombre = "Letras para cartel"
    categoria = "Letras y carteles"
    descripcion = ("Texto para calar en chapa, con puentes en las islas (O, A, B, D, P, R, 0…) para que no se "
                   "caigan. Sin marco: das el ancho total y sale en DXF para armar el cartel en el CAD. Con marco: "
                   "el cartel entero (chapa, 1 o 2 líneas y agujeros), listo para el nesting.")
    usa_espesor = True
    solo_exportar = True             # sin marco: sin «Agregar al nesting» (ver solo_exportar_si)
    ayuda_espesor = "Por defecto, el del material elegido. Se usa para el puente automático y el aviso de trazo fino."
    params = [
        # ---- Marco
        Param("marco", "Forma", "Ninguno", unidad="", tipo="iconos", opciones=MARCOS, grupo="Marco",
              ayuda=("Ninguno = solo las letras, sueltas, en DXF (el cartel lo armás en el CAD). Con una forma = "
                     "la chapa del cartel entera, con las letras caladas, lista para el nesting.")),
        Param("marco_ancho", "Ancho", 800, minimo=50, maximo=20000, grupo="Marco",
              etiqueta_si=lambda c: idioma.marca("Diámetro") if c.get("marco") == "Círculo" else idioma.marca("Ancho"),
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno",
              ayuda="Ancho total del cartel (en el círculo, el diámetro)."),
        Param("marco_alto", "Alto", 400, minimo=50, maximo=20000, grupo="Marco", junto=True,
              visible=lambda c: c.get("marco", "Ninguno") not in ("Ninguno", "Círculo"),
              ayuda="Alto total del cartel."),
        Param("margen", "Margen", 20, minimo=0, maximo=1000, grupo="Marco", junto=True,
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno",
              ayuda="Distancia mínima entre el borde del cartel y las letras."),
        Param("detalle", "Detalle", 0, minimo=0, maximo=5000, grupo="Marco", junto=True,
              ayuda=("Depende de la forma: rectángulo = radio de las esquinas (0 = vivas); esquinas invertidas o "
                     "en chaflán = tamaño de la esquina; arco arriba = alto del arco; ticket = cuánto entran los "
                     "lados curvos; hexágono = largo de las puntas; escudo = alto de la parte curva. Salvo en el "
                     "rectángulo, 0 = un tamaño automático."),
              etiqueta_si=lambda c: DETALLE.get(c.get("marco"), idioma.marca("Detalle")),
              visible=lambda c: c.get("marco", "Ninguno") not in ("Ninguno", "Círculo", "Óvalo")),
        Param("agujeros", "Agujeros", "Ninguno", junto=True, unidad="", tipo="opcion", opciones=AGUJEROS,
              grupo="Marco", visible=lambda c: c.get("marco", "Ninguno") != "Ninguno",
              ayuda="Ninguno, 2 arriba (para colgar) o 4 (uno cerca de cada esquina)."),
        Param("diam_ag", "Ø agujero", 8, minimo=1, maximo=200, grupo="Marco", junto=True,
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno" and c.get("agujeros", "Ninguno") != "Ninguno",
              ayuda="Diámetro de los agujeros de fijación."),
        Param("dist_ag", "Al borde", 15, minimo=1, maximo=1000, grupo="Marco", junto=True,
              ayuda="Del centro del agujero al borde del cartel.",
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno" and c.get("agujeros", "Ninguno") != "Ninguno"),
        # ---- Texto / Línea 1
        Param("texto", "Texto", "TALLER", unidad="", tipo="texto",
              grupo=_G_LINEA1,
              ayuda=("Lo que se escribe. Sin marco va una sola línea: para más, generá cada línea por separado. "
                     "Con marco, esta es la línea de arriba.")),
        Param("fuente", "Fuente", "Anton", unidad="", tipo="opcion", opciones=list(FUENTES), grupo=_G_LINEA1,
              ayuda="Tipo de letra (6 incluidas, gratuitas para uso comercial)."),
        Param("espaciado", "Espaciado", 0, unidad="%", minimo=-10, maximo=100, grupo=_G_LINEA1, junto=True,
              ayuda=("Aire extra entre letras, en % del cuerpo de la letra. 0 = el de la fuente; negativo = más "
                     "juntas.")),
        Param("ancho", "Ancho del texto", 600, minimo=10, maximo=20000, grupo=_G_LINEA1,
              visible=lambda c: c.get("marco", "Ninguno") == "Ninguno",
              ayuda=("Sin marco: ancho total que tiene que medir el texto; el programa busca el alto de letra que "
                     "da ese ancho (lo muestra en la línea de datos).")),
        Param("tam1", "Tamaño", 100, unidad="%", minimo=10, maximo=100, tipo="deslizador", grupo=_G_LINEA1,
              ayuda=("Con marco: tamaño de la línea 1. 100 % = lo más grande que entra en el cartel; al lado se ve"
                     " el alto en mm."),
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno"),
        # ---- Línea 2
        Param("texto2", "Texto (opcional)", "", unidad="", tipo="texto", grupo="Línea 2",
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno",
              ayuda="Segunda línea, debajo de la primera (solo con marco). Vacío = una sola línea."),
        Param("fuente2", "Fuente", "Anton", unidad="", tipo="opcion", opciones=list(FUENTES), grupo="Línea 2",
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno",
              ayuda="Tipo de letra de la línea 2 (puede ser otra que la de la línea 1)."),
        Param("tam2", "Tamaño", 50, unidad="%", minimo=10, maximo=100, tipo="deslizador", grupo="Línea 2",
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno",
              ayuda=("Tamaño de la línea 2, como el de la línea 1. Si las dos no entran juntas, el cartel se marca"
                     " en rojo.")),
        # ---- Puentes
        Param("puente", "Ancho", 0, minimo=0, maximo=100, grupo="Puentes",
              ayuda=("Ancho de las uniones que sostienen las islas (el centro de la O, la A, la B…) para que no se"
                     " caigan. 0 = automático: 1,5 × espesor, mínimo 3 mm.")),
        Param("n_puentes", "Por isla", "Automático", unidad="", tipo="opcion", grupo="Puentes", junto=True,
              opciones=["Automático", "1", "2"],
              ayuda="Automático = 2 puentes (arriba y abajo) en las islas grandes y 1 en las chicas. O fijo 1 o 2."),
        # ---- Fondo (con marco): liso como siempre o calado como los paneles, con una franja lisa pareja alrededor
        # de todo el bloque de texto (no letra por letra; entre línea 1 y 2 también liso)
        Param("fondo", "Fondo", "Liso", unidad="", tipo="opcion", opciones=FONDOS, grupo="Fondo",
              visible=lambda c: c.get("marco", "Ninguno") != "Ninguno",
              ayuda="Con marco: liso (chapa entera) o calado con un patrón decorativo, como los paneles calados."),
        Param("borde_txt", "Borde liso", 20, minimo=0, maximo=1000, grupo="Fondo", junto=True,
              visible=_calado,
              ayuda=("Franja lisa, sin calar, alrededor de cada línea de texto, para que las letras se lean. Entre"
                     " la línea 1 y la 2 queda todo liso.")),
        Param("patron", "Patrón", "Orgánico", unidad="", tipo="iconos", opciones=["Orgánico", "Geométrico"],
              grupo="Fondo", visible=_calado,
              ayuda="Orgánico = celdas irregulares tipo panal natural; geométrico = figuras iguales en grilla."),
        Param("celda", "Celda", 50, minimo=5, maximo=2000, grupo="Fondo", visible=_cal_org,
              ayuda="Distancia media entre centros de huecos vecinos (hueco + nervio). Más chica = más huecos."),
        Param("irregularidad", "Irregularidad", 50, unidad="%", minimo=0, maximo=100, grupo="Fondo", junto=True, visible=_cal_org,
              ayuda="0 % = celdas casi iguales (panal); 50 % = naturales; 100 % = más mezcla de tamaños y formas."),
        Param("radio", "Radio del hueco", 5, minimo=0, maximo=500, grupo="Fondo", visible=_cal_org,
              ayuda="Redondeo de las esquinas de cada hueco. 0 = esquinas vivas."),
        Param("variante", "Variante", 1, unidad="", minimo=1, maximo=9999, tipo="contador", grupo="Fondo", junto=True,
              visible=_cal_org,
              ayuda="Cambia el sorteo del patrón orgánico. El mismo número da siempre el mismo dibujo."),
        Param("figura", "Figura", "Círculo", unidad="", tipo="opcion", opciones=["Círculo", "Hexágono", "Cuadrado",
              "Rombo"], grupo="Fondo", visible=_cal_geo,
              ayuda="Forma de cada hueco del patrón geométrico."),
        Param("grilla", "Grilla", "Tresbolillo", unidad="", tipo="opcion", opciones=["Tresbolillo", "Recta"], junto=True,
              grupo="Fondo", visible=_cal_geo,
              ayuda="Tresbolillo = filas corridas medio paso (más denso); recta = filas y columnas alineadas."),
        Param("paso", "Paso", 35, minimo=5, maximo=2000, grupo="Fondo", visible=_cal_geo,
              ayuda="Distancia entre centros de figuras vecinas."),
        Param("tam", "Tamaño", 80, unidad="% del paso", minimo=5, maximo=200, grupo="Fondo", junto=True,
              visible=_cal_geo,
              ayuda=("Tamaño de cada figura en % del paso. Si dejaría menos nervio que el mínimo, se achica sola "
                     "(y avisa).")),
        Param("giro", "Giro", 0, unidad="°", minimo=-360, maximo=360, grupo="Fondo",
              visible=lambda c: _cal_geo(c) and c.get("figura") != "Círculo",
              ayuda="Gira cada figura sobre su centro (no se aplica al círculo)."),
        Param("nervio", "Nervio", 0, minimo=0, maximo=500, grupo="Fondo",
              visible=_calado,
              ayuda=("Ancho mínimo de chapa entre dos huecos, para que la plasma no lo corte ni lo deforme. 0 = "
                     "automático: 2 × espesor, mínimo 5 mm. Por debajo, se usa igual pero avisa.")),
        Param("hueco_min", "Hueco mínimo", 0, minimo=0, maximo=1000, grupo="Fondo", junto=True,
              visible=_calado,
              ayuda=("Los huecos más chicos que esto se sacan (Ø del círculo que entra en el hueco). 0 = "
                     "automático: 5 × espesor, mínimo 6 mm.")),
    ]

    def __init__(self):
        self.notas, self.extra, self.bloqueo = [], {}, None
        self.calado = []

    def solo_exportar_si(self, crudo):
        """Sin marco solo se exporta el DXF (las letras sueltas con puentes salen partidas); con marco es una pieza
        entera (la chapa con las letras caladas) y se puede agregar al nesting."""
        return crudo.get("marco", "Ninguno") == "Ninguno"

    def resumen(self, v):
        t = _texto_limpio(v["texto"])
        if v.get("marco", "Ninguno") != "Ninguno":
            alto = v["marco_ancho"] if v["marco"] == "Círculo" else v["marco_alto"]
            return f"«{t[:24]}{'…' if len(t) > 24 else ''}» {idioma.trad_var(v['marco'])} {fmt(v['marco_ancho'])} × {fmt(alto)}"
        return f"«{t[:24]}{'…' if len(t) > 24 else ''}» {fmt(v['ancho'])} mm"

    def generar(self, v, espesor):
        self.extra, self.bloqueo, self.calado = {}, None, []
        if v.get("marco", "Ninguno") != "Ninguno":
            return self._con_marco(v, espesor)
        return self._sin_marco(v, espesor)

    def _sin_marco(self, v, espesor):
        """Letras sueltas (validado en el taller el 17/18-nov-2026): NO CAMBIAR sin repetir esa prueba."""
        from shapely import affinity
        self.notas = []
        texto = _texto_limpio(v["texto"])
        if not texto:
            raise ValueError(idioma.trad("Escribí el texto."))
        if len(texto) > 80:
            raise ValueError(idioma.trad("Máximo 80 caracteres por línea."))
        f, _, _, upem, _, alto_may = _fuente(v["fuente"])
        esp = v["espaciado"] / 100 * upem
        # 1.ª pasada gruesa para la escala; 2.ª con tramos de ~SEG_MM ya a escala
        anillos, faltan = _contornos(texto, v["fuente"], upem / 8, esp)
        G = _relleno(anillos)
        if G is None:
            raise ValueError(idioma.trad("La fuente no tiene ninguno de esos caracteres."))
        s0 = v["ancho"] / max(G.bounds[2] - G.bounds[0], 1e-9)
        anillos, faltan = _contornos(texto, v["fuente"], SEG_MM / s0, esp)
        G = _relleno(anillos)
        x0, y0, x1, y1 = G.bounds
        s = v["ancho"] / (x1 - x0)                   # mm por unidad de la fuente
        G = affinity.scale(G, s, s, origin=(x0, y0))
        G = affinity.translate(G, -x0, -y0)
        w = v["puente"] if v["puente"] > 0 else max(1.5 * espesor, PUENTE_MIN)
        polis, n_p, sin = con_puentes(G, w, v["n_puentes"])
        p = PiezaGen(idioma.trad("Letras {v1}", v1=texto[:30]))
        for q in sorted(polis, key=lambda q: (q.bounds[0], q.bounds[1])):
            p.poly([(round(x, 4), round(y, 4)) for x, y in list(q.exterior.coords)[:-1]])
            for r in q.interiors:                    # solo si quedó una isla sin puente (con aviso)
                p.poly([(round(x, 4), round(y, 4)) for x, y in list(r.coords)[:-1]])
        # notas: tamaño y avisos
        alto = G.bounds[3] - G.bounds[1]
        may = alto_may * s
        con_may = any(c.isupper() or c.isdigit() for c in texto)     # el alto de mayúscula solo si hay alguna
        puentes = idioma.trad_n("{n} puente de {w} mm", "{n} puentes de {w} mm", n_p, w=fmt(w))
        self.notas.append(idioma.trad("Alto de las mayúsculas: {may} mm · alto total: {alto} mm · {puentes}",
                                      may=fmt(may), alto=fmt(alto), puentes=puentes)
                          if may > 0 and con_may else
                          idioma.trad("Alto total: {alto} mm · {puentes}", alto=fmt(alto), puentes=puentes))
        if faltan:
            self.notas.append(idioma.trad("⚠ La fuente no tiene: {v1} (se dejó el espacio).", v1=" ".join(sorted(set(faltan)))))
        if sin:
            self.notas.append(idioma.trad("⚠ {sin} isla(s) quedaron sin puente: revisalas en el CAD.", sin=sin))
        t_min = max(espesor, TRAZO_MIN)
        fino = G.difference(G.buffer(-t_min / 2, join_style=2).buffer(t_min / 2, join_style=2))
        if fino.area > 0.02 * G.area:
            self.notas.append(idioma.trad("⚠ Hay partes del trazo de menos de {t_min} mm: la plasma puede no resolverlas. Agrandá el ancho o usá una fuente más gruesa.", t_min=fmt(t_min)))
        if w < espesor:
            self.notas.append(idioma.trad("⚠ El puente ({w} mm) es más fino que la chapa ({espesor} mm): puede deformarse o cortarse.", w=fmt(w), espesor=fmt(espesor)))
        if may > 0 and w > 0.15 * (may if con_may else alto):
            self.notas.append(idioma.trad("⚠ Los puentes son anchos para ese alto de letra: la lectura se puede complicar."))
        return [p]

    def _linea(self, texto, fuente, esp_pct, paso):
        """Superficie de una línea en unidades de la fuente, llevada a (0, 0), + caracteres que faltan + alto de
        mayúscula (unidades de la fuente)."""
        from shapely import affinity
        _, _, _, upem, _, alto_may = _fuente(fuente)
        anillos, faltan = _contornos(texto, fuente, paso, esp_pct / 100 * upem)
        G = _relleno(anillos)
        if G is None:
            raise ValueError(idioma.trad("La fuente {fuente} no tiene ninguno de esos caracteres.", fuente=fuente))
        x0, y0, _, _ = G.bounds
        return affinity.translate(G, -x0, -y0), faltan, alto_may

    def _con_marco(self, v, espesor):
        """Cartel: marco + 1 o 2 líneas caladas adentro (con puentes) + agujeros. Una sola pieza para el nesting."""
        from shapely import affinity
        from shapely.geometry import Point, box
        from shapely.ops import unary_union
        self.notas = []
        textos = [(_texto_limpio(v["texto"]), v["fuente"], v["tam1"])]
        if not textos[0][0]:
            raise ValueError(idioma.trad("Escribí el texto de la línea 1."))
        if _texto_limpio(v["texto2"]):
            textos.append((_texto_limpio(v["texto2"]), v["fuente2"], v["tam2"]))
        for t, _, _ in textos:
            if len(t) > 80:
                raise ValueError(idioma.trad("Máximo 80 caracteres por línea."))
        W = v["marco_ancho"]
        H = W if v["marco"] == "Círculo" else v["marco_alto"]
        F = forma_marco(v["marco"], W, H, v["detalle"])
        if not F.is_valid or F.is_empty:
            raise ValueError(idioma.trad("Con esas medidas el marco no se puede armar: revisá el tamaño del detalle."))
        centros = agujeros_marco(F, v["agujeros"], v["diam_ag"], v["dist_ag"])
        A = F.buffer(-v["margen"])
        for c in centros:                            # las letras no se acercan a los agujeros más que al borde
            A = A.difference(Point(c).buffer(v["diam_ag"] / 2 + max(v["margen"], 3)))
        if A.is_empty:
            raise ValueError(idioma.trad("No queda lugar para las letras: bajá el margen o los agujeros."))
        if A.geom_type != "Polygon":
            A = max(A.geoms, key=lambda g: g.area)
        xc = (A.bounds[0] + A.bounds[2]) / 2
        # 1.º: escala aproximada con tramos gruesos; 2.º: la línea con tramos de ~SEG_MM y sus medidas exactas
        geos = []
        for t, f, pct in textos:
            upem = _fuente(f)[3]
            G0, _, _ = self._linea(t, f, v["espaciado"], upem / 8)
            w0, h0 = G0.bounds[2], G0.bounds[3]
            s_est = max(pct / 100 * min((A.bounds[2] - A.bounds[0]) / w0, (A.bounds[3] - A.bounds[1]) / h0), 1e-6)
            geos.append(self._linea(t, f, v["espaciado"], SEG_MM / s_est))
        lineas = [(G.bounds[2], G.bounds[3]) for G, _, _ in geos]
        s = [escala_max(A, xc, lineas, i) * pct / 100 for i, (_, _, pct) in enumerate(textos)]
        tams = _cajas(lineas, s, 0)
        gap = GAP_LINEAS * min(h for _, h in tams) if len(tams) > 1 else 0
        yb = ubicar(A, xc, tams, gap)
        p = PiezaGen(idioma.trad("Cartel {v1}", v1=textos[0][0][:30]))
        p.poly([(round(x, 4), round(y, 4)) for x, y in list(F.exterior.coords)[:-1]])
        for c in centros:
            p.circle(round(c[0], 4), round(c[1], 4), v["diam_ag"] / 2)
        for i, k in enumerate(s):                    # junto al deslizador: alto de mayúscula (o alto, si no hay)
            con_may = geos[i][2] and any(c.isupper() or c.isdigit() for c in textos[i][0])
            self.extra[f"tam{i + 1}"] = f"{fmt(geos[i][2] * k) if con_may else fmt(tams[i][1])} mm"
        if yb is None:                               # no entran juntas: se dibuja dónde irían, en rojo, y se bloquea
            self.bloqueo = idioma.trad("Las líneas juntas no entran en el marco: bajá el tamaño de alguna.")
            y = (A.bounds[1] + A.bounds[3]) / 2 + (sum(h for _, h in tams) + gap) / 2
            for w, h in tams:
                p.poly([(xc - w / 2, y - h), (xc + w / 2, y - h), (xc + w / 2, y), (xc - w / 2, y)], capa="MARCAS")
                y -= h + gap
            self.notas.append("⚠ " + self.bloqueo)
            return [p]
        partes, y = [], yb + sum(h for _, h in tams) + gap * (len(tams) - 1)
        for (G, _, _), k, (w, h) in zip(geos, s, tams):
            partes.append(affinity.translate(affinity.scale(G, k, k, origin=(0, 0)), xc - w / 2, y - h))
            y -= h + gap
        L = unary_union(partes)
        wp = v["puente"] if v["puente"] > 0 else max(1.5 * espesor, PUENTE_MIN)
        polis, n_p, sin = con_puentes(L, wp, v["n_puentes"])
        for q in sorted(polis, key=lambda q: (q.bounds[0], q.bounds[1])):
            p.poly([(round(x, 4), round(y, 4)) for x, y in list(q.exterior.coords)[:-1]])
            for r in q.interiors:
                p.poly([(round(x, 4), round(y, 4)) for x, y in list(r.coords)[:-1]])
        cal = self._fondo_calado(v, espesor, A, partes, p) if v.get("fondo", "Liso") == "Calado" else None
        # notas
        txt = [idioma.trad("Marco {W} × {H} mm", W=fmt(W), H=fmt(H))]
        for i, ((G, falt, may), k, (_, h), (t, _, _)) in enumerate(zip(geos, s, tams, textos), 1):
            con_may = may and any(c.isupper() or c.isdigit() for c in t)
            txt.append(idioma.trad("línea {i}: mayúsculas {m} mm", i=i, m=fmt(may * k)) if con_may
                       else idioma.trad("línea {i}: alto {m} mm", i=i, m=fmt(h)))
        txt.append(idioma.trad_n("{n} puente de {w} mm", "{n} puentes de {w} mm", n_p, w=fmt(wp)))
        self.notas.append(" · ".join(txt))
        faltan = sorted({c for _, falt, _ in geos for c in falt})
        if faltan:
            self.notas.append(idioma.trad("⚠ La fuente no tiene: {v1} (se dejó el espacio).", v1=" ".join(faltan)))
        if sin:
            self.notas.append(idioma.trad("⚠ {sin} isla(s) quedaron sin puente: revisalas en el CAD.", sin=sin))
        if not F.buffer(-0.01).contains(L):
            self.notas.append(idioma.trad("⚠ Las letras tocan el borde del marco."))
        if any(Point(c).buffer(v["diam_ag"] / 2).intersects(L) for c in centros):
            self.notas.append(idioma.trad("⚠ Un agujero pisa una letra."))
        t_min = max(espesor, TRAZO_MIN)
        fino = L.difference(L.buffer(-t_min / 2, join_style=2).buffer(t_min / 2, join_style=2))
        if fino.area > 0.02 * L.area:
            self.notas.append(idioma.trad("⚠ Hay partes del trazo de menos de {t_min} mm: la plasma puede no resolverlas. Agrandá el marco o el tamaño de las letras.", t_min=fmt(t_min)))
        if wp < espesor:
            self.notas.append(idioma.trad("⚠ El puente ({wp} mm) es más fino que la chapa ({espesor} mm): puede deformarse o cortarse.", wp=fmt(wp), espesor=fmt(espesor)))
        if cal:
            self.notas += cal
        return [p]

    def _fondo_calado(self, v, espesor, A, lineas, p):
        """Fondo calado: alrededor de cada línea queda lisa su caja (de lo más alto de la letra más alta a lo más bajo
        de esa línea, a lo largo de esa línea) más un borde parejo; entre una línea y la otra también queda liso (un
        puente del ancho de la línea más corta). El resto de la zona útil (marco − margen − agujeros) se cala con el
        motor de los paneles. Agrega los huecos a la pieza y devuelve las notas."""
        from shapely.geometry import Polygon, box
        from shapely.ops import unary_union
        from .paneles import calar, notas_calado
        b = v["borde_txt"]
        cajas = [box(q.bounds[0] - b, q.bounds[1] - b, q.bounds[2] + b, q.bounds[3] + b) for q in lineas]
        cajas.sort(key=lambda c: -c.bounds[3])                   # de arriba hacia abajo
        piezas = list(cajas)
        for a, c in zip(cajas, cajas[1:]):                       # entre línea y línea: liso
            x0, x1 = max(a.bounds[0], c.bounds[0]), min(a.bounds[2], c.bounds[2])
            if x1 > x0 and a.bounds[1] > c.bounds[3]:
                piezas.append(box(x0, c.bounds[3], x1, a.bounds[1]))
        caja = unary_union(piezas)
        r = v["radio"] if v["patron"] == "Orgánico" else 0.0
        if r > 0:                                                # esquinas como las de los huecos (también el escalón)
            caja = caja.buffer(r, quad_segs=16).buffer(-r, join_style=2)
            redondo = caja.buffer(-r, join_style=2)
            if not redondo.is_empty and redondo.geom_type == "Polygon":
                caja = redondo.buffer(r, quad_segs=16)
        Z = A.difference(caja)
        if Z.is_empty or Z.area < 1.0:
            return [idioma.trad("⚠ No queda lugar para el fondo calado: bajá el borde del texto o el margen.")]
        try:
            huecos, chicos, limitado, nervio, hmin = calar(Z, v, espesor)
        except ValueError as e:
            return [idioma.trad("⚠ Fondo calado: {e}", e=e)]
        for h in huecos:
            h.a_pieza(p)
        self.calado = huecos
        metros = sum(h.largo for h in huecos) / 1000
        F_area = Polygon(p.ents[0][2][0]).area
        cob = 100 * sum(h.area for h in huecos) / F_area
        return [idioma.trad("Fondo calado: {n} huecos · {cob} % del cartel · {m} m de corte más · borde liso del texto {b} mm",
                            n=len(huecos), cob=fmt(cob), m=fmt(metros), b=fmt(b))] + notas_calado(espesor, nervio, hmin,
                                                                                         chicos, limitado)

    def icono_opcion(self, clave, opcion, cv, w, h):
        """Miniatura de cada marco para la grilla de «Forma» (la misma geometría que sale) o del patrón del fondo."""
        if clave == "patron":
            from .paneles import PanelCalado
            return PanelCalado().icono_opcion(clave, opcion, cv, w, h)
        if opcion == "Ninguno":
            cv.create_text(w / 2, h / 2, text="ABC", fill=C_CUERPO, font=("Arial Black", int(h * 0.28), "bold"))
            return
        F = forma_marco(opcion, 800, 800 if opcion == "Círculo" else 500)
        x0, y0, x1, y1 = F.bounds
        k = min((w - 8) / (x1 - x0), (h - 8) / (y1 - y0))
        ox, oy = (w - (x1 - x0) * k) / 2, (h - (y1 - y0) * k) / 2
        pts = [c for x, y in F.exterior.coords for c in (ox + (x - x0) * k, h - oy - (y - y0) * k)]
        cv.create_polygon(*pts, fill=TEMA.FIG_CHAPA, outline=C_LINEA, width=1.5)

    def icono(self, cv, w, h):
        cv.create_rectangle(w * 0.08, h * 0.2, w * 0.92, h * 0.8, fill=TEMA.FIG_CHAPA, outline=C_LINEA, width=2)
        cv.create_text(w / 2, h / 2, text="ABC", fill=C_CUERPO, font=("Arial Black", int(h * 0.3), "bold"))
        for x in (w * 0.3, w * 0.5, w * 0.7):          # puentes sugeridos
            cv.create_line(x, h * 0.36, x, h * 0.64, fill=TEMA.FIG_CHAPA, width=2)


GENERADORES = [Letras()]
