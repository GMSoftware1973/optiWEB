"""Tronco de cono (reducción) concéntrico o excéntrico."""
import math

import idioma
from .base import (Generador, Param, PiezaGen, dividir_rango, desplegar_banda, fmt,
                   C_CUERPO, C_CUERPO2, C_BOCA, C_LINEA)

N = 720


class TroncoCono(Generador):
    id = "tronco_cono"
    nombre = "Tronco de cono / reducción"
    descripcion = ("Reducción entre dos bocas circulares paralelas. Concéntrica (desarrollo exacto en arcos) "
                   "o excéntrica (desarrollo por triangulación). Se puede dividir en partes si no entra en la plancha.")
    params = [
        Param("d1", "Ø exterior boca mayor", 400, minimo=5,
              ayuda="Diámetro exterior de la boca grande."),
        Param("d2", "Ø exterior boca menor", 200, minimo=0, ayuda="Diámetro exterior de la boca chica. 0 = cono completo, en punta."),
        Param("h", "Altura entre bocas", 300, minimo=1,
              ayuda="Distancia entre los planos de las dos bocas (paralelas)."),
        Param("exc", "Excentricidad (desplazamiento de la boca menor)", 0,
              ayuda=("Corrimiento del centro de la boca chica respecto de la grande. 0 = concéntrico. (Ø mayor − Ø"
                     " menor) / 2 = un lado queda vertical.")),
        Param("costura", "Posición de la costura", 180, unidad="°",
              grupo="Armado", ayuda="Dónde queda la soldadura, en grados: 0 = del lado hacia donde se corre la boca chica."),
        Param("partes", "Dividir en partes", 1, unidad="", minimo=1, maximo=12, tipo="int",
              grupo="Armado", ayuda="Corta el desarrollo en esa cantidad de chapas, para que entre en la plancha."),
    ]

    def resumen(self, v):
        s = f"Ø{fmt(v['d1'])}/Ø{fmt(v['d2'])} h{fmt(v['h'])}"
        return s + (f" exc{fmt(v['exc'])}" if v["exc"] else "")

    @staticmethod
    def _r2(v, t):
        """Radio neutro de la boca menor (0 si no hay boca)."""
        return (v["d2"] - t) / 2 if v["d2"] > 0 else 0.0

    def generar(self, v, t):
        if t <= 0 or t >= v["d1"] / 2 or (v["d2"] > 0 and t >= v["d2"] / 2):
            raise ValueError(idioma.trad("Espesor inválido para esos diámetros."))
        if v["d2"] > v["d1"]:
            raise ValueError(idioma.trad("La boca menor no puede ser mayor que la mayor."))
        if v["exc"] == 0 and v["d1"] != v["d2"]:
            return self._concentrico(v, t)
        return self._triangulado(v, t)

    def _concentrico(self, v, t):
        R1, R2, H = (v["d1"] - t) / 2, self._r2(v, t), v["h"]
        s = math.hypot(H, R1 - R2)                    # generatriz
        Rg, Rs = R1 * s / (R1 - R2), R2 * s / (R1 - R2)  # radios del desarrollo
        phi = 2 * math.pi * R1 / Rg                   # ángulo total del sector
        piezas = []
        k = v["partes"]
        for j in range(k):
            a0 = -phi / 2 + phi * j / k
            a1 = -phi / 2 + phi * (j + 1) / k
            bul = math.tan((a1 - a0) / 4)
            nom = idioma.trad("Cono {r}", r=self.resumen(v)) + (f" {j + 1}/{k}" if k > 1 else "")
            p = PiezaGen(nom)
            vert = [(Rg * math.cos(a0), Rg * math.sin(a0), bul), (Rg * math.cos(a1), Rg * math.sin(a1), 0)]
            if Rs > 1e-9:
                vert += [(Rs * math.cos(a1), Rs * math.sin(a1), -bul), (Rs * math.cos(a0), Rs * math.sin(a0), 0)]
            else:
                vert.append((0.0, 0.0, 0))               # sin boca (Rs = 0): el sector cierra en el vértice del cono
            p.lwbulge(vert)
            for q in range(4):                         # marcas cada 90° de la boca
                a = -phi / 2 + phi * q / 4
                if a0 + 1e-9 < a < a1 - 1e-9:
                    p.line((Rg * math.cos(a), Rg * math.sin(a)), ((Rg - 6) * math.cos(a), (Rg - 6) * math.sin(a)))
            piezas.append(p)
        return piezas

    def _triangulado(self, v, t):
        R1, R2, H, e = (v["d1"] - t) / 2, self._r2(v, t), v["h"], v["exc"]
        c0 = math.radians(v["costura"])
        P, Q = [], []
        for k in range(N + 1):
            th = c0 + 2 * math.pi * k / N
            P.append((R1 * math.cos(th), R1 * math.sin(th), 0.0))
            Q.append((e + R2 * math.cos(th), R2 * math.sin(th), H))
        piezas = []
        rangos = dividir_rango(N, v["partes"])
        for j, (i0, i1) in enumerate(rangos, 1):
            p2, q2 = desplegar_banda(P[i0:i1 + 1], Q[i0:i1 + 1])
            nom = idioma.trad("Cono {r}", r=self.resumen(v)) + (f" {j}/{len(rangos)}" if len(rangos) > 1 else "")
            p = PiezaGen(nom)
            cont = p2 + list(reversed(q2))
            if R2 <= 1e-9:                               # sin boca: la boca menor es un punto
                cont = p2 + [q2[-1]]
            p.poly(cont)
            for q in range(4):
                kq = round(N * q / 4)
                if i0 < kq < i1:
                    a, b = p2[kq - i0], q2[kq - i0]
                    L = math.dist(a, b)
                    p.line(a, (a[0] + (b[0] - a[0]) * 6 / L, a[1] + (b[1] - a[1]) * 6 / L))
            piezas.append(p)
        return piezas

    def icono(self, cv, w, h):
        x0, x1, y1 = w * 0.18, w * 0.82, h * 0.82
        x2, x3, y0 = w * 0.36, w * 0.64, h * 0.2
        cv.create_polygon(x0, y1, x2, y0, x3, y0, x1, y1, fill=C_CUERPO, outline=C_LINEA)
        cv.create_polygon((x2 + x3) / 2 + 6, y0, x3, y0, x1, y1, (x0 + x1) / 2 + 12, y1,
                          fill=C_CUERPO2, outline="")
        cv.create_oval(x0, y1 - 10, x1, y1 + 10, fill=C_CUERPO2, outline=C_LINEA)
        cv.create_oval(x2, y0 - 6, x3, y0 + 6, fill=C_BOCA, outline=C_LINEA)


GENERADORES = [TroncoCono()]
