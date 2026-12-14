"""Curva directa (codo de inglete) y desvío circular paralelo: caños redondos unidos por cortes oblicuos.

Todos los tramos son cilindros de radio neutro r. En cada unión el plano de corte biseca el ángulo
entre los dos ejes (β = ángulo / 2), así que la altura del desarrollo en cada generatriz es
    altura(θ) = L + r · cos θ · tan β        (θ = 0 en el talón, θ = π en la garganta)
con L medido sobre el eje, desde el extremo libre hasta el vértice (cruce de los dos ejes).
"""
import math

import idioma
from .base import Generador, Param, PiezaGen, dividir_rango, fmt
from .codo_sectores import COSTURA

N = 360


def _tira(nombre, cantidad, v, r, inf_fn, sup_fn):
    """Piezas (una por parte) de la tira desarrollada entre dos curvas y(θ). El desarrollo se apoya en y ≥ 0."""
    W = 2 * math.pi * r
    th0 = COSTURA[v["costura"]]
    xs, inf, sup = [], [], []
    for k in range(N + 1):
        th = th0 + 2 * math.pi * k / N
        xs.append(W * k / N)
        inf.append(inf_fn(th))
        sup.append(sup_fn(th))
    base = min(inf)
    inf = [y - base for y in inf]
    sup = [y - base for y in sup]
    rangos = dividir_rango(N, v["partes"])
    out = []
    for j, (i0, i1) in enumerate(rangos, 1):
        nom = nombre + (f" {j}/{len(rangos)}" if len(rangos) > 1 else "")
        p = PiezaGen(nom, cantidad)
        x0 = xs[i0]
        a = [(xs[i] - x0, sup[i]) for i in range(i0, i1 + 1)]
        b = [(xs[i] - x0, inf[i]) for i in range(i0, i1 + 1)]
        p.poly(a + list(reversed(b)))
        for q in range(4):                                  # generatrices de referencia (marcar, no cortar)
            kq = round(N * q / 4)
            if i0 < kq < i1:
                xm = xs[kq] - x0
                p.line((xm, inf[kq]), (xm, inf[kq] + 6))
                p.line((xm, sup[kq]), (xm, sup[kq] - 6))
        out.append(p)
    return out


def _radio(self_d, t):
    if t <= 0 or t >= self_d / 2:
        raise ValueError(idioma.trad("Espesor inválido para ese diámetro."))
    return (self_d - t) / 2


class CurvaDirecta(Generador):
    id = "curva_directa"
    nombre = "Curva directa"
    descripcion = ("Codo de caño redondo con un solo corte oblicuo (inglete): dos tramos rectos con el ángulo que "
                   "pidas. Cada tramo se mide sobre el eje, hasta el cruce de los dos ejes.")
    params = [
        Param("d", "Ø exterior", 200, minimo=10,
              ayuda="Diámetro exterior del caño."),
        Param("ang", "Ángulo de la curva", 60, unidad="°", minimo=5, maximo=150,
              ayuda="Cuánto cambia de dirección el caño (90° = codo en escuadra). Lleva un solo corte oblicuo."),
        Param("l1", "Largo del tramo 1 (al eje)", 300, minimo=1,
              ayuda=("Largo de un tramo sobre el eje, desde el extremo libre hasta el cruce de los dos ejes. Tiene"
                     " que ser mayor que el radio × tan(ángulo / 2).")),
        Param("l2", "Largo del tramo 2 (al eje)", 300, minimo=1,
              ayuda="Largo del otro tramo, medido igual (extremo libre → cruce de los ejes)."),
        Param("costura", "Costura", "Garganta", unidad="", tipo="opcion", opciones=list(COSTURA),
              grupo="Armado", ayuda=("Dónde queda la soldadura longitudinal del caño: garganta (lado interior de la curva), talón "
                     "(lado exterior) o costado.")),
        Param("partes", "Dividir cada tramo en partes", 1, unidad="", minimo=1, maximo=8, tipo="int",
              grupo="Armado", ayuda=("Corta el desarrollo en esa cantidad de chapas iguales, para que entre en la plancha o sea "
                     "más fácil de rolar. Cada parte lleva su costura.")),
    ]

    def angulo(self, v):
        return v.get("ang", 90.0)

    def resumen(self, v):
        return f"Ø{fmt(v['d'])} {fmt(self.angulo(v))}° {fmt(v['l1'])}+{fmt(v['l2'])}"

    def generar(self, v, t):
        r = _radio(v["d"], t)
        tb = math.tan(math.radians(self.angulo(v)) / 2)
        for k in ("l1", "l2"):
            if v[k] <= r * tb:
                raise ValueError(idioma.trad("El largo del tramo debe ser mayor que {v1} mm (r · tan(ángulo/2)) para que la garganta tenga chapa.", v1=fmt(r * tb)))
        base = idioma.trad("Curva directa {r}", r=self.resumen(v))
        ig = v["l1"] == v["l2"]
        out = []
        for nom, L, cant in ((base + (idioma.trad(" - tramo") if ig else idioma.trad(" - tramo 1")), v["l1"], 2 if ig else 1),
                             (base + idioma.trad(" - tramo 2"), v["l2"], 1)):
            if not ig or not out:
                out += _tira(nom, cant, v, r, lambda th: 0.0, lambda th, L=L: L + r * math.cos(th) * tb)
        return out

    def icono(self, cv, w, h):
        from .base import C_CUERPO, C_CUERPO2, C_LINEA
        a = math.radians(self.angulo(self.valores_defecto()))
        cx, cy, L, r = w * 0.40, h * 0.62, w * 0.34, h * 0.13
        for (ex, ey), col in (((cx - L, cy), C_CUERPO), ((cx + math.cos(a) * L, cy - math.sin(a) * L), C_CUERPO2)):
            dx, dy = ex - cx, ey - cy
            n = math.hypot(dx, dy)
            nx, ny = -dy / n * r, dx / n * r
            cv.create_polygon(cx + nx, cy + ny, cx - nx, cy - ny, ex - nx, ey - ny, ex + nx, ey + ny,
                              fill=col, outline=C_LINEA)


class CurvaDirecta90(CurvaDirecta):
    id = "curva_directa_90"
    nombre = "Curva directa 90°"
    descripcion = "Codo de caño redondo en escuadra, con un solo corte a 45° (inglete). Dos tramos rectos."
    params = [p for p in CurvaDirecta.params if p.clave != "ang"]

    def angulo(self, v):
        return 90.0


class DesvioParalelo(Generador):
    id = "desvio_paralelo"
    nombre = "Desvío circular paralelo"
    descripcion = ("Desvío en Z de caño redondo: entrada y salida paralelas, corridas una distancia dada, unidas "
                   "por un tramo inclinado con dos cortes oblicuos. Los tres tramos se miden sobre el eje.")
    params = [
        Param("d", "Ø exterior", 200, minimo=10,
              ayuda="Diámetro exterior del caño."),
        Param("desp", "Desplazamiento entre ejes", 250, minimo=1,
              ayuda=("Distancia entre el eje de entrada y el de salida, medida perpendicular a ellos (cuánto «se "
                     "corre» el caño).")),
        Param("ang", "Ángulo del tramo inclinado", 45, unidad="°", minimo=5, maximo=85,
              ayuda=("Inclinación del tramo del medio respecto de los tramos rectos. Con más ángulo, el desvío es "
                     "más corto.")),
        Param("l1", "Largo del tramo de entrada (al eje)", 300, minimo=1,
              ayuda=("Largo del tramo de entrada sobre el eje, desde el extremo libre hasta el cruce con el eje "
                     "del tramo inclinado. Tiene que ser mayor que el radio × tan(ángulo / 2).")),
        Param("l3", "Largo del tramo de salida (al eje)", 300, minimo=1,
              ayuda="Largo del tramo de salida, medido igual."),
        Param("costura", "Costura", "Garganta", unidad="", tipo="opcion", opciones=list(COSTURA),
              grupo="Armado", ayuda=("Dónde queda la soldadura longitudinal del caño: garganta (lado interior de la curva), talón "
                     "(lado exterior) o costado.")),
        Param("partes", "Dividir cada tramo en partes", 1, unidad="", minimo=1, maximo=8, tipo="int",
              grupo="Armado", ayuda=("Corta el desarrollo en esa cantidad de chapas iguales, para que entre en la plancha o sea "
                     "más fácil de rolar. Cada parte lleva su costura.")),
    ]

    def largo_inclinado(self, v):
        """Largo del tramo del medio sobre el eje (de vértice a vértice)."""
        return v["desp"] / math.sin(math.radians(v["ang"]))

    def resumen(self, v):
        return idioma.trad("Ø{d} desv.{desp} {ang}°", d=fmt(v['d']), desp=fmt(v['desp']), ang=fmt(v['ang']))

    def generar(self, v, t):
        r = _radio(v["d"], t)
        tb = math.tan(math.radians(v["ang"]) / 2)
        for k in ("l1", "l3"):
            if v[k] <= r * tb:
                raise ValueError(idioma.trad("El largo de los tramos rectos debe ser mayor que {v1} mm (r · tan(ángulo/2)) para que la garganta tenga chapa.", v1=fmt(r * tb)))
        Li = self.largo_inclinado(v)
        base = idioma.trad("Desvío {r}", r=self.resumen(v))
        ig = v["l1"] == v["l3"]
        out = []
        for nom, L, cant in ((base + (idioma.trad(" - tramo recto") if ig else idioma.trad(" - entrada")), v["l1"], 2 if ig else 1),
                             (base + idioma.trad(" - salida"), v["l3"], 1)):
            if not ig or not out:
                out += _tira(nom, cant, v, r, lambda th: 0.0, lambda th, L=L: L + r * math.cos(th) * tb)
        # tramo del medio: los dos talones quedan de lados opuestos (la Z): ambos bordes son la misma curva
        out += _tira(base + idioma.trad(" - inclinado"), 1, v, r,
                     lambda th: -r * math.cos(th) * tb, lambda th: Li - r * math.cos(th) * tb)
        return out

    def icono(self, cv, w, h):
        from .base import C_CUERPO, C_CUERPO2, C_LINEA
        r = h * 0.10
        pts = [(w * 0.08, h * 0.72), (w * 0.34, h * 0.72), (w * 0.62, h * 0.30), (w * 0.92, h * 0.30)]
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy)
            nx, ny = -dy / n * r, dx / n * r
            cv.create_polygon(a[0] + nx, a[1] + ny, a[0] - nx, a[1] - ny, b[0] - nx, b[1] - ny, b[0] + nx, b[1] + ny,
                              fill=C_CUERPO if i != 1 else C_CUERPO2, outline=C_LINEA)


GENERADORES = [CurvaDirecta90(), CurvaDirecta(), DesvioParalelo()]
