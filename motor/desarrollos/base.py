"""
Base común de los generadores de piezas (formas básicas y desarrollos de chapa).

Cada generador:
  - declara sus parámetros (lista de Param)
  - genera una lista de PiezaGen (contornos de corte, marcas, líneas de plegado)
  - dibuja un ícono representativo (no acotado) en un tk.Canvas

Convenciones:
  - Todas las medidas en mm. Diámetros y medidas de secciones son EXTERIORES.
  - Los desarrollos se calculan sobre el espesor NEUTRO (diámetro exterior - espesor).
  - Capas: CORTE (se corta), MARCAS (referencias de armado, marcar/no cortar),
    PLEGADO (líneas de doblado).
"""
import math

import ezdxf

import idioma
import tema as TEMA

CAPAS = {"CORTE": 7, "MARCAS": 1, "PLEGADO": 2}


# ------------------------------------------------------------------ parámetros
class Param:
    def __init__(self, clave, etiqueta, defecto, unidad="mm", minimo=None, maximo=None,
                 tipo="float", opciones=None, ayuda="", visible=None, grupo=None, etiqueta_si=None, junto=False,
                 emergente=False):
        self.clave, self.etiqueta, self.defecto, self.unidad = clave, etiqueta, defecto, unidad
        self.minimo, self.maximo, self.tipo = minimo, maximo, tipo
        self.opciones, self.ayuda = opciones or [], ayuda
        # visible(crudo) → si el campo se muestra en Crear pieza según los demás (None = siempre). Oculto igual se
        # lee y valida con su último valor.
        self.visible = visible
        # grupo: título en negrita de la sección (texto o función crudo → texto); los parámetros seguidos con el
        # mismo grupo van bajo un solo título. etiqueta_si(crudo) → rótulo según los demás (None = etiqueta).
        # ayuda: no se muestra en Crear pieza; va a la ayuda en la web (botón «?», NO_DISTRIBUIR/generar_ayuda.py).
        self.grupo, self.etiqueta_si = grupo, etiqueta_si
        # junto: en Crear pieza va en el mismo renglón que el campo anterior (solo números, opciones y contadores;
        # rótulo + casilla uno al lado del otro). Los demás tipos lo ignoran.
        self.junto = junto
        # emergente (solo «iconos»): no ocupa lugar en el formulario; se elige en una ventanita que abre
        # Generador.abre_emergente (Cartel con figura: tocar «Ícono…» abre los 28 íconos)
        self.emergente = emergente

    def convertir(self, texto):
        """Convierte el texto ingresado al tipo del parámetro y valida límites."""
        if self.tipo in ("opcion", "iconos"):
            if texto not in self.opciones:
                raise ValueError(idioma.trad("{etiqueta}: opción inválida.", etiqueta=idioma.trad_var(self.etiqueta)))
            return texto
        if self.tipo in ("texto", "imagen"):          # imagen: «nombre|PNG en base64» (desarrollos/logo.py)
            return str(texto)
        if self.tipo == "bool":
            return bool(texto) if not isinstance(texto, str) else texto.lower() in ("1", "true", "sí", "si")
        s = str(texto).strip()
        if s == "":
            raise ValueError(idioma.trad("{etiqueta}: falta el valor.", etiqueta=idioma.trad_var(self.etiqueta)))
        try:
            v = int(idioma.leer_num(s)) if self.tipo in ("int", "contador") else idioma.leer_num(s)
        except ValueError:
            raise ValueError(idioma.trad("{etiqueta}: valor inválido «{v1}».", etiqueta=idioma.trad_var(self.etiqueta), v1=texto))
        if self.minimo is not None and v < self.minimo:
            raise ValueError(idioma.trad("{etiqueta}: mínimo {minimo}.", etiqueta=idioma.trad_var(self.etiqueta), minimo=self.minimo))
        if self.maximo is not None and v > self.maximo:
            raise ValueError(idioma.trad("{etiqueta}: máximo {maximo}.", etiqueta=idioma.trad_var(self.etiqueta), maximo=self.maximo))
        return v


# ------------------------------------------------------------------ pieza generada
class PiezaGen:
    """Una pieza plana a cortar. Entidades: lista de (capa, tipo, datos):
         ("CORTE", "poly", (puntos, cerrado))   ("CORTE", "circle", (cx, cy, r))
         ("CORTE", "lwbulge", [(x, y, bulge), ...])   (polilínea cerrada con arcos exactos)
         ("MARCAS"|"PLEGADO", "line", ((x1, y1), (x2, y2)))"""

    def __init__(self, nombre, cantidad=1):
        self.nombre, self.cantidad, self.ents = nombre, int(cantidad), []

    def poly(self, pts, capa="CORTE", cerrado=True):
        self.ents.append((capa, "poly", (list(pts), cerrado)))
        return self

    def circle(self, cx, cy, r, capa="CORTE"):
        self.ents.append((capa, "circle", (cx, cy, r)))
        return self

    def lwbulge(self, pts_bulge, capa="CORTE"):
        self.ents.append((capa, "lwbulge", list(pts_bulge)))
        return self

    def line(self, p1, p2, capa="MARCAS"):
        self.ents.append((capa, "line", (tuple(p1), tuple(p2))))
        return self

    def a_doc(self, solo_corte=False):
        """Documento ezdxf en memoria con la pieza. solo_corte: sin MARCAS ni PLEGADO (DXF para la mesa)."""
        doc = ezdxf.new("R2000", setup=False)
        doc.units = 4
        for nom, col in CAPAS.items():
            if nom not in doc.layers and not (solo_corte and nom != "CORTE"):
                doc.layers.add(nom, color=col)
        msp = doc.modelspace()
        for capa, tipo, d in self.ents:
            if solo_corte and capa != "CORTE":
                continue
            at = {"layer": capa}
            if tipo == "poly":
                msp.add_lwpolyline(d[0], close=d[1], dxfattribs=at)
            elif tipo == "circle":
                msp.add_circle((d[0], d[1]), d[2], dxfattribs=at)
            elif tipo == "lwbulge":
                msp.add_lwpolyline(d, format="xyb", close=True, dxfattribs=at)
            elif tipo == "line":
                msp.add_line(d[0], d[1], dxfattribs=at)
        return doc

    def con_muescas(self, ancho=5.0, prof=5.0):
        """Copia de la pieza con una muesca en V (ancho × profundidad, mm) en el contorno de corte, en cada
        extremo de línea de PLEGADO que toca el borde. La V entra en la pieza siguiendo la línea; si varias
        líneas llegan al mismo punto, una sola V en la dirección promedio."""
        nueva = PiezaGen(self.nombre, self.cantidad)
        nueva.ents = list(self.ents)
        lineas = [d for capa, tipo, d in self.ents if capa == "PLEGADO" and tipo == "line"]
        if not lineas or ancho <= 0 or prof <= 0:
            return nueva
        for i, (capa, tipo, d) in enumerate(nueva.ents):
            if capa == "CORTE" and tipo == "poly" and d[1]:
                pts = muescas_v(d[0], lineas, ancho, prof)
                if pts is not None:
                    nueva.ents[i] = (capa, tipo, (pts, True))
        return nueva

    def limites(self):
        xs, ys = [], []
        for _, tipo, d in self.ents:
            if tipo == "poly":
                pts = d[0]
            elif tipo == "lwbulge":
                pts = [(p[0], p[1]) for p in d]
                for k, (x, y, b) in enumerate(d):           # los arcos pueden salir de los vértices
                    if abs(b) > 1e-12:
                        pts += _extremos_arco((x, y), d[(k + 1) % len(d)][:2], b)
            elif tipo == "circle":
                pts = [(d[0] - d[2], d[1] - d[2]), (d[0] + d[2], d[1] + d[2])]
            else:
                pts = list(d)
            xs += [p[0] for p in pts]
            ys += [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)


def _extremos_arco(p0, p1, bulge):
    """Puntos del arco p0→p1 (bulge) a 0°, 90°, 180° y 270° de su centro, si caen dentro del arco."""
    th = 4 * math.atan(bulge)                             # ángulo barrido, + antihorario
    c = math.dist(p0, p1)
    if c < 1e-12:
        return []
    r = abs(c / (2 * math.sin(th / 2)))
    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    ux, uy = (p1[0] - p0[0]) / c, (p1[1] - p0[1]) / c
    h = r * math.cos(th / 2) * (1 if th > 0 else -1)     # del medio de la cuerda al centro (con signo)
    cx, cy = mx - uy * h, my + ux * h
    a0 = math.atan2(p0[1] - cy, p0[0] - cx)
    out = []
    for q in range(4):
        a = q * math.pi / 2
        rel = (a - a0) % (2 * math.pi) if th > 0 else (a0 - a) % (2 * math.pi)
        if 1e-12 < rel < abs(th) - 1e-12:
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


# ------------------------------------------------------------------ generador
class Generador:
    id = ""
    nombre = ""
    categoria = "Desarrollos"        # "Formas básicas" | "Desarrollos"
    descripcion = ""
    usa_espesor = True
    tiene_pliegues = False           # genera líneas de PLEGADO: Crear pieza ofrece las muescas en V
    solo_exportar = False            # True: Crear pieza solo exporta el DXF (sin «Agregar al nesting»)
    notas = []                       # avisos / datos del último generar(), para mostrar debajo del formulario
    extra = {}                       # {clave: texto} junto al valor de un deslizador (ej. el alto en mm)
    bloqueo = None                   # texto: el último generar() se puede ver pero no agregar ni exportar
    panel_derecho = ()               # grupos que Crear pieza pone arriba de la vista previa (Cartel con figura: Marco)
    compacto = False                 # Crear pieza: rótulo al lado del texto y del deslizador (no en un renglón aparte)

    def abre_emergente(self, clave, opcion):
        """Crear pieza: al tocar esta opción de una grilla de íconos, clave del Param(emergente=True) a elegir en una
        ventanita (o None)."""
        return None

    def grupos_opcion(self, clave):
        """Crear pieza: las opciones de un Param emergente agrupadas [(título, [opciones])] (o None = sin grupos)."""
        return None

    def solo_exportar_si(self, crudo):
        """Como solo_exportar, según los valores del formulario (Letras: depende del marco)."""
        return self.solo_exportar

    def icono_opcion(self, clave, opcion, cv, w, h):
        """Dibujo de una opción de un Param tipo «iconos» (Crear pieza: grilla de miniaturas en lugar de desplegable)."""
        cv.create_text(w / 2, h / 2, text=opcion[:3], fill=C_LINEA)
    params = []

    def valores_defecto(self):
        return {p.clave: p.defecto for p in self.params}

    def leer(self, crudo):
        """Convierte y valida un dict {clave: texto} -> {clave: valor}."""
        return {p.clave: p.convertir(crudo.get(p.clave, p.defecto)) for p in self.params}

    def generar(self, v, espesor):
        raise NotImplementedError

    def resumen(self, v):
        return ""

    def icono(self, cv, w, h):
        pass


# ------------------------------------------------------------------ utilidades geométricas
def dividir_rango(n_total, partes):
    """Divide índices 0..n_total en 'partes' rangos [(i0, i1)] que comparten el extremo."""
    partes = max(1, int(partes))
    cortes = [round(n_total * k / partes) for k in range(partes + 1)]
    return [(cortes[k], cortes[k + 1]) for k in range(partes)]


def contorno_entre(sup, inf):
    """Contorno cerrado entre dos curvas recorridas en el mismo sentido (listas de puntos)."""
    return list(sup) + list(reversed(inf))


def desplegar_banda(P, Q):
    """Desarrolla una superficie reglada (cono, cilindro oblicuo) dada por pares de puntos 3D
    P[i] (borde 1) y Q[i] (borde 2), por triangulación con longitudes verdaderas.
    Devuelve (p2d, q2d). Exacto salvo el error de cuerda (despreciable con 360+ divisiones)."""
    def d(a, b):
        return math.dist(a, b)

    def tercer_punto(a, b, ra, rb, lado):
        # punto a distancia ra de a y rb de b, del lado indicado de a->b (lado = +1 / -1)
        ab = d(a, b)
        x = (ra * ra - rb * rb + ab * ab) / (2 * ab)
        y = math.sqrt(max(ra * ra - x * x, 0.0))
        ux, uy = (b[0] - a[0]) / ab, (b[1] - a[1]) / ab
        return (a[0] + ux * x - uy * y * lado, a[1] + uy * x + ux * y * lado)

    p2 = [(0.0, 0.0)]
    q2 = [(0.0, d(P[0], Q[0]))]
    for i in range(len(P) - 1):
        # nuevo P a la derecha del segmento P->Q (avance en +x)
        np_ = tercer_punto(p2[i], q2[i], d(P[i], P[i + 1]), d(Q[i], P[i + 1]), -1)
        nq = tercer_punto(np_, q2[i], d(P[i + 1], Q[i + 1]), d(Q[i], Q[i + 1]), -1)
        p2.append(np_)
        q2.append(nq)
    return p2, q2


def muescas_v(pts, lineas, ancho, prof, tol=0.01):
    """Contorno cerrado 'pts' con una V en cada extremo de 'lineas' [(p1, p2)] que cae sobre él.
    Devuelve los puntos nuevos, o None si no hay extremos sobre el borde o la V lo partiría."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    pg = Polygon(pts)
    if not pg.is_valid or pg.area <= 0:
        return None
    borde, grupos = pg.exterior, []                  # [[x, y, ux, uy]]: punto y dirección hacia adentro
    for a, b in lineas:
        for e, o in ((a, b), (b, a)):
            L = math.dist(e, o)
            if L < 1e-9 or borde.distance(Point(e)) > tol:
                continue
            u = ((o[0] - e[0]) / L, (o[1] - e[1]) / L)
            g = next((g for g in grupos if math.dist(g[:2], e) < 0.5), None)
            if g:
                g[2] += u[0]; g[3] += u[1]
            else:
                grupos.append([e[0], e[1], u[0], u[1]])
    tris = []
    for x, y, ux, uy in grupos:
        n = math.hypot(ux, uy)
        if n < 1e-9:
            continue
        ux, uy, ext = ux / n, uy / n, 1.0             # la V empieza 1 mm afuera: corte limpio en el borde
        k = ancho / 2 * (prof + ext) / prof           # así el ancho sobre el borde es justo 'ancho'
        tris.append(Polygon([(x + ux * prof, y + uy * prof),
                             (x - ux * ext - uy * k, y - uy * ext + ux * k),
                             (x - ux * ext + uy * k, y - uy * ext - ux * k)]))
    if not tris:
        return None
    r = pg.difference(unary_union(tris))
    if r.geom_type != "Polygon" or r.interiors or not r.is_valid:
        return None
    return list(r.exterior.coords)[:-1]


def rectangulo(x0, y0, w, h):
    return [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]


def fmt(v):
    """Número corto para nombres de piezas."""
    return idioma.corto(v, 1)


# ------------------------------------------------------------------ ayudas de dibujo de íconos
C_CUERPO, C_CUERPO2, C_BOCA, C_LINEA = TEMA.FIG_CUERPO, TEMA.FIG_CUERPO2, TEMA.FIG_BOCA, TEMA.FIG_LINEA


def cil_h(cv, x0, x1, yc, r, fill=C_CUERPO, sombra=C_CUERPO2):
    """Cilindro horizontal visto en perspectiva simple."""
    ry = r * 0.38
    cv.create_rectangle(x0, yc - r, x1, yc + r, fill=fill, outline="")
    cv.create_rectangle(x0, yc + r * 0.25, x1, yc + r, fill=sombra, outline="")
    cv.create_oval(x1 - ry, yc - r, x1 + ry, yc + r, fill=sombra, outline=C_LINEA)
    cv.create_line(x0, yc - r, x1, yc - r, fill=C_LINEA)
    cv.create_line(x0, yc + r, x1, yc + r, fill=C_LINEA)
    cv.create_oval(x0 - ry, yc - r, x0 + ry, yc + r, fill=C_BOCA, outline=C_LINEA)


def cil_v(cv, xc, y0, y1, r, fill=C_CUERPO, sombra=C_CUERPO2, boca=True):
    """Cilindro vertical: y0 arriba (boca), y1 abajo."""
    ry = r * 0.38
    cv.create_rectangle(xc - r, y0, xc + r, y1, fill=fill, outline="")
    cv.create_rectangle(xc + r * 0.25, y0, xc + r, y1, fill=sombra, outline="")
    cv.create_line(xc - r, y0, xc - r, y1, fill=C_LINEA)
    cv.create_line(xc + r, y0, xc + r, y1, fill=C_LINEA)
    if boca:
        cv.create_oval(xc - r, y0 - ry, xc + r, y0 + ry, fill=C_BOCA, outline=C_LINEA)


def caja(cv, x0, y0, x1, y1, prof=12, fill=C_CUERPO, sombra=C_CUERPO2, tapa=C_BOCA):
    """Prisma rectangular en perspectiva caballera."""
    cv.create_polygon(x0, y0, x0 + prof, y0 - prof * 0.6, x1 + prof, y0 - prof * 0.6, x1, y0,
                      fill=tapa, outline=C_LINEA)
    cv.create_polygon(x1, y0, x1 + prof, y0 - prof * 0.6, x1 + prof, y1 - prof * 0.6, x1, y1,
                      fill=sombra, outline=C_LINEA)
    cv.create_rectangle(x0, y0, x1, y1, fill=fill, outline=C_LINEA)
