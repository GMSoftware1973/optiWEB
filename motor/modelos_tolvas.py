"""Modelos de la galería, con capturas hechas en el visor del programa."""

import os
import sys

import idioma
import portones as P
import tolvas as T


DESCRIPCIONES = {
    "rect": idioma.marca("Cuerpo de cuatro caras y fondo de pirámide truncada."),
    "circ": idioma.marca("Cuerpo cilíndrico y fondo cónico."),
}
MODELOS = {clave: {"id": clave, "nombre": nombre, "desc": DESCRIPCIONES[clave]} for clave, nombre in T.MODELOS}


def modelos_de(_para):
    return MODELOS.values()


def modelo(mid):
    return MODELOS.get(mid)


def filas_modelo(_modelo):
    return []


def imagen_modelo(mid, _para):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "modelos_tolva", f"{mid}.webp")


def datos_muestra(mid):
    import vista3d

    pata = P.Perfil("60 × 60 × 2", "tubo", 60, 60, 2)
    it = {"modelo": mid, "perfil_pata": pata.nombre}
    return vista3d.datos_tolva(T.generar(it, {pata.nombre: pata}), galeria=True)
