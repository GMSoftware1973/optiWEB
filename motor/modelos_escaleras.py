"""Tipos de escalera de la galería y datos para capturar sus vistas 3D."""

import os
import sys

import escaleras as E
import idioma
import portones as P


DESCRIPCIONES = {
    "recta": idioma.marca("Un tramo recto de piso a piso."),
    "recta_descanso": idioma.marca("Dos tramos alineados con descanso intermedio."),
    "l": idioma.marca("Dos tramos con descanso y giro de 90°."),
    "u": idioma.marca("Dos tramos paralelos con descanso y giro de 180°."),
}
MODELOS = {tipo: {"id": tipo, "nombre": nombre, "desc": DESCRIPCIONES[tipo]}
           for tipo, nombre in E.TIPOS}


def modelos_de(_para):
    return MODELOS.values()


def modelo(mid):
    return MODELOS.get(mid)


def filas_modelo(m):
    if m["id"] in E.CON_DESCANSO:
        return [(idioma.trad("Descanso"), idioma.trad("Sí"))]
    return []


def imagen_modelo(mid, _para):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "modelos_escalera", f"{mid}.webp")


def datos_muestra(mid):
    """Misma escalera de muestra para la captura estática y su vista interactiva inicial."""
    import vista3d

    perfiles = {p.nombre: p for p in (
        P.Perfil("160 × 60 × 3", "tubo", 160, 60, 3),
        P.Perfil("40 × 40 × 4", "angulo", 40, 40, 4),
        P.Perfil("40 × 40 × 2", "tubo", 40, 40, 2),
    )}
    it = E.normalizar_item({"tipo": mid, "nombre": E.TEXTO[mid], "baranda": "un_lado", "lado": "der",
                           "perfil_zanca": "160 × 60 × 3", "perfil_escuadra": "40 × 40 × 4",
                           "perfil_descanso": "160 × 60 × 3", "perfil_pasamanos": "40 × 40 × 2",
                           "perfil_parante": "40 × 40 × 2"})
    calculo = E.calcular([it], perfiles)
    return vista3d.datos_escalera(calculo["resultados"][0], calculo["items"][0], calculo)
