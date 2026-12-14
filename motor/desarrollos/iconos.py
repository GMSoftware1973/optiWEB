"""
Imágenes del catálogo de «Crear pieza»: cada figura en 3D simple, con sombreado y bordes suaves.

Se dibuja con Pillow a 4× y se reduce (antialias). Si Pillow no está instalado, o el generador no
tiene imagen acá, ui_desarrollos usa el ícono que dibuja cada generador (método icono()).
Para un generador nuevo: agregar una función figura_<id>(r) y sumarla a FIGURAS.
"""
import math

from PIL import Image, ImageDraw
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
from shapely import affinity

import idioma
import tema as TEMA

SS = 4                                   # sobremuestreo
FONDO = TEMA.CATALOGO_FONDO                  # mismo tono claro que usaban los íconos
# Rediseño (30-nov): la chapa en tono acero; el naranja / ámbar quedó para PRO y avisos. El nombre NARANJA se mantiene
# (lo usan todas las figuras): es «el color de la pieza».
NARANJA = TEMA.CATALOGO_ACERO
AZUL_INT = TEMA.CATALOGO_INTERIOR                 # interior de caños y bocas
LUZ = (-0.45, -0.55, 0.70)               # dirección de la luz (desde adelante-izquierda-arriba)
AZ, EL = math.radians(38), math.radians(30)


def _norm(v):
    m = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / m for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _add(*vs):
    return tuple(sum(c) for c in zip(*vs))


def _mul(v, k):
    return tuple(c * k for c in v)


LUZ_N = _norm(LUZ)


def _tono(col, f):
    return tuple(max(0, min(255, int(round(c * f)))) for c in col)


def _sombra(col, n):
    """Lambert + ambiente: n es la normal (mundo) que mira hacia la cámara."""
    return _tono(col, 0.52 + 0.58 * max(0.0, _dot(_norm(n), LUZ_N)))


class Escena:
    """Caras 3D por objeto; se dibujan objeto por objeto (en el orden agregado) y, dentro de cada
    objeto, primero las caras de atrás (interior) y después las de adelante, de lejos a cerca."""

    def __init__(self):
        self.objetos = []

    def objeto(self):
        self.objetos.append([])
        return self.objetos[-1]

    @staticmethod
    def proy(p):
        x, y, z = p
        xr = x * math.cos(AZ) - y * math.sin(AZ)
        yr = x * math.sin(AZ) + y * math.cos(AZ)
        return xr, z * math.cos(EL) + yr * math.sin(EL), yr * math.cos(EL) - z * math.sin(EL)

    @staticmethod
    def hacia_camara(n):
        nx, ny, nz = n
        nyr = nx * math.sin(AZ) + ny * math.cos(AZ)
        return nyr * math.cos(EL) - nz * math.sin(EL) < 0

    def dibujar(self, w, h, planos=()):
        W, H = w * SS, h * SS
        caras = [(o, f) for o in self.objetos for f in o]
        pts = [self.proy(p)[:2] for _, f in caras for p in f["pts"]]
        for pl in planos:
            for z in (pl["z"], pl["z"] - pl["t"]):
                pts += [self.proy((p[0], p[1], z))[:2] for p in pl["pts"]]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        e = min(W * 0.84 / (max(xs) - min(xs)), H * 0.80 / (max(ys) - min(ys)))
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        T = lambda p: (W / 2 + (p[0] - cx) * e, H / 2 - (p[1] - cy) * e)
        im = Image.new("RGB", (W, H), FONDO)
        d = ImageDraw.Draw(im)
        for pl in planos:                                  # chapas planas (con agujeros), debajo
            _placa(d, pl, T, e)
        def prof(f):
            return sum(self.proy(p)[2] for p in f["pts"]) / len(f["pts"])
        objs = sorted((o for o in self.objetos if o), key=lambda o: sum(map(prof, o)) / len(o), reverse=True)
        for o in objs:                                     # objetos de lejos a cerca
            atras = [f for f in o if not self.hacia_camara(f["n"])]
            adelante = [f for f in o if self.hacia_camara(f["n"])]
            for grupo, frente in ((atras, False), (adelante, True)):
                for f in sorted(grupo, key=prof, reverse=True):
                    if frente:
                        col = _sombra(f["col"], f["n"])
                    else:                                   # interior: se ve con la normal invertida
                        col = _sombra(f.get("col_int", AZUL_INT), _mul(f["n"], -1))
                    poly = [T(self.proy(p)) for p in f["pts"]]
                    borde = _tono(col, 0.72) if f.get("arista") else col
                    d.polygon(poly, fill=col, outline=borde, width=SS if f.get("arista") else 1)
            for f in adelante:                              # costuras entre gajos (solo lo visible)
                if f.get("costura"):
                    d.line([T(self.proy(p)) for p in f["costura"]], fill=_tono(NARANJA, 0.45), width=int(SS * 1.1))
        return im


def _placa(d, pl, T, e):
    """Chapa plana sobre z=0 con espesor: contorno exterior y agujeros (anillos 2D)."""
    proy = lambda q: T(Escena.proy((q[0], q[1], pl["z"])))
    top = Polygon([proy(q) for q in pl["pts"]], [[proy(q) for q in hq] for hq in pl["agujeros"]]).buffer(0)
    dy = pl["t"] * math.cos(EL) * e
    abajo = affinity.translate(top, 0, dy)
    ext = Polygon(top.exterior)
    lados = [ext, affinity.translate(ext, 0, dy)]
    c = list(ext.exterior.coords)
    for a, b in zip(c, c[1:]):
        lados.append(Polygon([a, b, (b[0], b[1] + dy), (a[0], a[1] + dy)]).buffer(0))
    sil = unary_union(lados)
    col = pl.get("col", NARANJA)
    _fill(d, sil, _tono(col, 0.62), None)
    _fill(d, Polygon(top.exterior), _sombra(col, (0, 0, 1)), _tono(col, 0.55))
    for hole in top.interiors:                      # pared interior del agujero y lo que se ve a través
        hp = Polygon(hole)
        _fill(d, hp, _tono(col, 0.50), None)
        visto = hp.intersection(affinity.translate(hp, 0, dy))
        _fill(d, visto, FONDO, None)
        d.line(list(hp.exterior.coords), fill=_tono(col, 0.42), width=SS)
    del abajo


def _fill(d, g, col, borde):
    for p in getattr(g, "geoms", [g]):
        if p.is_empty or p.geom_type != "Polygon":
            continue
        d.polygon(list(p.exterior.coords), fill=col, outline=borde, width=SS if borde else 1)


# ------------------------------------------------------------------ constructores 3D
def _quad(obj, a, b, c, dd, ref, col=NARANJA, arista=False, col_int=AZUL_INT):
    """Cara a-b-c-d con la normal orientada hacia 'ref' (un vector que apunta afuera)."""
    n = _cross(_sub(b, a), _sub(dd, a))
    if _dot(n, ref) < 0:
        n = _mul(n, -1)
    obj.append({"pts": [a, b, c, dd], "n": n, "col": col, "arista": arista, "col_int": col_int})


def _tubo(obj, anillo_a, anillo_b, centro_ref, col=NARANJA, costura=False):
    """Banda entre dos anillos de puntos (mismo n); la normal apunta lejos de centro_ref(p).
    costura: marca el borde del primer anillo como línea de unión (se dibuja donde se ve)."""
    n = len(anillo_a)
    for i in range(n):
        j = (i + 1) % n
        a, b, c, dd = anillo_a[i], anillo_a[j], anillo_b[j], anillo_b[i]
        m = _mul(_add(a, b, c, dd), 0.25)
        _quad(obj, a, b, c, dd, _sub(m, centro_ref(m)), col)
        if costura:
            obj[-1]["costura"] = [a, b]


def _circ(c, u, w, r, n=56, desde=0.0):
    return [_add(c, _mul(u, r * math.cos(desde + 2 * math.pi * k / n)), _mul(w, r * math.sin(desde + 2 * math.pi * k / n)))
            for k in range(n)]


def _eje_x(m):
    return (m[0], 0.0, 0.0)


def _eje_z(m):
    return (0.0, 0.0, m[2])


# ------------------------------------------------------------------ figuras
def figura_rectangulo(esc):
    w, h, r, ag, m = 3.0, 2.0, 0.28, 0.13, 0.36
    pts = []
    for (cx, cy), a0 in (((w - r, r), -90), ((w - r, h - r), 0), ((r, h - r), 90), ((r, r), 180)):
        for k in range(9):
            a = math.radians(a0 + 90 * k / 8)
            pts.append((cx + r * math.cos(a) - w / 2, cy + r * math.sin(a) - h / 2))
    hs = [[(x + ag * math.cos(2 * math.pi * k / 32), y + ag * math.sin(2 * math.pi * k / 32)) for k in range(32)]
          for x, y in ((m - w / 2, m - h / 2), (w / 2 - m, m - h / 2), (w / 2 - m, h / 2 - m), (m - w / 2, h / 2 - m))]
    return [{"pts": pts, "agujeros": hs, "t": 0.16, "z": 0.0}]


def _disco(r_ext, r_int, extras=()):
    n = 96
    ext = [(r_ext * math.cos(2 * math.pi * k / n), r_ext * math.sin(2 * math.pi * k / n)) for k in range(n)]
    hs = []
    if r_int:
        hs.append([(r_int * math.cos(2 * math.pi * k / n), r_int * math.sin(2 * math.pi * k / n)) for k in range(n)])
    hs += extras
    return [{"pts": ext, "agujeros": hs, "t": 0.16, "z": 0.0}]


def figura_disco(esc):
    return _disco(1.25, 0.55)


def figura_brida(esc):
    ag = []
    for k in range(8):
        a = math.pi / 8 + k * math.pi / 4
        x, y = 0.95 * math.cos(a), 0.95 * math.sin(a)
        ag.append([(x + 0.12 * math.cos(2 * math.pi * j / 28), y + 0.12 * math.sin(2 * math.pi * j / 28)) for j in range(28)])
    return _disco(1.3, 0.5, ag)


def _cilindro_x(esc, x0, x1, R, n=56):
    o = esc.objeto()
    a = _circ((x0, 0, 0), (0, 1, 0), (0, 0, 1), R, n)
    b = _circ((x1, 0, 0), (0, 1, 0), (0, 0, 1), R, n)
    _tubo(o, a, b, _eje_x)
    return o


def figura_t_cil_cil(esc):
    R, r = 0.62, 0.42
    _cilindro_x(esc, -1.7, 1.7, R)
    o = esc.objeto()
    n = 48
    sup = _circ((0, 0, 1.75), (1, 0, 0), (0, 1, 0), r, n)
    inf = [(p[0], p[1], math.sqrt(max(R * R - p[1] * p[1], 0))) for p in sup]
    _tubo(o, inf, sup, _eje_z)


def figura_t_rect_cil(esc, *, R=.62, a=.95, b=.70, top=1.75, principal=3.4):
    _cilindro_x(esc, -principal / 2, principal / 2, R)
    o = esc.objeto()
    n = 16
    zc = lambda y: math.sqrt(max(R * R - y * y, 0))
    ys = [-b / 2 + b * k / n for k in range(n + 1)]
    for x, s in ((-a / 2, -1), (a / 2, 1)):          # caras B (curvas abajo), divididas en franjas
        for y0, y1 in zip(ys, ys[1:]):
            _quad(o, (x, y0, zc(y0)), (x, y1, zc(y1)), (x, y1, top), (x, y0, top), (s, 0, 0), arista=False)
    for y, s in ((-b / 2, -1), (b / 2, 1)):          # caras A (planas)
        _quad(o, (-a / 2, y, zc(y)), (a / 2, y, zc(y)), (a / 2, y, top), (-a / 2, y, top), (0, s, 0), arista=True)


def figura_t_cil_rect(esc):
    L, W, H = 3.2, 2.2, 0.9
    o = esc.objeto()
    x0, x1, y0, y1 = -L / 2, L / 2, -W / 2, W / 2
    _quad(o, (x0, y0, H), (x1, y0, H), (x1, y1, H), (x0, y1, H), (0, 0, 1), arista=True)
    _quad(o, (x0, y0, 0), (x1, y0, 0), (x1, y0, H), (x0, y0, H), (0, -1, 0), arista=True)
    _quad(o, (x1, y0, 0), (x1, y1, 0), (x1, y1, H), (x1, y0, H), (1, 0, 0), arista=True)
    _quad(o, (x0, y1, 0), (x1, y1, 0), (x1, y1, H), (x0, y1, H), (0, 1, 0), arista=True)
    _quad(o, (x0, y0, 0), (x0, y1, 0), (x0, y1, H), (x0, y0, H), (-1, 0, 0), arista=True)
    t = esc.objeto()
    r = 0.48
    _tubo(t, _circ((0, 0, H), (1, 0, 0), (0, 1, 0), r, 48), _circ((0, 0, H + 1.4), (1, 0, 0), (0, 1, 0), r, 48), _eje_z)


def figura_codo_sectores(esc, *, Rc=1.6, r=.52, n_g=4, ang=math.pi / 2, recto=0, pared=0):
    C = (0.0, 0.0, Rc)
    P = lambda a: (Rc * math.sin(a), 0.0, Rc * (1 - math.cos(a)))
    tg = lambda a: (math.cos(a), 0.0, math.sin(a))
    beta = ang / (2 * (n_g - 1))
    limites = [0.0] + [beta + 2 * beta * k for k in range(n_g - 1)] + [ang]
    for k in range(n_g):
        a0, a1 = limites[k], limites[k + 1]
        m = 2 * beta * k  # los ejes de los extremos son perpendiculares a las bocas
        t, u, w = tg(m), _norm(_sub(P(m), C)), (0.0, 1.0, 0.0)
        o = esc.objeto()
        direcciones = _circ((0, 0, 0), u, w, 1, 96 if pared else 48)

        def anillo(a, radio, prolongacion):
            n, z = tg(a), P(a)
            puntos = []
            for d in direcciones:
                g = _add(P(m), _mul(d, radio))
                s = _dot(_sub(z, g), n) / _dot(t, n)
                puntos.append(_add(g, _mul(t, s + prolongacion)))
            return puntos

        desplaza_a, desplaza_b = (-recto if k == 0 else 0), (recto if k == n_g - 1 else 0)
        anillos = anillo(a0, r, desplaza_a), anillo(a1, r, desplaza_b)
        col = NARANJA if k in (0, n_g - 1) else _tono(NARANJA, 0.82)
        cen = lambda q, m=m, t=t: _add(P(m), _mul(t, _dot(_sub(q, P(m)), t)))
        _tubo(o, anillos[0], anillos[1], cen, col, costura=k > 0)
        if not pared:
            continue
        interiores = anillo(a0, r - pared, desplaza_a), anillo(a1, r - pared, desplaza_b)
        n = len(direcciones)
        _tubo(o, interiores[0], interiores[1], cen, _tono(col, .58))
        for i, cara in enumerate(o):
            d, siguiente = direcciones[i % n], direcciones[(i + 1) % n]
            if i >= n:
                d, siguiente = _mul(d, -1), _mul(siguiente, -1)
                cara["n"] = _mul(cara["n"], -1)
            cara["normales"] = (d, siguiente, siguiente, d)
        for extremo, activo, normal in ((0, k == 0, _mul(t, -1)), (1, k == n_g - 1, t)):
            if activo:
                a, b = anillos[extremo], interiores[extremo]
                for i in range(n):
                    j = (i + 1) % n
                    _quad(o, a[i], a[j], b[j], b[i], normal, _tono(col, 1.22))


def figura_codo_rect(esc):
    ri, ro, b, n = 0.9, 2.1, 0.75, 24
    o = esc.objeto()
    # centro de la curva en (0, y, ro): radios ri (garganta) y ro (talón)
    Pc = lambda rr, a, y: (rr * math.sin(a), y, ro - rr * math.cos(a))
    angs = [math.pi / 2 * k / n for k in range(n + 1)]
    for a0, a1 in zip(angs, angs[1:]):
        m = (a0 + a1) / 2
        rad = (math.sin(m), 0, -math.cos(m))
        _quad(o, Pc(ro, a0, -b / 2), Pc(ro, a1, -b / 2), Pc(ro, a1, b / 2), Pc(ro, a0, b / 2), rad)      # talón
        _quad(o, Pc(ri, a0, -b / 2), Pc(ri, a1, -b / 2), Pc(ri, a1, b / 2), Pc(ri, a0, b / 2), _mul(rad, -1))  # garganta
        for y, s in ((-b / 2, -1), (b / 2, 1)):                                                            # tapas
            _quad(o, Pc(ri, a0, y), Pc(ro, a0, y), Pc(ro, a1, y), Pc(ri, a1, y), (0, s, 0))


def figura_tronco_cono(esc):
    o = esc.objeto()
    a = _circ((0, 0, 0), (1, 0, 0), (0, 1, 0), 1.25, 64)
    b = _circ((0, 0, 1.5), (1, 0, 0), (0, 1, 0), 0.62, 64)
    _tubo(o, a, b, _eje_z)


def figura_tronco_piramide(esc):
    o = esc.objeto()
    A, B, a, b, H = 1.3, 1.05, 0.5, 0.42, 1.5
    sup = [(A, B, H), (-A, B, H), (-A, -B, H), (A, -B, H)]
    inf = [(a, b, 0.0), (-a, b, 0.0), (-a, -b, 0.0), (a, -b, 0.0)]
    for i in range(4):
        j = (i + 1) % 4
        m = _mul(_add(sup[i], sup[j], inf[j], inf[i]), 0.25)
        _quad(o, sup[i], sup[j], inf[j], inf[i], _sub(m, _eje_z(m)))


def figura_transicion_rect_red(esc):
    o = esc.objeto()
    ha, hb, r, H, m = 1.25, 0.95, 0.6, 1.45, 12
    q = lambda a: (r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), H)
    lados = [((ha, -hb, 0), -90), ((ha, hb, 0), 0), ((-ha, hb, 0), 90), ((-ha, -hb, 0), 180)]
    for i, (c, ang) in enumerate(lados):
        prev = lados[i - 1][0]
        t = q(ang)
        _quad(o, prev, c, t, t, _sub(_mul(_add(prev, c, t), 1 / 3), _eje_z(t)))        # cara plana
        for k in range(m):                                                              # cono de esquina
            a, b = q(ang + 90 * k / m), q(ang + 90 * (k + 1) / m)
            _quad(o, c, a, b, b, _sub(_mul(_add(c, a, b), 1 / 3), _eje_z(a)))


def _caño_inglete(esc, a, b, r, plano_a, plano_b, col, costura=False, n=48, o=None):
    """Cilindro de eje a→b cuyos extremos se cortan por planos (punto, normal); None = corte recto."""
    u = _norm(_sub(b, a))
    ref = (0.0, 1.0, 0.0) if abs(u[1]) < 0.9 else (1.0, 0.0, 0.0)
    e1 = _norm(_cross(u, ref))
    e2 = _cross(u, e1)
    anillos = []
    for c, pl in ((a, plano_a), (b, plano_b)):
        ring = []
        for j in range(n):
            ph = 2 * math.pi * j / n
            g = _add(c, _mul(e1, r * math.cos(ph)), _mul(e2, r * math.sin(ph)))
            if pl is not None:
                s_ = _dot(_sub(pl[0], g), pl[1]) / _dot(u, pl[1])
                g = _add(g, _mul(u, s_))
            ring.append(g)
        anillos.append(ring)
    o = o if o is not None else esc.objeto()
    cen = lambda q: _add(a, _mul(u, _dot(_sub(q, a), u)))
    m = 8                                              # franjas a lo largo: el orden de dibujo sale mejor
    ints = [[_add(_mul(p0, 1 - k / m), _mul(p1, k / m)) for p0, p1 in zip(*anillos)] for k in range(m + 1)]
    for k in range(m):
        _tubo(o, ints[k], ints[k + 1], cen, col, costura=costura and k == 0)


def figura_curva_directa(esc, ang=60.0):
    r, L = 0.52, 1.7
    al = math.radians(ang)
    d1, d2 = (1.0, 0.0, 0.0), (math.cos(al), 0.0, math.sin(al))
    V = (0.0, 0.0, 0.0)
    pl = (V, _norm(_add(d1, d2)))
    _caño_inglete(esc, _mul(d1, -L), V, r, None, pl, NARANJA)
    _caño_inglete(esc, V, _mul(d2, L), r, pl, None, _tono(NARANJA, 0.93), costura=True)


def figura_curva_directa_90(esc):
    figura_curva_directa(esc, 90.0)


def figura_desvio_paralelo(esc):
    r, L, Li, al = 0.45, 1.3, 1.9, math.radians(45)
    d1, d2 = (1.0, 0.0, 0.0), (math.cos(al), 0.0, math.sin(al))
    n = _norm(_add(d1, d2))
    V1 = (0.0, 0.0, 0.0)
    V2 = _mul(d2, Li)
    p1, p2 = (V1, n), (V2, n)
    o = esc.objeto()                                   # un solo objeto: los interiores quedan tapados por los vecinos
    _caño_inglete(esc, _mul(d1, -L), V1, r, None, p1, NARANJA, o=o)
    _caño_inglete(esc, V1, V2, r, p1, p2, _tono(NARANJA, 0.93), costura=True, o=o)
    _caño_inglete(esc, V2, _add(V2, _mul(d1, L)), r, p2, None, NARANJA, costura=True, o=o)


def figura_helicoide(esc, vueltas=1.6, n=72, *, R=1.25, r=.32, paso=1.05):
    """Hélice de sinfín alrededor de un eje vertical: ala (superficie helicoidal) y eje."""
    eje = ala = esc.objeto()                          # un solo objeto: el ala pasa por delante y por detrás del eje
    z0, z1 = -R / 5, paso * vueltas + R / 5
    _tubo(eje, _circ((0, 0, z0), (1, 0, 0), (0, 1, 0), r * 0.98, 40), _circ((0, 0, z1), (1, 0, 0), (0, 1, 0), r * 0.98, 40),
          _eje_z, _tono(NARANJA, 0.85))
    m = int(n * vueltas)
    h = lambda rad, k: (rad * math.cos(2 * math.pi * k / n), rad * math.sin(2 * math.pi * k / n), paso * k / n)
    for k in range(m):
        a, b, c, d = h(r, k), h(R, k), h(R, k + 1), h(r, k + 1)
        nrm = _cross(_sub(b, a), _sub(d, a))
        _quad(ala, a, b, c, d, nrm if nrm[2] > 0 else _mul(nrm, -1), NARANJA, col_int=_tono(NARANJA, 0.7))


def figura_letras(esc):
    """Cartel de chapa con «ABC» calado, hecho con el mismo motor de Letras (cartel de 3 × 2)."""
    from .letras import Letras
    g = Letras()
    v = g.leer(dict(g.valores_defecto(), marco="Rectángulo", marco_ancho=300, marco_alto=200, margen=26, detalle=14,
                    texto="ABC", fuente="Archivo Black", tam1=100, texto2="", agujeros="Ninguno"))
    p = g.generar(v, 2.0)[0]
    polis = [d[0] for c, t, d in p.ents if c == "CORTE" and t == "poly"]
    k, ox, oy = 0.01, -1.5, -1.0
    a_icono = lambda pts: [(ox + x * k, oy + y * k) for x, y in pts]
    return [{"pts": a_icono(polis[0]), "agujeros": [a_icono(q) for q in polis[1:]], "t": 0.12, "z": 0.0}]


def figura_cartel_figura(esc):
    """Cartel de panadería (arco arriba, figura + texto calados), hecho con el mismo motor de Cartel con figura."""
    from .plantillas import Plantilla
    from shapely.geometry import Point
    g = Plantilla()
    v = g.leer(dict(g.valores_defecto(), figura="Panadería", marco="Arco arriba", marco_ancho=240, marco_alto=300,
                    margen=14, texto=idioma.trad("PAN"), adorno="Ninguno"))
    p = g.generar(v, 1.0)[0]
    polis = [d[0] for c, t, d in p.ents if c == "CORTE" and t == "poly"]
    polis += [list(Point(d[0], d[1]).buffer(d[2], quad_segs=8).exterior.coords)[:-1]
              for c, t, d in p.ents if c == "CORTE" and t == "circle"]
    k, ox, oy = 0.0085, -1.02, -1.275
    a_icono = lambda pts: [(ox + x * k, oy + y * k) for x, y in pts]
    return [{"pts": a_icono(polis[0]), "agujeros": [a_icono(q) for q in polis[1:]], "t": 0.12, "z": 0.0}]


def figura_panel(esc):
    """Chapa calada con el patrón orgánico, hecha con el mismo motor de Paneles calados (chapa de 3 × 2)."""
    from .paneles import PanelCalado
    g = PanelCalado()
    v = g.leer(dict(g.valores_defecto(), marco_ancho=300, marco_alto=200, margen=14, celda=48, radio=4,
                    nervio=6, hueco_min=8, variante=3))
    g.generar(v, 2.0)
    k, ox, oy = 0.01, -1.5, -1.0
    pts = [(ox, oy), (ox + 3, oy), (ox + 3, oy + 2), (ox, oy + 2)]
    hs = [[(ox + x * k, oy + y * k) for x, y in list(h.geo.exterior.coords)[:-1]] for h in g.huecos]
    return [{"pts": pts, "agujeros": hs, "t": 0.12, "z": 0.0}]


def _figura_iconos(gid, icono, marco, W, H):
    """Chapa con un ícono calado, hecha con el mismo motor de «Íconos» (cartel de W × H, en centésimas)."""
    from .senales import GENERADORES
    g = next(x for x in GENERADORES if x.id == gid)
    v = g.leer(dict(g.valores_defecto(), icono=icono, modo="Calado", marco=marco, marco_ancho=W, marco_alto=H,
                    margen=0.13 * min(W, H), detalle=0.06 * min(W, H), tam_m=100, puente=3))
    p = g.generar(v, 2.0)[0]
    polis = [d[0] for c, t, d in p.ents if c == "CORTE" and t == "poly"]
    k, ox, oy = 0.01, -W / 200, -H / 200
    a_icono = lambda pts: [(ox + x * k, oy + y * k) for x, y in pts]
    return [{"pts": a_icono(polis[0]), "agujeros": [a_icono(q) for q in polis[1:]], "t": 0.12, "z": 0.0}]


def _figura_logo(esc):
    """Chapa con el dibujo de muestra de «Logo / imagen» (sol y montañas) calado con puentes."""
    from shapely import affinity
    from .letras import con_puentes
    from .logo import figura_muestra
    G = affinity.scale(figura_muestra(), 1.9, 1.9, origin=(0, 0))
    G = affinity.translate(G, 150 - (G.bounds[0] + G.bounds[2]) / 2, 100 - (G.bounds[1] + G.bounds[3]) / 2)
    polis, _, _ = con_puentes(G, 5)
    k, ox, oy = 0.01, -1.5, -1.0
    a = lambda pts: [(ox + x * k, oy + y * k) for x, y in pts]
    placa = [(0, 0), (300, 0), (300, 200), (0, 200)]
    hue = [a(list(q.exterior.coords)[:-1]) for q in polis]
    return [{"pts": a(placa), "agujeros": hue, "t": 0.12, "z": 0.0}]


FIGURAS = {
    "rectangulo": figura_rectangulo, "disco": figura_disco, "brida": figura_brida,
    "t_cil_cil": figura_t_cil_cil, "t_rect_cil": figura_t_rect_cil, "t_cil_rect": figura_t_cil_rect,
    "codo_sectores": figura_codo_sectores, "codo_rect": figura_codo_rect, "tronco_cono": figura_tronco_cono, "tronco_piramide": figura_tronco_piramide,
    "transicion_rect_red": figura_transicion_rect_red,
    "curva_directa": figura_curva_directa, "curva_directa_90": figura_curva_directa_90,
    "desvio_paralelo": figura_desvio_paralelo,
    "helicoide": figura_helicoide,
    "paneles": figura_panel,
    "letras": figura_letras,
    "logo": _figura_logo,
    "cartel_figura": figura_cartel_figura,
    "iconos_banos": lambda esc: _figura_iconos("iconos_banos", "Hombre y mujer", "Rectángulo", 300, 200),
    "iconos_prohibicion": lambda esc: _figura_iconos("iconos_prohibicion", "Prohibido estacionar", "Rectángulo",
                                                     240, 240),
    "iconos_seguridad": lambda esc: _figura_iconos("iconos_seguridad", "Salida", "Rectángulo", 300, 200),
    "iconos_comercio": lambda esc: _figura_iconos("iconos_comercio", "Café", "Rectángulo", 300, 200),
    "iconos_varios": lambda esc: _figura_iconos("iconos_varios", "Mascotas", "Rectángulo", 300, 200),
}


def imagen(gen_id, w, h, radio=0, fuera=None):
    """Imagen RGB de w×h px del generador, o None si no tiene figura definida acá.
    radio / fuera: esquinas redondeadas sobre el color 'fuera' (el de la tarjeta)."""
    fn = FIGURAS.get(gen_id)
    if fn is None:
        return None
    esc = Escena()
    planos = fn(esc) or []
    big = esc.dibujar(w, h, planos)
    if radio and fuera:
        base = Image.new("RGB", big.size, fuera)
        mask = Image.new("L", big.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, big.size[0] - 1, big.size[1] - 1), radius=radio * SS, fill=255)
        base.paste(big, mask=mask)
        big = base
    return big.resize((w, h), Image.LANCZOS)
