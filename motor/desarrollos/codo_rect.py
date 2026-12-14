"""Curva rectangular (codo de conducto rectangular) con tapas planas y bandas roladas."""
import math

import idioma
from .base import Generador, Param, PiezaGen, fmt, C_CUERPO, C_CUERPO2, C_BOCA, C_LINEA


class CodoRect(Generador):
    id = "codo_rect"
    nombre = "Curva rectangular"
    descripcion = ("Codo de conducto rectangular: 2 tapas laterales planas (sector de corona) y 2 bandas "
                   "roladas (garganta y talón) que van entre las tapas. Medidas de sección exteriores.")
    params = [
        Param("a", "Sección: lado en el plano de la curva", 300, minimo=5,
              ayuda="Lado de la sección en el plano de la curva: distancia entre garganta y talón, medida por fuera."),
        Param("b", "Sección: lado perpendicular", 200, minimo=5,
              ayuda="El otro lado de la sección: ancho entre las tapas laterales, medido por fuera."),
        Param("ri", "Radio interior (garganta, por fuera)", 150, minimo=0,
              ayuda="Radio de la garganta (la banda de adentro), medido por fuera. 0 = garganta en esquina viva."),
        Param("ang", "Ángulo de la curva", 90, unidad="°", minimo=5, maximo=180,
              ayuda="Cuánto gira la curva. 90° = codo en escuadra."),
        Param("recto1", "Tramo recto entrada", 0, minimo=0,
              ayuda="Tramo recto en la entrada, que se suma a tapas y bandas. 0 = sin tramo."),
        Param("recto2", "Tramo recto salida", 0, minimo=0,
              ayuda="Tramo recto en la salida. 0 = sin tramo."),
    ]

    def resumen(self, v):
        return f"{fmt(v['a'])}×{fmt(v['b'])} R{fmt(v['ri'])} {fmt(v['ang'])}°"

    def generar(self, v, t):
        a, b, ri = v["a"], v["b"], v["ri"]
        al = math.radians(v["ang"])
        L1, L2 = v["recto1"], v["recto2"]
        if t <= 0 or 2 * t >= min(a, b):
            raise ValueError(idioma.trad("Espesor inválido para esa sección."))
        base = idioma.trad("Curva rect {r}", r=self.resumen(v))
        # ---- tapa lateral
        ro = ri + a
        td = (-math.sin(al), math.cos(al))
        pi_ = (ri * math.cos(al), ri * math.sin(al))
        po = (ro * math.cos(al), ro * math.sin(al))
        bul = math.tan(al / 4)
        crudo = [(ri, -L1, 0), (ro, -L1, 0), (ro, 0, bul), (po[0], po[1], 0),
                 (po[0] + L2 * td[0], po[1] + L2 * td[1], 0), (pi_[0] + L2 * td[0], pi_[1] + L2 * td[1], 0),
                 (pi_[0], pi_[1], -bul), (ri, 0, 0)]
        pts = []
        for p in crudo:                             # quita puntos repetidos (tramos rectos = 0, ri = 0)
            if pts and math.dist(p[:2], pts[-1][:2]) < 1e-9:
                pts[-1] = (pts[-1][0], pts[-1][1], p[2])
                continue
            pts.append(p)
        if math.dist(pts[0][:2], pts[-1][:2]) < 1e-9:
            pts.pop()
        tapa = PiezaGen(idioma.trad("{base} - tapa", base=base), 2).lwbulge(pts)
        if L1 > 0:
            tapa.line((ri, 0), (ri + 8, 0)).line((ro, 0), (ro - 8, 0))
        if L2 > 0:
            tapa.line(pi_, (pi_[0] + 8 * math.cos(al), pi_[1] + 8 * math.sin(al)))
            tapa.line(po, (po[0] - 8 * math.cos(al), po[1] - 8 * math.sin(al)))

        # ---- bandas (van entre las tapas)
        ancho = b - 2 * t
        piezas = [tapa]
        for nom, rn in ((idioma.trad("garganta"), ri + t / 2), (idioma.trad("talón"), ro - t / 2)):
            arco = al * rn
            largo = L1 + arco + L2
            p = PiezaGen(idioma.trad("{base} - banda {nom}", base=base, nom=nom)).poly([(0, 0), (largo, 0), (largo, ancho), (0, ancho)])
            for x in (L1, L1 + arco):                # inicio y fin del rolado
                if 0 < x < largo:
                    p.line((x, 0), (x, 8)).line((x, ancho), (x, ancho - 8))
            piezas.append(p)
        return piezas

    def icono(self, cv, w, h):
        cx, cy = w * 0.2, h * 0.85
        ri, ro = min(w, h) * 0.22, min(w, h) * 0.62
        pts = []
        for k in range(13):
            a = math.pi / 2 * k / 12
            pts.append((cx + ro * math.cos(a), cy - ro * math.sin(a)))
        for k in range(12, -1, -1):
            a = math.pi / 2 * k / 12
            pts.append((cx + ri * math.cos(a), cy - ri * math.sin(a)))
        d = 10
        cv.create_polygon(*[c for p in pts for c in (p[0] + d, p[1] - d * 0.6)], fill=C_CUERPO2, outline=C_LINEA)
        cv.create_polygon(*[c for p in pts for c in p], fill=C_CUERPO, outline=C_LINEA)
        cv.create_polygon(cx + ri, cy, cx + ro, cy, cx + ro + d, cy - d * 0.6, cx + ri + d, cy - d * 0.6,
                          fill=C_BOCA, outline=C_LINEA)


GENERADORES = [CodoRect()]
