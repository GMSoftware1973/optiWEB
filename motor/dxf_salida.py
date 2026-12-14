"""
DXF de salida (para la mesa y para otros programas).

1. Formato R12 (AC1009): el más compatible (AutoCAD 2004, FastNest, FastCAM, cualquier CAM).
   ezdxf escribe objetos de AutoCAD 2007+ (MATERIAL, MLEADERSTYLE) incluso en un DXF R2000, y
   AutoCAD 2004 / 2005 rechaza el archivo («Código de grupo DXF inesperado: 94» en MATERIAL).
   R12 no tiene esa sección. Líneas, arcos, círculos y polilíneas (con sus arcos) pasan exactos;
   R12 no guarda la unidad ($INSUNITS): el archivo va en mm.
2. Arcos en lugar de tramos: las curvas de las piezas generadas (y splines, elipses o polilíneas de
   muchos tramos de otros DXF) se reemplazan por una polilínea de arcos y rectas que pasa por los
   mismos vértices de arranque y se aparta a lo sumo TOL_ARCOS de la original. Menos entidades
   para FastNest y arcos (G02/G03) en lugar de cientos de rectas para la mesa.
"""
import logging
import os
import shutil
import tempfile
from contextlib import contextmanager
import idioma
import math

import numpy as np
from ezdxf import path as ezpath
from ezdxf.addons import r12export
from ezdxf.entities import LWPolyline

TOL_ARCOS = 0.02        # mm: desvío máximo del ajuste de arcos respecto de la curva original
MIN_TRAMOS = 8          # polilíneas con menos tramos rectos se dejan como están
APLANADO = 0.005        # mm: precisión al aplanar splines y elipses antes de ajustar
R_MAX = 1e5             # mm: radios mayores se tratan como recta


# ------------------------------------------------------------------ ajuste de arcos
def _circulo(a, b, c):
    """Centro y radio del círculo que pasa por a, b, c (None si están alineados)."""
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-12:
        return None
    a2, b2, c2 = a[0] ** 2 + a[1] ** 2, b[0] ** 2 + b[1] ** 2, c[0] ** 2 + c[1] ** 2
    ux = (a2 * (b[1] - c[1]) + b2 * (c[1] - a[1]) + c2 * (a[1] - b[1])) / d
    uy = (a2 * (c[0] - b[0]) + b2 * (a[0] - c[0]) + c2 * (b[0] - a[0])) / d
    return ux, uy, math.hypot(a[0] - ux, a[1] - uy)


def _recta(P, i, j, tol):
    """¿Los vértices i..j están todos a menos de tol del segmento P[i]–P[j]?"""
    if j - i < 2:
        return True
    a, b = P[i], P[j]
    ab = b - a
    L2 = float(ab @ ab)
    Q = P[i + 1:j] - a
    if L2 < 1e-18:
        return bool(np.all(np.hypot(Q[:, 0], Q[:, 1]) <= tol))
    t = np.clip(Q @ ab / L2, 0.0, 1.0)
    D = Q - t[:, None] * ab
    return bool(np.all(np.hypot(D[:, 0], D[:, 1]) <= tol))


def _arco(P, i, j, tol):
    """Ángulo barrido (con signo, + antihorario) del arco que pasa por P[i], P[(i+j)//2] y P[j], si
    los vértices i..j y el punto medio de cada tramo quedan a menos de tol de él y lo recorren en un
    solo sentido; None si no."""
    c = _circulo(P[i], P[(i + j) // 2], P[j])
    if c is None or c[2] > R_MAX:
        return None
    cx, cy, r = c
    V = P[i:j + 1]
    M = (V[:-1] + V[1:]) / 2                       # el tramo se aparta del arco más en su punto medio
    if np.any(np.abs(np.hypot(V[:, 0] - cx, V[:, 1] - cy) - r) > tol) or \
            np.any(np.abs(np.hypot(M[:, 0] - cx, M[:, 1] - cy) - r) > tol):
        return None
    ang = np.unwrap(np.arctan2(V[:, 1] - cy, V[:, 0] - cx))
    d = np.diff(ang)
    if not (np.all(d > 1e-12) or np.all(d < -1e-12)):
        return None
    barrido = float(ang[-1] - ang[0])
    return barrido if abs(barrido) < 2 * math.pi - 1e-6 else None


def _mas_largo(prueba, j0, n):
    """Mayor j en [j0, n) con prueba(j) verdadera, avanzando a saltos que se duplican y afinando por
    bisección (rápido con curvas de cientos de vértices). Solo devuelve j que pasaron la prueba;
    None si ni j0 pasa."""
    if j0 >= n:
        return None, None
    r0 = prueba(j0)
    if r0 is None:
        return None, None
    ok, r_ok, paso = j0, r0, 1
    while True:                                    # galope: ok pasa, ok + paso todavía no se sabe
        j = ok + paso
        if j >= n:
            j = n - 1
            if j == ok:
                return ok, r_ok
        r = prueba(j)
        if r is None:
            mal = j
            break
        ok, r_ok, paso = j, r, paso * 2
        if ok == n - 1:
            return ok, r_ok
    while mal - ok > 1:                            # bisección entre el último que pasó y el que no
        m = (ok + mal) // 2
        r = prueba(m)
        if r is None:
            mal = m
        else:
            ok, r_ok = m, r
    return ok, r_ok


def ajustar_arcos(pts, cerrado, tol=TOL_ARCOS):
    """Puntos (sin arcos) -> [(x, y, bulge)] con rectas y arcos. Conserva el primer punto (el arranque
    que eligió el orden de corte) y los extremos de cada tramo caen sobre vértices originales."""
    P = np.asarray(pts, dtype=float)[:, :2]
    if cerrado and len(P) > 1 and np.hypot(*(P[0] - P[-1])) > 1e-9:
        P = np.vstack([P, P[:1]])
    n = len(P)
    out, i = [], 0
    while i < n - 1:
        jl, _ = _mas_largo(lambda j: True if _recta(P, i, j, tol) else None, i + 1, n)
        ja, barrido = _mas_largo(lambda j: _arco(P, i, j, tol), i + 2, n)
        if ja is not None and ja > jl:
            out.append((float(P[i, 0]), float(P[i, 1]), math.tan(barrido / 4)))
            i = ja
        else:
            out.append((float(P[i, 0]), float(P[i, 1]), 0.0))
            i = jl
    if not cerrado:
        out.append((float(P[-1, 0]), float(P[-1, 1]), 0.0))
    return out


def _puntos(e):
    """(puntos WCS, cerrado) de la entidad si conviene ajustarla con arcos; None si se deja como está."""
    tipo = e.dxftype()
    if tipo in ("LWPOLYLINE", "POLYLINE"):
        if tipo == "POLYLINE" and not e.is_2d_polyline:
            return None
        if tipo == "LWPOLYLINE":
            if any(abs(b) > 1e-12 for *_, b in e.get_points("xyb")) or len(e) < 3:
                return None
            n_tramos = len(e) - (0 if e.closed else 1)
        else:
            vs = list(e.vertices)
            if any(abs(v.dxf.get("bulge", 0)) > 1e-12 for v in vs) or len(vs) < 3:
                return None
            n_tramos = len(vs) - (0 if e.is_closed else 1)
        if n_tramos < MIN_TRAMOS:
            return None
        p = ezpath.make_path(e)
        pts = [(v.x, v.y) for v in p.control_vertices()]       # solo rectas: los vértices tal cual
        cerrado = e.closed if tipo == "LWPOLYLINE" else e.is_closed
    elif tipo in ("SPLINE", "ELLIPSE"):
        p = ezpath.make_path(e)
        pts = [(v.x, v.y) for v in p.flattening(APLANADO)]
        cerrado = len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-6
    else:
        return None
    if cerrado and len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-9:
        pts = pts[:-1]
    return (pts, cerrado) if len(pts) >= 3 else None


def simplificar(e, tol=TOL_ARCOS):
    """Entidad lista para el DXF de salida: una polilínea de arcos y rectas en lugar de una de muchos
    tramos, una spline o una elipse; cualquier otra entidad, sin cambios. Siempre una entidad por
    entidad (la verificación al exportar cuenta entidades)."""
    try:
        r = _puntos(e)
    except Exception:
        return e
    if r is None:
        return e
    pts, cerrado = r
    nuevos = ajustar_arcos(pts, cerrado, tol)
    if e.dxftype() in ("LWPOLYLINE", "POLYLINE") and len(nuevos) >= len(pts):
        return e
    nueva = LWPolyline.new(dxfattribs={"layer": e.dxf.layer, "color": e.dxf.get("color", 256)})
    nueva.set_points(nuevos, format="xyb")
    nueva.closed = cerrado
    return nueva


# ------------------------------------------------------------------ guardar
def guardar(doc, ruta):
    """Guarda el documento como DXF R12 (ver arriba). Los datos van en mm aunque R12 no lo diga."""
    nivel = r12export.logger.level
    r12export.logger.setLevel(logging.ERROR)        # sin el aviso «$INSUNITS no se exporta en R12»
    try:
        with open(ruta, "wt", encoding="cp1252", errors="replace") as fh:
            r12export.write(doc, fh)
    finally:
        r12export.logger.setLevel(nivel)
    return ruta


def es_r12(doc):
    return doc.dxfversion == "AC1009"


@contextmanager
def lote(carpeta):
    """Prepara en el mismo disco y conserva los originales hasta terminar la publicación."""
    temporal = tempfile.mkdtemp(prefix=".optimax-", dir=carpeta)
    conservar = False
    publicados = []
    try:
        nuevos = []
        yield temporal, nuevos
        if any(os.path.dirname(os.path.abspath(ruta)) != os.path.abspath(temporal) for ruta in nuevos):
            raise ValueError(idioma.trad("El lote contiene un archivo fuera de la carpeta temporal."))
        for ruta in nuevos:
            if not os.path.isfile(ruta):
                raise FileNotFoundError(ruta)
        destinos = [os.path.join(carpeta, os.path.basename(ruta)) for ruta in nuevos]
        if len({os.path.normcase(ruta) for ruta in destinos}) != len(destinos):
            raise ValueError(idioma.trad("El lote contiene nombres de archivo repetidos."))
        respaldo = tempfile.mkdtemp(dir=temporal)
        anteriores = []
        for i, destino in enumerate(destinos):
            copia = None
            if os.path.lexists(destino):
                copia = os.path.join(respaldo, str(i))
                shutil.copy2(destino, copia, follow_symlinks=False)
            anteriores.append(copia)
        try:
            for ruta, destino, copia in zip(nuevos, destinos, anteriores):
                os.replace(ruta, destino)
                publicados.append((destino, copia))
        except BaseException as error:
            for destino, copia in reversed(publicados):
                try:
                    if copia is None:
                        os.unlink(destino)
                    else:
                        os.replace(copia, destino)
                except OSError:
                    conservar = True
            if conservar:
                raise OSError(idioma.trad("No se pudieron restaurar todos los archivos. Respaldos en {carpeta}",
                                         carpeta=respaldo)) from error
            raise
    finally:
        if not conservar:
            shutil.rmtree(temporal, ignore_errors=True)
