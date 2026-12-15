#!/usr/bin/env python3
"""
nesting.py — Distribución automática de piezas DXF en planchas para corte CNC (plasma / láser).

Requisitos:  pip install ezdxf shapely numpy scipy customtkinter pillow cryptography fpdf2
Archivos:    nesting.py + ui_desarrollos.py + plano.py + carpeta desarrollos/ (generadores de piezas)

Cómo funciona:
  - Cada DXF de entrada = una pieza (cualquier forma: líneas, arcos, círculos, polilíneas,
    splines, elipses, bloques). Los contornos cerrados interiores se toman como agujeros.
  - La plancha se discretiza en una grilla. Cada pieza, inflada en "separación/2", se rasteriza
    de forma CONSERVADORA. Por convolución se obtienen todas las posiciones libres y se elige
    la más cercana al extremo de empuje (abajo o izquierda). Luego la pieza se desliza con
    geometría exacta para dejar la separación justa.
  - Se hacen VARIAS PASADAS en paralelo con distintos órdenes de colocación y se queda la mejor:
      1) menos piezas sin ubicar, 2) menos planchas, 3) última plancha más corta (mayor
      sobrante continuo), 4) menor largo total usado.
  - Exporta un DXF por plancha con la geometría ORIGINAL (arcos, círculos, splines intactos):
      capa CORTE    -> piezas
      capa PLANCHA  -> contorno de la plancha (no cortar)
      capa SOBRANTE -> línea de corte del retazo sobrante (opcional)
    MARCAS y PLEGADO no van al DXF (la mesa los cortaría): van al plano PDF (plano.py).
  - Al exportar, relee cada DXF y verifica medidas, posiciones, borde y separación.
Unidades: se leen del DXF ($INSUNITS) y se pasa todo a mm; sin unidades se asume mm.
"""
import sys
import datetime
import gc
import io
import itertools
import json
import logging
import math
import os
import random
import sys
import tempfile
import time
import multiprocessing as mp
import zipfile
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, wait, FIRST_COMPLETED
from importlib import import_module
from bisect import bisect_left, insort
from collections import Counter
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon
from shapely.ops import nearest_points, unary_union, polygonize
from shapely import affinity
from shapely.strtree import STRtree
import ezdxf
import dxf_salida
import idioma
import tema as TEMA
from ezdxf import path as ezpath
from ezdxf import bbox as ezbbox
from ezdxf.math import Matrix44

# --- optiWEB: módulos que el nesting no usa; se importan recién la primera vez que alguien los pide ---
import importlib as _importlib


class _Diferido:
    def __init__(self, nombre):
        self._nombre = nombre
        self.__name__ = nombre      # _validar_opciones_proyecto lo lee sin importar el módulo

    def __getattr__(self, atributo):
        return getattr(_importlib.import_module(self._nombre), atributo)


portones = _Diferido("portones")
escaleras = _Diferido("escaleras")
tolvas = _Diferido("tolvas")
plano = _Diferido("plano")



def oaconvolve(*args, **kwargs):
    """scipy.signal.oaconvolve, cargado recién al distribuir (10-dic: importarlo al abrir costaba 2,5 s del arranque)."""
    from scipy.signal import oaconvolve as convolucion
    return convolucion(*args, **kwargs)


APP_NOMBRE, APP_VERSION, APP_AUTOR = "optiMAX", "3.5.0", "GMSoftware"   # versión: igual que instalador.iss

# Escaleras: oculto otra vez el 17-nov-2026 (pedido de Max: primero se valida Letras), sin validar en el taller.
# False = oculto: sin botón en el panel, sin abrir proyectos de escaleras y sin nombrarlo en los textos.
MOSTRAR_ESCALERAS = True
# pestaña de Ajustes → ancla de su sección en optimax.lat/ayuda/ajustes.html (botón «?» / F1)
ANCLA_AJUSTES = {idioma.marca("Materiales"): "materiales", idioma.marca("Costos y moneda"): "costos",
                 idioma.marca("Empresa"): "empresa", idioma.marca("Barras y perfiles"): "barras-perfiles"}


# nombres de los tipos de trabajo (ids en español; se muestran traducidos)
_NOMBRES_TRABAJO = (idioma.marca("chapa"), idioma.marca("barras"), idioma.marca("guillotina"), idioma.marca("portones"),
                    idioma.marca("escaleras"), idioma.marca("tolvas"))


def _trabajos(*nombres):
    """«chapa, barras o portones»: los tipos de trabajo nombrados (sin escaleras si el módulo está oculto)."""
    n = [idioma.trad_var(x) for x in nombres if MOSTRAR_ESCALERAS or x != "escaleras"]
    return idioma.trad("{lista} o {ultimo}", lista=", ".join(n[:-1]), ultimo=n[-1]) if len(n) > 1 else "".join(n)

# Versión DEMO (sin clave PRO): qué queda limitado
DEMO_NIVEL_MAX = 1                    # niveles 0..1 (Rápido, Normal); Profundo y Máximo son PRO
DEMO_MAX_PASADAS = 24                 # tope de órdenes en Avanzado
FRACCION_PASADAS_INICIALES = 0.65     # parte del tiempo reservada para la primera etapa si hay afinado
DEMO_GENERADORES = {"codo_sectores", "iconos_banos"}  # figuras que se pueden usar (las formas básicas siempre)
DEMO_PIEZAS_CORTE = 5                 # barras y guillotina: piezas en total (sumando cantidades) en la DEMO

TIPOS = {"LINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE", "LWPOLYLINE", "POLYLINE"}
TOL_CURVA = 0.05   # mm, precisión del aplanado de curvas para el cálculo
TOL_UNION = 0.05   # mm, extremos más cercanos que esto se consideran unidos
CACHE_MAX_BYTES = 200 * 1024 * 1024   # tope del caché de máscaras por proceso de cálculo

# Unidades del DXF ($INSUNITS) -> (nombre, mm por unidad). 0 o no reconocido: se asume mm.
UNIDADES_DXF = {1: (idioma.marca("pulgadas"), 25.4), 2: (idioma.marca("pies"), 304.8), 4: ("mm", 1.0), 5: ("cm", 10.0),
                6: (idioma.marca("metros"), 1000.0), 14: ("dm", 100.0)}
MAX_PIEZA_MM = 10000.0      # si al convertir la pieza supera esto, las unidades están mal declaradas
MIN_PIEZA_SIN_UNID = 25.0   # sin unidades y más chica que esto (mm): probablemente está en pulgadas
TOL_VERIF = 0.1             # mm, tolerancia de la verificación dimensional al exportar

# Costeo de corte (plasma). Velocidades en mm/min (la unidad del avance F de la CNC)
VEL_CORTE_DEF = {1.0: 1800.0, 1.5: 1500.0, 2.0: 1200.0}   # chapa negra, plasma 40 A (datos de Max)
PERFORACION_S = 3.0         # s de pausa por perforación (desde que se posiciona hasta que arranca)
MAQUINA_DEF = {"costo_hora": 1.0, "margen": 1.0, "vel_vacio": 5000.0}   # margen: factor (1,3 = +30 %)
# Ajustes del sistema: moneda (en todo el programa) y datos de la empresa (encabezado del presupuesto PDF)
MONEDA_DEF = "Bs"
MONEDA_IDIOMA = {"pt": "R$"}       # moneda por defecto si el programa arranca por 1.ª vez en ese idioma
EMPRESA_DEF = {"nombre": "", "nit": "", "telefono": "", "direccion": "", "email": "", "validez": 7}

# Profundidad de cálculo. Lo que más mejora el resultado es probar más órdenes de colocación
# (pasadas) con grilla rápida; los niveles altos además repiten los mejores órdenes con grilla fina.
# Cada nivel incluye los órdenes del anterior, así que (si termina) nunca da un resultado peor.
# (nombre, resolución mm, pasadas, tiempo máx. s, descripción, órdenes a afinar, resolución fina mm)
NIVELES = [(idioma.marca("Rápido"), 4.0, 8, 20, idioma.marca("8 órdenes · hasta 20 s"), 0, 2.0),
           (idioma.marca("Normal"), 4.0, 24, 60, idioma.marca("24 órdenes · hasta 1 min"), 0, 2.0),
           (idioma.marca("Profundo"), 4.0, 48, 180, idioma.marca("48 órdenes y afina los 3 mejores · hasta 3 min"), 3, 2.5),
           (idioma.marca("Máximo"), 4.0, 96, 600, idioma.marca("96 órdenes y afina los 6 mejores · hasta 10 min"), 6, 2.0)]
CAMPOS_NIVEL = ("res", "pasadas", "tmax", "refinar", "res_fina")     # campos de Avanzado que fija cada nivel
NIVELES_V = 2               # versión de la tabla: configuraciones guardadas con otra se reinician a Normal
RES_PISO = 1.0              # mm, resolución mínima que aplica el ajuste automático por pieza chica
RES_DIVISOR = 10.0          # resolución <= lado menor de la pieza más chica / esto


def resolucion_efectiva(piezas, res):
    """Achica la resolución si hay piezas chicas, para que la grilla no les pierda huecos.
    Como mucho a la mitad de la del nivel (cada mitad cuesta ~4 veces más tiempo) y nunca
    debajo de RES_PISO. Solo la usa la interfaz con los niveles; el motor no cambia."""
    lados = [min(p.ancho, p.alto) for p in piezas if p.cantidad > 0 and min(p.ancho, p.alto) > 0]
    if not lados:
        return res
    piso = max(RES_PISO, res / 2)
    return round(max(piso, min(res, min(lados) / RES_DIVISOR)), 2) if res > piso else res


# ------------------------------------------------------------------ lectura de piezas
def _entidades(entidades, prof=0):
    for e in entidades:
        t = e.dxftype()
        if t == "INSERT" and prof < 8:
            yield from _entidades(e.virtual_entities(), prof + 1)
        elif t in TIPOS:
            yield e


def _poligonos(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]


def _angulos_alineacion(geom):
    """Ángulos que dejan los bordes principales de la pieza paralelos a los ejes de la plancha
    (rectángulo mínimo rotado y borde más largo de la envolvente convexa)."""
    out = set()

    def agregar(p, q):
        th = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
        for k in range(4):
            out.add(round((-th + 90 * k) % 360, 1))
    try:
        c = list(geom.minimum_rotated_rectangle.exterior.coords)
        agregar(c[0], c[1])
        h = geom.convex_hull
        if h.geom_type == "Polygon":
            cs = list(h.exterior.coords)
            agregar(*max(zip(cs, cs[1:]), key=lambda s: math.dist(*s)))
    except Exception:
        pass
    return sorted(out)


class Forma:
    """Geometría liviana y serializable de una pieza (lo que viaja a los procesos de cálculo)."""
    def __init__(self, idx, geom, llena, cantidad):
        self.idx, self.geom, self.llena, self.cantidad = idx, geom, llena, int(cantidad)
        self.area = geom.area
        b = geom.bounds
        self.ancho, self.alto = b[2] - b[0], b[3] - b[1]
        self.alin = _angulos_alineacion(llena)


PAR_IDX = 100000                      # índices de las formas «par» (no chocan con los de las piezas)
PAR_CONVEXIDAD = 0.95                 # piezas casi convexas (área / envolvente) no se emparejan: no ganan


class FormaPar(Forma):
    """Dos copias de una pieza encastradas: la original y otra girada 180° alrededor del centroide y
    trasladada en t (a la separación pedida). Se distribuye como una sola forma y después se separa
    en sus dos piezas (piezas())."""
    def __init__(self, idx, f, t, cantidad):
        c = f.llena.centroid
        girar = lambda g: affinity.translate(affinity.rotate(g, 180, origin=c), t[0], t[1])
        llena = unary_union([f.llena, girar(f.llena)])
        geom = unary_union([f.geom, girar(f.geom)])
        minx, miny = llena.bounds[:2]
        super().__init__(idx, affinity.translate(geom, -minx, -miny), affinity.translate(llena, -minx, -miny),
                         cantidad)
        self.base = f.idx
        self.va = (-minx, -miny)                                     # dónde queda la pieza original
        self.vb = (2 * c.x + t[0] - minx, 2 * c.y + t[1] - miny)    # y la girada (rotada 180° en el origen)

    def piezas(self, ang, dx, dy):
        """Las dos piezas como (idx, ángulo, dx, dy), con el mismo criterio que una pieza suelta:
        geom rotada en el origen y trasladada."""
        a = math.radians(ang)
        R = lambda v: (math.cos(a) * v[0] - math.sin(a) * v[1], math.sin(a) * v[0] + math.cos(a) * v[1])
        (ax, ay), (bx, by) = R(self.va), R(self.vb)
        return [(self.base, ang, dx + ax, dy + ay), (self.base, round((ang + 180) % 360, 6), dx + bx, dy + by)]


def buscar_pares(llena, sep, n=8, paso=4):
    """Traslados t de la copia girada 180° que dejan los pares más compactos. Para cada dirección se
    acerca la copia hasta quedar a 'sep' (bisección; el último punto probado siempre cumple la separación).
    Ranking alternado: menor rectángulo envolvente rotado y menor envolvente convexa."""
    c = llena.centroid
    b0 = affinity.rotate(llena, 180, origin=c)
    x0, y0, x1, y1 = llena.bounds
    lejos = 2 * max(x1 - x0, y1 - y0) + sep
    cands = []
    for g in range(0, 360, paso):
        ux, uy = math.cos(math.radians(g)), math.sin(math.radians(g))
        lo, hi = 0.0, lejos
        for _ in range(22):
            m = (lo + hi) / 2
            otra = affinity.translate(b0, ux * m, uy * m)
            if (llena.distance(otra) >= sep if sep > 0 else not llena.relate_pattern(otra, "T********")):
                hi = m
            else:
                lo = m
        t = (ux * hi, uy * hi)
        u = unary_union([llena, affinity.translate(b0, *t)])
        cands.append((u.minimum_rotated_rectangle.area, u.convex_hull.area, g, t))
    out, vistos = [], set()
    for a, b in zip(sorted(cands), sorted(cands, key=lambda x: x[1])):
        for x in (a, b):
            if x[2] not in vistos:
                vistos.add(x[2])
                out.append(x[3])
    return out[:n]


CAPAS_AUX = ("MARCAS", "PLEGADO")      # capas que se exportan pero no forman parte del contorno


class Pieza:
    def __init__(self, ruta=None, cantidad=1, doc=None, nombre=None, origen=None,
                 escala=None, unidades=None, aviso_unidades=None):
        """Desde un archivo DXF (ruta) o desde un documento ezdxf en memoria (doc + nombre).
        origen: dict con el generador y sus parámetros, si la pieza fue creada en la app.
        escala / unidades / aviso_unidades: los ya detectados (al abrir un proyecto)."""
        self.ruta = ruta
        self.nombre = nombre or os.path.basename(ruta)
        self.cantidad = int(cantidad)
        self.origen = origen
        # escala a mm: solo para archivos; las piezas generadas en la app ya vienen en mm
        # (ezdxf.new() marca los documentos como metros por defecto, no hay que creerle)
        self.escala, self.unidades, self.aviso_unidades = 1.0, "mm", ""
        desde_archivo = doc is None
        if desde_archivo:
            doc = ezdxf.readfile(ruta)
        self._doc = doc                                  # mantiene vivas las entidades
        self.ents = list(_entidades(doc.modelspace()))
        if not self.ents:
            raise ValueError(idioma.trad("{nombre}: no tiene geometría utilizable.", nombre=self.nombre))
        if desde_archivo:
            self.escala = self._detectar_unidades(doc)
        elif escala is not None:                         # proyecto guardado: DXF original + su escala
            self.escala = float(escala)
            self.unidades, self.aviso_unidades = unidades or "mm", aviso_unidades or ""
        g = self._construir()
        minx, miny, _, _ = g.bounds
        self.base = (-minx, -miny)                       # traslado al origen
        self.geom = affinity.translate(g, -minx, -miny)  # con agujeros
        self.llena = unary_union([Polygon(p.exterior) for p in _poligonos(self.geom)])
        self.area = self.geom.area
        b = self.geom.bounds
        self.ancho, self.alto = b[2] - b[0], b[3] - b[1]

    def forma(self, idx):
        return Forma(idx, self.geom, self.llena, self.cantidad)

    def _detectar_unidades(self, doc):
        """Factor a mm según $INSUNITS, con control de plausibilidad. Completa self.unidades
        (texto para la tarjeta) y self.aviso_unidades (advertencia, vacío si no hay)."""
        try:
            cod = int(doc.header.get("$INSUNITS", 0) or 0)
        except (TypeError, ValueError):
            cod = 0
        try:
            ext = ezbbox.extents([e for e in self.ents if e.dxf.layer.upper() not in CAPAS_AUX], fast=True)
            lado = max(ext.size.x, ext.size.y) if ext.has_data else 0.0
        except Exception:
            lado = 0.0
        if cod not in UNIDADES_DXF:
            self.unidades = idioma.trad("sin unidades → mm") if cod == 0 else idioma.trad("unidades no reconocidas → mm")
            if 0 < lado < MIN_PIEZA_SIN_UNID:
                self.aviso_unidades = idioma.trad("muy chica: ¿pulgadas?")
            return 1.0
        nombre, f = UNIDADES_DXF[cod]
        if f == 1.0:
            return 1.0
        if lado * f > MAX_PIEZA_MM:
            self.aviso_unidades = idioma.trad("dice {nombre}, se tomó mm", nombre=idioma.trad_var(nombre))
            return 1.0
        self.unidades = f"{idioma.trad_var(nombre)} → mm"
        return f

    def _construir(self):
        trazos = []
        esc = self.escala
        for e in self.ents:
            if e.dxf.layer.upper() in CAPAS_AUX:
                continue
            try:
                pts = [(v.x * esc, v.y * esc) for v in ezpath.make_path(e).flattening(TOL_CURVA / esc)]
            except Exception:
                continue
            if len(pts) >= 2:
                trazos.append(pts)
        anillos = _anillos(trazos)
        if not anillos:
            raise ValueError(idioma.trad("{nombre}: no se encontraron contornos cerrados.", nombre=self.nombre))
        g = None
        for ext in anillos:                             # par/impar: exterior - agujeros
            g = ext if g is None else g.symmetric_difference(ext)
        return g.buffer(0)


# ------------------------------------------------------------------ DXF con varias piezas
# Un DXF puede traer varias piezas dibujadas juntas. Se separan por anidamiento de contornos
# (par/impar: exterior = pieza, dentro = agujero, dentro del agujero = otra pieza), se agrupan las
# idénticas (misma forma, trasladada o girada 90°) y cada pieza conserva sus entidades originales
# (arcos, círculos, polilíneas) para exportar la geometría exacta.
CAPAS_ANOTACION = ("COTA", "DIM", "TEXT", "DEFPOINTS", "ANOT", "NOTA", "EJES", "CENTRO", "AXIS", "CENTER")
LINEAS_ANOTACION = ("CENTER", "CENTRO", "PHANTOM", "FANTASMA", "AXIS")   # tipos de línea de ejes
TOL_ASIGNA = 0.2           # mm, una entidad pertenece a la pieza si su trazo cae sobre su contorno
TOL_IGUAL = 0.25           # mm, distancia máxima (Hausdorff) para considerar idénticas dos piezas
RAICES_MARCO_RECTANGULAR = 0.98   # el contorno exterior ocupa ≥ este % de su rectángulo → posible marco


def _tipo_linea(e, doc):
    try:
        lt = (e.dxf.get("linetype", "BYLAYER") or "BYLAYER").upper()
        if lt == "BYLAYER":
            lt = (doc.layers.get(e.dxf.layer).dxf.linetype or "CONTINUOUS").upper()
        return lt
    except Exception:
        return "CONTINUOUS"


def _es_anotacion(e, doc):
    """Cotas, textos, ejes y líneas de centro: no son contorno de corte."""
    capa = e.dxf.layer.upper()
    if any(k in capa for k in CAPAS_ANOTACION):
        return True
    return any(_tipo_linea(e, doc).startswith(k) for k in LINEAS_ANOTACION)


def _trazo(e, esc):
    try:
        pts = [(v.x * esc, v.y * esc) for v in ezpath.make_path(e).flattening(TOL_CURVA / esc)]
    except Exception:
        return None
    return pts if len(pts) >= 2 else None


def _anillos(trazos):
    """Contornos cerrados únicos (Polygon sin agujeros) que forman los trazos."""
    reps = []

    def snap(p):
        for r in reps:
            if abs(r[0] - p[0]) <= TOL_UNION and abs(r[1] - p[1]) <= TOL_UNION:
                return r
        reps.append(p)
        return p

    lineas, cerrados = [], []
    for pts in trazos:
        pts = list(pts)
        pts[0], pts[-1] = snap(pts[0]), snap(pts[-1])
        ls = LineString(pts)
        if ls.is_ring:
            cerrados.append(Polygon(ls))
        elif ls.length > 0:
            lineas.append(ls)
    anillos = {}
    for c in itertools.chain(cerrados, polygonize(unary_union(lineas))):
        ext = Polygon(c.exterior)
        anillos[(round(ext.area, 2), round(ext.centroid.x, 2), round(ext.centroid.y, 2))] = ext
    return list(anillos.values())


def _partes(anillos):
    """Piezas (Polygon con agujeros) por anidamiento par/impar de los anillos.
    Devuelve (piezas, info) con info = {raices, marco_tipico}: 'raices' = cantidad de contornos que no
    están dentro de otro; 'marco_tipico' = un único contorno rectangular cuyos huecos contienen piezas
    (lo que pasa si el archivo trae el marco de la plancha)."""
    n = len(anillos)
    if n == 0:
        return [], {"raices": 0, "marco_tipico": False}
    arbol = STRtree(anillos)
    padre = [None] * n
    for i in range(n):
        cands = [j for j in arbol.query(anillos[i], predicate="within")
                 if j != i and anillos[j].area > anillos[i].area]
        if cands:
            padre[i] = min(cands, key=lambda j: anillos[j].area)
    prof = [0] * n
    for i in sorted(range(n), key=lambda i: -anillos[i].area):      # el padre siempre es más grande
        prof[i] = 0 if padre[i] is None else prof[padre[i]] + 1
    huecos = {}
    for j in range(n):
        if padre[j] is not None and prof[j] % 2 == 1:
            huecos.setdefault(padre[j], []).append(anillos[j])
    piezas = [Polygon(anillos[i].exterior.coords, [h.exterior.coords for h in huecos.get(i, [])])
              for i in range(n) if prof[i] % 2 == 0]
    raices = [i for i in range(n) if prof[i] == 0]
    marco = False
    if len(raices) == 1:
        a = anillos[raices[0]]
        rect = a.area >= RAICES_MARCO_RECTANGULAR * shapely.box(*a.bounds).area
        con_piezas = any(prof[j] == 2 for j in range(n))
        marco = rect and con_piezas
    return piezas, {"raices": len(raices), "marco_tipico": marco}


def _normalizada(g, giro=0):
    if giro:
        g = affinity.rotate(g, giro, origin="centroid")
    b = g.bounds
    return affinity.translate(g, -b[0], -b[1])


def _son_iguales(a, b, interiores_a=(), interiores_b=()):
    """Misma forma (con agujeros), trasladada o girada en múltiplos de 90°. El espejo NO cuenta."""
    if abs(a.area - b.area) > 2e-3 * a.area or abs(a.length - b.length) > 2e-3 * a.length:
        return False
    if len(a.interiors) != len(b.interiors) or len(interiores_a) != len(interiores_b):
        return False
    na = _normalizada(a)
    for giro in (0, 90, 180, 270):
        rotada = affinity.rotate(b, giro, origin=b.centroid)
        if shapely.hausdorff_distance(na, _normalizada(rotada), densify=0.05) > TOL_IGUAL:
            continue
        if not interiores_a:
            return True
        dx, dy = a.bounds[0] - rotada.bounds[0], a.bounds[1] - rotada.bounds[1]
        otros = [affinity.translate(affinity.rotate(t, giro, origin=b.centroid), dx, dy) for t in interiores_b]
        if _coinciden_trazos(interiores_a, otros, tolerancia=1e-6):
            return True
    return False


class Candidata:
    """Pieza detectada dentro de un DXF con varias. 'ents' son las entidades originales del DXF."""
    def __init__(self, geom, ents, cantidad=1, num=1):
        self.geom, self.ents, self.cantidad, self.activa, self.num = geom, ents, cantidad, True, num
        b = geom.bounds
        self.ancho, self.alto, self.area = b[2] - b[0], b[3] - b[1], geom.area


def detectar_piezas(base, sin_marco=None):
    """Separa en piezas el DXF ya leído como Pieza 'base'. sin_marco: True ignora el contorno exterior
    único (marco de plancha); None lo decide solo si parece marco. Las piezas iguales se agrupan
    sumando la cantidad. Devuelve {cands, n_partes, ignoradas, raices, marco, marco_tipico}."""
    doc, esc = base._doc, base.escala
    ents, trazos = [], []
    for e in base.ents:
        if e.dxf.layer.upper() in CAPAS_AUX or _es_anotacion(e, doc):
            continue
        t = _trazo(e, esc)
        if t:
            ents.append(e)
            trazos.append(t)
    vacio = {"cands": [], "n_partes": 0, "ignoradas": len(base.ents), "raices": 0, "marco": False,
             "marco_tipico": False}
    anillos = _anillos(trazos) if trazos else []
    if not anillos:
        return vacio
    polys, info = _partes(anillos)
    marco = info["marco_tipico"] if sin_marco is None else bool(sin_marco)
    if marco and info["raices"] == 1:
        mayor = max(anillos, key=lambda a: a.area)
        polys, _ = _partes([a for a in anillos if a is not mayor])
    else:
        marco = False
    if not polys:
        return vacio
    # entidades de cada pieza: las que caen (todas sus muestras) sobre su contorno
    bordes = [p.boundary.buffer(TOL_ASIGNA) for p in polys]
    arbol = STRtree(polys)
    interiores = [[] for _ in polys]
    ambiguos = []
    cajas = np.array([p.bounds for p in polys]) + np.array([-TOL_ASIGNA, -TOL_ASIGNA, TOL_ASIGNA, TOL_ASIGNA])
    asign, usadas = [[] for _ in polys], 0
    for e, t in zip(ents, trazos):
        m = np.array([t[0], t[len(t) // 2], t[-1]])
        cerca = np.flatnonzero((m[:, 0:1] >= cajas[:, 0]).all(axis=0) & (m[:, 0:1] <= cajas[:, 2]).all(axis=0)
                               & (m[:, 1:2] >= cajas[:, 1]).all(axis=0) & (m[:, 1:2] <= cajas[:, 3]).all(axis=0))
        linea = LineString(t)
        candidatos = [i for i in cerca if bordes[i].covers(linea)]
        en_borde = bool(candidatos)
        if not en_borde:
            candidatos = list(arbol.query(linea, predicate="covered_by"))
        if len(candidatos) == 1:
            i = candidatos[0]
            asign[i].append(e)
            # Un corte paralelo muy próximo al borde también distingue dos piezas.
            if not en_borde or (polys[i].contains(linea) and not linea.is_ring):
                interiores[i].append(linea)
            usadas += 1
        elif candidatos or (not linea.is_ring and not (marco and mayor.boundary.buffer(TOL_ASIGNA).covers(linea))):
            ambiguos.append(e.dxf.handle or e.dxftype())
    orden = sorted((i for i in range(len(polys)) if asign[i]),
                   key=lambda i: (round(polys[i].bounds[0]), round(polys[i].bounds[1])))
    grupos = []                                         # [índice representante, cantidad]
    for i in orden:
        for g in grupos:
            if _son_iguales(polys[g[0]], polys[i], interiores[g[0]], interiores[i]):
                g[1] += 1
                break
        else:
            grupos.append([i, 1])
    return {"cands": [Candidata(polys[i], asign[i], q, k) for k, (i, q) in enumerate(grupos, 1)],
            "n_partes": len(orden), "ambiguos": ambiguos,
            "ignoradas": len(base.ents) - usadas, "raices": info["raices"], "marco": marco,
            "marco_tipico": info["marco_tipico"]}


def piezas_desde_candidatas(base, cands):
    """Pieza por cada candidata activa, con su propio documento DXF (entidades originales)."""
    varias = len(cands) > 1                              # un solo grupo (todas iguales): conserva el nombre
    cands = [c for c in cands if c.activa and c.cantidad > 0]
    stem = os.path.splitext(base.nombre)[0]
    out = []
    for c in cands:
        doc = ezdxf.new("R2010")
        msp = doc.modelspace()
        for e in c.ents:
            try:
                ne = e.copy()
                if ne.dxf.layer not in doc.layers:
                    doc.layers.add(ne.dxf.layer)
                if ne.dxf.hasattr("linetype") and ne.dxf.linetype not in doc.linetypes:
                    ne.dxf.discard("linetype")
                msp.add_entity(ne)
            except Exception as e:
                raise ValueError(idioma.trad("No se pudo leer la pieza «{v1}»: {e}", v1=base.nombre, e=e)) from e
        pz = Pieza(doc=doc, nombre=f"{stem}_{c.num}.dxf" if varias else base.nombre, cantidad=c.cantidad,
                   escala=base.escala, unidades=base.unidades, aviso_unidades=base.aviso_unidades)
        pz.ruta = base.ruta
        out.append(pz)
    return out


# ------------------------------------------------------------------ motor de una pasada
def _periodo_simetria(g):
    """Menor giro (grados) que deja la pieza igual: 15 (disco), 45 (brida de 8), 90, 180 o 360.
    Los ángulos que difieren en ese giro dan la misma máscara, así que se prueban una sola vez."""
    try:
        c, tol = g.centroid, g.length * TOL_CURVA          # desvío medio admitido: el del aplanado
        for n in (24, 12, 8, 6, 4, 3, 2):
            if g.symmetric_difference(affinity.rotate(g, 360 / n, origin=c)).area <= tol:
                return 360 / n
    except Exception:
        pass
    return 360.0


class Plancha:
    def __init__(self, ny, nx):
        self.occ = np.zeros((ny, nx), dtype=np.float32)
        self.colocadas = []   # (idx_forma, angulo, dx, dy, geom_final)
        self.colision = []    # geometría usada para separaciones (llena si no se permiten agujeros)
        self.tope = 0         # primera fila (o columna) de la grilla libre de punta a punta
        self.fallidas = set() # piezas que ya no entraron: la plancha solo se llena, no vuelven a entrar


def _puntaje_planchas(no_entran, largos, longitud, sep, sob_min):
    util = sum(r for r in (longitud - (u + sep) for u in largos) if r >= sob_min)
    return (no_entran, len(largos), round(-util, 1), round(sum(largos), 1))


class Nester:
    def __init__(self, formas, ancho=2000, alto=1000, borde=10, sep=3,
                 rot_paso=90, res=2.0, usar_agujeros=False, empuje="abajo", sob_min=100):
        self.F = {f.idx: f for f in formas}
        self.W, self.H = float(ancho), float(alto)
        self.borde, self.sep, self.res = float(borde), float(sep), float(res)
        self.sob_min = float(sob_min)
        # rot_paso == 5 -> modo "Libre": cada 15° + ángulos de alineación + refinado de a 5°
        self.libre = int(rot_paso) == 5
        paso = 15 if self.libre else int(rot_paso)
        self.angulos = [0] if paso <= 0 else list(range(0, 360, paso))
        self.usar_agujeros = usar_agujeros
        self.empuje = _empujes(dict(empuje=empuje, ancho=self.W, alto=self.H))[0]
        self.gx0 = self.gy0 = self.borde - self.sep / 2
        self.nx = int(math.floor((self.W - 2 * self.borde + self.sep) / self.res))
        self.ny = int(math.floor((self.H - 2 * self.borde + self.sep) / self.res))
        self._cache, self._cache_bytes = {}, 0
        self.planchas, self.no_entran = [], []
        self.periodo = {f.idx: _periodo_simetria(f.geom if usar_agujeros else f.llena) for f in formas}

    def _mascara(self, idx, ang):
        k = (idx, ang)
        if k not in self._cache:
            f = self.F[idx]
            g = affinity.rotate(f.geom if self.usar_agujeros else f.llena, ang, origin=(0, 0))
            # inflado = sep/2 + medio diagonal de celda -> rasterización conservadora
            gi = g.buffer(self.sep / 2 + self.res * 0.7072, quad_segs=8)
            minx, miny, maxx, maxy = gi.bounds
            w = int(math.ceil((maxx - minx) / self.res))
            h = int(math.ceil((maxy - miny) / self.res))
            xs = minx + (np.arange(w) + 0.5) * self.res
            ys = miny + (np.arange(h) + 0.5) * self.res
            X, Y = np.meshgrid(xs, ys)
            shapely.prepare(gi)
            M = shapely.contains_xy(gi, X, Y).astype(np.uint8)      # 1 byte por celda
            self._cache_bytes += M.nbytes
            if self._cache_bytes > CACHE_MAX_BYTES:                  # tope de memoria por proceso
                self._cache.clear()
                self._cache_bytes = M.nbytes
            self._cache[k] = (M, minx, miny)
        return self._cache[k]

    def _evaluar(self, pl, idx, ang):
        """Mejor posición para la pieza con un ángulo dado: (score, ang, ox, oy) o None."""
        M, _, _ = self._mascara(idx, ang)
        h, w = M.shape
        if h > self.ny or w > self.nx:
            return None
        # Más allá del tope todo está libre: la primera posición válida está antes, así que basta
        # convolucionar hasta el tope + la pieza (mismo resultado, mucho menos cálculo).
        occ = pl.occ
        if self.empuje == "abajo":
            if pl.tope + h <= self.ny:
                occ = occ[:pl.tope + h]
        elif pl.tope + w <= self.nx:
            occ = occ[:, :pl.tope + w]
        libre = oaconvolve(occ, M[::-1, ::-1].astype(np.float32), mode="valid") < 0.5
        if self.empuje == "abajo":
            filas = np.flatnonzero(libre.any(axis=1))
            if filas.size == 0:
                return None
            oy = int(filas[0])
            ox = int(np.flatnonzero(libre[oy])[0])
            return ((oy + h, ox), ang, ox, oy)
        cols = np.flatnonzero(libre.any(axis=0))
        if cols.size == 0:
            return None
        ox = int(cols[0])
        oy = int(np.flatnonzero(libre[:, ox])[0])
        return ((ox + w, oy), ang, ox, oy)

    def _mejor_posicion(self, pl, idx):
        per = self.periodo.get(idx, 360.0)
        if per < 360:                               # pieza simétrica: solo ángulos distintos
            red = lambda a: round(a % per, 1)
            # La simetría evita máscaras repetidas; el giro físico debe ser uno permitido.
            cands = list({red(a): a for a in reversed(self.angulos)}.values())
            if self.libre:
                cands = sorted(set(cands) | {red(a) for a in self.F[idx].alin})
        else:
            red = lambda a: round(a % 360, 1)
            cands = list(self.angulos)
            if self.libre:
                cands = sorted(set(cands) | set(self.F[idx].alin))
        res = [r for r in (self._evaluar(pl, idx, a) for a in cands) if r]
        if self.libre and res:
            res.sort(key=lambda r: r[0])
            probadas = set(cands)
            for r in res[:3]:                       # refinado de a 5° alrededor de los 3 mejores
                for d in (-10, -5, 5, 10):
                    a = red(r[1] + d)
                    if a not in probadas:
                        probadas.add(a)
                        x = self._evaluar(pl, idx, a)
                        if x:
                            res.append(x)
        return min(res, key=lambda r: r[0]) if res else None

    def _colocar(self, pl, idx):
        if idx in pl.fallidas:
            return False
        m = self._mejor_posicion(pl, idx)
        f = self.F[idx]
        if m is None and not pl.colocadas:
            # La máscara inflada puede exceder la grilla aunque el contorno quepa exactamente.
            angulos = sorted(set(self.angulos + f.alin)) if self.libre else self.angulos
            if self.libre:
                angulos = sorted(set(angulos).union(range(0, 360, 5)))
            for ang in angulos:
                x0, y0, x1, y1 = affinity.rotate(f.llena, ang, origin=(0, 0)).bounds
                if x1 - x0 <= self.W - 2 * self.borde + 1e-9 and y1 - y0 <= self.H - 2 * self.borde + 1e-9:
                    dx, dy = self.borde - x0, self.borde - y0
                    break
            else:
                return False
        elif m is None:
            pl.fallidas.add(idx)
            return False
        else:
            _, ang, ox, oy = m
            _, minx, miny = self._mascara(idx, ang)
            dx = self.gx0 + ox * self.res - minx
            dy = self.gy0 + oy * self.res - miny
        rot = affinity.rotate(f.geom, ang, origin=(0, 0))
        rot_col = rot if self.usar_agujeros else affinity.rotate(f.llena, ang, origin=(0, 0))
        dx, dy = self._compactar(pl, rot_col, dx, dy)
        g_col = affinity.translate(rot_col, dx, dy)
        self._marcar(pl, g_col)          # sin agujeros libres si la opción está desactivada
        pl.colocadas.append((idx, ang, dx, dy, affinity.translate(rot, dx, dy)))
        pl.colision.append(g_col)
        return True

    def _compactar(self, pl, rot, dx, dy):
        """Desliza la pieza hacia el extremo de empuje con geometría exacta, recuperando el margen
        extra que agrega la grilla (la separación final queda en el valor pedido)."""
        paso, alcance = 0.25, self.res * 3 + 1
        b = affinity.translate(rot, dx, dy).bounds
        zona = shapely.box(b[0] - alcance - self.sep, b[1] - alcance - self.sep,
                           b[2] + self.sep, b[3] + self.sep)
        vecinos = np.array([g for g in pl.colision if g.intersects(zona)], dtype=object)
        util = shapely.box(self.borde, self.borde, self.W - self.borde, self.H - self.borde)

        def ok(x, y):
            g = affinity.translate(rot, x, y)
            if not util.covers(g):
                return False
            if self.sep == 0:
                return not shapely.relate_pattern(g, vecinos, "T********").any()
            return vecinos.size == 0 or shapely.distance(g, vecinos).min() >= self.sep - 1e-6

        dirs = ((0, -1), (-1, 0)) if self.empuje == "abajo" else ((-1, 0), (0, -1))
        for _ in range(2):
            for vx, vy in dirs:
                t = 0.0
                while t + paso <= alcance and ok(dx + vx * (t + paso), dy + vy * (t + paso)):
                    t += paso
                dx, dy = dx + vx * t, dy + vy * t
        return dx, dy

    def _marcar(self, pl, g):
        """Marca en la grilla (de forma conservadora) la pieza colocada, inflada en sep/2."""
        gi = g.buffer(self.sep / 2 + self.res * 0.7072, quad_segs=8)
        minx, miny, maxx, maxy = gi.bounds
        i0 = max(0, int(math.floor((minx - self.gx0) / self.res)))
        j0 = max(0, int(math.floor((miny - self.gy0) / self.res)))
        i1 = min(self.nx, int(math.ceil((maxx - self.gx0) / self.res)))
        j1 = min(self.ny, int(math.ceil((maxy - self.gy0) / self.res)))
        if i1 <= i0 or j1 <= j0:
            return
        xs = self.gx0 + (np.arange(i0, i1) + 0.5) * self.res
        ys = self.gy0 + (np.arange(j0, j1) + 0.5) * self.res
        X, Y = np.meshgrid(xs, ys)
        shapely.prepare(gi)
        sub = shapely.contains_xy(gi, X, Y).astype(np.float32)
        pl.occ[j0:j1, i0:i1] = np.maximum(pl.occ[j0:j1, i0:i1], sub)
        pl.tope = max(pl.tope, j1 if self.empuje == "abajo" else i1)

    def ejecutar(self, secuencia):
        for idx in secuencia:
            if any(self._colocar(pl, idx) for pl in self.planchas):
                continue
            pl = Plancha(self.ny, self.nx)
            if self._colocar(pl, idx):
                self.planchas.append(pl)
            else:
                self.no_entran.append(idx)
        return self

    def _largo_usado(self, pl):
        k = 3 if self.empuje == "abajo" else 2
        return max(c[4].bounds[k] for c in pl.colocadas)

    def puntaje(self):
        """Menor es mejor: 1) piezas sin ubicar, 2) planchas, 3) más sobrante ÚTIL en total
        (retazos menores al mínimo cuentan como desperdicio), 4) menor largo total usado."""
        L = self.H if self.empuje == "abajo" else self.W
        largos = [self._largo_usado(pl) for pl in self.planchas]
        return _puntaje_planchas(len(self.no_entran), largos, L, self.sep, self.sob_min)


# ------------------------------------------------------------------ varias pasadas
def _pasada(args):
    formas, params, secuencia, etiqueta, compactar = args
    n = Nester(formas, **params).ejecutar(secuencia)
    F = {f.idx: f for f in formas}
    par = lambda i: isinstance(F[i], FormaPar)                # los pares se separan en sus dos piezas
    planchas = [[x for c in pl.colocadas for x in (F[c[0]].piezas(*c[1:4]) if par(c[0]) else [c[:4]])]
                for pl in n.planchas]
    no_entran = [x for i in n.no_entran for x in ([F[i].base] * 2 if par(i) else [i])]
    resultado = {"etiqueta": etiqueta, "puntaje": n.puntaje(), "no_entran": no_entran, "secuencia": secuencia,
                 "planchas": planchas, "empuje": n.empuje}
    if compactar and not n.usar_agujeros:
        largos = [n._largo_usado(pl) for pl in n.planchas]
        return _compactar_resultado(resultado, F, params, largos)
    return resultado


def generar_secuencias(formas, n_pasadas, semilla=1):
    inst = [f.idx for f in formas for _ in range(f.cantidad)]
    F = {f.idx: f for f in formas}
    criterios = [
        (idioma.trad("área"), lambda f: f.area),
        (idioma.trad("lado mayor"), lambda f: max(f.ancho, f.alto)),
        (idioma.trad("rectángulo envolvente"), lambda f: f.ancho * f.alto),
        (idioma.trad("ancho"), lambda f: f.ancho),
        (idioma.trad("alto"), lambda f: f.alto),
        (idioma.trad("perímetro"), lambda f: f.geom.length),
    ]
    out, vistas = [], set()

    def agregar(nombre, seq):
        t = tuple(seq)
        if t not in vistas:
            vistas.add(t)
            out.append((nombre, seq))

    for nom, k in criterios:
        agregar(nom, sorted(inst, key=lambda i: (k(F[i]), i), reverse=True))
    rnd = random.Random(semilla)
    intentos, j = 0, 1
    while len(out) < n_pasadas and intentos < n_pasadas * 20:
        intentos += 1
        base_k = criterios[rnd.randrange(3)][1]
        claves = [base_k(F[i]) * math.exp(rnd.gauss(0, 0.35)) for i in inst]
        seq = [i for _, i in sorted(zip(claves, inst), key=lambda t: -t[0])]
        before = len(out)
        agregar(idioma.trad("aleatoria {j}", j=j), seq)
        j += len(out) - before
    return out[:max(1, n_pasadas)]


def secuencias_pares(formas, params, n_pasadas, n_normales, t_max=10.0):
    """Pasadas extra con pares encastrados a 180° (FormaPar) de cada tipo con cantidad >= 2 y forma no
    convexa. Con piezas iguales todos los órdenes son el mismo: estas pasadas son las que prueban
    distribuciones distintas. Devuelve (formas + pares, [(nombre, secuencia)])."""
    t0, pares = time.time(), {}                       # idx de la pieza -> [FormaPar] (mejor primero)
    paso = int(params.get("rot_paso", 90))
    if paso <= 0 or 180 % paso:
        return formas, []
    n_var = min(45, max(6, n_pasadas // 2))           # más profundidad, más variantes de par
    for f in sorted(formas, key=lambda f: -f.area * f.cantidad):
        if f.cantidad < 2 or time.time() - t0 > t_max:
            continue
        sep = float(params["sep"])
        if f.llena.geom_type == "Polygon" and len(f.llena.exterior.coords) == 4:
            # Dos triángulos a 180° comparten un lado. Separar sus lados paralelos en mm.
            c = f.llena.centroid
            vertices = list(f.llena.exterior.coords)
            traslados = []
            for (x, y), (u, v) in zip(vertices, vertices[1:]):
                nx, ny = v - y, x - u
                longitud = math.hypot(nx, ny)
                if (x - c.x) * nx + (y - c.y) * ny < 0:
                    nx, ny = -nx, -ny
                traslados.append((x + u - 2*c.x + sep*nx/longitud, y + v - 2*c.y + sep*ny/longitud))
        elif f.llena.area / max(f.llena.convex_hull.area, 1e-9) > PAR_CONVEXIDAD:
            continue
        else:
            traslados = buscar_pares(f.llena, sep, n_var)
        pares[f.idx] = [FormaPar(PAR_IDX + 100 * len(pares) + k, f, t, f.cantidad // 2)
                        for k, t in enumerate(traslados)]
    if not pares:
        return formas, []
    variantes = max(len(v) for v in pares.values())
    n_par = min(max(n_pasadas - n_normales, n_pasadas // 4, variantes), variantes * 4)
    extra, por_variante = [], []
    for k in range(variantes):
        unidades = []
        for f in formas:
            v = pares.get(f.idx)
            if not v:
                unidades.append(f)
                continue
            fp = v[min(k, len(v) - 1)]
            unidades.append(fp)
            extra.append(fp)
            if f.cantidad % 2:                        # cantidad impar: la que sobra va suelta
                unidades.append(Forma(f.idx, f.geom, f.llena, 1))
        por_variante.append(generar_secuencias(unidades, n_par, semilla=k + 1))
    secs, vistas = [], set()
    for i in range(n_par * variantes):               # alterna variantes: primero el primer orden de cada una
        k, j = i % variantes, i // variantes
        if j < len(por_variante[k]):
            nombre, seq = por_variante[k][j]
            if tuple(seq) not in vistas:
                vistas.add(tuple(seq))
                secs.append((idioma.trad("pares 180° ({k}) · {nombre}", k=k + 1, nombre=nombre), seq))
        if len(secs) >= n_par:
            break
    unicas = {f.idx: f for f in extra}
    return list(formas) + list(unicas.values()), secs


def _empujes(params):
    empuje = params.get("empuje", "abajo")
    if empuje != "auto":
        return (empuje,)
    if float(params["alto"]) >= float(params["ancho"]):
        return "abajo", "izquierda"
    return "izquierda", "abajo"


def _clave_resultado(resultado, params):
    _, planchas, retazo, usado = resultado["puntaje"]
    if params.get("empuje") != "auto":
        return (len(resultado["no_entran"]), planchas, retazo, usado)
    empuje = resultado["empuje"]
    ancho_retazo = float(params["ancho"] if empuje == "abajo" else params["alto"])
    return (len(resultado["no_entran"]), planchas, retazo * ancho_retazo, usado * ancho_retazo,
            empuje != _empujes(params)[0])


def _candidato_valido(resultado, formas, params):
    originales = {f.idx: f for f in formas if not isinstance(f, FormaPar)}
    cuenta = Counter(resultado["no_entran"])
    borde, sep = params.get("borde", 10), params.get("sep", 3)
    paso = params.get("rot_paso", 90)
    util = shapely.box(borde-1e-8, borde-1e-8, params.get("ancho", 2000)-borde+1e-8,
                       params.get("alto", 1000)-borde+1e-8)
    rotadas = {}
    for pl in resultado["planchas"]:
        geoms = []
        for idx, ang, dx, dy in pl:
            if idx not in originales or not all(map(math.isfinite, (ang, dx, dy))):
                return False
            if paso != 5 and abs(math.remainder(ang, paso or 360)) > 1e-7:
                return False
            cuenta[idx] += 1
            if (idx, ang) not in rotadas:
                f = originales[idx]
                rotadas[idx, ang] = affinity.rotate(f.geom if params.get("usar_agujeros") else f.llena,
                                                    ang, origin=(0, 0))
            g = affinity.translate(rotadas[idx, ang], dx, dy)
            if not util.covers(g):
                return False
            geoms.append(g)
        arbol = STRtree(geoms)
        for i, g in enumerate(geoms):
            x, y, u, v = g.bounds
            for j in arbol.query(shapely.box(x-sep, y-sep, u+sep, v+sep)):
                if j <= i:
                    continue
                distancia = g.distance(geoms[j])
                if distancia < sep - 1e-6 or (distancia == 0 and g.intersection(geoms[j]).area > 1e-12):
                    return False
    return cuenta == Counter({i: f.cantidad for i, f in originales.items()})


def optimizar(formas, params, n_pasadas=32, t_max=60.0, procesos=None, progreso=None, cancelar=None,
              secuencias=None, todos=None, esperar_primero=True, compactar=False):
    """Corre varias pasadas en paralelo y devuelve (mejor_resultado, pasadas_completadas).
    cancelar: threading.Event opcional; al activarse corta las pasadas en curso y devuelve la mejor
    terminada hasta ese momento (None si no terminó ninguna).
    secuencias: [(nombre, orden)] o [(nombre, orden, empuje)] a usar en vez de generarlas.
    todos: lista donde se agrega cada
    resultado. esperar_primero=False: al vencer el tiempo corta aunque no haya terminado ninguna.
    compactar: cierra huecos de cada distribución antes de compararlas."""
    progreso = progreso or (lambda *a: None)
    cancelado = (lambda: cancelar.is_set()) if cancelar is not None else (lambda: False)
    secs = secuencias if secuencias is not None else generar_secuencias(formas, n_pasadas)
    opciones = {empuje: dict(params, empuje=empuje) for empuje in _empujes(params)}
    trabajos = [(formas, opciones[empuje], orden, nombre, compactar)
                for nombre, orden, *direccion in secs for empuje in (direccion or opciones)]
    procesos = procesos or max(1, (os.cpu_count() or 2) - 1)
    mejor, hechas, t0 = None, 0, time.time()

    def considerar(r):
        nonlocal mejor, hechas
        hechas += 1
        if not _candidato_valido(r, formas, params):
            return
        if todos is not None:
            todos.append(r)
        if mejor is None or _clave_resultado(r, params) < _clave_resultado(mejor, params):
            mejor = r
        progreso(hechas, len(trabajos), mejor)

    # sin cancelación, un solo proceso corre acá mismo; con cancelación va siempre a un proceso
    # aparte, para poder cortarlo al instante
    if cancelar is None and (procesos == 1 or len(trabajos) == 1):
        for t in trabajos:
            considerar(_pasada(t))
            if time.time() - t0 > t_max:
                break
        return mejor, hechas

    ex = ProcessPoolExecutor(max_workers=procesos, mp_context=mp.get_context("spawn"))
    pend = set()
    try:
        pend = {ex.submit(_pasada, t) for t in trabajos}
        while pend:
            if cancelado():
                break
            restante = t_max - (time.time() - t0)
            if restante <= 0 and (mejor is not None or not esperar_primero):
                break
            espera = max(restante, 0.5) if cancelar is None else 0.2     # con cancelación: revisa seguido
            hechos, pend = wait(pend, timeout=espera, return_when=FIRST_COMPLETED)
            for f in hechos:
                considerar(f.result())
    finally:
        if pend:
            # quedaron pasadas en curso: se cortan para que no sigan consumiendo CPU y memoria
            for p in list(getattr(ex, "_processes", {}).values()):
                try:
                    p.terminate()
                except Exception:
                    pass
        ex.shutdown(wait=False, cancel_futures=True)
    return mejor, hechas


@dataclass(frozen=True)
class _OrientacionBanda:
    angulo: int
    x0: float
    y0: float
    capacidad: int
    ancho: float
    largo: float

    def colocar(self, idx, lateral, avance, vertical):
        x, y = (lateral, avance) if vertical else (avance, lateral)
        return idx, self.angulo, x - self.x0, y - self.y0


def _orientaciones_banda(forma, angulos, vertical, ancho_util, largo_util, sep):
    opciones = []
    for angulo in angulos:
        x0, y0, x1, y1 = affinity.rotate(forma.geom, angulo, origin=(0, 0)).bounds
        ancho, largo = x1 - x0 + sep, y1 - y0 + sep
        if not vertical:
            ancho, largo = largo, ancho
        capacidad = math.floor((ancho_util + 1e-9) / ancho)
        if capacidad and largo <= largo_util + 1e-9:
            opciones.append(_OrientacionBanda(angulo, x0, y0, capacidad, ancho, largo))
    return opciones


def _bandas_varios_tipos(formas, orientaciones, ancho_util, largo_util):
    """Prueba distintas rotaciones por tipo y agrupa bandas completas en planchas."""
    criterios = (
        lambda o, n: (((n + o.capacidad - 1) // o.capacidad) * o.largo, o.largo / o.capacidad),
        lambda o, _: (o.largo / o.capacidad, o.largo),
        lambda o, _: (o.largo, o.ancho),
        lambda o, _: (o.ancho, o.largo),
    )
    probadas = set()
    for clave in criterios:
        tipos = [(f, min(opciones, key=lambda o: clave(o, f.cantidad)))
                 for f, opciones in zip(formas, orientaciones)]
        giros = tuple(o.angulo for _, o in tipos)
        if giros in probadas:
            continue
        probadas.add(giros)
        # Las bandas altas se abren primero. Las piezas más bajas pueden ocupar el ancho restante.
        tipos.sort(key=lambda t: (t[1].largo, t[1].ancho), reverse=True)
        min_ancho = min(o.ancho for _, o in tipos)
        bandas, anchos_libres = [], []
        for f, o in tipos:
            faltan = f.cantidad
            while faltan:
                i = bisect_left(anchos_libres, (o.ancho - 1e-9, -1))
                if i == len(anchos_libres):
                    libre, k = ancho_util, len(bandas)
                    bandas.append((o.largo, []))
                else:
                    libre, k = anchos_libres.pop(i)
                caben = math.floor((libre + 1e-9) / o.ancho)
                n = min(caben, faltan)
                bandas[k][1].append((f.idx, o, n))
                libre -= n * o.ancho
                if libre >= min_ancho - 1e-9:
                    insort(anchos_libres, (libre, k))
                faltan -= n

        # Las bandas salen ordenadas por largo decreciente. Elegir la plancha más llena
        # que aún admite la banda concentra el espacio libre en las últimas planchas.
        min_largo = bandas[-1][0]
        libres, planchas = [], []
        for largo, grupos in bandas:
            i = bisect_left(libres, (largo - 1e-9, -1))
            if i == len(libres):
                k, restante = len(planchas), largo_util
                planchas.append([])
            else:
                restante, k = libres.pop(i)
            planchas[k].append((largo, grupos))
            restante -= largo
            if restante >= min_largo - 1e-9:
                insort(libres, (restante, k))
        yield planchas


def _bandas_un_tipo(forma, orientaciones, largo_util):
    """Encuentra la combinación de bandas más corta que aloja todas las copias."""
    primera, ultima = orientaciones[0], orientaciones[-1]
    n = forma.cantidad
    limite = math.floor((largo_util + 1e-9) / primera.largo)
    def otras_filas(filas):
        return max(0, math.floor((largo_util - filas * primera.largo + 1e-9) / ultima.largo))

    # Llenar planchas completas y optimizar el largo de la última con las copias restantes.
    fijas = max(range(min(limite, (n + primera.capacidad - 1) // primera.capacidad) + 1),
                key=lambda filas: filas * primera.capacidad + otras_filas(filas) * ultima.capacidad)
    mezcla = (fijas, otras_filas(fijas))
    capacidad = fijas * primera.capacidad + mezcla[1] * ultima.capacidad
    completas = (n - 1) // capacidad
    n -= completas * capacidad
    tope = min((n + primera.capacidad - 1) // primera.capacidad, math.floor((largo_util + 1e-9) / primera.largo))
    menor = largo_util + 1e-9
    bandas = None
    for filas in range(tope, -1, -1):
        faltan = max(0, n - filas * primera.capacidad)
        otras = (faltan + ultima.capacidad - 1) // ultima.capacidad
        ocupado = filas * primera.largo + otras * ultima.largo
        if ocupado <= largo_util + 1e-9 and (bandas is None or ocupado < menor - 1e-9):
            menor, bandas = ocupado, (filas, otras)
        if len(orientaciones) == 1:
            break
    if bandas is not None:
        filas = []
        for o, cantidad in zip((primera, ultima), bandas):
            for _ in range(cantidad):
                copias = min(o.capacidad, n)
                filas.append((o.largo, [(forma.idx, o, copias)]))
                n -= copias
        llena = [(o.largo, [(forma.idx, o, o.capacidad)]) for o, cantidad in zip((primera, ultima), mezcla)
                 for _ in range(cantidad)] if completas else []
        yield [llena] * completas + [filas]


def _filas_y_columnas(formas, params, cancelar=None):
    """Combina bandas de copias a 0° y 90° (si está permitido) en una plancha.

    Cada copia ocupa su caja envolvente. Separar las cajas en mm garantiza el borde y la
    separación entre contornos, incluso si son curvos. El nesting general también compite,
    para aprovechar entrantes cuando las piezas pueden quedar más juntas que sus cajas.
    """
    if not formas:
        return None
    vertical = params.get("empuje", "abajo") == "abajo"
    transversal, longitudinal = float(params.get("ancho", 2000)), float(params.get("alto", 1000))
    if not vertical:
        transversal, longitudinal = longitudinal, transversal
    borde, sep = float(params.get("borde", 10)), float(params.get("sep", 3))
    ancho_util = transversal - 2 * borde + sep
    largo_util = longitudinal - 2 * borde + sep
    paso = int(params.get("rot_paso", 90))
    angulos = (0, 90) if paso > 0 and 90 % paso == 0 else (0,)
    orientaciones = [_orientaciones_banda(f, angulos, vertical, ancho_util, largo_util, sep) for f in formas]
    if not all(orientaciones):
        return None

    candidatos = (_bandas_un_tipo(formas[0], orientaciones[0], largo_util) if len(formas) == 1
                  else _bandas_varios_tipos(formas, orientaciones, ancho_util, largo_util))
    sob_min = float(params.get("sob_min", 100))
    mejor, puntaje = None, None
    for planchas in candidatos:
        largos = [borde + sum(largo for largo, _ in pl) - sep for pl in planchas]
        puntos = _puntaje_planchas(0, largos, longitudinal, sep, sob_min)
        if puntaje is None or puntos < puntaje:
            mejor, puntaje = planchas, puntos
        if cancelar is not None and cancelar.is_set():
            break
    if mejor is None:
        return None

    planchas = []
    for bandas in mejor:
        colocadas = []
        avance = borde
        for largo, grupos in bandas:
            lateral = borde
            for idx, o, cantidad in grupos:
                colocadas.extend(o.colocar(idx, lateral + i * o.ancho, avance, vertical) for i in range(cantidad))
                lateral += cantidad * o.ancho
            avance += largo
        planchas.append(colocadas)
    etiqueta = "filas compactas" if idioma.actual() == "es" else idioma.trad("rectángulo envolvente")
    return dict(etiqueta=etiqueta, puntaje=puntaje, no_entran=[],
                secuencia=[c[0] for pl in planchas for c in pl],
                planchas=planchas, empuje="abajo" if vertical else "izquierda")


def _filas_alternadas(formas, params):
    if len(formas) != 1 or formas[0].cantidad < 3:
        return None
    f = formas[0]
    if f.llena.geom_type != "Polygon" or len(f.llena.exterior.coords) < 13:
        return None
    cx, cy = f.llena.centroid.coords[0]
    radios = [math.hypot(x-cx, y-cy) for x, y in f.llena.exterior.coords]
    radio = max(radios)
    if radio - min(radios) > TOL_CURVA:
        return None
    vertical = params["empuje"] == "abajo"
    ancho, largo = params["ancho"], params["alto"]
    if not vertical:
        ancho, largo = largo, ancho
    borde, sep = params.get("borde", 10), params.get("sep", 3)
    paso = 2 * radio + sep
    alto_fila = math.sqrt(3) * paso / 2
    ancho_libre = ancho - 2 * (borde + radio)
    filas = 1 + math.floor((largo - 2 * (borde + radio) + 1e-9) / alto_fila)
    planchas, largos, faltan = [], [], f.cantidad
    while faltan:
        pl = []
        for fila in range(filas):
            inicio = (fila % 2) * paso / 2
            caben = 1 + math.floor((ancho_libre - inicio + 1e-9) / paso)
            if caben <= 0:
                break
            avance = borde + radio + fila * alto_fila
            for i in range(min(caben, faltan)):
                lateral = borde + radio + inicio + i * paso
                x, y = (lateral, avance) if vertical else (avance, lateral)
                pl.append((f.idx, 0, x - cx, y - cy))
                faltan -= 1
            if not faltan:
                break
        if not pl:
            return None
        planchas.append(pl)
        largos.append(avance + radio)
    return dict(etiqueta=idioma.trad("filas alternadas"), planchas=planchas, empuje=params["empuje"],
                no_entran=[], secuencia=[f.idx] * f.cantidad,
                puntaje=_puntaje_planchas(0, largos, largo, sep, params.get("sob_min", 100)))


def _compactar_plancha(colocadas, F, params, eje):
    """Cierra huecos en el eje de empuje cuando los rectángulos envolventes garantizan la separación."""
    if not colocadas or len(colocadas) > 150 or any(ang % 90 for _, ang, _, _ in colocadas):
        return colocadas, None
    limites = {}
    per = 1 - eje
    sep, borde = float(params.get("sep", 3)), float(params.get("borde", 10))
    cajas = []
    for idx, ang, dx, dy in colocadas:
        if (idx, ang) not in limites:
            caja = shapely.box(*F[idx].geom.bounds)
            limites[idx, ang] = affinity.rotate(caja, ang, origin=(0, 0)).bounds
        b = limites[idx, ang]
        trasl = (dx, dy)
        cajas.append((b[eje] + trasl[eje], b[eje + 2] + trasl[eje],
                      b[per] + trasl[per], b[per + 2] + trasl[per]))

    salida = list(colocadas)
    fijas = []
    for i in sorted(range(len(cajas)), key=lambda i: cajas[i][0]):
        inicio, fin, p0, p1 = cajas[i]
        nuevo = borde
        for fin_anterior, a0, a1 in fijas:
            libre = max(p0 - a1, a0 - p1)
            if libre < sep:
                distancia = math.sqrt(max(0.0, sep**2 - max(0.0, libre)**2))
                nuevo = max(nuevo, fin_anterior + distancia)
        if nuevo > inicio + 1e-6:
            # El acomodo original puede aprovechar entrantes que la caja no representa.
            return colocadas, None
        cambio = min(0.0, nuevo - inicio)
        idx, ang, dx, dy = colocadas[i]
        salida[i] = (idx, ang, dx, dy + cambio) if eje else (idx, ang, dx + cambio, dy)
        fijas.append((fin + cambio, p0, p1))
    return salida, max(c[0] for c in fijas)


def _compactar_resultado(resultado, F, params, largos_originales):
    eje = int(params.get("empuje", "abajo") == "abajo")
    planchas, largos = [], []
    for pl, largo_original in zip(resultado["planchas"], largos_originales):
        nueva, largo = _compactar_plancha(pl, F, params, eje)
        planchas.append(nueva)
        largos.append(largo_original if largo is None else largo)
    longitud = float(params.get("alto", 1000) if eje else params.get("ancho", 2000))
    puntaje = _puntaje_planchas(resultado["puntaje"][0], largos, longitud,
                                float(params.get("sep", 3)), float(params.get("sob_min", 100)))
    if puntaje > resultado["puntaje"]:
        return resultado
    return dict(resultado, planchas=planchas, puntaje=puntaje)


def optimizar_niveles(formas, params, n_pasadas, t_max, refinar=0, res_fina=None, procesos=None,
                      progreso=None, cancelar=None):
    """Profundidad de cálculo en dos etapas.
    1) n_pasadas órdenes distintos por dirección de empuje con la resolución de params (rápida).
       También compara filas o columnas de uno o varios tipos calculadas sin grilla.
    2) Si refinar > 0: repite los 'refinar' mejores órdenes con res_fina en el tiempo que queda.
    Se queda con el mejor resultado de todo. progreso(hechas, total, mejor_global, etapa).
    Devuelve (mejor, pasadas_completadas, info) con info = {total, hechas, refinar, refinadas}."""
    progreso = progreso or (lambda *a: None)
    t0 = time.time()
    afina = refinar > 0 and res_fina and res_fina < params["res"]
    secs = generar_secuencias(formas, n_pasadas)
    formas_con_pares, secs_par = secuencias_pares(formas, params, n_pasadas, len(secs), min(10.0, t_max * 0.15))
    secs += secs_par
    todos = []
    tiempo_inicial = t_max * FRACCION_PASADAS_INICIALES if afina else t_max
    mejor, hechas = optimizar(formas_con_pares, params, len(secs), tiempo_inicial, procesos,
                              lambda h, tot, m: progreso(h, tot, m, 1), cancelar, secuencias=secs, todos=todos,
                              compactar=True)
    empujes = _empujes(params)
    for empuje in empujes:
        if cancelar is not None and cancelar.is_set():
            break
        direccion = dict(params, empuje=empuje)
        for candidato in (_filas_y_columnas(formas, direccion, cancelar), _filas_alternadas(formas, direccion)):
            if candidato and (mejor is None or _clave_resultado(candidato, params) < _clave_resultado(mejor, params)):
                if _candidato_valido(candidato, formas, params):
                    mejor = candidato
    info = {"total": len(secs) * len(empujes), "hechas": hechas, "refinar": 0, "refinadas": 0,
            "empuje_auto": len(empujes) > 1}
    restante = t_max - (time.time() - t0)
    if mejor is None or not todos or not afina or restante < 1 or (cancelar is not None and cancelar.is_set()):
        return mejor, hechas, info
    top, vistos = [], set()
    for r in sorted(todos, key=lambda r: _clave_resultado(r, params)):
        k = (r["empuje"], tuple(r["secuencia"]))
        if k not in vistos:
            vistos.add(k)
            top.append((idioma.trad("fino · {etiqueta}", etiqueta=r["etiqueta"]), r["secuencia"], r["empuje"]))
        if len(top) >= refinar:
            break
    info["refinar"] = len(top)
    base = mejor

    def prog2(h, tot, m):
        progreso(h, tot, m if _clave_resultado(m, params) < _clave_resultado(base, params) else base, 2)
    m2, h2 = optimizar(formas_con_pares, dict(params, res=res_fina), len(top), restante, procesos, prog2, cancelar,
                       secuencias=top, esperar_primero=False, compactar=True)
    info["refinadas"] = h2
    if m2 is not None and _clave_resultado(m2, params) < _clave_resultado(mejor, params):
        mejor = m2
    return mejor, hechas, info


# ------------------------------------------------------------------ resultado
def nombres_planchas(base, n):
    """Nombres de archivo: 'base.dxf' si hay una plancha; 'base1.dxf', 'base2.dxf'… si hay varias."""
    return [f"{base}.dxf"] if n == 1 else [f"{base}{k + 1}.dxf" for k in range(n)]


def _geometria_corte(ents):
    """Reconstruye las piezas (con agujeros) desde las entidades de corte de una plancha entera.
    Mismo criterio que Pieza (contornos cerrados, par/impar), pero rápido para muchas piezas."""
    celdas, lineas = {}, []

    def snap(p):
        cx, cy = int(math.floor(p[0] / TOL_UNION)), int(math.floor(p[1] / TOL_UNION))
        for i in (cx - 1, cx, cx + 1):
            for j in (cy - 1, cy, cy + 1):
                for r in celdas.get((i, j), ()):
                    if abs(r[0] - p[0]) <= TOL_UNION and abs(r[1] - p[1]) <= TOL_UNION:
                        return r
        celdas.setdefault((cx, cy), []).append(p)
        return p

    for e in ents:
        try:
            pts = [(v.x, v.y) for v in ezpath.make_path(e).flattening(TOL_CURVA)]
        except Exception:
            continue
        if len(pts) < 2:
            continue
        pts[0], pts[-1] = snap(pts[0]), snap(pts[-1])
        ls = LineString(pts)
        if ls.length > 0:
            lineas.append(ls)
    if not lineas:
        return []
    anillos = {}
    for c in polygonize(unary_union(lineas)):
        ext = Polygon(c.exterior)
        anillos[(round(ext.area, 2), round(ext.centroid.x, 2), round(ext.centroid.y, 2))] = ext
    ext = list(anillos.values())
    arbol = STRtree(ext)
    prof = [len(arbol.query(r, predicate="within")) - 1 for r in ext]   # anillos que lo contienen
    partes = []
    for i, r in enumerate(ext):
        if prof[i] % 2:                                    # profundidad impar = agujero
            continue
        hijos = [ext[j] for j in arbol.query(r, predicate="contains") if prof[j] == prof[i] + 1]
        partes.append(r.difference(unary_union(hijos)) if hijos else r)
    return [p for g in partes for p in _poligonos(g.buffer(0))]


@dataclass(frozen=True)
class AvisoCorte:
    tipo: str
    detalle: str
    piezas: tuple = ()         # índices de colocación en la plancha
    tramo: tuple = ()          # dos puntos en mm, cuando el aviso tiene una medida localizable
    medida: str = ""


def _trazos_corte(entidades):
    """Trayectorias completas, incluso las que no forman un polígono."""
    trazos = []
    for entidad in entidades:
        puntos = [(v.x, v.y) for v in ezpath.make_path(entidad).flattening(TOL_VERIF / 8)]
        if len(puntos) < 2:
            raise ValueError(entidad.dxftype())
        trazos.append(LineString(puntos))
    return trazos


def _coinciden_trazos(esperados, leidos, tolerancia=TOL_VERIF):
    if len(esperados) != len(leidos):
        return False
    arbol = STRtree(leidos)
    usados = set()
    for trazo in esperados:
        x0, y0, x1, y1 = trazo.bounds
        zona = shapely.box(x0 - tolerancia, y0 - tolerancia, x1 + tolerancia, y1 + tolerancia)
        candidatos = [(trazo.hausdorff_distance(leidos[i]), i) for i in arbol.query(zona) if i not in usados]
        distancia, indice = min(candidatos, default=(math.inf, None))
        if distancia > tolerancia:
            return False
        usados.add(indice)
    return True


def _clave_ruta(ruta):
    return os.path.normcase(os.path.abspath(ruta))


def _firma_pedido(piezas):
    return tuple((id(p), p.cantidad) for p in piezas)


_CAMPOS_DISTRIBUCION = ("W", "H", "borde", "sep", "sob_min", *CAMPOS_NIVEL)


def _firma_ajustes(opciones):
    campos = opciones.get("campos") or {}
    valores = {k: idioma.leer_num(campos[k]) for k in _CAMPOS_DISTRIBUCION if k in campos}
    valores.update({k: opciones[k] for k in ("rot", "emp", "aguj") if k in opciones})
    return valores


def _ajustes_compatibles(actuales, guardados, datos_plancha):
    if guardados is not None:
        return actuales == guardados
    # Los proyectos anteriores solo conservan los parámetros físicos de la plancha.
    return all(actuales[campo] == datos_plancha[clave]
               for campo, clave in (("W", "ancho"), ("H", "alto"), ("borde", "borde"),
                                    ("sep", "sep"), ("sob_min", "sob_min"))
               if campo in actuales and clave in datos_plancha)


class ExportacionInvalida(ValueError):
    def __init__(self, problemas, avisos):
        super().__init__("\n".join(problemas))
        self.problemas, self.avisos = problemas, avisos


class Solucion:
    def __init__(self, piezas, params, resultado, pasadas):
        self.piezas = list(piezas)
        self.pedido = _firma_pedido(piezas)
        self.ajustes = None
        self.W, self.H = float(params["ancho"]), float(params["alto"])
        self.borde, self.sep = float(params["borde"]), float(params["sep"])
        self.empuje = resultado.get("empuje", _empujes(params)[0])
        self.sob_min = float(params.get("sob_min", 100))
        self.etiqueta, self.pasadas = resultado["etiqueta"], pasadas
        self.no_entran = [piezas[i].nombre for i in resultado["no_entran"]]
        self.no_entran_idx = list(resultado["no_entran"])
        self._conteos = {}      # entidades por pieza de cada DXF exportado (para verificarlo)
        self._avisos_corte = {}
        self.planchas = []
        for pl in resultado["planchas"]:
            lst = []
            for idx, ang, dx, dy in pl:
                g = affinity.translate(affinity.rotate(piezas[idx].geom, ang, origin=(0, 0)), dx, dy)
                lst.append((idx, ang, dx, dy, g))
            self.planchas.append(lst)

    def aprovechamiento(self, k):
        return sum(c[4].area for c in self.planchas[k]) / (self.W * self.H)

    def aprovechamiento_total(self):
        if not self.planchas:
            return 0.0
        return sum(c[4].area for pl in self.planchas for c in pl) / (self.W * self.H * len(self.planchas))

    def material(self, kg_m2):
        """kg de chapa, de piezas cortadas y de sobrante aprovechable (todas las planchas)."""
        f = kg_m2 * 1e-6                        # mm² -> kg
        chapa = self.W * self.H * f * len(self.planchas)
        piezas = sum(c[4].area for pl in self.planchas for c in pl) * f
        sob = sum((s[2] * s[3]) for k in range(len(self.planchas)) if (s := self.sobrante(k))) * f
        return chapa, piezas, sob

    def detalle(self, kg_m2):
        """Por tipo de pieza ubicada: [(nombre, cantidad, kg_unitario)]."""
        cuenta = {}
        for pl in self.planchas:
            for c in pl:
                cuenta[c[0]] = cuenta.get(c[0], 0) + 1
        return [(self.piezas[i].nombre, n, self.piezas[i].area * kg_m2 * 1e-6)
                for i, n in sorted(cuenta.items())]

    def costeo(self, mat, maq):
        """Corte por plasma. mat: vel_corte (mm/min, 0 = sin dato) y perforacion_s; maq: vel_vacio (mm/min).
        Por pieza: metros de corte (exterior + agujeros), perforaciones (1 por contorno cerrado) y minutos =
        corte + perforaciones + su parte del recorrido en vacío de la plancha (repartido por perforación,
        con el orden de corte optimizado). Minutos = None si falta la velocidad de corte.
        Devuelve {"piezas": [(idx, n, mm_u, perf_u, min_u)], "planchas": [(mm, perf, vacio_mm, min)]}."""
        v, ps = float(mat.get("vel_corte") or 0), float(mat.get("perforacion_s", PERFORACION_S) or 0)
        vv = float(maq.get("vel_vacio") or MAQUINA_DEF["vel_vacio"])
        med = {idx: self.medidas_corte(idx) for idx in {c[0] for pl in self.planchas for c in pl}}
        planchas, vac_u, cuenta = [], {}, {}
        for k, pl in enumerate(self.planchas):
            planchas.append(self.corte_plancha(k, mat, maq))
            mm, perf, vac, _ = planchas[-1]
            for c in pl:                                  # parte del vacío de esta plancha que le toca
                vac_u[c[0]] = vac_u.get(c[0], 0.0) + (vac * med[c[0]][1] / perf if perf else 0.0)
                cuenta[c[0]] = cuenta.get(c[0], 0) + 1
        piezas = []
        for idx in sorted(cuenta):
            mm, perf = med[idx]
            n = cuenta[idx]
            t = (mm / v + perf * ps / 60 + vac_u[idx] / n / vv) if v > 0 else None
            piezas.append((idx, n, mm, perf, t))
        return {"piezas": piezas, "planchas": planchas}

    def presupuesto(self, mat, maq):
        """Presupuesto del trabajo (todas las planchas). Por pieza: chapa con desperdicio (la chapa usada
        menos el sobrante reutilizable, repartida por peso) + corte = costo; precio = costo × margen.
        Corte y minutos = None si el material no tiene velocidad de corte.
        Devuelve {"filas": [dict por tipo de pieza], "tot": dict de totales}."""
        kg_m2 = mat["kg_m2"]
        p = mat["precio_m2"] / kg_m2 if kg_m2 > 0 else 0.0          # precio por kg
        ch, mg = float(maq.get("costo_hora", 0) or 0), float(maq.get("margen", 1) or 1)
        chapa, piezas, sob = self.material(kg_m2)
        factor = (chapa - sob) / piezas if piezas > 0 else 1.0
        cos = self.costeo(mat, maq)
        filas = []
        for (nombre, n, kgu), (_, _, mm, perf, t) in zip(self.detalle(kg_m2), cos["piezas"]):
            chapa_u = kgu * p * factor
            corte_u = t / 60 * ch if t is not None else None
            total_u = chapa_u + (corte_u or 0.0)
            filas.append({"nombre": nombre, "n": n, "kg_u": kgu, "mm_u": mm, "perf_u": perf, "min_u": t,
                          "chapa_u": chapa_u, "corte_u": corte_u, "total_u": total_u,
                          "precio_u": total_u * mg, "precio": total_u * mg * n})
        pls = cos["planchas"]
        minutos = None if any(x[3] is None for x in pls) else sum(x[3] for x in pls)
        costo_chapa = (chapa - sob) * p
        costo_corte = minutos / 60 * ch if minutos is not None else None
        costo = costo_chapa + (costo_corte or 0.0)
        tot = {"piezas": sum(f["n"] for f in filas), "tipos": len(filas), "planchas": len(self.planchas),
               "W": self.W, "H": self.H, "aprovechamiento": self.aprovechamiento_total(),
               "kg_piezas": piezas, "kg_chapa": chapa, "kg_sobrante": sob, "kg_desperdicio": chapa - sob - piezas,
               "mm": sum(x[0] for x in pls), "perf": sum(x[1] for x in pls), "vacio": sum(x[2] for x in pls),
               "minutos": minutos, "costo_chapa": costo_chapa, "costo_chapa_bruto": chapa * p,
               "costo_corte": costo_corte, "costo": costo, "margen": mg, "costo_hora": ch, "precio": costo * mg}
        return {"filas": filas, "tot": tot}

    def medidas_corte(self, idx):
        """(mm de corte, perforaciones) de una pieza: exterior + agujeros; 1 perforación por contorno."""
        g = self.piezas[idx].geom
        return g.length, sum(1 + len(p.interiors) for p in _poligonos(g))

    def corte_plancha(self, k, mat, maq):
        """(mm de corte, perforaciones, mm en vacío, minutos | None) de la plancha k."""
        v, ps = float(mat.get("vel_corte") or 0), float(mat.get("perforacion_s", PERFORACION_S) or 0)
        vv = float(maq.get("vel_vacio") or MAQUINA_DEF["vel_vacio"])
        med = [self.medidas_corte(c[0]) for c in self.planchas[k]]
        mm, perf = sum(m[0] for m in med), sum(m[1] for m in med)
        vac = self.orden_corte(k).vacio
        return mm, perf, vac, (mm / v + perf * ps / 60 + vac / vv) if v > 0 else None

    def verificar(self, k):
        geoms = [c[4] for c in self.planchas[k]]
        sep_min = math.inf
        if len(geoms) > 1:
            arbol = STRtree(geoms)
            for i, g in enumerate(geoms):
                for j in arbol.query(g.buffer(self.sep * 2 + 1)):
                    if j > i:
                        sep_min = min(sep_min, g.distance(geoms[j]))
        dentro = not any(a.tipo == "borde" for a in self.avisos_corte(k))
        return sep_min, dentro

    def avisos_corte(self, k):
        """Problemas de la distribución, con la ubicación del tramo que los origina."""
        if k not in self._avisos_corte:
            geometrias = [c[4] for c in self.planchas[k]]
            avisos = list(self._avisos_ubicacion(k, geometrias, 1e-6))
            ya_fuera = {a.piezas[0] for a in avisos if a.tipo == "borde"}
            for j, colocacion in enumerate(self.planchas[k]):
                if j not in ya_fuera:
                    try:
                        trazos = _trazos_corte(self._copias_corte(*colocacion[:4]))
                    except Exception:
                        trazos = None
                    avisos.extend(self._avisos_trazos(j, trazos, 1e-6))
            self._avisos_corte[k] = tuple(avisos)
        return self._avisos_corte[k]

    def _avisos_trazos(self, pieza, trazos, tolerancia):
        if trazos is None:
            yield AvisoCorte("dxf", idioma.trad("Hay un trazo de corte que no se puede verificar."), (pieza,))
            return
        util = shapely.box(self.borde, self.borde, self.W - self.borde, self.H - self.borde)
        util = util.buffer(tolerancia, join_style="mitre")
        for trazo in trazos:
            if not util.covers(trazo):
                fuera = trazo.difference(util)
                punto = fuera.representative_point()
                borde = nearest_points(util, punto)[0]
                yield AvisoCorte("borde", idioma.trad("Hay un trazo de corte fuera del borde de seguridad."),
                                 (pieza,), ((punto.x, punto.y), (borde.x, borde.y)))
                return

    def _avisos_ubicacion(self, k, geometrias, tolerancia):
        pl = self.planchas[k]
        ubicadas = [(i, g) for i, g in enumerate(geometrias) if not g.is_empty]
        arbol = STRtree([g for _, g in ubicadas])
        alcance = self.sep

        for j, (i, g) in enumerate(ubicadas):
            nombre = self.piezas[pl[i][0]].nombre
            x0, y0, x1, y1 = g.bounds
            margen, lado_idx = min((x0, 0), (y0, 1), (self.W - x1, 2), (self.H - y1, 3))
            if margen < self.borde - tolerancia:
                extremo = (x0, y0, x1, y1)[lado_idx]
                eje = lado_idx % 2
                lado = LineString([(extremo, y0), (extremo, y1)] if eje == 0 else [(x0, extremo), (x1, extremo)])
                p, _ = nearest_points(g, lado)
                limite = self.borde if lado_idx < 2 else (self.W, self.H)[eje] - self.borde
                q = (limite, p.y) if eje == 0 else (p.x, limite)
                yield AvisoCorte("borde", idioma.trad("{pieza}: {real} mm al borde · mínimo {minimo} mm",
                                 pieza=nombre, real=idioma.corto(margen), minimo=idioma.corto(self.borde)),
                                 (i,), ((p.x, p.y), q), f"{idioma.corto(margen)} / {idioma.corto(self.borde)} mm")

            zona = shapely.box(x0 - alcance, y0 - alcance, x1 + alcance, y1 + alcance)
            for indice in sorted(int(m) for m in arbol.query(zona) if m > j):
                otro, h = ubicadas[indice]
                distancia = g.distance(h)
                area_comun = g.intersection(h).area if distancia == 0 else 0
                superpuestas = area_comun > 1e-12
                if not superpuestas and distancia >= self.sep - tolerancia:
                    continue
                nombre_h = self.piezas[pl[otro][0]].nombre
                p, q = nearest_points(g, h)
                if superpuestas:
                    detalle = idioma.trad("{pieza} y {otra}: las piezas se superponen.", pieza=nombre, otra=nombre_h)
                    medida = f"{idioma.corto(area_comun)} mm²"
                else:
                    detalle = idioma.trad("{pieza} y {otra}: {real} mm de separación · mínimo {minimo} mm",
                                          pieza=nombre, otra=nombre_h, real=idioma.corto(distancia),
                                          minimo=idioma.corto(self.sep))
                    medida = f"{idioma.corto(distancia)} / {idioma.corto(self.sep)} mm"
                yield AvisoCorte("cruce" if superpuestas else "separacion", detalle, (i, otro), ((p.x, p.y), (q.x, q.y)), medida)

    def sobrante(self, k):
        """Retazo continuo libre al final de la plancha: (eje, coord_corte, ancho, largo) o None.
        Un retazo más angosto que el sobrante mínimo útil se considera desperdicio (None)."""
        geoms = [c[4] for c in self.planchas[k]]
        if self.empuje == "abajo":
            corte = max(g.bounds[3] for g in geoms) + self.sep
            largo = self.H - corte
            return ("y", corte, self.W, largo) if largo >= max(self.sob_min, 1.0) else None
        corte = max(g.bounds[2] for g in geoms) + self.sep
        largo = self.W - corte
        return ("x", corte, largo, self.H) if largo >= max(self.sob_min, 1.0) else None

    def _copias_corte(self, idx, ang, dx, dy):
        """Copias de las entidades de corte de una pieza, llevadas a su lugar en la plancha (mm).
        Las de MARCAS y PLEGADO no van: la mesa las cortaría (están en el plano PDF)."""
        pz = self.piezas[idx]
        pasos = [Matrix44.translate(pz.base[0], pz.base[1], 0),
                 Matrix44.z_rotate(math.radians(ang)),
                 Matrix44.translate(dx, dy, 0)]
        esc = getattr(pz, "escala", 1.0)
        if esc != 1.0:                                  # DXF en otra unidad: primero a mm
            pasos.insert(0, Matrix44.scale(esc, esc, esc))
        m = Matrix44.chain(*pasos)
        out = []
        for e in pz.ents:
            if e.dxf.layer.upper() in CAPAS_AUX:
                continue
            try:
                ne = e.copy()
                ne.transform(m)
                ne.dxf.layer = "CORTE"
                ne.dxf.color = 256
                out.append(ne)
            except Exception:                           # tipo que no se copia/transforma: como polilínea
                p = ezpath.make_path(e).transform(m)
                out.extend(ezpath.to_lwpolylines([p], distance=0.02, dxfattribs={"layer": "CORTE"}))
        return out

    def orden_corte(self, k):
        """Orden de corte optimizado de la plancha k (corte.ordenar_plancha), calculado una vez."""
        if not hasattr(self, "_ordenes"):
            self._ordenes = {}
        if k not in self._ordenes:
            import corte
            pl = self.planchas[k]
            self._ordenes[k] = corte.ordenar_plancha([self._copias_corte(*c[:4]) for c in pl], [c[4] for c in pl])
        return self._ordenes[k]

    def exportar(self, carpeta, prefijo="plancha", nombres=None, contorno=True, sobrante=True, solo=None,
                 ordenar=True, adicionales=None):
        """Publica el lote solo después de verificar los DXF y generar los adjuntos elegidos."""
        if self.pedido != _firma_pedido(self.piezas):
            raise ValueError(idioma.trad("El pedido cambió. Volvé a calcular antes de exportar."))
        solo = None if solo is None else sorted(set(solo))
        conteos = {}
        with dxf_salida.lote(carpeta) as (temporal, archivos):
            rutas = self._escribir_dxf(temporal, prefijo, nombres, contorno, sobrante, solo, ordenar, conteos)
            avisos = {}
            try:
                problemas = self.verificar_exportacion(rutas, indices=solo, avisos=avisos, conteos=conteos)
            except Exception as e:
                detalle = idioma.trad("No se pudo completar la verificación: {e}", e=e)
                raise ExportacionInvalida([detalle], {None: [AvisoCorte("dxf", detalle)]}) from e
            if problemas:
                raise ExportacionInvalida(problemas, avisos)
            archivos.extend(rutas)
            if adicionales is not None:
                archivos.extend(adicionales(temporal))
        definitivas = [os.path.join(carpeta, os.path.basename(ruta)) for ruta in rutas]
        for temporal, definitiva in zip(rutas, definitivas):
            self._conteos[_clave_ruta(definitiva)] = conteos[_clave_ruta(temporal)]
        return definitivas

    def _escribir_dxf(self, carpeta, prefijo, nombres, contorno, sobrante, solo, ordenar, conteos):
        """Un DXF por plancha. nombres: lista de nombres de archivo (si no, prefijo_01.dxf…).
        contorno / sobrante: incluir el marco de la plancha y la línea de corte del retazo.
        solo: índices de las planchas a exportar (None = todas).
        ordenar: orden de corte optimizado (FastCAM corta en el orden del archivo); si no, el de colocación.
        La línea del sobrante va al final: se corta después de las piezas.
        Se guarda en DXF R12 y las curvas de muchos tramos salen como arcos (dxf_salida)."""
        rutas = []
        for k, pl in enumerate(self.planchas):
            if solo is not None and k not in solo:
                continue
            doc = ezdxf.new("R2000", setup=False)
            doc.units = 4  # mm
            doc.layers.add("CORTE", color=7)
            doc.layers.add("PLANCHA", color=8)
            doc.layers.add("SOBRANTE", color=3)
            msp = doc.modelspace()
            if contorno:
                msp.add_lwpolyline([(0, 0), (self.W, 0), (self.W, self.H), (0, self.H)],
                                   close=True, dxfattribs={"layer": "PLANCHA"})
            if ordenar:
                secuencia = self.orden_corte(k).secuencia
            else:
                secuencia = [(j, self._copias_corte(*c[:4])) for j, c in enumerate(pl)]
            n_ini, bloques = len(msp), []
            for j, ents in secuencia:
                antes_pz = len(msp)
                for ne in ents:
                    ne = dxf_salida.simplificar(ne)        # curvas de muchos tramos -> arcos (una entidad)
                    antes = len(msp)
                    try:
                        msp.add_foreign_entity(ne, copy=True)
                    except Exception:
                        pass
                    if len(msp) == antes:                  # no se pudo copiar: como polilínea
                        ezpath.render_lwpolylines(msp, [ezpath.make_path(ne)], distance=0.02,
                                                  dxfattribs={"layer": "CORTE"})
                bloques.append((j, len(msp) - antes_pz))
            s = self.sobrante(k) if sobrante else None
            if s:
                p1, p2 = ((0, s[1]), (self.W, s[1])) if s[0] == "y" else ((s[1], 0), (s[1], self.H))
                msp.add_line(p1, p2, dxfattribs={"layer": "SOBRANTE"})
            nombre = nombres[k] if nombres else f"{prefijo}_{k + 1:02d}.dxf"
            if nombre != os.path.basename(nombre) or nombre in ("", ".", ".."):
                raise ValueError(idioma.trad("El nombre del DXF debe ser un nombre de archivo."))
            ruta = os.path.join(carpeta, nombre)
            dxf_salida.guardar(doc, ruta)                   # R12: lo abren AutoCAD 2004, FastNest y FastCAM
            rutas.append(ruta)
            conteos[_clave_ruta(ruta)] = (n_ini, bloques, 1 if s else 0)
        return rutas

    def plano(self, ruta, indices=None, material=None, pie=""):
        """Plano PDF de las piezas con marcas o pliegues de las planchas indicadas (None = todas).
        Devuelve la cantidad de páginas (0 = ninguna pieza lo necesita; no se crea el archivo)."""
        import plano
        cuenta = {}
        for k, pl in enumerate(self.planchas):
            if indices is None or k in indices:
                for c in pl:
                    cuenta[c[0]] = cuenta.get(c[0], 0) + 1
        extra = [(idioma.trad("Material"), material)] if material else []
        hojas = [plano.hoja(pz.nombre, cuenta[i], pz.ents, getattr(pz, "escala", 1.0), pz.origen, extra)
                 for i, pz in enumerate(self.piezas) if i in cuenta and plano.tiene_marcas(pz.ents)]
        if hojas:
            plano.guardar_plano(ruta, hojas, pie)
        return len(hojas)

    def verificar_exportacion(self, rutas, indices=None, avisos=None, conteos=None):
        """Relee los DXF exportados y compara cada pieza con la distribución calculada:
        unidades, contornos y agujeros, forma y posición (desvío máximo TOL_VERIF), borde de
        seguridad y separación entre piezas. Devuelve la lista de problemas (vacía si todo coincide)."""
        problemas = []

        def problema(texto, plancha=None):
            problemas.append(texto)
            if avisos is not None:
                avisos.setdefault(plancha, []).append(AvisoCorte("dxf", texto))

        indices = sorted(set(indices)) if indices is not None else range(len(self.planchas))
        esperados = len(indices)
        if len(rutas) != esperados:
            problema(idioma.trad("Se esperaban {esperados} archivos y se generaron {n}.", esperados=esperados, n=len(rutas)))
        for j, ruta in enumerate(rutas[:esperados]):
            k = indices[j]
            nom = os.path.basename(ruta)
            try:
                doc = ezdxf.readfile(ruta)
            except Exception as e:
                problema(idioma.trad("{nom}: no se pudo releer ({e}).", nom=nom, e=e), k)
                continue
            if not dxf_salida.es_r12(doc) and doc.units != 4:  # R12 no guarda la unidad: va en mm
                problema(idioma.trad("{nom}: el archivo no quedó marcado en mm.", nom=nom), k)
            conteo = (self._conteos if conteos is None else conteos).get(_clave_ruta(ruta))
            ents = list(doc.modelspace())
            if conteo is None or len(ents) != conteo[0] + sum(n for _, n in conteo[1]) + conteo[2] \
                    or sorted(j for j, _ in conteo[1]) != list(range(len(self.planchas[k]))):
                problema(idioma.trad("{nom}: la cantidad de entidades no coincide con lo exportado.", nom=nom), k)
                continue
            pos = conteo[0]
            leidas_pz = [None] * len(self.planchas[k])
            trayectorias = []
            if pos:
                marco = LineString([(0, 0), (self.W, 0), (self.W, self.H), (0, self.H), (0, 0)])
                try:
                    marco_ok = (ents[0].dxf.layer.upper() == "PLANCHA"
                                and _coinciden_trazos([marco], _trazos_corte(ents[:pos])))
                except Exception:
                    marco_ok = False
                if not marco_ok:
                    problema(idioma.trad("{nom}: el contorno de la plancha no coincide.", nom=nom), k)
            for j_pz, n in conteo[1]:                      # bloques en el orden del archivo (orden de corte)
                idx, ang, dx, dy, g_esp = self.planchas[k][j_pz]
                trozo = [e for e in ents[pos:pos + n] if e.dxf.layer.upper() == "CORTE"]
                pos += n
                try:
                    trazos = _trazos_corte(trozo)
                    trayectorias.extend(trazos)
                except Exception:
                    trazos = None
                try:
                    coinciden = trazos is not None and len(trozo) == n and _coinciden_trazos(
                        _trazos_corte(self._copias_corte(idx, ang, dx, dy)), trazos)
                except Exception:
                    coinciden = False
                leidas = _geometria_corte(trozo)
                esperadas = _poligonos(g_esp)
                leidas_pz[j_pz] = unary_union(leidas) if leidas else Polygon()
                if not coinciden or sum(1 + len(p.interiors) for p in leidas) != sum(1 + len(p.interiors) for p in esperadas):
                    texto = idioma.trad("{pieza} · {archivo}: los trazos de corte no coinciden con lo calculado.",
                                        pieza=self.piezas[idx].nombre, archivo=nom)
                    problemas.append(texto)
                    if avisos is not None:
                        avisos.setdefault(k, []).append(AvisoCorte("dxf", texto, (j_pz,)))
                for a in self._avisos_trazos(j_pz, trazos, TOL_VERIF):
                    problemas.append(f"{nom} · {a.detalle}")
                    if avisos is not None:
                        avisos.setdefault(k, []).append(a)
            for a in self._avisos_ubicacion(k, leidas_pz, TOL_VERIF):
                texto = f"{nom} · {a.detalle}"
                problemas.append(texto)
                if avisos is not None:
                    avisos.setdefault(k, []).append(AvisoCorte(a.tipo, texto, a.piezas, a.tramo, a.medida))
            if conteo[2]:
                s = self.sobrante(k)
                extremos = [(0, s[1]), (self.W, s[1])] if s[0] == "y" else [(s[1], 0), (s[1], self.H)]
                try:
                    retazo = _trazos_corte(ents[pos:])
                    correcto = (ents[pos].dxf.layer.upper() == "SOBRANTE"
                                and _coinciden_trazos([LineString(extremos)], retazo)
                                and not any(retazo[0].crosses(t) for t in trayectorias)
                                and not any(retazo[0].relate_pattern(g, "T********") for g in leidas_pz))
                except Exception:
                    correcto = False
                if not correcto:
                    problema(idioma.trad("{nom}: el corte del sobrante no coincide o cruza una pieza.", nom=nom), k)
        return problemas


# ------------------------------------------------------------------ proyecto (.nesting)
FORMATO_PROYECTO = 1
EXT_PROYECTO = ".nesting"
EXT_CARTEL = ".sfg"                                  # diseño de Carteles (el formato de SignForge)


def guardar_proyecto(ruta, piezas, opciones, sol=None):
    """Guarda el trabajo en un archivo .nesting (un zip): proyecto.json + el DXF de cada pieza.
    Las piezas quedan embebidas (no depende de los DXF originales). Si sol corresponde a estas
    piezas, guarda también la distribución para verla al abrir sin recalcular."""
    datos = []
    tmp = ruta + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for i, p in enumerate(piezas):
            buf = io.StringIO()
            p._doc.write(buf)
            nombre_arch = f"piezas/{i:03d}.dxf"
            z.writestr(nombre_arch, buf.getvalue().encode("utf-8"))
            datos.append({"archivo": nombre_arch, "nombre": p.nombre, "cantidad": int(p.cantidad),
                          "color": getattr(p, "color", None), "escala": p.escala, "unidades": p.unidades,
                          "aviso_unidades": p.aviso_unidades, "origen": p.origen, "ruta_original": p.ruta})
        res = None
        if sol is not None and sol.planchas and sol.pedido == _firma_pedido(piezas):
            ids = {id(p): i for i, p in enumerate(piezas)}
            params = {"ancho": sol.W, "alto": sol.H, "borde": sol.borde, "sep": sol.sep,
                      "empuje": sol.empuje, "sob_min": sol.sob_min}
            res = {"piezas": [ids[id(p)] for p in sol.piezas],
                   "params": params, "ajustes": sol.ajustes,
                   "etiqueta": sol.etiqueta, "pasadas": sol.pasadas,
                   "no_entran": sol.no_entran_idx,
                   "planchas": [[[int(c[0]), float(c[1]), float(c[2]), float(c[3])] for c in pl]
                                for pl in sol.planchas]}
            if not _resultado_guardado_vigente(piezas, opciones, res):
                res = None
        z.writestr("proyecto.json", json.dumps(
            {"formato": "Nesting CNC", "version": FORMATO_PROYECTO, "app": APP_VERSION,
             "guardado": datetime.datetime.now().isoformat(timespec="seconds"),
             "piezas": datos, "opciones": opciones, "resultado": res}, ensure_ascii=False, indent=1))
    os.replace(tmp, ruta)                      # recién al final: un error no deja el archivo a medias


def cargar_proyecto(ruta):
    """Lee un .nesting. Devuelve (piezas, opciones, resultado | None).
    resultado['piezas'] son índices en 'piezas' de las que forman la distribución guardada."""
    try:
        with zipfile.ZipFile(ruta) as z:
            d = json.loads(z.read("proyecto.json").decode("utf-8-sig"))
            return _leer_proyecto(z, d)
    except KeyError as e:
        raise ValueError(idioma.trad("No es un proyecto de optiMAX (falta proyecto.json).")) from e
    except (zipfile.BadZipFile, OSError, UnicodeError, json.JSONDecodeError, RuntimeError, EOFError, zlib.error) as e:
        raise ValueError(idioma.trad("No es un proyecto de optiMAX válido ({e}).", e=e)) from e


def _validar_version_proyecto(version, maxima):
    try:
        if type(version) not in (int, str):
            raise ValueError(version)
        numero = int(version)
    except ValueError as e:
        raise ValueError(idioma.trad("No es un proyecto de optiMAX.")) from e
    if numero < 0:
        raise ValueError(idioma.trad("No es un proyecto de optiMAX."))
    if numero > maxima:
        raise ValueError(idioma.trad("El proyecto se guardó con una versión más nueva del programa. Actualizá optiMAX."))


def _leer_proyecto(z, d):
    if not isinstance(d, dict) or d.get("formato") != "Nesting CNC":
        raise ValueError(idioma.trad("No es un proyecto de optiMAX."))
    _validar_version_proyecto(d.get("version", 0), FORMATO_PROYECTO)
    opciones = d.get("opciones")
    if opciones is None:
        opciones = {}
    datos_piezas = d.get("piezas", [])
    if not isinstance(opciones, dict) or not isinstance(datos_piezas, list):
        raise ValueError(idioma.trad("No es un proyecto de optiMAX."))
    _validar_opciones_proyecto(opciones)
    piezas = []
    for q in datos_piezas:
        nombre = q.get("nombre") if isinstance(q, dict) else None
        try:
            if not isinstance(nombre, str) or not nombre.strip():
                raise ValueError(idioma.trad("No es un proyecto de optiMAX."))
            if q.get("origen") is not None and not isinstance(q["origen"], dict):
                raise ValueError(idioma.trad("No es un proyecto de optiMAX."))
            for clave in ("unidades", "aviso_unidades", "ruta_original", "color"):
                if q.get(clave) is not None and not isinstance(q[clave], str):
                    raise ValueError(idioma.trad("No es un proyecto de optiMAX."))
            color = q.get("color")
            if color and (len(color) != 7 or color[0] != "#" or
                          any(c not in "0123456789abcdefABCDEF" for c in color[1:])):
                raise ValueError(idioma.trad("No es un proyecto de optiMAX."))
            doc = ezdxf.read(io.StringIO(z.read(q["archivo"]).decode("utf-8")))
            p = Pieza(doc=doc, nombre=nombre, cantidad=q.get("cantidad", 1), origen=q.get("origen"),
                      escala=q.get("escala", 1.0), unidades=q.get("unidades"),
                      aviso_unidades=q.get("aviso_unidades"))
        except Exception as e:
            raise ValueError(idioma.trad("No se pudo leer la pieza «{v1}»: {e}", v1=nombre or "?", e=e)) from e
        p.ruta = q.get("ruta_original")
        if color:
            p.color = color
        piezas.append(p)
    res = d.get("resultado")
    if res and not _resultado_guardado_vigente(piezas, opciones, res):
        res = None
    return piezas, opciones, res


def _validar_opciones_proyecto(opciones):
    def invalido():
        return ValueError(idioma.trad("No es un proyecto de optiMAX."))

    tipo = opciones.get("tipo")
    if tipo is not None and tipo not in TIPOS_PROYECTO:
        raise invalido()
    if tipo == "letras":
        _leer_diseno_letras(opciones.get("letras"))
    for clave in ("campos", "barras", "guillotina", "portones", "escaleras", "tolvas"):
        valor = opciones.get(clave)
        if valor is not None and not isinstance(valor, dict):
            raise invalido()
    for clave in ("rot", "emp", "preset", "material"):
        valor = opciones.get(clave)
        if valor is not None and not isinstance(valor, str):
            raise invalido()
    for clave in ("barras", "guillotina"):
        lista = (opciones.get(clave) or {}).get("lista")
        if lista is not None and not isinstance(lista, str):
            raise invalido()
    for modulo in (portones, escaleras, tolvas):
        datos = opciones.get(modulo.__name__) or {}
        if datos:
            _validar_version_proyecto(datos.get("version", 1) or 1, modulo.VERSION)
        items = datos.get("items")
        if items is not None and (not isinstance(items, list) or any(not isinstance(x, dict) for x in items)):
            raise invalido()
        try:
            for item in items or []:
                if modulo is portones:
                    portones.item_de_archivo(item)
                else:
                    modulo.normalizar_item(item)
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as e:
            raise invalido() from e


def _leer_diseno_letras(diseno):
    """Valida los campos editables y normaliza las medidas al formato del generador."""
    from desarrollos.letras import Letras

    invalido = idioma.trad("El diseño de Letras no es válido.")
    if not isinstance(diseno, dict) or not isinstance(diseno.get("params"), dict):
        raise ValueError(invalido)
    nombre = diseno.get("nombre")
    if nombre is not None and not isinstance(nombre, str):
        raise ValueError(invalido)
    campos = diseno["params"]
    generador = Letras()
    if any(p.clave in campos and type(campos[p.clave]) not in (str, int, float) for p in generador.params):
        raise ValueError(invalido)
    try:
        params = generador.leer(campos)
        espesor = idioma.leer_num(diseno.get("espesor"))
        cantidad = idioma.leer_num(diseno.get("cantidad"))
        if (any(isinstance(v, float) and not math.isfinite(v) for v in params.values())
                or not math.isfinite(espesor) or espesor <= 0 or not cantidad.is_integer() or cantidad < 1):
            raise ValueError(invalido)
    except (TypeError, OverflowError) as e:
        raise ValueError(invalido) from e
    return {"params": params, "nombre": nombre, "espesor": espesor, "cantidad": int(cantidad)}


def _resultado_guardado_vigente(piezas, opciones, res):
    try:
        indices = res["piezas"]
        if sorted(indices) != list(range(len(piezas))):
            return False
        solicitadas = Counter({j: piezas[i].cantidad for j, i in enumerate(indices) if piezas[i].cantidad})
        calculadas = Counter(c[0] for plancha in res["planchas"] for c in plancha)
        calculadas.update(res.get("no_entran", []))
        return solicitadas == calculadas and _ajustes_compatibles(
            _firma_ajustes(opciones), res.get("ajustes"), res["params"])
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        return False


# ------------------------------------------------------------------ materiales (JSON editable)
def _carpeta_app():
    """Carpeta de datos. Como script: junto al .py. Instalado (exe): %APPDATA%\\NestingCNC (nombre histórico: NO renombrar, ahí están
    la licencia, los precios y la configuración de quien ya instaló),
    porque Archivos de programa no permite escribir."""
    if getattr(sys, "frozen", False):
        base = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "NestingCNC")
        os.makedirs(base, exist_ok=True)
        return base
    return os.path.dirname(os.path.abspath(__file__))


def ruta_recurso(nombre):
    """Archivo incluido con el programa (ícono): junto al .py, o dentro del ejecutable compilado."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(
        sys.executable if getattr(sys, "frozen", False) else __file__))
    return os.path.join(base, nombre)


def ruta_materiales():
    return os.path.join(_carpeta_app(), "materiales.json")


def ruta_config():
    return os.path.join(_carpeta_app(), "config_nesting.json")


LIMITE_RECIENTES = 20
# figuras de «Crear pieza» que pasaron a Carteles (fase 4): sus piezas guardadas se abren ahí con ✎
INICIO_CARTELES = ("carteles",)    # entradas de Inicio que abren Carteles (10-dic: una sola; antes también Letras,
                                   # Logos e Íconos, que llevaban al mismo módulo)
CARTELES_VIEJOS = ("letras", "cartel_figura", "logo", "iconos_banos", "iconos_prohibicion", "iconos_seguridad",
                   "iconos_comercio", "iconos_varios")
TIPOS_PROYECTO = ("chapa", "barras", "guillotina", "portones", "escaleras", "tolvas", "letras")


def _normalizar_recientes(datos):
    if not isinstance(datos, list):
        return []
    recientes, vistas = [], set()
    for par in datos:
        if not isinstance(par, (list, tuple)) or len(par) != 2:
            continue
        ruta, tipo = par
        if (not isinstance(ruta, str) or "\x00" in ruta or not os.path.isabs(ruta)
                or not ruta.lower().endswith(EXT_PROYECTO) or tipo not in TIPOS_PROYECTO):
            continue
        clave = os.path.normcase(os.path.normpath(ruta))
        if clave not in vistas:
            vistas.add(clave)
            recientes.append((ruta, tipo))
            if len(recientes) == LIMITE_RECIENTES:
                break
    return recientes


def _leer_config():
    try:
        with open(ruta_config(), encoding="utf-8-sig") as fh:
            datos = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return {}
    return datos if isinstance(datos, dict) else {}


# Paleta de la interfaz de escritorio.
# los colores viven en tema.py (paleta única); acá solo se la nombra como siempre
PALETAS = {"optimax": TEMA.paleta()}


def _materiales_defecto():
    out = []
    for ancho, largo in ((1000, 2000), (1220, 2440), (1500, 3000)):
        for e in (1, 1.5, 2, 3, 4.5, 6):
            nombre = idioma.trad("Chapa negra {e} mm", e=idioma.corto(e, 2))
            out.append({"nombre": f"{nombre} · {ancho}×{largo}", "ancho": ancho, "largo": largo, "espesor": e,
                        "kg_m2": round(e * 7.85, 3), "precio_m2": 0.0,
                        "vel_corte": VEL_CORTE_DEF.get(e, 0.0), "perforacion_s": PERFORACION_S})
    return out


def _guardar_json_atomico(ruta, datos, anterior=None):
    fh = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.path.dirname(ruta) or ".", delete=False)
    temporal = fh.name
    try:
        with fh:
            json.dump(datos, fh, ensure_ascii=False, indent=2)
        if anterior is not None:
            with open(ruta, "rb") as fh:
                if fh.read() != anterior:
                    raise OSError("El catálogo cambió mientras se estaba actualizando.")
        os.replace(temporal, ruta)
    finally:
        try:
            os.unlink(temporal)
        except FileNotFoundError:
            pass


def _cargar_catalogo(ruta, predeterminados, normalizar):
    """Agrega una sola vez los materiales de esta versión, respetando las filas y precios guardados."""
    marca = ruta + ".catalogo-v1"
    anterior = None
    try:
        with open(ruta, "rb") as fh:
            anterior = fh.read()
        datos = json.loads(anterior.decode("utf-8-sig"))
        if not isinstance(datos, list) or any(not isinstance(m, dict) for m in datos):
            raise ValueError(ruta)
        normalizados = [normalizar(m) for m in datos]
        if os.path.isfile(marca):
            return normalizados
        nombres = {str(m.get("nombre") or "").strip().casefold() for m in datos}
        nuevos = [m for m in predeterminados() if m["nombre"].casefold() not in nombres]
        datos = nuevos + datos
        normalizados = nuevos + normalizados
    except FileNotFoundError:
        nuevos = datos = predeterminados()
        normalizados = nuevos
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        # Arrancar con el catálogo inicial sin sobreescribir el archivo dañado.
        return predeterminados()

    try:
        if nuevos:
            _guardar_json_atomico(ruta, datos, anterior)
        with open(marca, "a", encoding="utf-8"):
            pass
    except OSError:
        # Si no se pudo escribir, se conserva el archivo y se volverá a intentar al abrir.
        pass
    return normalizados


def normalizar_material(d):
    """Material leído del JSON con todos los campos. Devuelve (material, migrado): migrado = faltaban campos
    de versiones anteriores (precio por kg → por m²; velocidad de corte y pausa de perforación)."""
    e = float(d.get("espesor", 0))
    kg = float(d.get("kg_m2") or e * 7.85)
    if "precio_m2" in d:
        pm2 = float(d.get("precio_m2") or 0)
    else:                                       # archivo viejo: convierte precio/kg a precio/m²
        pm2 = round(float(d.get("precio_kg") or 0) * kg, 2)
    vel = float(d["vel_corte"] or 0) if "vel_corte" in d else VEL_CORTE_DEF.get(e, 0.0)
    ps = float(d["perforacion_s"] or 0) if "perforacion_s" in d else PERFORACION_S
    migrado = not all(k in d for k in ("precio_m2", "vel_corte", "perforacion_s"))
    m = {"nombre": str(d.get("nombre") or f"{e} mm"), "espesor": e, "kg_m2": kg, "precio_m2": pm2,
         "vel_corte": vel, "perforacion_s": ps}
    ancho, largo = float(d.get("ancho") or 0), float(d.get("largo") or 0)
    if ancho > 0 and largo > 0 and math.isfinite(ancho) and math.isfinite(largo):
        m.update(ancho=ancho, largo=largo)
    return m, migrado


def cargar_materiales():
    """Lee materiales.json (lo crea con valores por defecto si no existe).
    kg_m2 = peso por metro cuadrado (acero: espesor_mm × 7,85). precio_m2 = precio por m² de chapa.
    vel_corte = velocidad de corte por plasma (mm/min, 0 = sin dato). perforacion_s = pausa por perforación."""
    return _cargar_catalogo(ruta_materiales(), _materiales_defecto, lambda d: normalizar_material(d)[0])


def guardar_materiales(lista):
    _guardar_json_atomico(ruta_materiales(), lista)


# ------------------------------------------------------------------ materiales de barras (perfiles, tubos, ángulos)
BARRAS_CLAVES = ("largo", "corte", "material", "perfil", "precio", "kg_m", "reparto", "lista")   # lo que guarda el proyecto de barras


TXT_MODO_BARRAS = "Largo y cantidad de cada pieza; calcula las barras y da la lista de corte."

# guillotina (cizalla): rectángulos con cortes de lado a lado
GUILLOTINA_CLAVES = ("largo", "ancho", "corte", "refilado", "max_corte", "rotar", "material", "precio_m2", "kg_m2",
                     "reparto", "lista")
TXT_MODO_GUILLOTINA = "Rectángulos con cortes de lado a lado (cizalla), con plan de cortes en PDF."

# rejas y portones (herrería): ítems del trabajo (parámetros de cada reja / portón), corte de sierra y costos del taller
PORTONES_CLAVES = ("items", "corte", "colorear", "cotas", "costos", "filtro", "perfiles")
# escaleras (herrería): las mismas claves (ítems, corte de sierra, costos del taller con chapa por kg)
ESCALERAS_CLAVES = PORTONES_CLAVES
TOLVAS_CLAVES = PORTONES_CLAVES


def ruta_materiales_barras():
    return os.path.join(_carpeta_app(), "materiales_barras.json")


def _materiales_barras_defecto():
    """Catálogo inicial de perfiles de acero, con barras de 6000 mm."""
    grupos = (
        ("tubo", idioma.trad("Tubo cuadrado"), [(a, a, 1) for a in (15, 20, 25, 40)]),
        ("tubo", idioma.trad("Tubo rectangular"), [(20, 40, 1), (40, 80, 2), (50, 100, 2), (60, 120, 2)]),
        ("macizo_red", idioma.trad("Macizo redondo"), [(d, d, 0) for d in (25, 30)]),
        ("planchuela", idioma.trad("Planchuela"), [(a, e, 0) for a in (20, 25, 40, 50, 60) for e in (3, 4.5)]),
        ("angulo", idioma.trad("Ángulo"), [(a, a, 3) for a in (25, 40, 50, 60)]),
    )
    out = []
    for forma, nombre, perfiles in grupos:
        for dimensiones in perfiles:
            medidas = portones.texto_medidas(forma, *dimensiones)
            out.append({"nombre": f"{nombre} {medidas}", "largo": 6000.0, "precio": 0.0,
                        "kg_m": portones.kg_m_medidas(forma, medidas),
                        "forma": forma, "medidas": medidas})
    return out


def normalizar_material_barra(d):
    """Material de barras. forma y medidas (opcionales, para «Rejas y portones»): si faltan se deducen del nombre
    («Tubo cuadrado 40×40×2» → tubo, 40×40×2); el usuario las ve y las corrige en Ajustes → Barras y perfiles."""
    m = {"nombre": str(d.get("nombre") or "Material").strip(), "largo": float(d.get("largo") or 6000.0),
         "precio": float(d.get("precio") or 0.0), "kg_m": float(d.get("kg_m") or 0.0)}
    if "forma" in d or "medidas" in d:                  # ya cargadas (o borradas a propósito) en Ajustes
        forma, medidas = str(d.get("forma") or ""), str(d.get("medidas") or "").strip()
    else:
        forma, medidas = portones.deducir_perfil(m["nombre"])
        if not forma:
            return m                                    # sin datos de perfil: el material queda como antes
    m["forma"] = forma if forma in portones.TEXTO else ""
    m["medidas"] = medidas
    return m


def cargar_materiales_barras():
    """Lee materiales_barras.json (lo crea con ejemplos si no existe). Si está dañado, usa los ejemplos."""
    return _cargar_catalogo(ruta_materiales_barras(), _materiales_barras_defecto, normalizar_material_barra)


def guardar_materiales_barras(lista):
    _guardar_json_atomico(ruta_materiales_barras(), lista)


def preparar(piezas, ancho, alto, borde, sep, rot_paso, res, usar_agujeros, empuje="auto", sob_min=100):
    """Valida parámetros y devuelve (formas, params) listos para optimizar()."""
    if res < 0.2:
        raise ValueError(idioma.trad("Resolución mínima: 0.2 mm."))
    if sep < 0 or borde < 0:
        raise ValueError(idioma.trad("Borde y separación no pueden ser negativos."))
    if sob_min < 0:
        raise ValueError(idioma.trad("El sobrante mínimo útil no puede ser negativo."))
    if 2 * borde >= min(ancho, alto):
        raise ValueError(idioma.trad("Borde de seguridad demasiado grande para la plancha."))
    formas = [pz.forma(i) for i, pz in enumerate(piezas) if pz.cantidad > 0]
    if not formas:
        raise ValueError(idioma.trad("No hay piezas con cantidad > 0."))
    params = dict(ancho=ancho, alto=alto, borde=borde, sep=sep, rot_paso=rot_paso,
                  res=res, usar_agujeros=usar_agujeros, empuje=empuje, sob_min=sob_min)
    return formas, params


