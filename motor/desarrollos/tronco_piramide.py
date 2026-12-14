"""Tronco de pirámide rectangular (fondo de tolva), con la boca menor centrada o descentrada.

Las 4 caras son trapecios planos (los lados de las dos bocas son paralelos). Se desarrolla por caras, con longitudes
verdaderas, sobre el espesor neutro. Armado: 1 pieza (3 pliegues + 1 soldadura), 2 mitades (1 pliegue cada una) o
4 caras sueltas. Los pliegues van en la capa PLEGADO (salen las muescas en V y el plano PDF).
"""
import math

from shapely.geometry import Polygon

import idioma
from .base import (Generador, Param, PiezaGen, fmt, C_CUERPO, C_CUERPO2, C_BOCA, C_LINEA)

TOL = 1e-9


# ------------------------------------------------------------------ geometría 3D
def vertices(A, B, a, b, x, y, h):
    """(superiores, inferiores): 4 esquinas de cada boca, antihorario visto desde arriba: (+,+), (−,+), (−,−), (+,−).
    La boca mayor (A × B) está a la altura h, centrada; la menor (a × b) a z = 0, corrida (x, y)."""
    sup = [(A / 2, B / 2, h), (-A / 2, B / 2, h), (-A / 2, -B / 2, h), (A / 2, -B / 2, h)]
    inf = [(x + a / 2, y + b / 2, 0.0), (x - a / 2, y + b / 2, 0.0), (x - a / 2, y - b / 2, 0.0),
           (x + a / 2, y - b / 2, 0.0)]
    return sup, inf


def corridas(A, B, a, b, x, y):
    """Corrida horizontal de cada cara (de la boca mayor a la menor), en el orden de las caras:
    0 = lado +y, 1 = lado −x, 2 = lado −y, 3 = lado +x. Negativa = la boca menor sale de la mayor."""
    return [B / 2 - y - b / 2, A / 2 + x - a / 2, B / 2 + y - b / 2, A / 2 - x - a / 2]


def _sub(p, q):
    return (p[0] - q[0], p[1] - q[1], p[2] - q[2])


def _dot(p, q):
    return p[0] * q[0] + p[1] * q[1] + p[2] * q[2]


def _unit(p):
    n = math.sqrt(_dot(p, p))
    return (p[0] / n, p[1] / n, p[2] / n)


def cara_2d(sup, inf, k):
    """Cara k (entre las esquinas k y k+1) en su plano: [T0, T1, B1, B0] con T0 en el origen, T0→T1 sobre x y la
    bajada hacia la boca menor hacia +y."""
    T0, T1, B0, B1 = sup[k], sup[(k + 1) % 4], inf[k], inf[(k + 1) % 4]
    ex = _unit(_sub(T1, T0))
    d = _sub(B0, T0)
    r = tuple(d[i] - _dot(d, ex) * ex[i] for i in range(3))
    ey = _unit(r)
    out = []
    for P in (T0, T1, B1, B0):
        v = _sub(P, T0)
        out.append((_dot(v, ex), _dot(v, ey)))
    # control de planitud: el 4.º vértice tiene que quedar en el plano de los otros tres
    n = (ex[1] * ey[2] - ex[2] * ey[1], ex[2] * ey[0] - ex[0] * ey[2], ex[0] * ey[1] - ex[1] * ey[0])
    for P in (B1,):
        if abs(_dot(_sub(P, T0), n)) > 1e-6:
            raise ValueError(idioma.trad("Las bocas no son paralelas: la cara no es plana."))
    return out


def encadenar(caras):
    """Pone las caras [T0, T1, B1, B0] una a continuación de la otra, girando cada una sobre la arista que comparte
    con la anterior (T1–B1 de la anterior = T0–B0 de la siguiente). Devuelve las caras ya colocadas."""
    col = [list(caras[0])]
    for c in caras[1:]:
        P, Q = col[-1][1], col[-1][2]
        a0, b0 = c[0], c[3]
        if abs(math.dist(P, Q) - math.dist(a0, b0)) > 1e-6:
            raise ValueError(idioma.trad("Las caras no comparten la arista (error de geometría)."))
        giro = math.atan2(Q[1] - P[1], Q[0] - P[0]) - math.atan2(b0[1] - a0[1], b0[0] - a0[0])
        cs, sn = math.cos(giro), math.sin(giro)
        nuevo = []
        for v in c:
            dx, dy = v[0] - a0[0], v[1] - a0[1]
            nuevo.append((P[0] + dx * cs - dy * sn, P[1] + dx * sn + dy * cs))
        col.append(nuevo)
    return col


def desarrollar(sup, inf, orden):
    """Caras en 'orden' (lista de índices consecutivos, con vuelta) desarrolladas en un tira.
    Devuelve (contorno, pliegues, caras_colocadas)."""
    col = encadenar([cara_2d(sup, inf, k % 4) for k in orden])
    sup2 = [col[0][0]] + [c[1] for c in col]
    inf2 = [col[0][3]] + [c[2] for c in col]
    contorno = sup2 + list(reversed(inf2))
    pliegues = [(sup2[j], inf2[j]) for j in range(1, len(col))]
    return contorno, pliegues, col


def alinear(contorno, pliegues):
    """Gira la pieza para que el lado largo de su rectángulo mínimo quede sobre x y la lleva al origen."""
    mr = Polygon(contorno).minimum_rotated_rectangle
    pts = list(mr.exterior.coords)[:4]
    lados = [(math.dist(pts[i], pts[(i + 1) % 4]), pts[i], pts[(i + 1) % 4]) for i in range(4)]
    _, p, q = max(lados, key=lambda s: s[0])
    giro = -math.atan2(q[1] - p[1], q[0] - p[0])
    cs, sn = math.cos(giro), math.sin(giro)

    def g(v):
        return (v[0] * cs - v[1] * sn, v[0] * sn + v[1] * cs)
    c2 = [g(v) for v in contorno]
    pl2 = [(g(a), g(b)) for a, b in pliegues]
    x0, y0 = min(v[0] for v in c2), min(v[1] for v in c2)
    return ([(x - x0, y - y0) for x, y in c2],
            [((a[0] - x0, a[1] - y0), (b[0] - x0, b[1] - y0)) for a, b in pl2])


class TroncoPiramide(Generador):
    id = "tronco_piramide"
    nombre = "Fondo de tolva (tronco de pirámide)"
    descripcion = ("Tronco de pirámide rectangular entre una boca mayor y una menor, centrada o descentrada "
                   "(fondo de tolva). Desarrollo por caras, en 1 pieza con pliegues, 2 mitades o 4 caras.")
    tiene_pliegues = True
    params = [
        Param("A", "Boca mayor: lado A (exterior)", 1000, minimo=5,
              ayuda="Lado A de la boca grande, medido por fuera."),
        Param("B", "Boca mayor: lado B (exterior)", 800, minimo=5,
              ayuda="Lado B de la boca grande, medido por fuera."),
        Param("a", "Boca menor: lado a (exterior)", 200, minimo=5,
              ayuda="Lado de la boca chica en la dirección de A, por fuera."),
        Param("b", "Boca menor: lado b (exterior)", 150, minimo=5,
              ayuda="Lado de la boca chica en la dirección de B, por fuera."),
        Param("x", "Corrimiento de la boca menor en A", 0, ayuda="Corre la boca chica en la dirección de A. 0 = centrada."),
        Param("y", "Corrimiento de la boca menor en B", 0, ayuda="Corre la boca chica en la dirección de B. 0 = centrada."),
        Param("h", "Altura entre bocas", 700, minimo=1,
              ayuda="Distancia entre los planos de las dos bocas."),
        Param("partes", "Armado (1 pieza, 2 mitades o 4 caras)", 1, unidad="", minimo=1, maximo=4, tipo="int",
              grupo="Armado", ayuda=("1 = una sola chapa con pliegues; 2 = dos mitades; 4 = una chapa por cara (para soldar en las"
                     " aristas).")),
        Param("inicio", "Cara donde empieza el desarrollo (0 a 3)", 0, unidad="", minimo=0, maximo=3, tipo="int",
              grupo="Armado", ayuda=("Cara en la que empieza el desarrollo: cambia dónde cae la soldadura. 0 = lado +y, 1 = −x, 2 "
                     "= −y, 3 = +x.")),
    ]

    def resumen(self, v):
        s = f"{fmt(v['A'])}x{fmt(v['B'])}/{fmt(v['a'])}x{fmt(v['b'])} h{fmt(v['h'])}"
        if v["x"] or v["y"]:
            s += f" desc {fmt(v['x'])},{fmt(v['y'])}"
        return s

    def neutro(self, v, t):
        """Medidas sobre el espesor neutro: (A, B, a, b)."""
        return v["A"] - t, v["B"] - t, v["a"] - t, v["b"] - t

    def generar(self, v, t):
        if v["partes"] not in (1, 2, 4):
            raise ValueError(idioma.trad("El armado es de 1 pieza, 2 mitades o 4 caras."))
        if t <= 0 or t >= min(v["a"], v["b"]) / 2:
            raise ValueError(idioma.trad("Espesor inválido para esas medidas."))
        A, B, a, b = self.neutro(v, t)
        runs = corridas(A, B, a, b, v["x"], v["y"])
        if min(runs) < -TOL:
            raise ValueError(idioma.trad("La boca menor se sale de la mayor: hay una pared en voladizo."))
        sup, inf = vertices(A, B, a, b, v["x"], v["y"], v["h"])
        n, s0 = v["partes"], v["inicio"]
        por = 4 // n
        piezas = []
        for j in range(n):
            orden = [s0 + j * por + i for i in range(por)]
            cont, pl, _ = desarrollar(sup, inf, orden)
            pg = Polygon(cont)
            if not pg.is_valid or pg.area <= 0:
                raise ValueError(idioma.trad("El desarrollo en una pieza se superpone: usá 2 mitades o 4 caras."))
            cont, pl = alinear(cont, pl)
            nom = idioma.trad("Fondo {r}", r=self.resumen(v)) + (f" {j + 1}/{n}" if n > 1 else "")
            p = PiezaGen(nom)
            p.poly(cont)
            for a_, b_ in pl:
                p.line(a_, b_, "PLEGADO")
            piezas.append(p)
        return piezas

    def icono(self, cv, w, h):
        x0, x1, y1 = w * 0.16, w * 0.84, h * 0.84
        x2, x3, y0 = w * 0.38, w * 0.62, h * 0.24
        cv.create_polygon(x0, y1, x2, y0, x3, y0, x1, y1, fill=C_CUERPO, outline=C_LINEA)
        cv.create_polygon(x3, y0, x1, y1, x1 - 10, y1 + 6, x3 - 4, y0 + 4, fill=C_CUERPO2, outline=C_LINEA)
        cv.create_polygon(x2, y0, x3, y0, x3 - 4, y0 - 6, x2 - 4, y0 - 6, fill=C_BOCA, outline=C_LINEA)


GENERADORES = [TroncoPiramide()]
