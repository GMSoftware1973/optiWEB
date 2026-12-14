"""Cartel con figura (plantillas): el usuario elige la figura (una de rubro, un ícono o su logo), escribe una o dos
líneas de texto y pone el marco (forma y ancho × alto); sale el cartel entero para la plasma: marco + figura calada +
adorno + texto calado + agujeros, una sola pieza. (Antes «Cartel por rubro»: el rubro se sacó, 22-nov, pedido de Max:
la figura es lo único que aportaba y quedaba escondida; ahora va primera.)

Usa los motores que ya están validados, sin tocarlos:
  - marco y agujeros: letras.forma_marco / agujeros_marco (las 9 formas);
  - texto: Letras._linea (fuentes, relleno «distinto de cero») y letras.con_puentes (puentes en las islas);
  - figura: una de rubro (desarrollos/rubros.py), cualquiera de los íconos (senales.dibujo) o «Mi logo» (el motor de
    Logo / imagen: logo.Logo._dibujo + _despues_de_escalar). Es una u otra, nunca dos (decisión de Max, 22-nov).

Armado (todo dentro de la zona útil A = marco − margen − agujeros, como Letras):
  - «Figura arriba»: figura, adorno, línea 1 y línea 2 apiladas y centradas;
  - «Figura a la izquierda»: la figura en una columna a la izquierda y las líneas (con el adorno entre la 1 y la 2) a
    la derecha;
  - «Automática»: a la izquierda si el cartel es bastante más ancho que alto (W ≥ 1,7 × H), si no arriba.
  Cada elemento tiene un alto de referencia (PESOS) × un factor común u que se busca por bisección para que todo entre;
  un texto largo que no entra a lo ancho queda limitado a lo más grande que entra solo (no achica a los demás). Los
  deslizadores multiplican el alto de referencia de cada elemento (100 % = la proporción de la plantilla).
  Entre elemento y elemento queda chapa de al menos el nervio de los íconos: máx(2 × espesor, 5 mm).

Fondo liso (el calado, después). DEMO: la figura de la panadería y los íconos (`demo_libre`); las demás figuras y
«Mi logo», PRO.
"""
import copy

import idioma
from .base import Generador, Param, PiezaGen, fmt, C_LINEA
from .letras import (AGUJEROS, DETALLE, FUENTES, GAP_LINEAS, MARCOS, PUENTE_MIN, TRAZO_MIN, Letras, _fuente,
                     _poligonos, _texto_limpio, agujeros_marco, con_puentes, escala_max, forma_marco, ubicar)
from .rubros import DIBUJOS
from . import senales

# figura (una sola grilla): las de rubro + «Ícono» + «Mi logo». Nombres = valores guardados (en español), se muestran
# traducidos. Con una figura de rubro, la línea 1 vacía = su nombre en mayúsculas (en el idioma del programa).
FIGURAS = idioma.marcas(list(DIBUJOS) + ["Ícono", "Mi logo"])
ACCIONES = ("Ícono", "Mi logo")                 # opciones que abren un selector
FORMAS = [m for m in MARCOS if m != "Ninguno"]
DISPOSICION = idioma.marcas(["Automática", "Figura arriba", "Figura a la izquierda"])
ADORNOS = idioma.marcas(["Línea con rombo", "Ninguno"])
ICONOS = [n for g in senales.GRUPOS.values() for n in g]      # los 28 íconos, en el orden de la categoría Íconos
DEMO_FIGURAS = {"Panadería", "Ícono"}          # libres en la DEMO (decisión de Max, 22-nov)

# alto de referencia de cada elemento (× u). Figura arriba: la figura manda; a la izquierda: el texto llena la columna
PESOS = {"arriba": {"fig": 1.0, "l1": 0.30, "l2": 0.20},
         "izquierda": {"fig": 1.0, "l1": 0.34, "l2": 0.22}}
ADORNO_ALTO = 0.30         # alto del adorno = esto × alto de la línea 1 (con un mínimo para que se pueda cortar)
ADORNO_LARGO = 0.90        # largo del adorno = esto × ancho de la línea 1
ADORNO_TRAZO = 1.3         # barras del adorno de al menos 1,3 × máx(espesor, 3 mm) de alto (justo en el mínimo, la
                           # plasma las corta mal y el aviso de partes finas salta por toda la barra)
COLUMNA = (0.28, 0.48)     # «a la izquierda»: ancho de la columna de la figura, entre estas fracciones de la zona útil
HORIZONTAL = 1.7           # «Automática»: figura a la izquierda si W ≥ esto × H
ALTO_MIN_TEXTO = 12.0      # mm: si la línea 1 (o la figura, FIGURA_MIN) queda más chica, no entra (bloqueo)
FIGURA_MIN = 25.0
HOLGURA_TOPE = 0.90        # una línea que no entra a lo ancho queda en el 90 % de lo más grande que entra sola: con el
                           # 100 % solo entra en la franja más ancha de la zona útil y ata a todo el bloque a esa altura


def _logo():
    from .logo import Logo
    return Logo()


def _forma(v):
    return v["marco"]


def _forma_c(c):
    return c.get("marco", "Rectángulo")


def _es_logo(c):
    return c.get("figura", "Panadería") == "Mi logo"


def disposicion(v):
    """«arriba» o «izquierda» según la elección y las medidas (círculo: siempre arriba)."""
    if v["disposicion"] == "Figura arriba" or _forma(v) == "Círculo":
        return "arriba"
    if v["disposicion"] == "Figura a la izquierda":
        return "izquierda"
    return "izquierda" if v["marco_ancho"] >= HORIZONTAL * v["marco_alto"] else "arriba"


def adorno(L, h, espesor):
    """Línea con rombo: dos barras de punta redonda y un rombo en el medio, separados por el nervio. L = largo total,
    h = alto (el del rombo). Superficie a cortar con la esquina inferior izquierda en (0, 0)."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    nervio = max(2 * espesor, 5.0)
    t = max(0.34 * h, ADORNO_TRAZO * max(espesor, TRAZO_MIN))    # alto de las barras: holgado sobre el hueco mínimo
    h = max(h, 2.4 * t)
    a = 0.8 * h                                         # medio ancho del rombo
    y = h / 2
    rombo = Polygon([(L / 2 - a, y), (L / 2, h), (L / 2 + a, y), (L / 2, 0)])
    # el hueco entre barra y rombo se mide perpendicular al lado del rombo: se corre la punta de la barra lo necesario
    k = (a * a + y * y) ** 0.5 / y
    fin = L / 2 - a - nervio * k / 2 - t / 2 - nervio / 2
    if fin <= t:
        return rombo
    barras = [LineString([(t / 2, y), (fin, y)]).buffer(t / 2, quad_segs=16),
              LineString([(L - fin, y), (L - t / 2, y)]).buffer(t / 2, quad_segs=16)]
    return unary_union([rombo] + barras)


DETALLE_CORTO = DETALLE          # rótulos cortos del «detalle» según la forma (letras.DETALLE)


def _params():
    logo_campos = []
    for p in _logo().params:                           # los campos de la imagen de Logo / imagen, solo con «Mi logo»
        if p.grupo != "Imagen":
            continue
        q = copy.copy(p)
        q.grupo = idioma.marca("Figura")
        orig = p.visible
        q.visible = (lambda c, f=orig: _es_logo(c) and (f is None or f(c)))
        logo_campos.append(q)
    return [
        # ---- Figura (primera: es lo que define el cartel)
        Param("figura", "Figura", "Panadería", unidad="", tipo="iconos", opciones=FIGURAS, grupo="Figura",
              ayuda=("La figura del cartel: una de rubro (panadería, cafetería, taller…), un ícono para carteles o tu "
                     "logo (PNG o JPG). Va una sola figura.")),
        Param("icono", "Ícono", ICONOS[0], unidad="", tipo="iconos", opciones=ICONOS, grupo="Figura",
              visible=lambda c: c.get("figura") == "Ícono", emergente=True,     # se elige en una ventanita
              ayuda="El ícono que va como figura del cartel."),
        *logo_campos,
        Param("tam_fig", "Tamaño", 100, unidad="%", minimo=20, maximo=150, tipo="deslizador",
              grupo="Figura",
              ayuda="100 % = la proporción de la plantilla; al lado se ve la medida en mm."),
        # ---- Línea 1
        Param("texto", "Texto", "", unidad="", tipo="texto", grupo="Línea 1",
              ayuda=("El texto principal (por ejemplo, el rubro). Con una figura de rubro, vacío = su nombre en "
                     "mayúsculas; con un ícono o un logo hay que escribirlo.")),
        Param("fuente", "Fuente", "Anton", unidad="", tipo="opcion", opciones=list(FUENTES), grupo="Línea 1",
              ayuda="Una de las 6 fuentes del programa."),
        Param("espaciado", "Espaciado", 0, unidad="%", minimo=-10, maximo=100, grupo="Línea 1", junto=True,
              ayuda="Aire extra entre letras, en % del tamaño de la letra (vale para las dos líneas)."),
        Param("tam1", "Tamaño", 100, unidad="%", minimo=20, maximo=150, tipo="deslizador", grupo="Línea 1",
              ayuda="100 % = la proporción de la plantilla; al lado se ve el alto de las mayúsculas en mm."),
        # ---- Línea 2
        Param("texto2", "Texto (opcional)", "", unidad="", tipo="texto", grupo="Línea 2",
              ayuda="Segunda línea, por ejemplo el nombre del negocio o el teléfono. Vacía = una sola línea."),
        Param("fuente2", "Fuente", "Bebas Neue", unidad="", tipo="opcion", opciones=list(FUENTES), grupo="Línea 2",
              ayuda="Una de las 6 fuentes del programa."),
        Param("tam2", "Tamaño", 100, unidad="%", minimo=20, maximo=150, tipo="deslizador", grupo="Línea 2",
              ayuda="100 % = la proporción de la plantilla; al lado se ve el alto en mm."),
        # ---- Marco
        Param("marco", "Forma", "Rectángulo", unidad="", tipo="iconos", opciones=FORMAS, grupo="Marco",
              ayuda="Las 9 formas del cartel (las mismas de Letras para cartel)."),
        Param("marco_ancho", "Ancho", 600, minimo=100, maximo=20000, grupo="Marco",
              etiqueta_si=lambda c: idioma.marca("Diámetro") if _forma_c(c) == "Círculo" else idioma.marca("Ancho"),
              ayuda="Ancho total del cartel (en el círculo, el diámetro)."),
        Param("marco_alto", "Alto", 400, minimo=100, maximo=20000, grupo="Marco", junto=True,
              visible=lambda c: _forma_c(c) != "Círculo",
              ayuda="Alto total del cartel."),
        Param("margen", "Margen", 20, minimo=0, maximo=1000, grupo="Marco", junto=True,
              ayuda="Distancia mínima entre el borde del cartel y la figura o las letras."),
        Param("detalle", "Detalle", 0, minimo=0, maximo=5000, grupo="Marco", junto=True,
              etiqueta_si=lambda c: DETALLE_CORTO.get(_forma_c(c), idioma.marca("Detalle")),
              visible=lambda c: _forma_c(c) not in ("Círculo", "Óvalo"),
              ayuda=("Depende de la forma, igual que en Letras para cartel: radio de las esquinas, tamaño del chaflán, "
                     "alto del arco, etc. Salvo en el rectángulo, 0 = un tamaño automático.")),
        Param("agujeros", "Agujeros", "Ninguno", unidad="", tipo="opcion", opciones=AGUJEROS,
              grupo="Marco", junto=True, ayuda="Ninguno, 2 arriba (para colgar) o 4 (uno cerca de cada esquina)."),
        Param("diam_ag", "Ø agujero", 8, minimo=1, maximo=200, grupo="Marco", junto=True,
              visible=lambda c: c.get("agujeros", "Ninguno") != "Ninguno",
              ayuda="Diámetro de los agujeros de fijación."),
        Param("dist_ag", "Al borde", 15, minimo=1, maximo=1000, grupo="Marco", junto=True,
              visible=lambda c: c.get("agujeros", "Ninguno") != "Ninguno",
              ayuda="Del centro del agujero al borde del cartel."),
        # ---- Disposición y adorno
        Param("disposicion", "Disposición", "Automática", unidad="", tipo="opcion", opciones=DISPOSICION,
              grupo="Disposición y adorno",
              ayuda=("Figura arriba y el texto abajo, o la figura a la izquierda y el texto a la derecha. Automática = a "
                     "la izquierda si el cartel es bastante más ancho que alto.")),
        Param("adorno", "Adorno", "Línea con rombo", unidad="", tipo="opcion", opciones=ADORNOS,
              grupo="Disposición y adorno", junto=True,
              ayuda="Línea con un rombo en el medio, entre la figura y el texto (o entre las dos líneas), o nada."),
        # ---- Puentes
        Param("puente", "Ancho", 0, minimo=0, maximo=100, grupo="Puentes",
              ayuda="Ancho de los puentes que sostienen las islas de letras y figura (0 = 1,5 × espesor, mínimo 3 mm)."),
        Param("n_puentes", "Por isla", "Automático", unidad="", tipo="opcion", grupo="Puentes", junto=True,
              opciones=["Automático", "1", "2"],
              ayuda="Automático = 2 puentes en las islas grandes y 1 en las chicas. O fijo 1 o 2."),
    ]


class Plantilla(Generador):
    id = "cartel_figura"
    panel_derecho = ("Marco",)           # Crear pieza: el marco arriba de la vista previa
    compacto = True                      # rótulo al lado del texto y de los deslizadores
    nombre = "Cartel con figura"
    categoria = "Letras y carteles"
    descripcion = ("Cartel listo con una figura (panadería, cafetería, taller…), un ícono o tu logo: elegís la figura, "
                   "escribís el texto en una o dos líneas y ponés las medidas, y sale la chapa entera con la figura y el "
                   "texto calados con puentes y los agujeros, lista para el nesting.")
    usa_espesor = True

    def __init__(self):
        self.params = _params()
        self.notas, self.extra, self.bloqueo = [], {}, None
        self._lg = None

    # ---- licencia
    @staticmethod
    def demo_libre(crudo):
        """En la DEMO se puede agregar / exportar el cartel con la figura de la panadería o con un ícono (las demás
        figuras y el logo, PRO)."""
        return crudo.get("figura", "Panadería") in DEMO_FIGURAS

    def resumen(self, v):
        H = v["marco_ancho"] if _forma(v) == "Círculo" else v["marco_alto"]
        t = self._textos(v)[0][0]
        return (f"{idioma.trad_var(v['figura'])} «{t[:24]}{'…' if len(t) > 24 else ''}» {idioma.trad_var(_forma(v))} "
                f"{fmt(v['marco_ancho'])} × {fmt(H)}")

    def _textos(self, v):
        t1 = _texto_limpio(v["texto"])
        if not t1:
            if v["figura"] not in DIBUJOS:                 # con un ícono o un logo no hay nombre que poner
                raise ValueError(idioma.trad("Escribí el texto de la línea 1."))
            t1 = idioma.trad_var(v["figura"]).upper()
        out = [(t1, v["fuente"], v["tam1"], "l1")]
        if _texto_limpio(v["texto2"]):
            out.append((_texto_limpio(v["texto2"]), v["fuente2"], v["tam2"], "l2"))
        for t, _, _, _ in out:
            if len(t) > 80:
                raise ValueError(idioma.trad("Máximo 80 caracteres por línea."))
        return out

    # ---- figura (unidades propias, llevada a (0, 0)) y su paso a mm
    def _figura_base(self, v, W, H):
        from shapely import affinity
        if v["figura"] == "Mi logo":
            if not v["imagen"]:
                raise ValueError(idioma.trad("Elegí la imagen del logo."))
            self._lg = _logo()
            vl = dict(v, modo="Calado", marco="Rectángulo", marco_ancho=W, marco_alto=H, espejo="Normal", giro="0°")
            self._vl = vl
            return self._lg._dibujo(vl)
        self._lg = None
        if v["figura"] == "Ícono":
            if v["icono"] not in ICONOS:
                raise ValueError(idioma.trad("Elegí un ícono."))
            return senales.dibujo(v["icono"])
        G = DIBUJOS[v["figura"]]()
        x0, y0, _, _ = G.bounds
        return affinity.translate(G, -x0, -y0)

    def _figura_mm(self, G0, k, x, y):
        """Figura a la escala k con la esquina inferior izquierda en (x, y); con logo: arcos y manchas (Logo)."""
        from shapely import affinity
        G = affinity.translate(affinity.scale(G0, k, k, origin=(0, 0)), x, y)
        if self._lg is not None:
            G = self._lg._despues_de_escalar(G, self._vl)
        return G

    def _lineas(self, v, textos, A):
        """Superficies de las líneas (unidades de la fuente, en (0, 0)) con tramos de ~1 mm a la escala estimada."""
        lt = Letras()
        geos = []
        for t, f, _, _ in textos:
            upem = _fuente(f)[3]
            G0, _, _ = lt._linea(t, f, v["espaciado"], upem / 8)
            w0, h0 = G0.bounds[2], G0.bounds[3]
            s_est = max(0.5 * min((A.bounds[2] - A.bounds[0]) / w0, (A.bounds[3] - A.bounds[1]) / h0), 1e-6)
            geos.append(lt._linea(t, f, v["espaciado"], 1.0 / s_est))
        return geos

    # ---- generar
    def generar(self, v, espesor):
        from shapely.geometry import Point
        self.notas, self.extra, self.bloqueo = [], {}, None
        forma = _forma(v)
        W = v["marco_ancho"]
        H = W if forma == "Círculo" else v["marco_alto"]
        F = forma_marco(forma, W, H, v["detalle"])
        if not F.is_valid or F.is_empty:
            raise ValueError(idioma.trad("Con esas medidas el marco no se puede armar: revisá el tamaño del detalle."))
        centros = agujeros_marco(F, v["agujeros"], v["diam_ag"], v["dist_ag"])
        A = F.buffer(-v["margen"])
        for c in centros:
            A = A.difference(Point(c).buffer(v["diam_ag"] / 2 + max(v["margen"], 3)))
        if A.is_empty:
            raise ValueError(idioma.trad("No queda lugar para el dibujo: bajá el margen o los agujeros."))
        if A.geom_type != "Polygon":
            A = max(A.geoms, key=lambda g: g.area)
        textos = self._textos(v)
        G0 = self._figura_base(v, W, H)
        geos = self._lineas(v, textos, A)
        nervio = max(2 * espesor, 5.0)
        modo = disposicion(v)
        if modo == "arriba":
            arm = self._armar_arriba(v, espesor, A, G0, textos, geos, nervio)
        else:
            arm = self._armar_izquierda(v, espesor, A, G0, textos, geos, nervio)
        p = PiezaGen(idioma.trad("Cartel {v1}", v1=textos[0][0][:30]))
        p.poly([(round(x, 4), round(y, 4)) for x, y in list(F.exterior.coords)[:-1]])
        for c in centros:
            p.circle(round(c[0], 4), round(c[1], 4), v["diam_ag"] / 2)
        if arm is not None:                            # entra, pero tan chico que no sirve: igual que si no entrara
            fig_a, lin_a = arm[0], arm[1]
            if (max(fig_a.bounds[2] - fig_a.bounds[0], fig_a.bounds[3] - fig_a.bounds[1]) < FIGURA_MIN
                    or lin_a[0].bounds[3] - lin_a[0].bounds[1] < ALTO_MIN_TEXTO):
                arm = None
        if arm is None:                                # no entra: cajas en rojo y bloqueo (como Letras)
            self.bloqueo = idioma.trad("La figura y el texto no entran en el marco: bajá algún tamaño, el margen o "
                                       "agrandá el cartel.")
            ax0, ay0, ax1, ay1 = A.bounds
            p.poly([(ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1)], capa="MARCAS")
            self.notas.append("⚠ " + self.bloqueo)
            return [p]
        fig, lineas, orn, kf = arm
        return self._pieza(v, espesor, p, F, W, H, centros, fig, lineas, orn, kf, textos, geos, nervio)

    def _alto_adorno(self, v, espesor, h1):
        return (max(ADORNO_ALTO * h1, 2.4 * ADORNO_TRAZO * max(espesor, TRAZO_MIN)) if v["adorno"] != "Ninguno"
                else 0.0)

    def _resolver(self, v, espesor, A, xc, elems, tipos, gaps, w1):
        """elems[i] = (peso, ancho/alto, tope de alto, deslizador %) de cada fila de arriba hacia abajo (None en la fila
        del adorno, que toma su alto y largo de la línea 1). Busca el factor u más grande con el que todas las cajas
        apiladas entran en A con los deslizadores al 100 % (el armado de la plantilla); después cada deslizador escala
        solo su elemento (al 60 % la figura mide el 60 % y el resto queda igual; de más de 100 %, si no entra, None =
        bloqueo, como Letras). La línea 2 nunca pasa de la proporción de la plantilla respecto de la línea 1 (si la 1
        queda limitada por el ancho, la 2 baja con ella). Devuelve (u, altos, y de abajo) o None."""
        i1 = tipos.index("l1")
        i2 = tipos.index("l2") if "l2" in tipos else None
        io = tipos.index("orn") if "orn" in tipos else None

        def altos(u, con_pct=True):
            pre = [0.0] * len(tipos)
            for i, e in enumerate(elems):
                if e is not None:
                    peso, _, tope, _ = e
                    pre[i] = min(peso * u, tope) if tope is not None else peso * u
            if i2 is not None:
                pre[i2] = min(pre[i2], pre[i1] * elems[i2][0] / elems[i1][0])
            hs = [h * (e[3] / 100 if e is not None and con_pct else 1) for h, e in zip(pre, elems)]
            if io is not None:
                hs[io] = self._alto_adorno(v, espesor, hs[i1])
            return hs

        def cajas(hs):
            return [((ADORNO_LARGO * w1 * hs[i1]) if e is None else e[1] * h, h) for e, h in zip(elems, hs)]

        def entra(u, con_pct=False):
            hs = altos(u, con_pct)
            return ubicar_gaps(A, xc, cajas(hs), gaps(hs))

        _, ay0, _, ay1 = A.bounds
        lo, hi = 0.0, (ay1 - ay0) / max(sum(e[0] for e in elems if e is not None), 1e-9) * 3
        if entra(hi) is not None:
            lo = hi
        else:
            for _ in range(36):
                m = (lo + hi) / 2
                if entra(m) is not None:
                    lo = m
                else:
                    hi = m
        yb = entra(lo, True) if lo > 0 else None
        if yb is None:
            return None
        return lo, altos(lo), yb

    def _tope_linea(self, A, xc, w, h, pct):
        """Alto tope de la línea (o la figura): HOLGURA_TOPE × lo más grande con lo que entra sola en A."""
        k = escala_max(A, xc, [(w, h)], 0)
        return HOLGURA_TOPE * h * k if k > 0 else None

    def _armar_arriba(self, v, espesor, A, G0, textos, geos, nervio):
        xc = (A.bounds[0] + A.bounds[2]) / 2
        P = PESOS["arriba"]
        gw, gh = G0.bounds[2], G0.bounds[3]
        tf = self._tope_linea(A, xc, gw, gh, v["tam_fig"])      # la figura tampoco pasa de lo que entra sola
        if tf is None:
            return None
        elems = [(P["fig"], gw / gh, tf, v["tam_fig"])]
        tipos = ["fig"]
        hay_orn = v["adorno"] != "Ninguno"
        if hay_orn:
            elems.append(None)                          # se completa con el alto de la línea 1 (ver altos())
            tipos.append("orn")
        for (t, f, pct, cl), (G, _, _) in zip(textos, geos):
            w, h = G.bounds[2], G.bounds[3]
            tope = self._tope_linea(A, xc, w, h, pct)
            if tope is None:
                return None
            elems.append((P[cl], w / h, tope, pct))
            tipos.append(cl)
        i1 = tipos.index("l1")
        w1 = geos[0][0].bounds[2] / geos[0][0].bounds[3]   # ancho / alto de la línea 1

        def gaps(hs):
            out = []
            for a, b, ha, hb in zip(tipos, tipos[1:], hs, hs[1:]):
                if "fig" in (a, b):
                    out.append(max(nervio, 0.10 * hs[0]))
                elif "orn" in (a, b):
                    out.append(max(nervio, 0.35 * hs[i1]))
                else:
                    out.append(max(nervio, GAP_LINEAS * min(ha, hb)))
            return out

        res = self._resolver(v, espesor, A, xc, elems, tipos, gaps, w1)
        if res is None:
            return None
        _, hs, yb = res
        y = yb + sum(hs) + sum(gaps(hs))
        fig, lineas, orn, kf = None, [], None, None
        from shapely import affinity
        for tipo, h, g in zip(tipos, hs, gaps(hs) + [0]):
            if tipo == "fig":
                kf = h / gh
                fig = self._figura_mm(G0, kf, xc - gw * kf / 2, y - h)
            elif tipo == "orn":
                L = ADORNO_LARGO * w1 * hs[i1]
                O = adorno(L, h, espesor)
                orn = affinity.translate(O, xc - L / 2, y - h + (h - O.bounds[3]) / 2)
            else:
                G = geos[0 if tipo == "l1" else 1][0]
                k = h / G.bounds[3]
                lineas.append(affinity.translate(affinity.scale(G, k, k, origin=(0, 0)), xc - G.bounds[2] * k / 2,
                                                 y - h))
            y -= h + g
        return fig, lineas, orn, kf

    def _armar_izquierda(self, v, espesor, A, G0, textos, geos, nervio):
        """Figura en una columna a la izquierda; a la derecha, las líneas con el adorno entre la 1 y la 2 (o debajo
        de la 1). Se prueban varios anchos de columna y gana el que deja el texto más grande con la figura entera."""
        from shapely import affinity
        from shapely.geometry import box
        from shapely.prepared import prep
        ax0, ay0, ax1, ay1 = A.bounds
        aw = ax1 - ax0
        gw, gh = G0.bounds[2], G0.bounds[3]
        mejor = None
        for fr in [COLUMNA[0] + (COLUMNA[1] - COLUMNA[0]) * i / 5 for i in range(6)]:
            xs = ax0 + fr * aw
            Z1 = A.intersection(box(ax0, ay0, xs - nervio / 2, ay1))
            Z2 = A.intersection(box(xs + nervio / 2, ay0, ax1, ay1))
            if Z1.is_empty or Z2.is_empty:
                continue
            Z1 = Z1 if Z1.geom_type == "Polygon" else max(Z1.geoms, key=lambda g: g.area)
            Z2 = Z2 if Z2.geom_type == "Polygon" else max(Z2.geoms, key=lambda g: g.area)
            # figura: lo más grande que entra en la columna, centrada (bisección como Íconos con marco)
            PZ = prep(Z1)
            zx0, zy0, zx1, zy1 = Z1.bounds
            cx, cy = (zx0 + zx1) / 2, (zy0 + zy1) / 2

            def caja(k):
                return box(cx - gw * k / 2, cy - gh * k / 2, cx + gw * k / 2, cy + gh * k / 2)

            hi = min((zx1 - zx0) / gw, (zy1 - zy0) / gh)
            lo = 0.0
            if PZ.contains(caja(hi)):
                lo = hi
            else:
                for _ in range(30):
                    m = (lo + hi) / 2
                    if PZ.contains(caja(m)):
                        lo = m
                    else:
                        hi = m
            if lo <= 0:
                continue
            kf = lo * min(v["tam_fig"], 100) / 100         # a la izquierda, 100 % = la columna entera (no la pasa)
            # texto en la zona derecha
            xc = (Z2.bounds[0] + Z2.bounds[2]) / 2
            P = PESOS["izquierda"]
            tipos, elems = [], []
            for (t, f, pct, cl), (G, _, _) in zip(textos, geos):
                w, h = G.bounds[2], G.bounds[3]
                tope = self._tope_linea(Z2, xc, w, h, pct)
                if tope is None:
                    break
                tipos.append(cl)
                elems.append((P[cl], w / h, tope, pct))
            else:
                if v["adorno"] != "Ninguno":
                    tipos.insert(1, "orn")
                    elems.insert(1, None)
                i1 = tipos.index("l1")
                w1 = geos[0][0].bounds[2] / geos[0][0].bounds[3]

                def gaps(hs, tipos=tipos, i1=i1):
                    out = []
                    for a, b, ha, hb in zip(tipos, tipos[1:], hs, hs[1:]):
                        if "orn" in (a, b):
                            out.append(max(nervio, 0.35 * hs[i1]))
                        else:
                            out.append(max(nervio, GAP_LINEAS * min(ha, hb)))
                    return out

                res = self._resolver(v, espesor, Z2, xc, elems, tipos, gaps, w1)
                if res is not None:
                    _, hs, yb = res
                    nota = hs[i1]                              # gana el de la línea 1 más alta
                    if mejor is None or nota > mejor[0] + 1e-6:
                        mejor = (nota, kf, cx, cy, xc, tipos, hs, yb, gaps, w1, i1)
        if mejor is None:
            return None
        _, kf, cx, cy, xc, tipos, hs, yb, gaps, w1, i1 = mejor
        fig = self._figura_mm(G0, kf, cx - gw * kf / 2, cy - gh * kf / 2)
        y = yb + sum(hs) + sum(gaps(hs))
        lineas, orn = [], None
        for tipo, h, g in zip(tipos, hs, gaps(hs) + [0]):
            if tipo == "orn":
                L = ADORNO_LARGO * w1 * hs[i1]
                O = adorno(L, h, espesor)
                orn = affinity.translate(O, xc - L / 2, y - h + (h - O.bounds[3]) / 2)
            else:
                G = geos[0 if tipo == "l1" else 1][0]
                k = h / G.bounds[3]
                lineas.append(affinity.translate(affinity.scale(G, k, k, origin=(0, 0)), xc - G.bounds[2] * k / 2,
                                                 y - h))
            y -= h + g
        return fig, lineas, orn, kf

    def _pieza(self, v, espesor, p, F, W, H, centros, fig, lineas, orn, kf, textos, geos, nervio):
        from shapely.geometry import Point, box
        from shapely.ops import unary_union
        from .senales import _fino
        L = unary_union(lineas)
        todo = unary_union([g for g in (fig, L, orn) if g is not None and not g.is_empty])
        wp = v["puente"] if v["puente"] > 0 else max(1.5 * espesor, PUENTE_MIN)
        if v["figura"] == "Ícono":
            figura_calada, n_fig = senales.calado_pictograma(fig, v["icono"], wp, v["n_puentes"])
            resto = L if orn is None else L.union(orn)
            polis, n_p, sin = con_puentes(resto, wp, v["n_puentes"])
            polis = figura_calada + polis
            n_p += n_fig
        else:
            polis, n_p, sin = con_puentes(todo, wp, v["n_puentes"])
        if self._lg is None:
            chapa = F.difference(unary_union([Point(c).buffer(v["diam_ag"] / 2) for c in centros])) if centros else F
            senales.verificar_calado(polis, sin, chapa)
        for q in sorted(polis, key=lambda q: (q.bounds[0], q.bounds[1])):
            p.poly([(round(x, 4), round(y, 4)) for x, y in list(q.exterior.coords)[:-1]])
            for r in q.interiors:
                p.poly([(round(x, 4), round(y, 4)) for x, y in list(r.coords)[:-1]])
        # junto a los deslizadores: medidas en mm
        fx0, fy0, fx1, fy1 = fig.bounds
        self.extra["tam_fig"] = f"{fmt(fx1 - fx0)} × {fmt(fy1 - fy0)} mm"
        datos = [idioma.trad("Marco {W} × {H} mm", W=fmt(W), H=fmt(H)),
                 idioma.trad("figura {a} × {b} mm", a=fmt(fx1 - fx0), b=fmt(fy1 - fy0))]
        for i, ((t, _, _, cl), (_, _, may), q) in enumerate(zip(textos, geos, lineas), 1):
            alto = q.bounds[3] - q.bounds[1]
            k = alto / geos[i - 1][0].bounds[3]
            con_may = may and any(c.isupper() or c.isdigit() for c in t)
            m = fmt(may * k) if con_may else fmt(alto)
            self.extra[f"tam{i}"] = f"{m} mm"
            datos.append(idioma.trad("línea {i}: mayúsculas {m} mm", i=i, m=m) if con_may
                         else idioma.trad("línea {i}: alto {m} mm", i=i, m=m))
        datos.append(idioma.trad_n("{n} puente de {w} mm", "{n} puentes de {w} mm", n_p, w=fmt(wp)) if n_p
                     else idioma.trad("sin islas (no lleva puentes)"))
        self.notas.append(" · ".join(datos))
        # avisos
        faltan = sorted({c for _, falt, _ in geos for c in falt})
        if faltan:
            self.notas.append(idioma.trad("⚠ La fuente no tiene: {v1} (se dejó el espacio).", v1=" ".join(faltan)))
        if sin:
            self.notas.append(idioma.trad("⚠ {sin} isla(s) quedaron sin puente: revisalas en el CAD.", sin=sin))
        if self._lg is not None:
            self.notas.extend(getattr(self._lg, "_avisos_logo", []))
        t_min = max(espesor, TRAZO_MIN)
        if _fino(todo, t_min).area > 0.02 * todo.area:
            self.notas.append(idioma.trad("⚠ Hay partes del dibujo o de las letras de menos de {t_min} mm: la plasma "
                                          "puede no resolverlas. Agrandá el cartel o el tamaño.", t_min=fmt(t_min)))
        x0, y0, x1, y1 = fig.bounds
        chapa = box(x0 - 2 * nervio, y0 - 2 * nervio, x1 + 2 * nervio, y1 + 2 * nervio).difference(fig)
        if _fino(chapa, 0.95 * nervio).area > 0.01 * max(fig.area, 1e-9):
            self.notas.append(idioma.trad("⚠ La chapa entre partes de la figura queda de menos de {nervio} mm (2 × "
                                          "espesor, mínimo 5): puede deformarse o cortarse. Agrandá la figura.",
                                          nervio=fmt(nervio)))
        if not F.buffer(-0.01).contains(todo):
            self.notas.append(idioma.trad("⚠ El dibujo toca el borde del marco."))
        if any(Point(c).buffer(v["diam_ag"] / 2).intersects(todo) for c in centros):
            self.notas.append(idioma.trad("⚠ Un agujero pisa el dibujo."))
        if wp < espesor:
            self.notas.append(idioma.trad("⚠ El puente ({wp} mm) es más fino que la chapa ({espesor} mm): puede "
                                          "deformarse o cortarse.", wp=fmt(wp), espesor=fmt(espesor)))
        self.figura, self.lineas, self.adorno = fig, lineas, orn     # para las pruebas
        return [p]

    # ---- dibujos de la interfaz
    def icono_opcion(self, clave, opcion, cv, w, h):
        if clave == "figura":
            if opcion in DIBUJOS:
                senales.dibujar(cv, DIBUJOS[opcion](), w, h)
            return
        if clave == "icono":
            senales.dibujar(cv, senales.dibujo(opcion), w, h)
            return
        if clave == "marco":
            Letras().icono_opcion(clave, opcion, cv, w, h)
            return
        self._logo_ui().icono_opcion(clave, opcion, cv, w, h)

    @staticmethod
    def estilo_opcion(clave, opcion):
        """La ventana muestra los selectores de ícono e imagen como botones sobre las figuras."""
        return "accion" if clave == "figura" and opcion in ACCIONES else ""

    def _logo_ui(self):
        if getattr(self, "_lgui", None) is None:
            self._lgui = _logo()
        return self._lgui

    def preparar_iconos(self, crudo):
        """Prepara las muestras de color de la imagen del logo."""
        self._logo_ui().preparar_iconos(crudo)

    @staticmethod
    def abre_emergente(clave, opcion):
        """«Elegir ícono» abre la ventanita con los 28 íconos."""
        return "icono" if clave == "figura" and opcion == "Ícono" else None

    @staticmethod
    def grupos_opcion(clave):
        if clave == "icono":
            return [(g, list(d)) for g, d in senales.GRUPOS.items()]
        return None

    def opcion_visible(self, clave, opcion, crudo):
        if clave == "color":
            return self._logo_ui().opcion_visible(clave, opcion, crudo)
        return True

    @staticmethod
    def cargar_archivo(ruta):
        from .logo import cargar_imagen
        return cargar_imagen(ruta)

    @staticmethod
    def texto_imagen(payload):
        from .logo import Logo
        return Logo.texto_imagen(payload)

    def icono(self, cv, w, h):
        senales.dibujar(cv, DIBUJOS["Panadería"](), w, h)


def ubicar_gaps(A, xc, tams, gaps):
    """Como letras.ubicar, pero con un hueco propio entre cada par de cajas (gaps[i] = entre la i y la i + 1).
    Devuelve la y de abajo del bloque o None."""
    from shapely.geometry import box
    from shapely.prepared import prep
    PA = prep(A)
    _, ay0, _, ay1 = A.bounds
    alto = sum(h for _, h in tams) + sum(gaps)
    if alto > ay1 - ay0:
        return None
    n = 120
    buenos = []
    for i in range(n + 1):
        yb = ay0 + (ay1 - ay0 - alto) * i / n
        y, ok = yb + alto, True
        for j, (w, h) in enumerate(tams):
            if not PA.contains(box(xc - w / 2, y - h, xc + w / 2, y)):
                ok = False
                break
            y -= h + (gaps[j] if j < len(gaps) else 0)
        buenos.append(yb if ok else None)
    tramos, act = [], []
    for b in buenos:
        if b is None:
            if act:
                tramos.append(act)
            act = []
        else:
            act.append(b)
    if act:
        tramos.append(act)
    if not tramos:
        return None
    t = max(tramos, key=len)
    return (t[0] + t[-1]) / 2


GENERADORES = [Plantilla()]
