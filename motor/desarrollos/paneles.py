"""
Paneles calados (categoría «Paneles calados», PRO): una chapa con huecos decorativos generados por patrón, para
celosías, frentes, separadores y cercos. Sale UNA pieza (contorno del marco + huecos + agujeros de fijación).

Patrones:
  - Orgánico: celdas de Voronoi sobre puntos de Poisson (distancia mínima variable con el degradé), emparejadas con
    pasadas de Lloyd según la irregularidad, achicadas medio nervio y con las esquinas redondeadas.
  - Geométrico: grilla recta o tresbolillo de círculos, hexágonos, cuadrados o rombos; el tamaño de cada figura
    sigue el degradé («medio tono») y nunca deja menos que el nervio entre vecinas.

Mínimos de corte (decisión de Max, 18-nov-2026): nervio = máx(2 × espesor, 5 mm), hueco = máx(5 × espesor, 6 mm)
(Ø del círculo inscripto). Los dos se pueden poner a mano; por debajo del mínimo se usa igual, con aviso.

El azar sale de random.Random(variante): el mismo número da siempre el mismo panel (también al reabrir con ✎).
"""
import math
import random

import idioma
import tema as TEMA
from .base import Generador, Param, PiezaGen, fmt, C_CUERPO, C_LINEA
from .letras import MARCOS, AGUJEROS, DETALLE, forma_marco, agujeros_marco

MARCOS_PANEL = [m for m in MARCOS if m != "Ninguno"]          # las 9 formas del cartel
# opciones = valores guardados (en español); se muestran traducidas (idioma.marcas / trad_var)
PATRONES = idioma.marcas(["Orgánico", "Geométrico"])
FIGURAS = idioma.marcas(["Círculo", "Hexágono", "Cuadrado", "Rombo"])
_PLURAL_FIGURA = idioma.marcas({"Círculo": "círculos", "Hexágono": "hexágonos", "Cuadrado": "cuadrados",
                                "Rombo": "rombos"})        # nombre de la pieza («círculos · Rectángulo 800 × 400»)
GRILLAS = idioma.marcas(["Tresbolillo", "Recta"])
DEGRADES = idioma.marcas(["Uniforme", "Horizontal", "Vertical", "Desde el centro"])

NERVIO_K, NERVIO_MIN = 2.0, 5.0       # nervio automático = máx(2 × espesor, 5 mm)
HUECO_K, HUECO_MIN = 5.0, 6.0         # hueco mínimo automático = máx(5 × espesor, 6 mm)
TOPE_HUECOS = 3000                    # más que esto traba la vista previa (y no tiene sentido en una chapa)
DENSIDAD_ACERO = 7.85                 # kg / (m² · mm)
K_POISSON = 0.72                      # distancia mínima de Poisson = celda × K (medido: área media de celda = la del panal de paso «celda»)
QUAD = 8                              # segmentos por cuarto de círculo en los redondeos (al exportar pasan a arcos)


def nervio_auto(espesor):
    return max(NERVIO_K * espesor, NERVIO_MIN)


def hueco_auto(espesor):
    return max(HUECO_K * espesor, HUECO_MIN)


# ------------------------------------------------------------------ degradé
def factor_degrade(tipo, desde, hasta, caja):
    """Función (x, y) → factor de tamaño (desde % … hasta %) según el degradé, sobre la caja (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = caja
    a, b = desde / 100.0, hasta / 100.0
    if tipo == "Uniforme":
        return lambda x, y: 1.0
    if tipo == "Horizontal":                         # izquierda → derecha
        return lambda x, y: a + (b - a) * min(max((x - x0) / max(x1 - x0, 1e-9), 0.0), 1.0)
    if tipo == "Vertical":                           # abajo → arriba
        return lambda x, y: a + (b - a) * min(max((y - y0) / max(y1 - y0, 1e-9), 0.0), 1.0)
    if tipo == "Desde el centro":                    # centro → esquinas
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rmax = max(math.hypot(x1 - cx, y1 - cy), 1e-9)
        return lambda x, y: a + (b - a) * min(math.hypot(x - cx, y - cy) / rmax, 1.0)
    raise ValueError(idioma.trad("Degradé desconocido: {tipo}", tipo=tipo))


# ------------------------------------------------------------------ orgánico
def puntos_poisson(caja, radio, rng, intentos=20):
    """Puntos de Poisson (Bridson) en la caja con distancia mínima variable radio(x, y): ningún punto queda a menos
    de radio(candidato) de otro. Grilla de aceleración con la distancia mínima más chica (un punto por celda)."""
    import numpy as np
    x0, y0, x1, y1 = caja
    W, H = x1 - x0, y1 - y0
    # radio mínimo de la caja (muestreo en una grilla: el degradé es lineal / radial, alcanza)
    rmin = min(radio(x0 + W * i / 8, y0 + H * j / 8) for i in range(9) for j in range(9))
    g = rmin / math.sqrt(2)
    nx, ny = int(W / g) + 1, int(H / g) + 1
    tope = int(W * H / (rmin * rmin * 0.6)) + 16    # más puntos que esto no entran con distancia ≥ rmin
    grilla = -np.ones((nx, ny), dtype=np.int64)
    P = np.empty((tope, 2))
    n = 0

    def agregar(x, y):
        nonlocal n
        P[n] = (x, y)
        grilla[min(int((x - x0) / g), nx - 1), min(int((y - y0) / g), ny - 1)] = n
        n += 1

    agregar(x0 + W * rng.random(), y0 + H * rng.random())
    activos = [0]
    while activos and n < tope:
        k = rng.randrange(len(activos))
        px, py = P[activos[k]]
        r = radio(px, py)
        nuevo = False
        for _ in range(intentos):
            ang = 2 * math.pi * rng.random()
            d = r * (1 + rng.random())               # anillo [r, 2r]
            cx, cy = px + d * math.cos(ang), py + d * math.sin(ang)
            if not (x0 <= cx <= x1 and y0 <= cy <= y1):
                continue
            rc = radio(cx, cy)
            w = int(math.ceil(rc / g))
            gi, gj = int((cx - x0) / g), int((cy - y0) / g)
            vec = grilla[max(gi - w, 0):min(gi + w + 1, nx), max(gj - w, 0):min(gj + w + 1, ny)]
            idx = vec[vec >= 0]
            if idx.size:
                q = P[idx]
                if (((q[:, 0] - cx) ** 2 + (q[:, 1] - cy) ** 2).min()) < rc * rc:
                    continue
            agregar(cx, cy)
            activos.append(n - 1)
            nuevo = True
            break
        if not nuevo:
            activos[k] = activos[-1]
            activos.pop()
    return [(float(x), float(y)) for x, y in P[:n]]


def celdas_voronoi(pts, caja):
    """Celda de Voronoi de cada punto (en el mismo orden), recortada a la caja. Las celdas se asocian a su punto
    por contención (no depende de que la versión de shapely tenga «ordered»)."""
    import numpy as np
    import shapely
    from shapely.geometry import MultiPoint, box
    B = box(*caja)
    P = np.asarray(pts, dtype=float)
    # celdas sin recortar (extendidas más allá de la caja): cada punto cae dentro de la suya aunque haya quedado
    # fuera de la caja (sacudón de la irregularidad); recién después se recortan
    x0, y0, x1, y1 = caja
    m = max(x1 - x0, y1 - y0)
    E = box(min(x0, P[:, 0].min()) - m, min(y0, P[:, 1].min()) - m, max(x1, P[:, 0].max()) + m,
            max(y1, P[:, 1].max()) + m)
    celdas = np.array(list(shapely.voronoi_polygons(MultiPoint(pts), extend_to=E).geoms), dtype=object)
    arbol = shapely.STRtree(celdas)
    ip, ic = arbol.query(shapely.points(P), predicate="within")
    out = [None] * len(pts)
    for i, j in zip(ip.tolist(), ic.tolist()):
        if out[i] is None:
            out[i] = celdas[j]
    sin = [i for i, c in enumerate(out) if c is None]          # punto justo en un borde (no debería pasar)
    for i in sin:
        j = int(arbol.nearest(shapely.points(P[i])))
        out[i] = celdas[j]
    rec = shapely.intersection(np.array(out, dtype=object), B)
    return [None if c.is_empty else c for c in rec]


def relajar(pts, caja, pasadas, paso=1.0):
    """Lloyd: cada punto va hacia el centroide de su celda (paso 1 = todo el camino). No cambia la cantidad de
    puntos, así que la densidad del degradé se mantiene."""
    import numpy as np
    import shapely
    for _ in range(pasadas):
        celdas = celdas_voronoi(pts, caja)
        P = np.asarray(pts, dtype=float)
        ok = np.array([c is not None for c in celdas])
        if ok.any():
            cen = shapely.get_coordinates(shapely.centroid(np.array([c for c in celdas if c is not None],
                                                                     dtype=object)))
            P[ok] += (cen - P[ok]) * paso
        pts = [(float(x), float(y)) for x, y in P]
    return pts


def _partes(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon" and not q.is_empty]


def quad_para(r, sagita=0.005):
    """Segmentos por cuarto de círculo para que la cuerda se aparte a lo sumo «sagita» mm del arco (así, al exportar,
    dxf_salida los vuelve a juntar en arcos con su tolerancia de 0,02 mm)."""
    if r <= sagita:
        return 1
    return int(min(64, max(2, math.ceil((math.pi / 4) / math.acos(1 - sagita / r)))))


class Hueco:
    """Un hueco del panel. tipo: «poly» (polígono exacto), «redondeado» (polígono convexo `nucleo` + radio r:
    sale como polilínea con arcos exactos) o «circulo». geo = shapely (los arcos aproximados a 0,005 mm) para
    controles; area y largo son exactos."""

    def __init__(self, tipo, geo, nucleo=None, r=0.0, centro=None):
        self.tipo, self.nucleo, self.r, self.centro = tipo, nucleo, r, centro
        if tipo == "redondeado":
            self.geo = nucleo.buffer(r, quad_segs=quad_para(r))
            self.area = nucleo.area + nucleo.length * r + math.pi * r * r       # Steiner (núcleo convexo)
            self.largo = nucleo.length + 2 * math.pi * r
        elif tipo == "circulo":
            from shapely.geometry import Point
            self.geo = Point(centro).buffer(r, quad_segs=quad_para(r))
            self.area, self.largo = math.pi * r * r, 2 * math.pi * r
        else:
            self.geo, self.area, self.largo = geo, geo.area, geo.exterior.length

    def bulges(self):
        """Polilínea cerrada [(x, y, bulge)] del núcleo ensanchado r: por cada vértice, el arco de la esquina
        (tan(θ/4), θ = giro de la esquina) y la recta hasta la esquina siguiente."""
        from shapely.geometry.polygon import orient
        V = list(orient(self.nucleo, 1.0).exterior.coords)[:-1]           # antihorario
        n, r, out = len(V), self.r, []
        def normal(a, b):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            return (dy / L, -dx / L)
        N = [normal(V[k], V[(k + 1) % n]) for k in range(n)]               # normal exterior del lado k → k+1
        for k in range(n):
            na, nb = N[k - 1], N[k]
            th = math.atan2(na[0] * nb[1] - na[1] * nb[0], na[0] * nb[0] + na[1] * nb[1])
            x, y = V[k]
            if th > 1e-9:
                out.append((round(x + r * na[0], 4), round(y + r * na[1], 4), math.tan(th / 4)))
            out.append((round(x + r * nb[0], 4), round(y + r * nb[1], 4), 0.0))
        return out

    def a_pieza(self, p):
        if self.tipo == "redondeado":
            p.lwbulge(self.bulges())
        elif self.tipo == "circulo":
            p.circle(round(self.centro[0], 4), round(self.centro[1], 4), self.r)
        else:
            p.poly([(round(x, 4), round(y, 4)) for x, y in list(self.geo.exterior.coords)[:-1]])


def _convexo(q):
    return q.convex_hull.area - q.area <= 1e-9 * max(q.area, 1.0)


def huecos_organico(A, celda, irregularidad, radio_esq, nervio, degrade, rng):
    """Huecos (lista de Polygon) del patrón orgánico dentro de la zona útil A. Devuelve (huecos, n_celdas)."""
    caja0 = A.bounds
    f = factor_degrade(degrade[0], degrade[1], degrade[2], caja0)
    fmin = min(degrade[1], degrade[2]) / 100 if degrade[0] != "Uniforme" else 1.0
    fmax = max(degrade[1], degrade[2]) / 100 if degrade[0] != "Uniforme" else 1.0
    m = celda * fmax                                 # se siembra también un poco afuera: las celdas del borde
    caja = (caja0[0] - m, caja0[1] - m, caja0[2] + m, caja0[3] + m)   # quedan enteras hasta el margen
    estim = A.area / (0.87 * (celda * fmin) ** 2)    # celdas hexagonales de paso «celda»
    if estim > TOPE_HUECOS:
        raise ValueError(idioma.trad("Quedarían unos {v1} huecos (máximo {TOPE_HUECOS}): agrandá la celda o achicá el panel.", v1=int(estim), TOPE_HUECOS=TOPE_HUECOS))
    pts = puntos_poisson(caja, lambda x, y: celda * K_POISSON * f(x, y), rng)
    # irregularidad: 0 % = 6 pasadas de Lloyd (casi panal) · 50 % = Poisson tal cual · 100 % = Poisson + sacudón
    # de ± 0,3 celda (variación de tamaño entre celdas, medida: 7 % · 14 % · 19 %)
    if irregularidad < 50:
        pts = relajar(pts, caja, int(round(6 * (1 - irregularidad / 50))), paso=1.0)
    elif irregularidad > 50:
        a = 0.6 * (irregularidad - 50) / 50
        pts = [(x + a * celda * f(x, y) * (rng.random() - 0.5), y + a * celda * f(x, y) * (rng.random() - 0.5))
               for x, y in pts]
    # solo quedan los puntos que caen en A: si se dejan los de afuera, sus celdas entran en A como astillas que
    # no llegan al hueco mínimo y el margen sale con «cuñas» más gruesas; así las celdas del borde llegan enteras
    import numpy as np
    import shapely
    adentro = shapely.contains_xy(A, *np.asarray(pts, dtype=float).T)
    pts = [p for p, ok in zip(pts, adentro.tolist()) if ok]
    if len(pts) < 2:
        raise ValueError(idioma.trad("La celda es demasiado grande para ese panel: achicala."))
    celdas = celdas_voronoi(pts, caja)
    # la celda se recorta a A ensanchada medio nervio y después se achica medio nervio: el hueco del borde queda
    # justo sobre el borde de A (el margen es exacto) y entre dos huecos vecinos queda el nervio entero
    A_ext = A.buffer(nervio / 2, join_style=2)
    shapely.prepare(A_ext)
    C = np.array([c for c in celdas if c is not None], dtype=object)
    C = C[shapely.intersects(C, A_ext)]
    adentro = shapely.contains(A_ext, C)
    C = np.where(adentro, C, shapely.intersection(C, A_ext))
    C = shapely.get_parts(C)
    C = C[shapely.get_type_id(C) == 3]               # solo polígonos (el recorte puede dejar líneas sueltas)
    r = max(radio_esq, 0.0)
    if r <= 0:                                       # esquinas vivas: el polígono achicado medio nervio
        H = shapely.get_parts(shapely.buffer(C, -nervio / 2, join_style="mitre"))
        H = H[(shapely.get_type_id(H) == 3) & ~shapely.is_empty(H)]
        return [Hueco("poly", h) for h in H], len(C)
    # con radio: núcleo = celda achicada (medio nervio + r) y después redondeado r; la celda de Voronoi es convexa,
    # así que el núcleo también y el hueco sale con arcos exactos. Si el recorte contra un marco cóncavo (ticket,
    # esquinas invertidas) lo dejó cóncavo, se redondea con shapely (arcos aproximados a 0,005 mm)
    K = shapely.get_parts(shapely.buffer(C, -(nervio / 2 + r), join_style="mitre"))
    K = K[(shapely.get_type_id(K) == 3) & ~shapely.is_empty(K)]
    out = []
    for q in K:
        if _convexo(q):
            out.append(Hueco("redondeado", None, nucleo=q, r=r))
        else:
            for h in _partes(q.buffer(r, quad_segs=quad_para(r))):
                out.append(Hueco("poly", h))
    return out, len(C)


# ------------------------------------------------------------------ geométrico
def figura(tipo, d, giro=0.0, centro=(0.0, 0.0)):
    """Figura de «tamaño» d: círculo Ø d, hexágono d entre caras (en punta arriba, encastra en tresbolillo),
    cuadrado de lado d, rombo con diagonales d. giro en grados."""
    from shapely.geometry import Point, Polygon
    from shapely import affinity
    if tipo == "Círculo":
        F = Point(0, 0).buffer(d / 2, quad_segs=quad_para(d / 2))
    elif tipo == "Hexágono":
        R = d / math.sqrt(3)
        F = Polygon([(R * math.cos(math.radians(30 + 60 * k)), R * math.sin(math.radians(30 + 60 * k)))
                     for k in range(6)])
    elif tipo == "Cuadrado":
        F = Polygon([(-d / 2, -d / 2), (d / 2, -d / 2), (d / 2, d / 2), (-d / 2, d / 2)])
    elif tipo == "Rombo":
        F = Polygon([(0, -d / 2), (d / 2, 0), (0, d / 2), (-d / 2, 0)])
    else:
        raise ValueError(idioma.trad("Figura desconocida: {tipo}", tipo=tipo))
    if giro and tipo != "Círculo":
        F = affinity.rotate(F, giro, origin=(0, 0))
    return affinity.translate(F, *centro) if centro != (0.0, 0.0) else F


def inscripto(tipo, d):
    """Ø del círculo inscripto en la figura de tamaño d (para el hueco mínimo)."""
    return d / math.sqrt(2) if tipo == "Rombo" else d


def vecinos(grilla, paso):
    if grilla == "Recta":
        return [(paso, 0), (0, paso), (paso, paso), (paso, -paso)]
    h = paso * math.sqrt(3) / 2
    return [(paso, 0), (paso / 2, h), (-paso / 2, h)]


def tam_max(tipo, grilla, paso, giro, nervio):
    """Tamaño más grande de la figura con el que, en la grilla uniforme, entre vecinas queda al menos el nervio.
    Una figura más chica (degradé) solo se aleja de sus vecinas, así que el tope vale para todo el panel."""
    from shapely import affinity
    lo, hi = 0.0, 2.0 * paso

    def ok(d):
        F = figura(tipo, d, giro)
        return all(F.distance(affinity.translate(F, dx, dy)) >= nervio - 1e-9 for dx, dy in vecinos(grilla, paso))
    for _ in range(40):
        m = (lo + hi) / 2
        if ok(m):
            lo = m
        else:
            hi = m
    return lo


def centros_grilla(A, grilla, paso):
    """Centros de la grilla cubriendo la caja de A, centrada en el medio de A (queda simétrica)."""
    x0, y0, x1, y1 = A.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    dy = paso if grilla == "Recta" else paso * math.sqrt(3) / 2
    nx, ny = int((x1 - x0) / (2 * paso)) + 2, int((y1 - y0) / (2 * dy)) + 2
    out = []
    for j in range(-ny, ny + 1):
        corr = (paso / 2 if (j % 2) else 0.0) if grilla == "Tresbolillo" else 0.0
        for i in range(-nx, nx + 1):
            out.append((cx + i * paso + corr, cy + j * dy))
    return out


def huecos_geometrico(A, tipo, grilla, paso, tam_pct, giro, nervio, degrade, hmin):
    """Huecos del patrón geométrico. Devuelve (huecos, descartados por chicos, tamaño máximo por el nervio o None)."""
    from shapely.prepared import prep
    dmax = tam_max(tipo, grilla, paso, giro, nervio)
    if dmax <= 0:
        raise ValueError(idioma.trad("Con ese paso y ese nervio no entra ninguna figura: agrandá el paso."))
    d0 = paso * tam_pct / 100
    limitado = dmax if d0 * (max(degrade[1], degrade[2]) / 100 if degrade[0] != "Uniforme" else 1) > dmax + 1e-6 \
        else None
    f = factor_degrade(degrade[0], degrade[1], degrade[2], A.bounds)
    zona = A.area / ((paso ** 2) * (1 if grilla == "Recta" else math.sqrt(3) / 2))
    if zona > TOPE_HUECOS:
        raise ValueError(idioma.trad("Quedarían unos {v1} huecos (máximo {TOPE_HUECOS}): agrandá el paso o achicá el panel.", v1=int(zona), TOPE_HUECOS=TOPE_HUECOS))
    PA = prep(A)
    huecos, chicos = [], 0
    for c in centros_grilla(A, grilla, paso):
        d = min(d0 * f(*c), dmax)
        if d <= 0:
            continue
        F = figura(tipo, d, giro, c)
        if not PA.contains(F):
            continue
        if inscripto(tipo, d) < hmin - 1e-9:
            chicos += 1
            continue
        huecos.append(Hueco("circulo", None, r=d / 2, centro=c) if tipo == "Círculo" else Hueco("poly", F))
    return huecos, chicos, limitado


# ------------------------------------------------------------------ calado de una zona (panel y cartel)
def calar(A, v, espesor):
    """Huecos del patrón pedido en la zona útil A (Polygon): v con las claves del patrón (patron, celda,
    irregularidad, radio, figura, grilla, paso, tam, giro, variante, nervio, hueco_min y, si están, degrade / desde /
    hasta). Devuelve (huecos ordenados, sacados por chicos, tamaño limitado o None, nervio, hueco mínimo)."""
    nervio = v["nervio"] if v["nervio"] > 0 else nervio_auto(espesor)
    hmin = v["hueco_min"] if v["hueco_min"] > 0 else hueco_auto(espesor)
    deg = (v.get("degrade", "Uniforme"), v.get("desde", 100), v.get("hasta", 100))
    limitado = None
    if v["patron"] == "Orgánico":
        rng = random.Random(int(v["variante"]))
        crudos, _ = huecos_organico(A, v["celda"], v["irregularidad"], v["radio"], nervio, deg, rng)
        huecos, chicos = [], 0
        for h in crudos:                             # entra = cabe un círculo de Ø hueco mínimo
            if h.tipo == "redondeado":               # inscripto del redondeado = el del núcleo + r
                entra = hmin / 2 <= h.r or not h.nucleo.buffer(-(hmin / 2 - h.r)).is_empty
            else:
                entra = h.area > 0 and not h.geo.buffer(-hmin / 2).is_empty
            if entra:
                huecos.append(h)
            else:
                chicos += 1
    else:
        huecos, chicos, limitado = huecos_geometrico(A, v["figura"], v["grilla"], v["paso"], v["tam"],
                                                     v["giro"], nervio, deg, hmin)
    if not huecos:
        raise ValueError(idioma.trad("Con esas medidas no entra ningún hueco de al menos {hmin} mm: agrandá la celda / el paso o bajá el hueco mínimo.", hmin=fmt(hmin)))
    huecos.sort(key=lambda h: (round(h.geo.bounds[1], 3), round(h.geo.bounds[0], 3)))
    return huecos, chicos, limitado, nervio, hmin


def notas_calado(espesor, nervio, hmin, chicos, limitado):
    """Datos y avisos del calado: nervio y hueco en uso, por debajo del mínimo, huecos sacados, tamaño limitado."""
    n_auto, h_auto = nervio_auto(espesor), hueco_auto(espesor)
    out = [idioma.trad("Nervio {nervio} mm · hueco mínimo {hmin} mm", nervio=fmt(nervio), hmin=fmt(hmin))]
    if nervio < n_auto - 1e-9:
        out.append(idioma.trad("⚠ Nervio por debajo del recomendado para {espesor} mm ({n_auto} mm): la plasma puede cortarlo o deformar la chapa.", espesor=fmt(espesor), n_auto=fmt(n_auto)))
    if hmin < h_auto - 1e-9:
        out.append(idioma.trad("⚠ Hueco mínimo por debajo del recomendado para {espesor} mm ({h_auto} mm): puede salir deforme o tapado de escoria.", espesor=fmt(espesor), h_auto=fmt(h_auto)))
    if chicos:
        out.append(idioma.trad_n("Se sacó {n} hueco de menos de {hmin} mm.", "Se sacaron {n} huecos de menos de {hmin} mm.",
                                 chicos, hmin=fmt(hmin)))
    if limitado is not None:
        out.append(idioma.trad("Tamaño de la figura limitado a {limitado} mm para dejar el nervio.", limitado=fmt(limitado)))
    return out


# ------------------------------------------------------------------ generador
def _es_org(c):
    return c.get("patron", "Orgánico") == "Orgánico"


def _con_degrade(c):
    return c.get("degrade", "Uniforme") != "Uniforme"


class PanelCalado(Generador):
    datos_en_pie = True               # Crear pieza muestra sus datos (alto de letra / huecos, peso) debajo de la vista
    panel_derecho = ("Marco",)        # Crear pieza: el marco arriba de la vista previa
    compacto = True
    id = "paneles"
    nombre = "Panel calado"
    categoria = "Paneles calados"
    descripcion = ("Chapa con huecos decorativos (celosías, frentes, separadores): patrón orgánico (Voronoi) o "
                   "geométrico, con degradé, dentro de cualquiera de los 9 marcos. Una pieza para el nesting.")
    usa_espesor = True
    params = [
        # ---- Marco
        Param("marco", "Forma", "Rectángulo", unidad="", tipo="iconos", opciones=MARCOS_PANEL, grupo="Marco",
              ayuda="Forma exterior de la chapa."),
        Param("marco_ancho", "Ancho", 1600, minimo=50, maximo=20000, grupo="Marco",
              etiqueta_si=lambda c: idioma.marca("Diámetro") if c.get("marco") == "Círculo" else idioma.marca("Ancho"),
              ayuda="Ancho total del panel (en el círculo, el diámetro)."),
        Param("marco_alto", "Alto", 800, minimo=50, maximo=20000, grupo="Marco", junto=True,
              visible=lambda c: c.get("marco") != "Círculo",
              ayuda="Alto total del panel."),
        Param("margen", "Margen", 20, minimo=0, maximo=1000, grupo="Marco", junto=True,
              ayuda="Franja lisa, sin huecos, entre el borde del panel y el calado."),
        Param("detalle", "Detalle", 0, minimo=0, maximo=5000, grupo="Marco", junto=True,
              etiqueta_si=lambda c: DETALLE.get(c.get("marco"), idioma.marca("Detalle")),
              visible=lambda c: c.get("marco") not in ("Círculo", "Óvalo"),
              ayuda=("Depende de la forma: rectángulo = radio de las esquinas (0 = vivas); esquinas invertidas o "
                     "en chaflán = tamaño de la esquina; arco arriba = alto del arco; ticket = cuánto entran los "
                     "lados curvos; hexágono = largo de las puntas; escudo = alto de la parte curva. Salvo en el "
                     "rectángulo, 0 = un tamaño automático.")),
        Param("agujeros", "Agujeros", "Ninguno", junto=True, unidad="", tipo="opcion", opciones=AGUJEROS,
              grupo="Marco",
              ayuda="Ninguno, 2 arriba (para colgar) o 4 (uno cerca de cada esquina)."),
        Param("diam_ag", "Ø agujero", 10, minimo=1, maximo=200, grupo="Marco", junto=True,
              visible=lambda c: c.get("agujeros", "Ninguno") != "Ninguno",
              ayuda="Diámetro de los agujeros de fijación."),
        Param("dist_ag", "Al borde", 15, minimo=1, maximo=1000, grupo="Marco", junto=True,
              visible=lambda c: c.get("agujeros", "Ninguno") != "Ninguno",
              ayuda="Del centro del agujero al borde del panel."),
        # ---- Patrón
        Param("patron", "Patrón", "Orgánico", unidad="", tipo="iconos", opciones=PATRONES, grupo="Patrón",
              ayuda=("Orgánico = celdas irregulares tipo panal natural (Voronoi); geométrico = figuras iguales en "
                     "grilla.")),
        Param("celda", "Celda", 80, minimo=5, maximo=2000, grupo="Patrón", visible=_es_org,
              ayuda="Distancia media entre centros de huecos vecinos (hueco + nervio). Más chica = más huecos."),
        Param("irregularidad", "Irregularidad", 50, unidad="%", minimo=0, maximo=100, grupo="Patrón", junto=True,
              visible=_es_org,
              ayuda="0 % = celdas casi iguales (panal); 50 % = naturales; 100 % = más mezcla de tamaños y formas."),
        Param("radio", "Radio del hueco", 5, minimo=0, maximo=500, grupo="Patrón", visible=_es_org,
              ayuda="Redondeo de las esquinas de cada hueco. 0 = esquinas vivas."),
        Param("figura", "Figura", "Círculo", unidad="", tipo="opcion", opciones=FIGURAS, grupo="Patrón",
              visible=lambda c: not _es_org(c),
              ayuda="Forma de cada hueco del patrón geométrico."),
        Param("grilla", "Grilla", "Tresbolillo", unidad="", tipo="opcion", opciones=GRILLAS, grupo="Patrón", junto=True,
              visible=lambda c: not _es_org(c),
              ayuda="Tresbolillo = filas corridas medio paso (más denso); recta = filas y columnas alineadas."),
        Param("paso", "Paso", 50, minimo=5, maximo=2000, grupo="Patrón", visible=lambda c: not _es_org(c),
              ayuda="Distancia entre centros de figuras vecinas."),
        Param("tam", "Tamaño", 80, unidad="% del paso", minimo=5, maximo=200, grupo="Patrón", junto=True,
              visible=lambda c: not _es_org(c),
              ayuda=("Tamaño de cada figura en % del paso. Si dejaría menos nervio que el mínimo, se achica sola "
                     "(y avisa).")),
        Param("giro", "Giro", 0, unidad="°", minimo=-360, maximo=360, grupo="Patrón",
              visible=lambda c: not _es_org(c) and c.get("figura") != "Círculo",
              ayuda="Gira cada figura sobre su centro (no se aplica al círculo)."),
        Param("variante", "Variante", 1, unidad="", minimo=1, maximo=9999, tipo="contador", grupo="Patrón", junto=True,
              visible=_es_org,
              ayuda="Cambia el sorteo del patrón orgánico. El mismo número da siempre el mismo panel."),
        # ---- Degradé
        Param("degrade", "Degradé", "Uniforme", unidad="", tipo="opcion", opciones=DEGRADES, grupo="Degradé",
              ayuda=("Hace variar el tamaño a lo largo del panel: horizontal (de izquierda a derecha), vertical "
                     "(de abajo hacia arriba) o desde el centro hacia las esquinas. Uniforme = todo igual.")),
        Param("desde", "Al comienzo", 100, unidad="%", minimo=5, maximo=300, grupo="Degradé",
              visible=_con_degrade,
              ayuda=("Tamaño al comienzo del degradé, en % (de la celda en el orgánico, de la figura en el "
                     "geométrico). 100 % = el tamaño elegido arriba.")),
        Param("hasta", "Al final", 40, unidad="%", minimo=5, maximo=300, grupo="Degradé", junto=True,
              visible=_con_degrade,
              ayuda=("Tamaño al final del degradé, en %. Más chico que el comienzo = los huecos se achican hacia "
                     "el final.")),
        # ---- Corte
        Param("nervio", "Nervio", 0, minimo=0, maximo=500, grupo="Corte",
              ayuda=("Ancho mínimo de chapa entre dos huecos, para que la plasma no lo corte ni lo deforme. 0 = "
                     "automático: 2 × espesor, mínimo 5 mm. Por debajo, se usa igual pero avisa.")),
        Param("hueco_min", "Hueco mínimo", 0, minimo=0, maximo=1000, grupo="Corte", junto=True,
              ayuda=("Los huecos más chicos que esto se sacan (Ø del círculo que entra en el hueco). 0 = "
                     "automático: 5 × espesor, mínimo 6 mm.")),
    ]

    def __init__(self):
        self.notas, self.extra, self.bloqueo = [], {}, None
        self.datos, self.huecos, self.agujeros = {}, [], []

    def resumen(self, v):
        alto = v["marco_ancho"] if v["marco"] == "Círculo" else v["marco_alto"]
        pat = idioma.trad("Orgánico") if v["patron"] == "Orgánico" else idioma.trad_var(_PLURAL_FIGURA[v["figura"]])
        return f"{pat} · {idioma.trad_var(v['marco'])} {fmt(v['marco_ancho'])} × {fmt(alto)}"

    def generar(self, v, espesor):
        import numpy as np
        import shapely
        from shapely.geometry import Point
        self.notas, self.extra, self.bloqueo, self.datos = [], {}, None, {}
        W = v["marco_ancho"]
        H = W if v["marco"] == "Círculo" else v["marco_alto"]
        F = forma_marco(v["marco"], W, H, v["detalle"])
        if not F.is_valid or F.is_empty:
            raise ValueError(idioma.trad("Con esas medidas el marco no se puede armar: revisá el tamaño del detalle."))
        centros = agujeros_marco(F, v["agujeros"], v["diam_ag"], v["dist_ag"])
        A = F.buffer(-v["margen"], join_style=2) if v["margen"] > 0 else F
        for c in centros:                            # los huecos no se acercan a los agujeros más que al borde
            R = v["diam_ag"] / 2 + max(v["margen"], 3)
            A = A.difference(Point(c).buffer(R, quad_segs=quad_para(R)))
        if A.is_empty or A.area <= 0:
            raise ValueError(idioma.trad("No queda lugar para calar: bajá el margen o los agujeros."))
        huecos, chicos, limitado, nervio, hmin = calar(A, v, espesor)
        huecos.sort(key=lambda h: (round(h.geo.bounds[1], 3), round(h.geo.bounds[0], 3)))
        self.huecos, self.agujeros = huecos, centros
        p = PiezaGen(idioma.trad("Panel orgánico {W}x{H}", W=fmt(W), H=fmt(H)) if v["patron"] == "Orgánico"
                     else idioma.trad("Panel geométrico {W}x{H}", W=fmt(W), H=fmt(H)))
        p.poly([(round(x, 4), round(y, 4)) for x, y in list(F.exterior.coords)[:-1]])
        for c in centros:
            p.circle(round(c[0], 4), round(c[1], 4), v["diam_ag"] / 2)
        for h in huecos:
            h.a_pieza(p)
        # ---- datos
        area_h = sum(h.area for h in huecos) + len(centros) * math.pi * (v["diam_ag"] / 2) ** 2
        area_p = F.area - area_h
        metros = (F.exterior.length + sum(h.largo for h in huecos)
                  + len(centros) * math.pi * v["diam_ag"]) / 1000
        perf = len(huecos) + len(centros) + 1
        cobertura = 100 * (1 - area_p / F.area)
        peso = area_p / 1e6 * espesor * DENSIDAD_ACERO
        self.datos = {"huecos": len(huecos), "chicos": chicos, "cobertura": cobertura, "metros": metros,
                      "perforaciones": perf, "peso": peso, "nervio": nervio, "hueco_min": hmin,
                      "limitado": limitado}
        self.notas.append(idioma.trad("{n} huecos · cobertura {cobertura} % · {metros} m de corte · {perf} perforaciones · {peso} kg (acero)", n=len(huecos), cobertura=fmt(cobertura), metros=fmt(metros), perf=perf, peso=fmt(peso)))
        self.notas += notas_calado(espesor, nervio, hmin, chicos, limitado)
        interior = F.buffer(-(v["margen"] - 0.01), join_style=2) if v["margen"] > 0.01 else F
        if not shapely.covered_by(np.array([h.geo for h in huecos], dtype=object), interior.buffer(0.01)).all():
            self.notas.append(idioma.trad("⚠ Hay huecos dentro del margen."))
        return [p]

    def icono_opcion(self, clave, opcion, cv, w, h):
        """Miniaturas: la forma del marco o una muestra del patrón."""
        if clave == "marco":
            F = forma_marco(opcion, 800, 800 if opcion == "Círculo" else 500)
            x0, y0, x1, y1 = F.bounds
            k = min((w - 8) / (x1 - x0), (h - 8) / (y1 - y0))
            ox, oy = (w - (x1 - x0) * k) / 2, (h - (y1 - y0) * k) / 2
            pts = [c for x, y in F.exterior.coords for c in (ox + (x - x0) * k, h - oy - (y - y0) * k)]
            cv.create_polygon(*pts, fill=TEMA.FIG_CHAPA, outline=C_LINEA, width=1.5)
            return
        # muestra del patrón hecha con el mismo motor (chapa de 290 × 200 con el margen chico)
        cv.create_rectangle(3, 3, w - 3, h - 3, fill=TEMA.FIG_CHAPA, outline=C_LINEA, width=1.5)
        g = PanelCalado()
        extra = (dict(celda=46, radio=4, variante=3) if opcion == "Orgánico"
                 else dict(patron="Geométrico", paso=34, tam=78))
        v = g.leer(dict(g.valores_defecto(), marco_ancho=290, marco_alto=200, margen=8, nervio=6, hueco_min=6,
                        **extra))
        g.generar(v, 1.0)
        k = min((w - 6) / 290, (h - 6) / 200)
        ox, oy = (w - 290 * k) / 2, (h - 200 * k) / 2
        for hh in g.huecos:
            pts = [c for x, y in list(hh.geo.exterior.coords)[:-1] for c in (ox + x * k, h - oy - y * k)]
            cv.create_polygon(*pts, fill=C_LINEA, outline="")

    def icono(self, cv, w, h):
        cv.create_rectangle(w * 0.08, h * 0.2, w * 0.92, h * 0.8, fill=TEMA.FIG_CHAPA, outline=C_LINEA, width=2)
        rng = random.Random(7)
        for i in range(5):
            for j in range(3):
                cx, cy = w * (0.18 + 0.16 * i), h * (0.32 + 0.18 * j)
                r = min(w, h) * (0.05 + 0.02 * rng.random())
                cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C_CUERPO, outline=C_LINEA)


GENERADORES = [PanelCalado()]
