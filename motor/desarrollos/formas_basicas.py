"""Formas básicas: rectángulo (esquinas redondeadas y agujeros), disco/arandela, brida."""
import math

import idioma
from .base import Generador, Param, PiezaGen, fmt, C_CUERPO, C_BOCA, C_LINEA

B90 = math.tan(math.radians(90) / 4)       # bulge de un arco de 90°


class Rectangulo(Generador):
    id = "rectangulo"
    nombre = "Rectángulo"
    categoria = "Formas básicas"
    descripcion = "Chapa rectangular con esquinas redondeadas y agujeros en las esquinas opcionales."
    usa_espesor = False
    params = [
        Param("ancho", "Ancho", 300, minimo=1,
              ayuda="Medida horizontal de la chapa."),
        Param("alto", "Alto", 200, minimo=1,
              ayuda="Medida vertical de la chapa."),
        Param("radio", "Radio de esquinas (0 = rectas)", 0, minimo=0,
              ayuda="Redondea las cuatro esquinas con ese radio. 0 = esquinas vivas."),
        Param("d_ag", "Ø agujeros en esquinas (0 = sin)", 0, minimo=0,
              grupo="Agujeros", ayuda="Diámetro de un agujero en cada esquina (para fijar la chapa). 0 = sin agujeros."),
        Param("m_ag", "Distancia del centro del agujero al borde", 20, minimo=0,
              grupo="Agujeros", ayuda="Desde el centro de cada agujero hasta los dos bordes de la chapa que tiene al lado."),
    ]

    def resumen(self, v):
        return f"{fmt(v['ancho'])}×{fmt(v['alto'])}"

    def generar(self, v, espesor):
        w, h, r = v["ancho"], v["alto"], v["radio"]
        if r * 2 > min(w, h):
            raise ValueError(idioma.trad("El radio de esquinas es mayor que la mitad del lado menor."))
        p = PiezaGen(idioma.trad("Rectángulo {v1}", v1=self.resumen(v)))
        if r > 0:
            p.lwbulge([(r, 0, 0), (w - r, 0, B90), (w, r, 0), (w, h - r, B90), (w - r, h, 0),
                       (r, h, B90), (0, h - r, 0), (0, r, B90)])
        else:
            p.poly([(0, 0), (w, 0), (w, h), (0, h)])
        d, m = v["d_ag"], v["m_ag"]
        if d > 0:
            if m - d / 2 <= 0 or 2 * m >= min(w, h):
                raise ValueError(idioma.trad("Los agujeros no entran: revise Ø y distancia al borde."))
            for cx, cy in ((m, m), (w - m, m), (w - m, h - m), (m, h - m)):
                p.circle(cx, cy, d / 2)
        return [p]

    def icono(self, cv, w, h):
        x0, y0, x1, y1 = w * 0.15, h * 0.25, w * 0.85, h * 0.75
        cv.create_rectangle(x0, y0, x1, y1, fill=C_CUERPO, outline=C_LINEA, width=2)
        for cx, cy in ((x0 + 12, y0 + 12), (x1 - 12, y0 + 12), (x0 + 12, y1 - 12), (x1 - 12, y1 - 12)):
            cv.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill=C_BOCA, outline=C_LINEA)


class Disco(Generador):
    id = "disco"
    nombre = "Disco / arandela"
    categoria = "Formas básicas"
    descripcion = "Disco macizo o arandela (corona circular)."
    usa_espesor = False
    params = [
        Param("d_ext", "Ø exterior", 200, minimo=1,
              ayuda="Diámetro del borde de afuera."),
        Param("d_int", "Ø interior (0 = disco macizo)", 0, minimo=0,
              ayuda="Diámetro del agujero central. 0 = disco macizo; mayor que 0 = arandela."),
    ]

    def resumen(self, v):
        return f"Ø{fmt(v['d_ext'])}" + (f"/Ø{fmt(v['d_int'])}" if v["d_int"] > 0 else "")

    def generar(self, v, espesor):
        if v["d_int"] >= v["d_ext"]:
            raise ValueError(idioma.trad("El Ø interior debe ser menor que el exterior."))
        r = v["d_ext"] / 2
        p = PiezaGen(idioma.trad("Arandela {r}", r=self.resumen(v)) if v["d_int"] > 0
                     else idioma.trad("Disco {r}", r=self.resumen(v)))
        p.circle(r, r, r)
        if v["d_int"] > 0:
            p.circle(r, r, v["d_int"] / 2)
        return [p]

    def icono(self, cv, w, h):
        cx, cy, r = w / 2, h / 2, min(w, h) * 0.36
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C_CUERPO, outline=C_LINEA, width=2)
        cv.create_oval(cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45, fill=C_BOCA, outline=C_LINEA)


class Brida(Generador):
    id = "brida"
    nombre = "Brida"
    categoria = "Formas básicas"
    descripcion = "Brida circular con agujeros equidistantes sobre un círculo de pernos."
    usa_espesor = False
    params = [
        Param("d_ext", "Ø exterior", 250, minimo=1,
              ayuda="Diámetro exterior de la brida."),
        Param("d_int", "Ø interior (0 = ciega)", 110, minimo=0,
              ayuda="Diámetro del agujero central (el del caño). 0 = brida ciega, sin agujero central."),
        Param("d_pernos", "Ø círculo de pernos", 190, minimo=1,
              grupo="Agujeros", ayuda="Diámetro del círculo donde van los centros de los agujeros de los bulones."),
        Param("n_ag", "Cantidad de agujeros", 8, unidad="", minimo=1, maximo=72, tipo="int",
              grupo="Agujeros", ayuda="Cuántos agujeros para bulones, repartidos a la misma distancia sobre el círculo de pernos."),
        Param("d_ag", "Ø agujeros", 18, minimo=0.5,
              grupo="Agujeros", ayuda="Diámetro de cada agujero para bulón."),
        Param("giro", "Giro del primer agujero", 22.5, unidad="°",
              grupo="Agujeros", ayuda=("Ángulo del primer agujero, medido desde la derecha (eje horizontal) en sentido antihorario. "
                     "Con 8 agujeros, 22,5° los deja a los costados de los ejes en lugar de encima.")),
    ]

    def resumen(self, v):
        return f"Ø{fmt(v['d_ext'])} {v['n_ag']}×Ø{fmt(v['d_ag'])}"

    def generar(self, v, espesor):
        R, ri, rp, ra = v["d_ext"] / 2, v["d_int"] / 2, v["d_pernos"] / 2, v["d_ag"] / 2
        if ri >= R:
            raise ValueError(idioma.trad("El Ø interior debe ser menor que el exterior."))
        if rp + ra >= R or (ri > 0 and rp - ra <= ri):
            raise ValueError(idioma.trad("Los agujeros se cruzan con el borde exterior o interior."))
        if v["n_ag"] > 1 and 2 * rp * math.sin(math.pi / v["n_ag"]) <= 2 * ra:
            raise ValueError(idioma.trad("Los agujeros se superponen entre sí."))
        p = PiezaGen(idioma.trad("Brida {v1}", v1=self.resumen(v)))
        p.circle(R, R, R)
        if ri > 0:
            p.circle(R, R, ri)
        for k in range(v["n_ag"]):
            a = math.radians(v["giro"]) + 2 * math.pi * k / v["n_ag"]
            p.circle(R + rp * math.cos(a), R + rp * math.sin(a), ra)
        return [p]

    def icono(self, cv, w, h):
        cx, cy, r = w / 2, h / 2, min(w, h) * 0.38
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C_CUERPO, outline=C_LINEA, width=2)
        cv.create_oval(cx - r * 0.42, cy - r * 0.42, cx + r * 0.42, cy + r * 0.42, fill=C_BOCA, outline=C_LINEA)
        for k in range(8):
            a = math.pi / 8 + k * math.pi / 4
            x, y = cx + r * 0.72 * math.cos(a), cy + r * 0.72 * math.sin(a)
            cv.create_oval(x - 4, y - 4, x + 4, y + 4, fill=C_BOCA, outline=C_LINEA)


GENERADORES = [Rectangulo(), Disco(), Brida()]
