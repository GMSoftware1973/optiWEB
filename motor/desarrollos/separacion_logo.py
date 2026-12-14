"""Separa y comprueba los recortes de un logo en las coordenadas del DXF (mm)."""

import shapely
from shapely import affinity
from shapely.geometry import MultiLineString, Polygon, box
from shapely.ops import nearest_points, unary_union

from .letras import _poligonos
from .senales import _C

PRECISION = 0.001
# Reserva para el redondeo y el ajuste de arcos del DXF (hasta 0,02 mm por borde).
RESERVA = 0.05


def _pares(geometrias, limite):
    if len(geometrias) < 2:
        return []
    arbol = shapely.STRtree(geometrias)
    tolerancia = min(PRECISION, limite / 100)
    ii, jj = arbol.query(geometrias, predicate="dwithin", distance=limite - tolerancia)
    orden = ii < jj
    ii, jj = ii[orden], jj[orden]
    distancias = shapely.distance(arbol.geometries[ii], arbol.geometries[jj])
    return sorted(zip(ii, jj, distancias))


def area_disponible(marco, agujeros, margen):
    area = marco.buffer(-margen)
    if agujeros:
        area = area.difference(unary_union([a.buffer(max(margen, 3)) for a in agujeros]))
    return area.buffer(PRECISION)


def corregir(G, minimo, margen, marco, agujeros, eje=None):
    """Desplaza recortes enteros sin agravar otros márgenes ni mover islas por separado."""
    partes = _poligonos(G)
    n = len(partes)
    fijos = [marco.boundary, *agujeros] if marco is not None else []
    geometria = partes + fijos
    if not _pares(geometria, minimo):
        return G

    # Un recorte dentro de una isla se queda con el contorno que lo contiene.
    fijas = set(range(n, len(geometria)))
    arbol = shapely.STRtree(partes)
    for i, p in enumerate(partes):
        if p.interiors:
            exterior = Polygon(p.exterior)
            for j in arbol.query(exterior, predicate="contains"):
                if j != i:
                    fijas.update((i, j))

    if marco is not None:
        area = area_disponible(marco, agujeros, margen)
    originales = G.bounds
    objetivo = minimo + RESERVA

    def aceptable(i, nueva, exclude):
        previa = geometria[i]
        if marco is not None and not area.covers(nueva):
            return False
        vecinos = [g for j, g in enumerate(geometria) if j != i and j != exclude]
        if not vecinos:
            return True
        dist = shapely.distance(nueva, vecinos)
        cercanos = dist < minimo - PRECISION
        if not cercanos.any():
            return True
        anteriores = shapely.distance(previa, [g for g, cerca in zip(vecinos, cercanos) if cerca])
        return (dist[cercanos] >= anteriores - PRECISION).all() and (dist[cercanos] > PRECISION).all()

    movido = False
    for _ in range(3):
        cambio = False
        considerados = set(fijas)
        for i, j, anterior in sorted(_pares(geometria, minimo), key=lambda par: par[2]):
            if anterior <= PRECISION or (i in considerados and j in considerados):
                continue
            considerados.update((i, j))
            a, b = nearest_points(geometria[i], geometria[j])
            distancia = a.distance(b)
            if not PRECISION < distancia < minimo - PRECISION:
                continue
            du = (objetivo - distancia) / distancia
            dx, dy = (a.x - b.x) * du, (a.y - b.y) * du
            for fi, fj in ((0.5, 0.5), (1, 0), (0, 1)):
                if (fi and i in fijas) or (fj and j in fijas):
                    continue
                pi = affinity.translate(geometria[i], fi * dx, fi * dy) if fi else geometria[i]
                pj = affinity.translate(geometria[j], -fj * dx, -fj * dy) if fj else geometria[j]
                if pi.distance(pj) < minimo + PRECISION:
                    continue
                if (fi and not aceptable(i, pi, j)) or (fj and not aceptable(j, pj, i)):
                    continue
                if eje is not None:
                    medidas = [pi.bounds if k == i else pj.bounds if k == j else g.bounds
                               for k, g in enumerate(geometria[:n])]
                    ancho = max(m[eje + 2] for m in medidas) - min(m[eje] for m in medidas)
                    if abs(ancho - (originales[eje + 2] - originales[eje])) > PRECISION:
                        continue
                geometria[i], geometria[j] = pi, pj
                cambio = True
                break
        if not cambio:
            break
        movido = True
    return unary_union(geometria[:n]) if movido else G


def bordes_corte(pieza):
    bordes = {}
    for i, (capa, tipo, datos) in enumerate(pieza.ents):
        if capa != "CORTE":
            continue
        if tipo == "poly" and datos[1]:
            bordes[i] = Polygon(datos[0]).exterior
        elif tipo == "circle":
            bordes[i] = _C(*datos).exterior
    return bordes


def material_corte(pieza, bordes, minimo, calado_sin_marco):
    bordes = list(bordes)
    # El marco virtual solo da un exterior al calado que se exporta sin chapa.
    if calado_sin_marco:
        x0, y0, x1, y1 = pieza.limites()
        d = 2 * minimo
        bordes.append(box(x0 - d, y0 - d, x1 + d, y1 + d).exterior)
    return shapely.build_area(MultiLineString(bordes))


def revisar(pieza, minimo, calado_sin_marco):
    """Puntos más cercanos de cortes distintos y zonas angostas dentro de un mismo contorno."""
    bordes = list(bordes_corte(pieza).values())
    marcas = []
    pares = sorted(_pares(bordes, minimo), key=lambda par: par[2])
    vistos = set()
    for i, j, distancia in pares:
        # En un dibujo muy ruidoso, marcá el peor margen de cada recorte.
        if len(pares) > 100 and i in vistos and j in vistos:
            continue
        vistos.update((i, j))
        a, b = nearest_points(bordes[i], bordes[j])
        marcas.append(((a.x, a.y), (b.x, b.y), distancia))

    # Un cuello del mismo contorno puede quedar fino aunque no tenga otro anillo vecino.
    material = material_corte(pieza, bordes, minimo, calado_sin_marco)
    radio = (minimo - PRECISION) / 2
    for chapa in _poligonos(material):
        nucleos = _poligonos(chapa.buffer(-radio, join_style="mitre"))
        if not nucleos:
            p = chapa.representative_point()
            marcas.append(((p.x, p.y), (p.x, p.y), None))
        elif len(nucleos) > 1:
            reabiertos = [n.buffer(radio, join_style="mitre").intersection(chapa) for n in nucleos]
            for zona in _poligonos(chapa.difference(unary_union(reabiertos))):
                if sum(zona.distance(n) < PRECISION for n in reabiertos) >= 2 and zona.area > PRECISION:
                    p = zona.representative_point()
                    marcas.append(((p.x, p.y), (p.x, p.y), None))
    return marcas
