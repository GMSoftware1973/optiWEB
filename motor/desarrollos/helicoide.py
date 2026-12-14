"""Helicoide (hélice de sinfín / chimango): una vuelta = una corona con un sector recortado.

Desarrollo de taller (el mismo que CALDsoft «Helicoide»): la hélice no es desarrollable, así que
se corta una corona cuyos bordes miden lo mismo que las hélices exterior e interior de una vuelta
y su ancho es el del ala; al estirarla hasta el paso, cada borde cae sobre su hélice.

  L1 = √((π·D1)² + paso²)    largo de la hélice exterior (una vuelta)
  L2 = √((π·D2)² + paso²)    largo de la hélice interior (sobre el eje)
  b  = (D1 − D2) / 2         ancho del ala
  r  = b·L2 / (L1 − L2)      radio interior de la corona;  R = r + b
  ángulo de la corona = L1 / R  (el resto, 360° − ese ángulo, es el sector que se recorta)

El espesor no cambia el desarrollo: la chapa del helicoide es perpendicular al eje (su espesor va
en el sentido del paso), así que D1 y D2 son directamente los bordes. Mismo criterio que CALDsoft
(con espesor 1 y 6 da igual). Referencia de Max: D1 200, D2 50, paso 150 → r 37,99, R 112,99,
cuerdas del recorte 63,12 y 21,22.
"""
import math

import idioma
from .base import Generador, Param, PiezaGen, fmt, C_CUERPO, C_CUERPO2, C_LINEA


def medidas(d1, d2, paso):
    """(L1, L2, b, r, R, ángulo de la corona en radianes)."""
    L1, L2 = math.hypot(math.pi * d1, paso), math.hypot(math.pi * d2, paso)
    b = (d1 - d2) / 2
    r = b * L2 / (L1 - L2)
    R = r + b
    return L1, L2, b, r, R, L1 / R


class Helicoide(Generador):
    id = "helicoide"
    nombre = "Helicoide (hélice de sinfín)"
    descripcion = ("Hélice de chimango / tornillo sinfín, una vuelta por pieza: se corta una corona con un sector "
                   "recortado y se estira hasta el paso. El espesor no cambia el desarrollo (solo cuenta para el "
                   "material).")
    params = [
        Param("d1", "Ø exterior de la hélice", 200, minimo=5,
              ayuda="Diámetro exterior de la hélice (el del chimango terminado)."),
        Param("d2", "Ø del eje (interior)", 50, minimo=1,
              ayuda="Diámetro del eje o caño sobre el que va soldada la hélice."),
        Param("paso", "Paso (avance por vuelta)", 150, minimo=1,
              ayuda="Cuánto avanza la hélice en una vuelta. Cada pieza es una vuelta."),
    ]

    def resumen(self, v):
        return f"Ø{fmt(v['d1'])}/Ø{fmt(v['d2'])} p{fmt(v['paso'])}"

    def generar(self, v, t):
        d1, d2, paso = v["d1"], v["d2"], v["paso"]
        if d2 >= d1:
            raise ValueError(idioma.trad("El Ø del eje tiene que ser menor que el Ø exterior."))
        _, _, _, r, R, ang = medidas(d1, d2, paso)
        a0 = math.pi + (2 * math.pi - ang) / 2       # corona de a0 a a0 + ang; el recorte queda a la izquierda
        am, a1 = a0 + ang / 2, a0 + ang
        bul = math.tan(ang / 8)                       # cada borde en dos arcos (menos de 180° cada uno)
        pt = lambda rad, a: (rad * math.cos(a), rad * math.sin(a))
        p = PiezaGen(idioma.trad("Helicoide {v1}", v1=self.resumen(v)))
        p.lwbulge([(*pt(R, a0), bul), (*pt(R, am), bul), (*pt(R, a1), 0.0),
                   (*pt(r, a1), -bul), (*pt(r, am), -bul), (*pt(r, a0), 0.0)])
        return [p]

    def icono(self, cv, w, h):
        cx, cy, R, r = w / 2, h / 2, min(w, h) * 0.38, min(w, h) * 0.14
        cv.create_arc(cx - R, cy - R, cx + R, cy + R, start=196, extent=328, style="pieslice",
                      fill=C_CUERPO, outline=C_LINEA)
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=C_CUERPO2, outline=C_LINEA)


GENERADORES = [Helicoide()]
