"""Curva redonda por sectores (codo de gajos)."""
import math

import idioma
from .base import Generador, Param, PiezaGen, dividir_rango, fmt, C_CUERPO, C_CUERPO2, C_BOCA, C_LINEA

N = 360
COSTURA = idioma.marcas({"Garganta": math.pi, "Talón": 0.0, "Costado": math.pi / 2})      # claves = valores guardados


class CodoSectores(Generador):
    id = "codo_sectores"
    nombre = "Curva redonda por sectores"
    descripcion = ("Codo de chapa en gajos: dos extremos (medio gajo) y gajos intermedios completos. "
                   "Los gajos encastran entre sí girados 180°, el nesting lo aprovecha.")
    params = [
        Param("d", "Ø exterior", 200, minimo=10,
              ayuda="Diámetro exterior del caño."),
        Param("ang", "Ángulo total de la curva", 90, unidad="°", minimo=5, maximo=180,
              ayuda="Cuánto gira la curva. 90° = codo en escuadra."),
        Param("piezas", "Cantidad de piezas (gajos)", 5, unidad="", minimo=2, maximo=24, tipo="int",
              ayuda=("Cantidad total de gajos, contando los dos extremos (que son medio gajo). Ej.: 5 = 2 extremos"
                     " + 3 intermedios. Más gajos = curva más suave.")),
        Param("rc", "Radio de curvatura (al eje)", 300, minimo=1,
              ayuda="Radio de la curva medido hasta el eje del caño. Lo usual: 1 a 1,5 veces el diámetro."),
        Param("recto", "Tramo recto en cada extremo", 0, minimo=0,
              ayuda=("Tramo recto que se suma en la punta de cada extremo (para soldar o embridar). 0 = sin tramo "
                     "recto.")),
        Param("costura", "Costura", "Garganta", unidad="", tipo="opcion", opciones=list(COSTURA),
              grupo="Armado", ayuda=("Dónde queda la soldadura longitudinal del caño: garganta (lado interior de la curva), talón "
                     "(lado exterior) o costado.")),
        Param("partes", "Dividir cada gajo en partes", 1, unidad="", minimo=1, maximo=8, tipo="int",
              grupo="Armado", ayuda="Corta cada gajo en esa cantidad de chapas, si no entra en la plancha."),
    ]

    def resumen(self, v):
        return f"Ø{fmt(v['d'])} {fmt(v['ang'])}° {v['piezas']}p"

    def datos(self, v, t):
        r = (v["d"] - t) / 2                        # radio neutro
        beta = math.radians(v["ang"]) / (2 * (v["piezas"] - 1))
        return r, beta

    def generar(self, v, t):
        if t <= 0 or t >= v["d"] / 2:
            raise ValueError(idioma.trad("Espesor inválido para ese diámetro."))
        r, beta = self.datos(v, t)
        rc = v["rc"]
        if rc <= v["d"] / 2:
            raise ValueError(idioma.trad("El radio de curvatura debe ser mayor que el radio del caño ({v1} mm).", v1=fmt(v['d'] / 2)))
        W = 2 * math.pi * r
        th0 = COSTURA[v["costura"]]
        xs, f = [], []
        for k in range(N + 1):
            th = th0 + 2 * math.pi * k / N
            xs.append(W * k / N)
            f.append(math.tan(beta) * (rc + r * math.cos(th)))   # media longitud de gajo en esa generatriz
        rangos = dividir_rango(N, v["partes"])
        n_med = v["piezas"] - 2
        piezas = []

        def armar(nombre, cant, arriba, abajo):
            for j, (i0, i1) in enumerate(rangos, 1):
                nom = nombre + (f" {j}/{len(rangos)}" if len(rangos) > 1 else "")
                p = PiezaGen(nom, cant)
                x0 = xs[i0]
                sup = [(xs[i] - x0, arriba[i]) for i in range(i0, i1 + 1)]
                inf = [(xs[i] - x0, abajo[i]) for i in range(i0, i1 + 1)]
                p.poly(sup + list(reversed(inf)))
                for q in range(4):
                    kq = round(N * q / 4)
                    if i0 < kq < i1:
                        xm = xs[kq] - x0
                        p.line((xm, abajo[kq]), (xm, abajo[kq] + 6))
                        p.line((xm, arriba[kq]), (xm, arriba[kq] - 6))
                piezas.append(p)

        base = idioma.trad("Codo {r}", r=self.resumen(v))
        armar(base + idioma.trad(" - extremo"), 2, [fi + v["recto"] for fi in f], [0.0] * (N + 1))
        if n_med > 0:
            armar(base + idioma.trad(" - intermedio"), n_med, f, [-fi for fi in f])
        return piezas

    def icono(self, cv, w, h):
        cx, cy = w * 0.22, h * 0.82
        R, r = min(w, h) * 0.52, min(w, h) * 0.14
        n = 4
        for k in range(n):
            a0 = math.pi / 2 * k / n
            a1 = math.pi / 2 * (k + 1) / n
            pts = []
            for a in (a0, a1):
                pts.append((cx + (R + r) * math.cos(a), cy - (R + r) * math.sin(a)))
            for a in (a1, a0):
                pts.append((cx + (R - r) * math.cos(a), cy - (R - r) * math.sin(a)))
            cv.create_polygon(*[c for p in pts for c in p], fill=C_CUERPO if k % 2 == 0 else C_CUERPO2,
                              outline=C_LINEA)
        # bocas
        cv.create_oval(cx + R - r, cy - 4, cx + R + r, cy + 6, fill=C_BOCA, outline=C_LINEA)
        cv.create_oval(cx - 6, cy - R - r, cx + 4, cy - R + r, fill=C_BOCA, outline=C_LINEA)


GENERADORES = [CodoSectores()]
