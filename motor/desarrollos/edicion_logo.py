"""Ajustes locales de los bordes de corte de un logo, en milímetros."""

import copy
import hashlib
import json
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

import idioma
from .separacion_logo import PRECISION, bordes_corte, material_corte


def historial(texto):
    try:
        datos = json.loads(texto or "[]")
    except (ValueError, TypeError):
        return []
    return datos if isinstance(datos, list) else []


def _huella(entidad):
    return hashlib.sha1(repr(entidad).encode()).hexdigest()


def _seccion(centro, direccion, largo):
    puntos = [centro + direccion * signo * largo for signo in (-1, 1)]
    return LineString(puntos)


def _medir_cuello(material, centro, largo):
    """Busca una sección que pase por la marca y atraviese material de lado a lado."""
    p = Point(centro)
    mejor = None
    for angulo in np.linspace(0, math.pi, 36, endpoint=False):
        direccion = np.array([math.cos(angulo), math.sin(angulo)])
        linea = _seccion(centro, direccion, largo)
        for tramo in shapely.get_parts(material.intersection(linea)):
            if tramo.geom_type != "LineString" or tramo.distance(p) > PRECISION:
                continue
            if mejor is None or tramo.length < mejor.length:
                mejor = tramo
    if mejor is None:
        raise ValueError(idioma.trad("No se pudieron ubicar los dos bordes de esta zona."))
    return np.array([mejor.coords[0], mejor.coords[-1]])


class AjusteLocal:
    def __init__(self, pieza, marca, minimo, calado_sin_marco, con_marco):
        self.pieza = pieza
        self.bordes = bordes_corte(pieza)
        self.minimo = minimo
        self.con_marco = con_marco
        a, b, distancia = marca
        self.largo = max(minimo * 2, 10)
        if distancia is None:
            material = material_corte(pieza, self.bordes.values(), minimo, calado_sin_marco)
            a, b = _medir_cuello(material, np.array(a), self.largo)
        self.puntos = np.array([a, b])
        self.centro = self.puntos.mean(axis=0)
        normal = self.puntos[1] - self.puntos[0]
        self.margen = float(np.linalg.norm(normal))
        if self.margen <= PRECISION:
            raise ValueError(idioma.trad("Los bordes se cruzan o se tocan. Revisá la imagen de origen."))
        self.normal = normal / self.margen
        self.indices = [min(self.bordes, key=lambda i: self.bordes[i].distance(Point(p))) for p in self.puntos]
        if any(self.bordes[i].distance(Point(p)) >= PRECISION for i, p in zip(self.indices, self.puntos)):
            raise ValueError(idioma.trad("No se pudieron ubicar los dos bordes de esta zona."))
        self.editables = [n for n, i in enumerate(self.indices) if (not con_marco or i != 0)
                          and pieza.ents[i][1] == "poly"]
        if not self.editables:
            raise ValueError(idioma.trad("Esta marca está entre bordes fijos del marco o agujeros."))
        self.tramo = min(max(10, 2 * minimo), min(self.bordes[self.indices[n]].length / 2 for n in self.editables))

    def operacion(self, lados, desplazamiento, tramo):
        maximo = min(self.bordes[self.indices[n]].length / 2 for n in lados)
        if tramo > maximo + PRECISION:
            raise ValueError(idioma.trad("El tramo supera los {maximo} mm disponibles en el borde.",
                                         maximo=idioma.corto(maximo, 3)))
        empujes = []
        for n in lados:
            i = self.indices[n]
            s = self.bordes[i].project(Point(self.puntos[n]))
            dx, dy = self.normal * (2 * n - 1) * desplazamiento
            empujes.append([i, _huella(self.pieza.ents[i]), s, float(dx), float(dy)])
        return {"tramo": tramo, "empujes": empujes}

    def medir(self, pieza):
        """Mide la sección elegida sobre las entidades resultantes, también si desapareció la marca roja."""
        linea = _seccion(self.centro, self.normal, self.largo * 4)
        puntos = []
        bordes = bordes_corte(pieza)
        for n, i in enumerate(self.indices):
            signo = 2 * n - 1
            cortes = bordes[i].intersection(linea)
            if cortes.is_empty:
                raise ValueError(idioma.trad("La sección salió del tramo editable. Reducí el ajuste."))
            coords = shapely.get_coordinates(cortes)
            distancias = (coords - self.centro) @ self.normal * signo
            validos = np.flatnonzero(distancias > 0)
            if not len(validos):
                raise ValueError(idioma.trad("La sección salió del tramo editable. Reducí el ajuste."))
            puntos.append(tuple(coords[validos[distancias[validos].argmin()]]))
        return puntos, math.dist(*puntos)


def _mover_tramo(anillo, empujes, tramo):
    coords = np.asarray(anillo.coords)
    distancia = np.r_[0, np.cumsum(np.linalg.norm(np.diff(coords, axis=0), axis=1))]
    largo = distancia[-1]
    mitad = min(tramo / 2, largo / 4)
    secciones = [distancia[:-1]]
    for s, _, _ in empujes:
        secciones.append((s + np.linspace(-mitad, mitad, 33)) % largo)
    s = np.unique(np.concatenate(secciones))
    xy = np.column_stack([np.interp(s, distancia, componente) for componente in coords.T])
    for centro, dx, dy in empujes:
        delta = np.abs((s - centro + largo / 2) % largo - largo / 2)
        peso = (1 + np.cos(np.pi * np.minimum(delta / mitad, 1))) / 2
        xy += peso[:, None] * [dx, dy]
    return [tuple(p) for p in np.round(xy, 4).tolist()]


def aplicar(pieza, operacion, con_marco):
    """Reemplaza solo los tramos ajustados y comprueba que los cortes mantengan su topología."""
    bordes = bordes_corte(pieza)
    tramo = operacion["tramo"]
    if not math.isfinite(tramo) or tramo <= 0:
        raise ValueError(idioma.trad("Ingresá una longitud de tramo válida."))
    por_borde = {}
    for i, huella, s, dx, dy in operacion["empujes"]:
        if (i not in bordes or (con_marco and i == 0) or pieza.ents[i][1] != "poly"
                or huella != _huella(pieza.ents[i]) or not all(map(math.isfinite, (s, dx, dy)))):
            raise ValueError(idioma.trad("Este ajuste corresponde a otro contorno."))
        por_borde.setdefault(i, []).append((s, dx, dy))
    salida = copy.copy(pieza)
    salida.ents = pieza.ents.copy()
    nuevas = {}
    for i, empujes in por_borde.items():
        puntos = _mover_tramo(bordes[i], empujes, tramo)
        poligono = Polygon(puntos)
        if not poligono.is_valid or not poligono.area:
            raise ValueError(idioma.trad("El ajuste cruza el mismo contorno. Reducí el desplazamiento o el tramo."))
        nuevas[i] = poligono
        salida.ents[i] = ("CORTE", "poly", (puntos, True))
    anteriores = {i: Polygon(borde) for i, borde in bordes.items()}
    for i, poligono in nuevas.items():
        for j, vecino in anteriores.items():
            if i == j:
                continue
            otro = nuevas.get(j, vecino)
            original = anteriores[i]
            if (poligono.boundary.intersects(otro.boundary)
                    or poligono.contains(otro) != original.contains(vecino)
                    or otro.contains(poligono) != vecino.contains(original)):
                raise ValueError(idioma.trad("El ajuste cruza otro corte. Reducí el desplazamiento o el tramo."))
    return salida


def restaurar(pieza, texto, con_marco):
    pendientes = 0
    for operacion in historial(texto):
        try:
            pieza = aplicar(pieza, operacion, con_marco)
        except (ValueError, TypeError, KeyError):
            pendientes += 1
    return pieza, pendientes
