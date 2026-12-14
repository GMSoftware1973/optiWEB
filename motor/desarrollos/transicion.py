"""Transición rectangular → redondo (boca rectangular a boca circular paralelas), por triangulación."""
import math

import idioma
from .base import Generador, Param, PiezaGen, desplegar_banda, fmt, C_CUERPO, C_CUERPO2, C_BOCA, C_LINEA

FINO = 180          # divisiones de cada cuarto de la boca redonda (precisión del contorno)


class TransicionRectRed(Generador):
    id = "transicion_rect_red"
    nombre = "Transición rectangular a redondo"
    descripcion = ("Unión entre una boca rectangular y una redonda paralelas, centrada o corrida: caras planas en "
                   "los lados y conos en las esquinas. Las líneas de plegado van al plano PDF; el DXF lleva solo el "
                   "corte.")
    tiene_pliegues = True
    params = [
        Param("a", "Boca rectangular: lado A (en X)", 400, minimo=5,
              ayuda="Lado A de la boca rectangular (en X), por fuera."),
        Param("b", "Boca rectangular: lado B (en Y)", 300, minimo=5,
              ayuda="Lado B de la boca rectangular (en Y), por fuera."),
        Param("d", "Ø exterior boca redonda", 250, minimo=5,
              ayuda="Diámetro exterior de la boca redonda."),
        Param("h", "Altura entre bocas", 300, minimo=1,
              ayuda="Distancia entre los planos de las dos bocas (paralelas)."),
        Param("ex", "Desplazamiento de la boca redonda en X", 0,
              ayuda="Corrimiento de la boca redonda en X, entre los centros de las dos bocas. 0 = centrada."),
        Param("ey", "Desplazamiento de la boca redonda en Y", 0,
              ayuda="Corrimiento de la boca redonda en Y. 0 = centrada."),
        Param("costura", "Costura", "Medio del lado A", unidad="", tipo="opcion",
              opciones=["Medio del lado A", "Medio del lado B"], grupo="Armado",
              ayuda="En qué lado de la boca rectangular queda la soldadura: al medio del lado A o del lado B."),
        Param("partes", "Dividir en partes", "1", unidad="", tipo="opcion", opciones=["1", "2", "4"], grupo="Armado",
              ayuda=("1 = una chapa; 2 = dos mitades; 4 = una parte por esquina. Los cortes van al medio de los "
                     "lados.")),
        Param("pliegues", "Líneas de plegado por esquina", 4, unidad="", minimo=1, maximo=24, tipo="int", grupo="Armado",
              ayuda=("Cuántas líneas de plegado lleva el cono de cada esquina (plegado por golpes). Más líneas = "
                     "curva más pareja. El borde con las caras planas siempre se marca.")),
    ]

    def resumen(self, v):
        s = f"{fmt(v['a'])}×{fmt(v['b'])} Ø{fmt(v['d'])} h{fmt(v['h'])}"
        if v["ex"] or v["ey"]:
            s += f" desp{fmt(v['ex'])}/{fmt(v['ey'])}"
        return s

    def superficie(self, v, t):
        """Triangulación sobre el espesor neutro: pares (P[i] en la boca rectangular, Q[i] en la redonda).
        Entre pares consecutivos se mueve uno solo de los dos (cara plana: P; cono de esquina: Q).
        Devuelve (P, Q, cortes, pliegues): índices de los medios de los lados (posibles cortes de partes,
        el primero es la costura) y de las líneas de plegado."""
        if t <= 0 or 2 * t >= min(v["a"], v["b"]) or 2 * t >= v["d"]:
            raise ValueError(idioma.trad("Espesor inválido para esas medidas."))
        ha, hb, r, H = (v["a"] - t) / 2, (v["b"] - t) / 2, (v["d"] - t) / 2, v["h"]
        cx, cy = v["ex"], v["ey"]
        n = v["pliegues"]
        m = n * math.ceil(FINO / n)                     # pasos por cuarto: múltiplo de los pliegues
        # lados en sentido antihorario: (medio, esquina final, ángulo del punto tangente en la boca redonda)
        lados = [((0.0, -hb), (ha, -hb), -90.0), ((ha, 0.0), (ha, hb), 0.0),
                 ((0.0, hb), (-ha, hb), 90.0), ((-ha, 0.0), (-ha, -hb), 180.0)]
        s0 = 0 if v["costura"] == "Medio del lado A" else 1
        lados = lados[s0:] + lados[:s0]

        def q(ang):
            a = math.radians(ang)
            return (cx + r * math.cos(a), cy + r * math.sin(a), H)

        P, Q, cortes, pliegues = [], [], [], []
        for medio, esq, ang in lados:
            cortes.append(len(P))
            P.append((medio[0], medio[1], 0.0)); Q.append(q(ang))           # medio del lado → tangente
            c = (esq[0], esq[1], 0.0)
            for k in range(m + 1):                                          # media cara plana + cono
                if k % (m // n) == 0:
                    pliegues.append(len(P))
                P.append(c); Q.append(q(ang + 90.0 * k / m))
        P.append(P[0]); Q.append(Q[0])                                      # cierra en la costura
        return P, Q, cortes, pliegues

    def generar(self, v, t):
        P, Q, cortes, pliegues = self.superficie(v, t)
        k = int(v["partes"])
        paso = 4 // k
        limites = [cortes[j] for j in range(0, 4, paso)] + [len(P) - 1]
        piezas = []
        for j in range(k):
            i0, i1 = limites[j], limites[j + 1]
            p2, q2 = desplegar_banda(P[i0:i1 + 1], Q[i0:i1 + 1])
            nom = idioma.trad("Transición {r}", r=self.resumen(v)) + (f" {j + 1}/{k}" if k > 1 else "")
            pz = PiezaGen(nom)
            pz.poly(_sin_repetidos(p2) + list(reversed(_sin_repetidos(q2))))
            for i in pliegues:
                if i0 <= i <= i1:
                    pz.line(p2[i - i0], q2[i - i0], capa="PLEGADO")
            piezas.append(pz)
        return piezas

    def icono(self, cv, w, h):
        x0, x1, y1 = w * 0.16, w * 0.84, h * 0.84
        x2, x3, y0 = w * 0.34, w * 0.66, h * 0.2
        cv.create_polygon(x0, y1, x2, y0, x3, y0, x1, y1, fill=C_CUERPO, outline=C_LINEA)
        cv.create_polygon((x2 + x3) / 2, y0, x3, y0, x1, y1, (x0 + x1) / 2 + 8, y1, fill=C_CUERPO2, outline="")
        cv.create_line(x0, y1, (x2 + x3) / 2 - 6, y0 + 4, fill=C_LINEA)
        cv.create_line(x1, y1, (x2 + x3) / 2 + 6, y0 + 4, fill=C_LINEA)
        cv.create_oval(x2, y0 - 6, x3, y0 + 6, fill=C_BOCA, outline=C_LINEA)


def _sin_repetidos(pts):
    out = []
    for p in pts:
        if not out or math.dist(p, out[-1]) > 1e-9:
            out.append(p)
    return out


GENERADORES = [TransicionRectRed()]
