"""T: ramal redondo sobre cara plana (caja o conducto rectangular), recto o inclinado."""
import math

import idioma
from .base import (Generador, Param, PiezaGen, dividir_rango, fmt, cil_v, caja)

N = 360


class TCilRect(Generador):
    id = "t_cil_rect"
    nombre = "T ramal redondo sobre caja"
    descripcion = ("Ramal de caño redondo sobre una cara plana (caja, tolva o conducto rectangular), a 90° "
                   "o inclinado. Genera el desarrollo del ramal y, opcional, la chapa de la cara con el "
                   "agujero (círculo o elipse).")
    params = [
        Param("dr", "Ø exterior ramal", 150, minimo=5,
              ayuda="Diámetro exterior del caño que se injerta sobre la cara plana."),
        Param("ang", "Ángulo ramal / cara", 90, unidad="°", minimo=15, maximo=90,
              ayuda=("Ángulo entre el eje del ramal y la cara. 90° = perpendicular (agujero redondo); menos = "
                     "inclinado (elipse).")),
        Param("largo", "Largo del ramal (sobre su eje, desde la cara)", 200, minimo=1,
              ayuda="Desde el punto donde el eje del ramal toca la cara hasta la boca libre."),
        Param("costura", "Posición de la costura", 0, unidad="°",
              grupo="Armado", ayuda=("Dónde queda la soldadura del ramal, en grados alrededor de su eje: 0 = del lado del ángulo "
                     "agudo.")),
        Param("partes", "Dividir el ramal en partes", 1, unidad="", minimo=1, maximo=8, tipo="int",
              grupo="Armado", ayuda=("Corta el desarrollo en esa cantidad de chapas iguales, para que entre en la plancha o sea "
                     "más fácil de rolar. Cada parte lleva su costura.")),
        Param("cara", "Generar chapa de la cara", "Sí", unidad="", tipo="opcion", opciones=["No", "Sí"],
              grupo="Chapa", ayuda="Sí = también sale la chapa de la cara con el agujero (círculo o elipse) ya cortado."),
        Param("cara_l", "Chapa de la cara: largo (en la dirección de inclinación)", 400, minimo=1,
              grupo="Chapa", ayuda="Largo de esa chapa, en la dirección hacia donde se inclina el ramal. El agujero queda centrado."),
        Param("cara_w", "Chapa de la cara: ancho", 300, minimo=1,
              grupo="Chapa", ayuda="Ancho de esa chapa (la otra dirección)."),
    ]

    def resumen(self, v):
        return f"Ø{fmt(v['dr'])} {fmt(v['ang'])}°"

    def generar(self, v, t):
        if t <= 0 or t >= v["dr"] / 2:
            raise ValueError(idioma.trad("Espesor inválido para ese diámetro."))
        al = math.radians(v["ang"])
        rn = (v["dr"] - t) / 2                     # corte plano: se calcula al diámetro medio
        W = 2 * math.pi * rn
        c0 = math.radians(v["costura"])
        cot = math.cos(al) / math.sin(al)
        xs, hs = [], []
        for k in range(N + 1):
            th = c0 + 2 * math.pi * k / N
            xs.append(W * k / N)
            hs.append(v["largo"] - rn * math.cos(th) * cot)
        if min(hs) <= 0:
            raise ValueError(idioma.trad("Largo del ramal insuficiente: debe ser mayor que {v1:.1f} mm.", v1=rn * cot))
        base = idioma.trad("T cil s/cara {r}", r=self.resumen(v))
        piezas = []
        rangos = dividir_rango(N, v["partes"])
        for j, (i0, i1) in enumerate(rangos, 1):
            p = PiezaGen(idioma.trad("{base} - ramal{v1}", base=base, v1=f" {j}/{len(rangos)}" if len(rangos) > 1 else ""))
            x0 = xs[i0]
            curva = [(xs[i] - x0, hs[i]) for i in range(i0, i1 + 1)]
            p.poly([(0, 0), (xs[i1] - x0, 0)] + list(reversed(curva)))
            for q in range(4):
                kq = round(N * q / 4)
                if i0 < kq < i1:
                    p.line((xs[kq] - x0, 0), (xs[kq] - x0, min(8.0, min(hs) / 3)))
            piezas.append(p)

        if v["cara"] == "Sí":
            Lc, Wc = v["cara_l"], v["cara_w"]
            ri = v["dr"] / 2 - t                    # agujero = interior del ramal
            ax, by = ri / math.sin(al), ri
            if 2 * ax >= Lc or 2 * by >= Wc:
                raise ValueError(idioma.trad("El agujero no entra en la chapa de la cara: mínimo {v1:.0f} × {v2:.0f} mm.", v1=2 * ax + 2, v2=2 * by + 2))
            p = PiezaGen(idioma.trad("{base} - cara {Lc}×{Wc}", base=base, Lc=fmt(Lc), Wc=fmt(Wc)))
            p.poly([(0, 0), (Lc, 0), (Lc, Wc), (0, Wc)])
            cx, cy = Lc / 2, Wc / 2
            if abs(v["ang"] - 90) < 1e-9:
                p.circle(cx, cy, ri)
            else:
                p.poly([(cx + ax * math.cos(2 * math.pi * k / N), cy + by * math.sin(2 * math.pi * k / N))
                        for k in range(N)])
            p.line((cx, 0), (cx, 6)).line((cx, Wc), (cx, Wc - 6))
            p.line((0, cy), (6, cy)).line((Lc, cy), (Lc - 6, cy))
            piezas.append(p)
        return piezas

    def icono(self, cv, w, h):
        caja(cv, w * 0.15, h * 0.55, w * 0.75, h * 0.85, prof=18)
        cil_v(cv, w * 0.47, h * 0.15, h * 0.5, h * 0.12)


GENERADORES = [TCilRect()]
