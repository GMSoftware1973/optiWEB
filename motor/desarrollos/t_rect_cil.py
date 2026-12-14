"""T: ramal rectangular sobre caño redondo (90°, centrado)."""
import math

import idioma
from .base import Generador, Param, PiezaGen, fmt, cil_h, caja


class TRectCil(Generador):
    id = "t_rect_cil"
    nombre = "T ramal rectangular sobre caño"
    descripcion = ("Ramal de sección rectangular apoyado sobre un caño redondo, a 90° y centrado. El ramal se arma "
                   "con 4 chapas: 2 caras rectas (lado A) y 2 caras con el corte curvo (lado B, van entre las "
                   "otras). Opcional: la chapa del caño con el agujero.")
    params = [
        Param("dp", "Ø exterior principal", 300, minimo=10,
              ayuda="Diámetro exterior del caño redondo sobre el que apoya el ramal."),
        Param("a", "Ramal: lado paralelo al eje del caño (A)", 200, minimo=5,
              ayuda="Lado del ramal paralelo al eje del caño. Las 2 caras A son rectas y van con el ancho completo."),
        Param("b", "Ramal: lado transversal al caño (B)", 150, minimo=5,
              ayuda=("Lado del ramal que cruza el caño. Las 2 caras B llevan el corte curvo y van entre las caras "
                     "A. Tiene que ser menor que el Ø del principal.")),
        Param("largo", "Largo del ramal (desde eje principal)", 300, minimo=1,
              ayuda="Desde el eje del caño hasta la boca libre del ramal."),
        Param("ppal", "Generar chapa del principal", "Sí", unidad="", tipo="opcion", opciones=["No", "Sí"],
              grupo="Chapa", ayuda="Sí = también sale la chapa del caño desarrollada, con el agujero rectangular ya cortado."),
        Param("largo_ppal", "Largo chapa del principal", 500, minimo=1,
              grupo="Chapa", ayuda="Largo de la chapa del principal (en la dirección de su eje). El agujero queda centrado."),
    ]

    def resumen(self, v):
        return f"{fmt(v['a'])}×{fmt(v['b'])} s/Ø{fmt(v['dp'])}"

    def generar(self, v, t):
        R, a, b, L = v["dp"] / 2, v["a"], v["b"], v["largo"]
        if t <= 0 or 2 * t >= min(a, b):
            raise ValueError(idioma.trad("Espesor inválido para esa sección."))
        yb = b / 2 - t                                  # cara interior de las caras A
        if yb >= R:
            raise ValueError(idioma.trad("El lado B del ramal es demasiado grande para ese caño."))
        base = idioma.trad("T rect {r}", r=self.resumen(v))
        h_a = L - math.sqrt(R * R - yb * yb)
        if h_a <= 0:
            raise ValueError(idioma.trad("Largo del ramal insuficiente: debe ser mayor que {v1:.1f} mm.", v1=math.sqrt(R*R - yb*yb)))
        cara_a = PiezaGen(idioma.trad("{base} - cara A", base=base), 2).poly([(0, 0), (a, 0), (a, h_a), (0, h_a)])
        cara_a.line((a / 2, 0), (a / 2, 8))
        n = 200
        curva = []
        for k in range(n + 1):
            y = -yb + 2 * yb * k / n
            curva.append((y + yb, L - math.sqrt(R * R - y * y)))
        wb = 2 * yb
        cara_b = PiezaGen(idioma.trad("{base} - cara B", base=base), 2).poly([(0, 0), (wb, 0)] + list(reversed(curva)))
        cara_b.line((wb / 2, 0), (wb / 2, 8))
        piezas = [cara_a, cara_b]

        if v["ppal"] == "Sí":
            Lp = v["largo_ppal"]
            Rn = (v["dp"] - t) / 2
            Wp = 2 * math.pi * Rn
            ax = a - 2 * t                              # agujero = interior del ramal
            s = Rn * math.asin(yb / R)
            if ax >= Lp:
                raise ValueError(idioma.trad("El agujero no entra en la chapa del principal: largo mínimo {v1:.0f} mm.", v1=ax + 2))
            p = PiezaGen(idioma.trad("{base} - principal {Lp}", base=base, Lp=fmt(Lp)))
            p.poly([(0, 0), (Lp, 0), (Lp, Wp), (0, Wp)])
            p.poly([(Lp / 2 - ax / 2, Wp / 2 - s), (Lp / 2 + ax / 2, Wp / 2 - s),
                    (Lp / 2 + ax / 2, Wp / 2 + s), (Lp / 2 - ax / 2, Wp / 2 + s)])
            p.line((Lp / 2, 0), (Lp / 2, 6)).line((Lp / 2, Wp), (Lp / 2, Wp - 6))
            piezas.append(p)
        return piezas

    def icono(self, cv, w, h):
        cil_h(cv, w * 0.15, w * 0.85, h * 0.68, h * 0.17)
        caja(cv, w * 0.38, h * 0.2, w * 0.58, h * 0.56, prof=14)


GENERADORES = [TRectCil()]
