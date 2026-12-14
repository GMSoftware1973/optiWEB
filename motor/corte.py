"""
Orden de corte de una plancha. FastCAM respeta el orden de las entidades del DXF, así que el orden
del archivo es el orden en que corta la mesa.

Reglas:
  1. Dentro de cada pieza, los contornos interiores (agujeros) antes que el exterior.
  2. Una pieza ubicada dentro del agujero de otra se corta antes que esa otra (si no, se cae con el recorte).
  3. Entre piezas: vecino más cercano desde el origen de la mesa (abajo a la izquierda), mejorado con 2-opt.
  4. Cada contorno arranca en su punto más cercano a donde quedó la antorcha: en las polilíneas cerradas se
     rota la lista de vértices y en las cadenas de líneas/arcos se rota la cadena. Los círculos quedan como
     CIRCLE (FastCAM decide su entrada); para medir el recorrido se toma su punto más cercano.
La geometría no cambia: solo el orden de las entidades y el vértice de arranque.
"""
import math
import time

import numpy as np
from ezdxf import path as ezpath
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

TOL = 0.05          # mm: extremos más cercanos que esto se consideran unidos (igual que Pieza)
APLANADO = 0.1      # mm: precisión de las curvas para ordenar y medir
T_MAX = 2.0         # s: tope de la mejora 2-opt por plancha


class Contorno:
    """Contorno de corte: entidades encadenadas (en orden), puntos aplanados y dónde puede arrancar."""

    def __init__(self, ents, pts, cerrado):
        self.ents, self.pts, self.cerrado = list(ents), pts, cerrado
        self.circulo = None         # (cx, cy, r): arranca en cualquier punto
        self.inicios = None         # np.array Nx2 de arranques posibles (vértices / nodos de la cadena)
        self.tipo = None            # "poli" (rota vértices) | "cadena" (rota entidades) | None
        self.prof = 0.0             # anidamiento dentro de la pieza (mayor = más adentro = antes)
        self.ambiguo = False

    def arranque(self, cur):
        """(distancia, punto, k) del mejor arranque desde cur. k = rotación (None = como está)."""
        if self.circulo:
            cx, cy, r = self.circulo
            d = math.hypot(cur[0] - cx, cur[1] - cy)
            p = (cx + r, cy) if d < 1e-9 else (cx + r * (cur[0] - cx) / d, cy + r * (cur[1] - cy) / d)
            return abs(d - r), p, None
        if self.inicios is not None:
            dd = np.hypot(self.inicios[:, 0] - cur[0], self.inicios[:, 1] - cur[1])
            k = int(np.argmin(dd))
            return float(dd[k]), (float(self.inicios[k, 0]), float(self.inicios[k, 1])), k
        return math.dist(cur, self.pts[0]), self.pts[0], None

    def fin(self, inicio):
        """Dónde queda la antorcha al terminar (cerrado: donde arrancó)."""
        return inicio if self.cerrado else self.pts[-1]

    def entidades(self, k):
        """Entidades listas para el DXF, arrancando en el inicio k (modifica las copias: usar una vez)."""
        if k is None or k == 0:
            return list(self.ents)
        if self.tipo == "poli":
            e = self.ents[0]
            pts = list(e.get_points("xyseb"))
            e.set_points(pts[k:] + pts[:k], format="xyseb")
            return [e]
        return self.ents[k:] + self.ents[:k]


# ------------------------------------------------------------------ contornos de una pieza
def _aplanar(e):
    try:
        return [(v.x, v.y) for v in ezpath.make_path(e).flattening(APLANADO)]
    except Exception:
        return []


def _simple(e, pts):
    """Contorno de una sola entidad cerrada (círculo, polilínea cerrada, spline o elipse cerrada)."""
    c = Contorno([e], pts, True)
    tipo = e.dxftype()
    try:
        plano = tuple(round(v, 9) for v in e.dxf.extrusion) == (0, 0, 1)
    except Exception:
        plano = False
    if tipo == "CIRCLE" and plano:
        c.circulo = (e.dxf.center.x, e.dxf.center.y, e.dxf.radius)
    elif tipo == "LWPOLYLINE" and e.closed and len(e) > 1:
        ocs, z = e.ocs(), e.dxf.elevation
        c.inicios = np.array([tuple(ocs.to_wcs((x, y, z)))[:2] for x, y in e.get_points("xy")])
        c.tipo = "poli"
    return c


def contornos(ents):
    """Agrupa las entidades de corte de una pieza en contornos (cadenas por extremos comunes).
    Devuelve None si la topología es ambigua (más de dos entidades en un mismo extremo)."""
    simples, sueltas = [], []
    for e in ents:
        pts = _aplanar(e)
        if len(pts) < 2:
            continue
        if len(pts) > 2 and math.dist(pts[0], pts[-1]) <= TOL:
            simples.append(_simple(e, pts))
        else:
            sueltas.append((e, pts))
    celdas, nodos = {}, []

    def nodo(p):
        cx, cy = int(math.floor(p[0] / TOL)), int(math.floor(p[1] / TOL))
        for i in (cx - 1, cx, cx + 1):
            for j in (cy - 1, cy, cy + 1):
                for n in celdas.get((i, j), ()):
                    if math.dist(nodos[n], p) <= TOL:
                        return n
        nodos.append(p)
        celdas.setdefault((cx, cy), []).append(len(nodos) - 1)
        return len(nodos) - 1

    ext = [(nodo(pts[0]), nodo(pts[-1])) for _, pts in sueltas]
    usos = {}
    for i, (a, b) in enumerate(ext):
        usos.setdefault(a, []).append(i)
        usos.setdefault(b, []).append(i)
    if any(len(v) > 2 for v in usos.values()):
        return None
    hecho, out = [False] * len(sueltas), list(simples)
    for i0 in range(len(sueltas)):
        if hecho[i0]:
            continue
        hecho[i0] = True
        cad, ns = [i0], [ext[i0][0], ext[i0][1]]          # nodos: ns[j] = inicio de cad[j]
        while True:                                         # hacia adelante
            sig = [i for i in usos[ns[-1]] if not hecho[i]]
            if not sig:
                break
            i = sig[0]
            hecho[i] = True
            cad.append(i)
            ns.append(ext[i][1] if ext[i][0] == ns[-1] else ext[i][0])
        while True:                                         # hacia atrás
            ant = [i for i in usos[ns[0]] if not hecho[i]]
            if not ant:
                break
            i = ant[0]
            hecho[i] = True
            cad.insert(0, i)
            ns.insert(0, ext[i][1] if ext[i][0] == ns[0] else ext[i][0])
        cerrado = ns[0] == ns[-1] and len(cad) > 1
        pts = []
        for j, i in enumerate(cad):                         # puntos en el sentido de la cadena
            p = sueltas[i][1]
            pts.extend(p if math.dist(p[0], nodos[ns[j]]) <= TOL else p[::-1])
        c = Contorno([sueltas[i][0] for i in cad], pts, cerrado)
        if cerrado:
            c.inicios = np.array([nodos[n] for n in ns[:-1]])
            c.tipo = "cadena"
        out.append(c)
    polys = []
    for c in out:
        try:
            pg = Polygon(c.pts) if c.cerrado and len(c.pts) > 3 else None
            polys.append(pg if pg is not None and pg.is_valid and pg.area > 0 else None)
        except Exception:
            polys.append(None)
    for c in out:                                           # anidamiento: cuántos contornos lo encierran
        p = Point(c.pts[0])
        c.prof = sum(1 for q, d in zip(polys, out) if q is not None and d is not c and q.contains(p))
        if not c.cerrado:
            c.prof += 0.5                                   # cortes abiertos: antes que su contorno
    return out


# ------------------------------------------------------------------ orden de una plancha
class _Pieza:
    def __init__(self, ents):
        conts = contornos(ents)
        if conts is None:                                   # ambigua: un bloque en el orden original
            pts = [p for e in ents for p in _aplanar(e)] or [(0.0, 0.0)]
            bloque = Contorno(ents, pts, False)
            bloque.ambiguo = True
            conts = [bloque]
        niveles = sorted({c.prof for c in conts}, reverse=True)
        self.grupos = [[c for c in conts if c.prof == n] for n in niveles]
        self.n_contornos = len(conts)
        ent = []
        for c in self.grupos[0]:                            # posibles entradas, para elegir la próxima pieza
            if c.circulo:
                cx, cy, r = c.circulo
                ent += [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 12, False)]
            elif c.inicios is not None:
                ent += [tuple(p) for p in c.inicios]
            else:
                ent.append(c.pts[0])
        self.entradas = np.array(ent)

    def distancia(self, cur):
        return float(np.min(np.hypot(self.entradas[:, 0] - cur[0], self.entradas[:, 1] - cur[1])))

    def recorrer(self, cur, sig=None):
        """Corta la pieza desde cur: [(contorno, k)], posición final, vacío (mm). sig: la pieza que sigue;
        el último contorno (cerrado: termina donde arranca) arranca del lado que acorta llegar y salir."""
        sec, vacio = [], 0.0
        for n, g in enumerate(self.grupos):
            resto = list(g)
            while resto:
                mejor = min(((c.arranque(cur), c) for c in resto), key=lambda x: x[0][0])
                (d, p, k), c = mejor
                if sig is not None and n == len(self.grupos) - 1 and len(resto) == 1 \
                        and c.inicios is not None and c.cerrado:
                    I, E = c.inicios, sig.entradas
                    ida = np.hypot(I[:, 0] - cur[0], I[:, 1] - cur[1])
                    vuelta = np.min(np.hypot(I[:, None, 0] - E[None, :, 0], I[:, None, 1] - E[None, :, 1]), axis=1)
                    k = int(np.argmin(ida + vuelta))
                    d, p = float(ida[k]), (float(I[k, 0]), float(I[k, 1]))
                resto.remove(c)
                sec.append((c, k))
                vacio += d
                cur = c.fin(p)
        return sec, cur, vacio


class PasoCorte:
    """Contorno de la secuencia o bloque original si el encadenado es ambiguo."""

    def __init__(self, pieza, contorno):
        self.pieza = pieza
        self.cerrado, self.prof, self.ambiguo = contorno.cerrado, contorno.prof, contorno.ambiguo
        if self.ambiguo:
            self.tramos = tuple(p for e in contorno.ents if len(p := _aplanar(e)) >= 2)
        else:
            self.tramos = (contorno.pts,)
        largo = max(self.tramos, key=len, default=contorno.pts)
        self.punto = largo[len(largo) // 2]


class Orden:
    """Resultado: secuencia [(j, [entidades])] en orden de corte y recorridos en vacío (mm)."""

    def __init__(self, secuencia, vacio, vacio_original, perforaciones, pasos=()):
        self.secuencia, self.vacio, self.vacio_original = secuencia, vacio, vacio_original
        self.perforaciones = perforaciones
        self.pasos = pasos


def precedencias(geoms):
    """dentro[i] = piezas ubicadas en un agujero de la pieza i (se cortan antes que i)."""
    llenas = [unary_union([Polygon(p.exterior) for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"])
              for g in geoms]
    arbol = STRtree(llenas)
    dentro = [set() for _ in geoms]
    for j, g in enumerate(geoms):
        pt = g.representative_point()
        for i in arbol.query(pt):
            if i != j and llenas[i].contains(pt):
                dentro[i].add(j)
    return dentro


def _simular(piezas, orden, inicio, anticipar=True):
    sec, cur, vacio = [], inicio, 0.0
    for i, j in enumerate(orden):
        sig = piezas[orden[i + 1]] if anticipar and i + 1 < len(orden) else None
        s, cur, v = piezas[j].recorrer(cur, sig)
        sec.append((j, s))
        vacio += v
    return sec, vacio


def _goloso(piezas, dentro, inicio):
    n, hechos, orden, cur = len(piezas), set(), [], inicio
    while len(orden) < n:
        disp = [j for j in range(n) if j not in hechos and dentro[j] <= hechos]
        if not disp:                                        # ciclo (no debería pasar): lo que falte, en orden
            disp = [j for j in range(n) if j not in hechos]
        j = min(disp, key=lambda i: piezas[i].distancia(cur))
        _, cur, _ = piezas[j].recorrer(cur)
        orden.append(j)
        hechos.add(j)
    return orden


def _dos_opt(puntos, inicio, t_max):
    """2-opt de camino abierto que arranca en 'inicio' (fijo). Devuelve el orden de los índices de puntos."""
    n = len(puntos)
    if n < 3:
        return list(range(n))
    P = np.vstack([np.array(inicio)[None, :], np.array(puntos)])
    ruta = np.arange(n + 1)
    t0, mejora = time.time(), True
    while mejora and time.time() - t0 < t_max:
        mejora = False
        for i in range(n - 1):
            a, b = P[ruta[i]], P[ruta[i + 1]]
            ks = np.arange(i + 2, n + 1)
            C = P[ruta[ks]]
            d_ab = math.hypot(*(a - b))
            delta = np.hypot(*(C - a).T) - d_ab
            sig = np.where(ks < n, ks + 1, ks)
            D = P[ruta[sig]]
            tiene = ks < n
            delta = delta + np.where(tiene, np.hypot(*(D - b).T) - np.hypot(*(D - C).T), 0.0)
            m = int(np.argmin(delta))
            if delta[m] < -1e-6:
                k = ks[m]
                ruta[i + 1:k + 1] = ruta[i + 1:k + 1][::-1].copy()
                mejora = True
            if time.time() - t0 >= t_max:
                break
    return [int(r) - 1 for r in ruta[1:]]


def _reparar(orden, dentro):
    """Mueve cada pieza detrás de las que tiene en sus agujeros, si 2-opt las dejó antes."""
    for _ in range(len(orden)):
        cambio = False
        pos = {j: i for i, j in enumerate(orden)}
        for j in list(orden):
            if dentro[j]:
                ult = max(pos[i] for i in dentro[j])
                if ult > pos[j]:
                    orden.remove(j)
                    orden.insert(ult, j)
                    cambio = True
                    break
        if not cambio:
            break
    return orden


def vacio_archivo(ents, inicio=(0.0, 0.0)):
    """Recorrido en vacío (mm) cortando las entidades en el orden dado: de donde termina una a donde
    arranca la siguiente (una entidad abierta, por su extremo más cercano, como al encadenar un contorno).
    Mismo criterio para el orden original y el optimizado."""
    cur, total = inicio, 0.0
    lista = [(e, p) for e in ents if len(p := _aplanar(e)) >= 2]
    for i, (e, pts) in enumerate(lista):
        if e.dxftype() == "CIRCLE":
            d, p, _ = _simple(e, pts).arranque(cur)
            total += d if d > TOL else 0.0
            cur = p
            continue
        s, f = pts[0], pts[-1]
        if math.dist(cur, f) <= TOL < math.dist(cur, s):      # sigue la cadena, dibujada al revés
            s, f = f, s
        elif math.dist(cur, s) > TOL and i + 1 < len(lista):  # empieza un contorno: el extremo que no
            q = lista[i + 1][1]                               # comparte con la entidad siguiente
            if min(math.dist(s, q[0]), math.dist(s, q[-1])) <= TOL < min(math.dist(f, q[0]), math.dist(f, q[-1])):
                s, f = f, s
        d = math.dist(cur, s)
        total += d if d > TOL else 0.0
        cur = f
    return total


def ordenar_plancha(ents_por_pieza, geoms, inicio=(0.0, 0.0), t_max=T_MAX):
    """ents_por_pieza: entidades de corte (copias ya ubicadas en la plancha) de cada pieza, en el orden
    de colocación. geoms: geometría shapely de cada pieza ubicada. Devuelve un Orden."""
    piezas = [_Pieza(e) for e in ents_por_pieza]
    dentro = precedencias(geoms)
    original = vacio_archivo([e for ents in ents_por_pieza for e in ents], inicio)
    o1 = _goloso(piezas, dentro, inicio)
    sec1, _ = _simular(piezas, o1, inicio, False)
    salidas = []                                            # dónde termina cada pieza en el orden goloso
    for j, s in sec1:
        c, k = s[-1]
        salidas.append((j, c.arranque(c.pts[0])[1] if c.circulo else
                        (tuple(c.inicios[k]) if k is not None else c.pts[0])))
    puntos = [p for _, p in salidas]
    o2 = [salidas[i][0] for i in _dos_opt(puntos, inicio, t_max)]
    o2 = _reparar(o2, dentro)
    sec, _ = min((_simular(piezas, o, inicio, a) for o in (o1, o2) for a in (True, False)), key=lambda x: x[1])
    secuencia = [(j, [e for c, k in s for e in c.entidades(k)]) for j, s in sec]
    vacio = vacio_archivo([e for _, ents in secuencia for e in ents], inicio)
    pasos = tuple(PasoCorte(j, c) for j, s in sec for c, _ in s)
    return Orden(secuencia, vacio, original, sum(p.n_contornos for p in piezas), pasos)
