"""T / injerto cilindro sobre cilindro (ángulo y excentricidad) + chapa del principal con agujero."""
import math

import idioma
from .base import (Generador, Param, PiezaGen, dividir_rango, fmt, cil_h, cil_v)

N = 360


def t_contacto(r, R, theta, alfa, e):
    """Distancia sobre el eje del ramal (desde su cruce con el plano del eje principal)
    donde la generatriz theta del ramal toca el cilindro de radio R."""
    y = e + r * math.sin(theta)
    z = math.sqrt(max(R * R - y * y, 0.0))
    return (z + r * math.cos(theta) * math.cos(alfa)) / math.sin(alfa)


def punto_3d(r, theta, t, alfa, e):
    """Punto 3D de la generatriz theta del ramal a distancia t sobre su eje.
    Eje principal = X; ramal en el plano XZ desplazado 'e' en Y, inclinado alfa respecto de X."""
    return (t * math.cos(alfa) + r * math.cos(theta) * math.sin(alfa),
            e + r * math.sin(theta),
            t * math.sin(alfa) - r * math.cos(theta) * math.cos(alfa))


class TCilCil(Generador):
    id = "t_cil_cil"
    nombre = "T cilindro / cilindro"
    descripcion = ("Injerto de un caño (ramal) sobre otro (principal), a cualquier ángulo y con "
                   "excentricidad. Genera el desarrollo del ramal y, opcional, la chapa del principal "
                   "con el agujero.")
    params = [
        Param("dp", "Ø exterior principal", 100, minimo=5,
              ayuda="Diámetro exterior del caño principal (el que recibe al otro)."),
        Param("dr", "Ø exterior ramal", 100, minimo=5,
              ayuda="Diámetro exterior del ramal (el caño que se injerta). Puede ser igual o menor que el principal."),
        Param("ang", "Ángulo ramal / principal", 90, unidad="°", minimo=15, maximo=90,
              ayuda="Ángulo entre los ejes de los dos caños. 90° = T a escuadra; menos de 90° = injerto inclinado."),
        Param("exc", "Excentricidad (desplazamiento lateral)", 0,
              ayuda=("Corre el eje del ramal hacia un costado del eje del principal. 0 = ejes que se cortan. Con "
                     "desplazamiento, el ramal entra «de costado».")),
        Param("largo", "Largo del ramal (desde eje principal)", 150, minimo=1,
              ayuda="Medido sobre el eje del ramal, desde el eje del principal hasta la boca libre del ramal."),
        Param("tipo", "Unión", "Apoyado", unidad="", tipo="opcion", opciones=["Apoyado", "Penetrante"],
              grupo="Armado", ayuda=("Apoyado: el ramal se apoya por fuera del principal (el corte toma el interior del ramal). "
                     "Penetrante: el ramal entra en el principal hasta su pared interior.")),
        Param("costura", "Posición de la costura", 0, unidad="°",
              grupo="Armado", ayuda=("Dónde queda la soldadura del ramal, en grados alrededor de su eje: 0 = sobre la línea del "
                     "eje del principal, 90 = al costado.")),
        Param("partes", "Dividir el ramal en partes", 1, unidad="", minimo=1, maximo=8, tipo="int",
              grupo="Armado", ayuda=("Corta el desarrollo en esa cantidad de chapas iguales, para que entre en la plancha o sea "
                     "más fácil de rolar. Cada parte lleva su costura.")),
        Param("ppal", "Generar chapa del principal", "Sí", unidad="", tipo="opcion", opciones=["No", "Sí"],
              grupo="Chapa", ayuda="Sí = también sale la chapa del caño principal desarrollada, con el agujero ya cortado."),
        Param("largo_ppal", "Largo chapa del principal", 300, minimo=1,
              grupo="Chapa", ayuda=("Largo de la chapa del principal (en la dirección de su eje). El cruce de los ejes queda en "
                     "el medio de la chapa.")),
    ]

    def resumen(self, v):
        return f"Ø{fmt(v['dp'])}/Ø{fmt(v['dr'])} {fmt(v['ang'])}°"

    def perfil(self, v, t):
        """Radios usados para el corte: (r_ramal, R_principal)."""
        if v["tipo"] == "Apoyado":
            return v["dr"] / 2 - t, v["dp"] / 2
        return v["dr"] / 2, v["dp"] / 2 - t

    def generar(self, v, t):
        if t <= 0 or t >= min(v["dp"], v["dr"]) / 2:
            raise ValueError(idioma.trad("Espesor inválido para esos diámetros."))
        alfa, e = math.radians(v["ang"]), v["exc"]
        r, R = self.perfil(v, t)
        if abs(e) + r > R + 1e-9:
            raise ValueError(idioma.trad("El ramal no apoya completo sobre el principal (Ø ramal + excentricidad mayor que el principal). Use 'Apoyado', reduzca el Ø o la excentricidad."))
        W = math.pi * (v["dr"] - t)
        c0 = math.radians(v["costura"])
        xs, hs = [], []
        for k in range(N + 1):
            th = c0 + 2 * math.pi * k / N
            xs.append(W * k / N)
            hs.append(v["largo"] - t_contacto(r, R, th, alfa, e))
        if min(hs) <= 0:
            need = v["largo"] - min(hs)
            raise ValueError(idioma.trad("Largo del ramal insuficiente: debe ser mayor que {need:.1f} mm.", need=need))
        piezas = []
        rangos = dividir_rango(N, v["partes"])
        for j, (i0, i1) in enumerate(rangos, 1):
            nom = idioma.trad("T {r} - ramal", r=self.resumen(v)) + (f" {j}/{len(rangos)}" if len(rangos) > 1 else "")
            p = PiezaGen(nom)
            x0 = xs[i0]
            curva = [(xs[i] - x0, hs[i]) for i in range(i0, i1 + 1)]
            p.poly([(0, 0), (xs[i1] - x0, 0)] + list(reversed(curva)))
            for q in range(4):            # marcas cada 90° desde la costura
                kq = round(N * q / 4)
                if i0 < kq < i1:
                    xm = xs[kq] - x0
                    p.line((xm, 0), (xm, min(8.0, min(hs) / 3)))
            piezas.append(p)

        if v["ppal"] == "Sí":
            piezas.append(self._principal(v, t, alfa, e))
        return piezas

    def _principal(self, v, t, alfa, e):
        Lp = v["largo_ppal"]
        Rn = (v["dp"] - t) / 2
        Wp = 2 * math.pi * Rn
        r_ag = v["dr"] / 2 - t if v["tipo"] == "Apoyado" else v["dr"] / 2
        R_ag = v["dp"] / 2
        ag = []
        for k in range(N):
            th = 2 * math.pi * k / N
            tt = t_contacto(r_ag, R_ag, th, alfa, e)
            x, y, _ = punto_3d(r_ag, th, tt, alfa, e)
            phi = math.asin(max(-1.0, min(1.0, y / R_ag)))
            ag.append((Lp / 2 + x, Wp / 2 + Rn * phi))
        xs = [a[0] for a in ag]
        if min(xs) <= 0 or max(xs) >= Lp:
            raise ValueError(idioma.trad("El agujero no entra en la chapa del principal: largo mínimo {v1:.0f} mm.", v1=max(xs) - min(xs) + 2))
        p = PiezaGen(idioma.trad("T {v1} - principal {Lp}", v1=self.resumen(v), Lp=fmt(Lp)))
        p.poly([(0, 0), (Lp, 0), (Lp, Wp), (0, Wp)])
        p.poly(ag)
        p.line((Lp / 2, 0), (Lp / 2, 6))
        p.line((Lp / 2, Wp), (Lp / 2, Wp - 6))
        return p

    def icono(self, cv, w, h):
        cil_h(cv, w * 0.18, w * 0.82, h * 0.66, h * 0.17)
        cil_v(cv, w * 0.5, h * 0.18, h * 0.6, h * 0.12)


GENERADORES = [TCilCil()]
