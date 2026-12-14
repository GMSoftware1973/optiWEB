"""Logo / imagen → pieza para cortar (categoría «Letras y carteles»).

El cliente manda el logo en PNG o JPG: no hace falta hoja de calibración (la foto la necesita porque mide algo físico;
la imagen es plana). La medida la pone el usuario: el lado más largo en mm, o el cartel con el deslizador, igual que
los íconos. Después del contorno, todo es lo de «Íconos» (`senales.Iconos`): calado con puentes (sin marco solo DXF,
con marco las 9 formas + agujeros) o silueta con las partes unidas, espejo, giro y avisos de mínimos.

Separar el dibujo del fondo (decisión de Max, 19-nov: no pedir la imagen en blanco y negro):
  - Todo menos el fondo (por defecto): fondo = lo transparente del PNG o, si no hay, el color de los bordes de la
    imagen; se corta todo lo que se aparta de ese color más que la tolerancia.
  - Un color: los colores principales del logo (k-medias en Lab, hasta 6) como muestras para elegir; se corta lo que
    está a menos de la tolerancia de ese color.
  - Claro / oscuro: umbral de Otsu + ajuste sobre el gris (escaneos, fotos de un dibujo); «Invertir» corta lo claro.

Contorno: la imagen se agranda (Lanczos) hasta ~1400 px de lado para aprovechar el borde suavizado del original, la
máscara se recorre con OpenCV (contornos exteriores + huecos), se suaviza (gaussiana circular, `foto.suavizar`) y se
simplifica (Douglas-Peucker). No se usa el ajuste a rectas y arcos de «Desde foto»: está pensado para piezas mecánicas
(esquinas vivas, radios) y un logo tiene curvas libres; las curvas pasan a arcos al exportar como en toda pieza
(`dxf_salida.simplificar`).

La imagen va GUARDADA en los parámetros («nombre|PNG base64», máx. 1600 px de lado): viaja con la pieza dentro del
.nesting y el ✎ la vuelve a abrir aunque el archivo original ya no esté (decisión de Max).
"""
import base64
import copy
import hashlib
import io
import math
import os

import numpy as np

import idioma
import tema as TEMA
from .base import Param, fmt
from .letras import _poligonos
from .senales import Iconos, _params, dibujar
from . import edicion_logo, separacion_logo

LADO_GUARDADO = 1600        # px: lado máximo de la imagen guardada en la pieza
TOPE_GUARDADO = 2_500_000   # caracteres: si el PNG en base64 pasa esto, se guarda a 1000 px
LADO_TRABAJO = 1400         # px: la imagen chica se agranda hasta acá para sacar el contorno
MAX_COLORES = 6
MM_POR_PX_AVISO = 1.0       # más de 1 mm por píxel del original: aviso de poca resolución (estimado, ajustable)
# Topes para que una foto, un degradé o un medio tono no cuelguen la ventana (el cálculo corre en el hilo de la
# interfaz). Medidos en la nube (Linux, ver CLAUDE.md): con los topes el peor caso queda en pocos segundos.
TOPE_CONTORNOS = 1000       # manchas + huecos que quedan después de «Quitar manchas»: más = error con mensaje
TOPE_PARTES_SILUETA = 150   # partes sueltas a unir en «Silueta»: más = error (unirlas es lento y no tiene sentido)
SEPARAR = idioma.marcas(["Todo menos el fondo", "Un color", "Claro / oscuro"])     # valores guardados (español)
ESCALA = idioma.marcas(["Tamaño", "Ancho", "Alto"])
SEPARACION = idioma.marcas(["Como está", "Corregir separación"])
EXTENSIONES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")


# ------------------------------------------------------------------ guardar / leer la imagen
def cargar_imagen(ruta):
    """Archivo de imagen → texto «nombre|PNG en base64» para guardar en la pieza (máx. LADO_GUARDADO px)."""
    from PIL import Image, ImageOps
    try:
        im = Image.open(ruta)
        im.load()
    except Exception as e:
        raise ValueError(idioma.trad("No se pudo abrir la imagen:\n{e}", e=e))
    im = ImageOps.exif_transpose(im)
    im = im.convert("RGBA") if ("A" in im.getbands() or im.mode == "P") else im.convert("RGB")
    nombre = os.path.splitext(os.path.basename(ruta))[0].replace("|", " ")
    for lado in (LADO_GUARDADO, 1000):
        j = im.copy()
        if max(j.size) > lado:
            j.thumbnail((lado, lado), Image.LANCZOS)
        buf = io.BytesIO()
        j.save(buf, "PNG", optimize=True)
        datos = base64.b64encode(buf.getvalue()).decode("ascii")
        if len(datos) <= TOPE_GUARDADO:
            break
    return f"{nombre}|{datos}"


def nombre_de(payload):
    return payload.split("|", 1)[0] if payload and "|" in payload else ""


_CACHE = {}


def _memo(clave, fn):
    if clave not in _CACHE:
        if len(_CACHE) > 24:
            _CACHE.clear()
        _CACHE[clave] = fn()
    return _CACHE[clave]


def _huella(payload):
    return hashlib.sha1(payload.encode("ascii", "ignore")).hexdigest()


def imagen(payload):
    """(rgb uint8 HxWx3 sobre blanco, alfa HxW o None, tamaño original (w, h)) de la imagen guardada."""
    def leer():
        from PIL import Image
        if not payload or "|" not in payload:
            raise ValueError(idioma.trad("Elegí una imagen (PNG o JPG)."))
        try:
            im = Image.open(io.BytesIO(base64.b64decode(payload.split("|", 1)[1])))
            im.load()
        except Exception:
            raise ValueError(idioma.trad("La imagen guardada está dañada: elegila de nuevo."))
        orig = im.size
        rgba = np.asarray(im.convert("RGBA")).astype(np.float32)
        a = rgba[:, :, 3] / 255.0
        rgb = (rgba[:, :, :3] * a[:, :, None] + 255.0 * (1 - a[:, :, None])).astype(np.uint8)
        alfa = rgba[:, :, 3].astype(np.uint8) if (a < 0.98).mean() > 0.005 else None
        return rgb, alfa, orig
    return _memo(("img", _huella(payload)), leer)


def _lab(rgb):
    import cv2
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)


def _fondo_lab(rgb):
    """Color del fondo = mediana de los bordes de la imagen (2 px)."""
    lab = _lab(rgb)
    b = np.concatenate([lab[:2].reshape(-1, 3), lab[-2:].reshape(-1, 3), lab[:, :2].reshape(-1, 3),
                        lab[:, -2:].reshape(-1, 3)])
    return np.median(b, axis=0)


def paleta(payload):
    """Colores principales del dibujo (sin el fondo): [(rgb, fracción)], de más a menos superficie (máx. 6)."""
    def calcular():
        import cv2
        rgb, alfa, _ = imagen(payload)
        lab = _lab(rgb).reshape(-1, 3)
        no_fondo = (alfa.reshape(-1) >= 128) if alfa is not None else \
            (np.linalg.norm(lab - _fondo_lab(rgb), axis=1) > 25)
        X = lab[no_fondo]
        if len(X) < 20:
            return []
        rng = np.random.default_rng(0)
        if len(X) > 20000:
            X = X[rng.choice(len(X), 20000, replace=False)]
        k = min(MAX_COLORES, len(X))
        cv2.setRNGSeed(0)
        _, et, cen = cv2.kmeans(X, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5), 3,
                                cv2.KMEANS_PP_CENTERS)
        cuenta = np.bincount(et.reshape(-1), minlength=k).astype(float)
        grupos = []                                  # se juntan los centros parecidos (bordes suavizados, JPG)
        for i in np.argsort(-cuenta):
            for gr in grupos:
                if np.linalg.norm(cen[i] - gr[0]) < 18:
                    gr[1] += cuenta[i]
                    break
            else:
                grupos.append([cen[i].copy(), cuenta[i]])
        tot = sum(g[1] for g in grupos)
        out = []
        for c, n in sorted(grupos, key=lambda g: -g[1]):
            if n / tot < 0.025:                       # menos = halos del JPG / bordes suavizados
                continue
            px = cv2.cvtColor(np.clip(c, 0, 255).astype(np.uint8).reshape(1, 1, 3), cv2.COLOR_LAB2RGB)[0, 0]
            out.append((tuple(int(x) for x in px), n / tot, c))
        return out[:MAX_COLORES]
    return _memo(("pal", _huella(payload)), calcular)


def mascara(payload, separar, color=1, tolerancia=0, ajuste=0, invertir=False):
    """(máscara uint8 0/1 en la imagen agrandada, factor de agrandado, distancia de color usada o None).
    tolerancia 0 = automática: el borde a mitad de camino entre el color del dibujo y lo que lo rodea (como el umbral
    de Otsu en claro / oscuro), así el contorno no engorda ni adelgaza con el borde suavizado de la imagen."""
    def calcular():
        import cv2
        from PIL import Image
        rgb, alfa, _ = imagen(payload)
        h, w = rgb.shape[:2]
        f = max(1.0, min(4.0, LADO_TRABAJO / max(h, w)))
        if f > 1.0:                                   # agrandar: el borde suavizado del original da un contorno fino
            W, H = int(round(w * f)), int(round(h * f))
            rgb2 = np.asarray(Image.fromarray(rgb).resize((W, H), Image.LANCZOS))
            alfa2 = None if alfa is None else np.asarray(Image.fromarray(alfa).resize((W, H), Image.LANCZOS))
        else:
            rgb2, alfa2 = rgb, alfa
        usada = None
        if separar == "Claro / oscuro":
            gris = cv2.cvtColor(rgb2, cv2.COLOR_RGB2GRAY)
            otsu, _ = cv2.threshold(gris, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            m = gris < np.clip(otsu + ajuste, 1, 254)
            if invertir:
                m = ~m
            if alfa2 is not None:
                m &= alfa2 >= 128
        elif separar == "Un color":
            pal = paleta(payload)
            if not pal:
                raise ValueError(idioma.trad("No se encontraron colores en la imagen."))
            k = min(max(int(color), 1), len(pal)) - 1
            c = pal[k][2]
            usada = tolerancia
            if tolerancia <= 0:                       # la mitad de la distancia al color más cercano (u el fondo)
                otros = [q[2] for i, q in enumerate(pal) if i != k]
                if alfa2 is None:
                    otros.append(_fondo_lab(rgb2))
                usada = max(8.0, 0.5 * min(np.linalg.norm(c - o) for o in otros)) if otros else 40.0
            m = np.linalg.norm(_lab(rgb2) - c, axis=2) < usada
            if alfa2 is not None:
                m &= alfa2 >= 128
        else:
            if alfa2 is not None:
                m = alfa2 >= 128
            else:
                D = np.linalg.norm(_lab(rgb2) - _fondo_lab(rgb2), axis=2)
                usada = tolerancia
                if tolerancia <= 0:                   # la mitad del contraste típico del dibujo con el fondo
                    dd = D[D > 20]
                    usada = max(12.0, 0.5 * float(np.percentile(dd, 90))) if dd.size else 20.0
                m = D > usada
        return m.astype(np.uint8), f, usada
    return _memo(("m", _huella(payload), separar, int(color), round(float(tolerancia), 2), round(float(ajuste), 2),
                  bool(invertir)), calcular)


def contornos(mask, suavizado, f, min_px=0.0):
    """Máscara → superficie shapely en píxeles de la imagen agrandada (y hacia arriba), suavizada y simplificada.
    min_px = superficie (px²) por debajo de la cual una mancha o un hueco seguro se descarta después con «Quitar
    manchas» (cota por lo bajo, ver Logo._min_px): se descartan acá, antes de armar la geometría, que es lo lento.
    Si aun así quedan más de TOPE_CONTORNOS, ValueError con el mensaje para el usuario (sin calcular nada)."""
    import cv2
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from foto import suavizar
    H = mask.shape[0]
    cs, jer = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if jer is None or not len(cs):
        return None, 0
    jer = jer[0]
    if min_px > 0:
        # El filtro exacto (en mm, sobre el polígono final) sigue en Logo._despues_de_escalar; acá solo se sacan los
        # que seguro no pasan: mancha = área + medio píxel de borde (el «buffer(0,5)» de abajo) + 1 < 0,8 × mínimo;
        # hueco = área del contorno (el hueco final es más chico) < 0,8 × mínimo.
        lim = 0.8 * min_px
        vale = [cv2.contourArea(c) + 0.5 * cv2.arcLength(c, True) + 1 >= lim if jer[i][3] == -1
                else cv2.contourArea(c) >= lim for i, c in enumerate(cs)]
    else:
        vale = [True] * len(cs)
    n_vale = sum(1 for i in range(len(cs)) if vale[i] and (jer[i][3] == -1 or vale[jer[i][3]]))
    if n_vale > TOPE_CONTORNOS:
        raise ValueError(idioma.trad("La imagen tiene demasiadas manchas para cortar ({n_vale}; máx. {TOPE_CONTORNOS}): parece una foto, un degradé o una trama. Subí «Quitar manchas», probá «Claro / oscuro» o limpiala en un editor.", n_vale=n_vale, TOPE_CONTORNOS=TOPE_CONTORNOS))
    sigma = suavizado * max(mask.shape) / 1000.0

    def puntos(c):
        P = c.reshape(-1, 2).astype(float)
        if len(P) >= 8 and sigma > 0:
            P = suavizar(P, sigma)
        P[:, 1] = H - P[:, 1]
        return P

    polis = []
    for i, c in enumerate(cs):
        if jer[i][3] != -1 or len(c) < 3 or not vale[i]:   # solo los exteriores (los huecos van con su exterior)
            continue
        huecos, j = [], jer[i][2]
        while j != -1:
            if len(cs[j]) >= 3 and vale[j]:
                huecos.append(puntos(cs[j]))
            j = jer[j][0]
        try:
            q = Polygon(puntos(c), [h for h in huecos if len(h) >= 3]).buffer(0)
        except Exception:
            continue
        if not q.is_empty:
            polis.append(q)
    if not polis:
        return None, 0
    # los contornos de OpenCV pasan por el centro de los píxeles del borde: medio píxel hacia afuera
    G = unary_union(polis).buffer(0.5, join_style=2).simplify(0.3, preserve_topology=True).buffer(0)
    return G, len(cs)


TOL_LOGO = (0.05, 0.25)     # mm: desvío al llevar el contorno a rectas y arcos = medio píxel del original, entre estos


def _anillo_arcos(P, tol):
    """Contorno (mm) → puntos que caen exactamente sobre rectas y arcos (desvío ≤ tol). Al exportar,
    dxf_salida.simplificar (0,02 mm) los reconoce como arcos: muchos menos tramos para AutoCAD / FastNest."""
    import math
    from ezdxf.math import bulge_to_arc
    from dxf_salida import ajustar_arcos
    tramos = ajustar_arcos(P, True, tol)
    out = []
    for i, (x, y, b) in enumerate(tramos):
        q = tramos[(i + 1) % len(tramos)]
        out.append((x, y))
        if abs(b) > 1e-9:
            c, _, _, r = bulge_to_arc((x, y), (q[0], q[1]), b)
            th = 4 * math.atan(b)                      # barrido con signo (+ = antihorario)
            a0 = math.atan2(y - c[1], x - c[0])
            paso = 2 * math.acos(max(-1.0, 1 - 0.004 / max(r, 1e-6)))       # cuerda a ≤ 0,004 mm del arco
            n = max(2, int(math.ceil(abs(th) / max(paso, 1e-3))))
            out.extend((c[0] + r * math.cos(a0 + th * k / n), c[1] + r * math.sin(a0 + th * k / n))
                       for k in range(1, n))
    return out


def a_arcos(G, tol):
    """Toda la superficie con sus contornos llevados a rectas y arcos (ver _anillo_arcos)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    polis = []
    for q in _poligonos(G):
        try:
            ext = _anillo_arcos(list(q.exterior.coords)[:-1], tol)
            hue = [_anillo_arcos(list(r.coords)[:-1], tol) for r in q.interiors]
            n = Polygon(ext, [h for h in hue if len(h) >= 3]).buffer(0)
            polis.append(n if not n.is_empty else q)
        except Exception:
            polis.append(q)
    return unary_union(polis).buffer(0) if polis else G


def figura_muestra():
    """Dibujo de muestra («imagen»: sol y montañas) para la miniatura y la imagen del catálogo."""
    from .senales import _C, _P, _U
    return _U(_C(70, 72, 12), _P([(0, 0), (34, 52), (52, 26), (66, 44), (100, 0)], 2))


def _con_marco(c):
    return c.get("modo", "Calado") == "Calado" and c.get("marco", "Ninguno") != "Ninguno"


class Logo(Iconos):
    """Logo o imagen del cliente → calado (con puentes) o silueta, con o sin cartel. PRO (la DEMO ve la vista previa)."""
    id = "logo"
    nombre = "Logo / imagen"
    categoria = "Letras y carteles"
    prefijo = "Logo"
    descripcion = ("Un logo o dibujo en PNG o JPG (como lo manda el cliente) pasa a pieza para cortar: calado en la chapa "
                   "con puentes, o silueta suelta, con o sin el cartel alrededor. La medida la ponés vos; la imagen "
                   "queda guardada en la pieza para editarla después.")

    valida_separacion_final = True

    def __init__(self):
        self.notas, self.extra, self.bloqueo = [], {}, None
        self.nombres = ["Logo"]
        self.grupo = "Logo"
        propios = [
            Param("imagen", "Imagen", "", unidad="", tipo="imagen", grupo="Imagen",
                  ayuda=("PNG, JPG, BMP o WEBP. Se guarda dentro de la pieza (hasta 1600 px de lado), así el ✎ la "
                         "vuelve a abrir aunque muevas o borres el archivo.")),
            Param("separar", "Separar", SEPARAR[0], unidad="", tipo="opcion", opciones=SEPARAR, grupo="Imagen",
                  ayuda=("Todo menos el fondo = corta todo lo que no es fondo (lo transparente del PNG o el color de los "
                         "bordes). Un color = solo el color elegido. Claro / oscuro = por brillo, para escaneos o fotos "
                         "de un dibujo.")),
            Param("color", "Color a cortar", "1", unidad="", tipo="iconos", opciones=[str(i) for i in
                                                                                      range(1, MAX_COLORES + 1)],
                  grupo="Imagen", visible=lambda c: c.get("separar") == "Un color",
                  ayuda="Los colores principales del logo, de más a menos superficie: tocá el que se corta."),
            Param("tolerancia", "Tolerancia de color", 0, unidad="", minimo=0, maximo=100, tipo="deslizador",
                  grupo="Imagen", visible=lambda c: c.get("separar", SEPARAR[0]) != "Claro / oscuro",
                  ayuda=("0 = automática: el borde queda a mitad de camino entre el dibujo y lo que lo rodea. A mano: "
                         "cuánto se puede apartar un píxel del color (o del fondo) para contarlo; más alto toma sombras "
                         "y bordes suavizados.")),
            Param("ajuste", "Ajuste del umbral", 0, unidad="", minimo=-100, maximo=100, tipo="deslizador",
                  grupo="Imagen", visible=lambda c: c.get("separar") == "Claro / oscuro",
                  ayuda="0 = automático (Otsu). Positivo toma más gris como dibujo; negativo, menos."),
            Param("invertir", "Cortar", "Lo oscuro", unidad="", tipo="opcion", opciones=["Lo oscuro", "Lo claro"], junto=True,
                  grupo="Imagen", visible=lambda c: c.get("separar") == "Claro / oscuro",
                  ayuda="Lo oscuro = dibujo oscuro sobre fondo claro (lo común). Lo claro = dibujo claro sobre oscuro."),
            Param("suavizado", "Suavizado", 2, unidad="", minimo=0, maximo=10, tipo="deslizador", grupo="Imagen",
                  ayuda=("Quita el serrucho de los píxeles. 0 = el borde tal cual; más alto redondea más las esquinas "
                         "chicas.")),
            Param("manchas", "Quitar manchas", 2, minimo=0, maximo=100, grupo="Imagen",
                  ayuda=("Manchas y huecos de menos de este lado (en mm, ya a la medida final) se descartan: ruido del "
                         "JPG, puntitos.")),
        ]
        comunes = []
        for p in _params(self.nombres)[1:]:            # todo lo de Íconos menos el selector de ícono
            q = copy.copy(p)
            if q.grupo == "Ícono":
                q.grupo = idioma.marca("Pieza")
            if q.clave in ("tam", "tam_m"):
                visible = q.visible
                q.visible = lambda c, visible=visible: c.get("eje_logo", ESCALA[0]) == ESCALA[0] and visible(c)
            comunes.append(q)
        self.params = propios + comunes + [
            Param("eje_logo", "Ajustar por", ESCALA[0], tipo="opcion", opciones=ESCALA, unidad="",
                  grupo="Escala del dibujo", ayuda="Elegí ancho o alto para fijar la medida manteniendo las proporciones."),
            Param("medida_logo", "Medida", 100, minimo=0.1, maximo=20000, grupo="Escala del dibujo",
                  visible=lambda c: c.get("eje_logo", ESCALA[0]) != ESCALA[0],
                  ayuda="Ancho o alto del dibujo en mm, según el eje elegido."),
            Param("modo_separacion", "Modo", SEPARACION[0], tipo="opcion", opciones=SEPARACION, unidad="",
                  grupo="Separación", ayuda="Como está conserva el dibujo. Corregir separación busca mover recortes independientes."),
            Param("separacion_min", "Mínima (0 = auto)", 0, minimo=0, maximo=500, grupo="Separación",
                  ayuda="Chapa mínima entre cortes. Con 0 se usa el mayor entre 5 mm y el doble del espesor."),
        ]

    def leer(self, crudo):
        v = super(Iconos, self).leer(crudo)
        v["icono"] = nombre_de(v["imagen"]) or "Logo"     # Iconos lo usa en las notas y el nombre de la pieza
        v["ajustes_margen"] = str(crudo.get("ajustes_margen", ""))
        if not math.isfinite(v["medida_logo"]) or not math.isfinite(v["separacion_min"]):
            raise ValueError(idioma.trad("Ingresá una medida válida para el dibujo y la separación."))
        return v

    @staticmethod
    def _eje_escala(v):
        eje = v.get("eje_logo", ESCALA[0])
        return None if eje == ESCALA[0] else ESCALA.index(eje) - 1

    def _factor_escala(self, v, ancho, alto, maximo=None):
        eje = self._eje_escala(v)
        if eje is None:
            return super()._factor_escala(v, ancho, alto, maximo)
        largo = (ancho, alto)[eje]
        factor = v["medida_logo"] / largo
        if maximo is not None and factor > maximo + 1e-9:
            raise ValueError(idioma.trad("La medida pedida supera los {maximo} mm que entran. Agrandá el marco o reducí la medida.",
                                          maximo=fmt(largo * maximo)))
        return factor

    @staticmethod
    def _separacion_minima(v, espesor):
        return v.get("separacion_min", 0) or max(2 * espesor, 5.0)

    def editar_margen(self, pieza, marca, v, espesor):
        return edicion_logo.AjusteLocal(pieza, marca, self._separacion_minima(v, espesor),
                                       self.solo_exportar_si(v), _con_marco(v))

    def _ajustar_calado(self, v, espesor, G, marco=None, agujeros=()):
        from shapely import affinity
        eje = self._eje_escala(v)
        if eje is not None:
            b = G.bounds
            factor = v["medida_logo"] / (b[eje + 2] - b[eje])
            G = affinity.scale(G, factor, factor, origin="center")
            if marco is not None and not separacion_logo.area_disponible(marco, agujeros, v["margen"]).covers(G):
                raise ValueError(idioma.trad("La medida del dibujo supera el espacio disponible. Agrandá el marco o reducí la medida."))
        if v.get("modo_separacion") == SEPARACION[1]:
            G = separacion_logo.corregir(G, self._separacion_minima(v, espesor), v["margen"], marco, agujeros,
                                         eje=eje)
        self._limites_logo = G.bounds
        return G

    def preparar_iconos(self, crudo):
        """La interfaz lo llama antes de dibujar las miniaturas: las muestras de color salen de la imagen actual."""
        self._payload_ui = crudo.get("imagen", "")

    def resumen(self, v):
        base = f"{idioma.trad('Logo')} {nombre_de(v['imagen'])}".strip()
        if _con_marco(v):
            alto = v["marco_ancho"] if v["marco"] == "Círculo" else v["marco_alto"]
            return f"{base} {idioma.trad_var(v['marco'])} {fmt(v['marco_ancho'])} × {fmt(alto)}"
        return f"{base} {fmt(v['tam'])} mm" + (idioma.trad(" silueta") if v["modo"] == "Silueta" else "")

    def _dibujo(self, v):
        from .senales import _transformar
        mask, f, usada = mascara(v["imagen"], v["separar"], v["color"], v["tolerancia"], v["ajuste"],
                                 v["invertir"] == "Lo claro")
        self._tol_usada = usada
        if not mask.any():
            raise ValueError(idioma.trad("No quedó nada para cortar: cambiá «Separar» o la tolerancia."))
        min_px = self._min_px(v, mask)
        clave = ("c", _huella(v["imagen"]), v["separar"], int(v["color"]), round(v["tolerancia"], 2),
                 round(v["ajuste"], 2), v["invertir"], round(v["suavizado"], 2), round(min_px, 3))
        G, n = _memo(clave, lambda: contornos(mask, v["suavizado"], f, min_px))
        if G is None or G.is_empty:
            raise ValueError(idioma.trad("No quedó nada para cortar: {v1}cambiá «Separar» o la tolerancia.", v1=idioma.trad("bajá «Quitar manchas» o ") if min_px > 0 else ""))
        x0, y0, x1, y1 = G.bounds
        self._px_orig = max(x1 - x0, y1 - y0) / f      # lado del dibujo en píxeles de la imagen original
        self._n_contornos = n
        return _transformar(G, v["espejo"], v["giro"])

    @staticmethod
    def _min_px(v, mask):
        """«Quitar manchas» pasado a px² de la imagen agrandada, POR LO BAJO, para descartar manchas antes de armar la
        geometría: el lado del dibujo nunca pasa de «Tamaño» (sin marco) ni del lado mayor del cartel (con marco), así
        los mm por píxel quedan por arriba y el mínimo en px² por abajo. Lo que queda lo filtra exacto
        _despues_de_escalar (en mm), igual que antes."""
        import math
        import cv2
        d = v.get("manchas", 0)
        if d <= 0:
            return 0.0
        _, _, w, h = cv2.boundingRect(mask)
        if max(w, h) <= 0:
            return 0.0
        if _con_marco(v):
            mm = max(v["marco_ancho"], v["marco_alto"])
        elif v.get("eje_logo", ESCALA[0]) != ESCALA[0]:
            # El otro lado puede ser mucho mayor que la medida pedida: filtrar en mm después de escalar.
            return 0.0
        else:
            mm = v["tam"]
        m = (d * max(w, h) / mm) ** 2
        if m < 1.0:
            return 0.0
        return 1.05 ** math.floor(math.log(m) / math.log(1.05))   # escalones de 5 % hacia abajo: menos recálculos

    def _despues_de_escalar(self, G, v):
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        x0, y0, x1, y1 = G.bounds
        mmpx = max(x1 - x0, y1 - y0) / max(self._px_orig, 1)
        # no se inventa precisión que la imagen no tiene: medio píxel del original (entre 0,05 y 0,25 mm)
        G = a_arcos(G, min(max(0.5 * mmpx, TOL_LOGO[0]), TOL_LOGO[1]))
        d = v.get("manchas", 0)
        if d > 0:
            limpio = []
            for q in _poligonos(G):
                if q.area < d * d:
                    continue
                limpio.append(Polygon(q.exterior, [r for r in q.interiors if Polygon(r).area >= d * d]))
            G = unary_union(limpio).buffer(0) if limpio else G
        if v.get("modo") == "Silueta":
            n_partes = len(_poligonos(G))
            if n_partes > TOPE_PARTES_SILUETA:
                raise ValueError(idioma.trad("En «Silueta» habría que unir {n_partes} partes sueltas (máx. {TOPE_PARTES_SILUETA}): usá «Calado» o subí «Quitar manchas».", n_partes=n_partes, TOPE_PARTES_SILUETA=TOPE_PARTES_SILUETA))
        x0, y0, x1, y1 = G.bounds
        mmpx = max(x1 - x0, y1 - y0) / max(self._px_orig, 1)
        self._avisos_logo = []
        if mmpx > MM_POR_PX_AVISO:
            self._avisos_logo.append(idioma.trad("⚠ La imagen tiene poca resolución para esta medida ({mmpx} mm por píxel): los bordes pueden salir redondeados. Conseguí una imagen más grande.", mmpx=fmt(mmpx)))
        if self._n_contornos > 1500:
            self._avisos_logo.append(idioma.trad("⚠ La imagen tiene muchísimas manchas (¿una foto o un degradé?): subí «Quitar manchas» o limpiala en un editor."))
        return G

    def generar(self, v, espesor):
        self._avisos_logo, self._tol_usada = [], None
        self.marcas_separacion = []
        piezas = super().generar(v, espesor)
        self.notas.extend(self._avisos_logo)
        pieza = piezas[0]
        if v["modo"] == "Silueta":
            self._ajustar_silueta(pieza, v, espesor)
        con_marco = _con_marco(v)
        ajustes = v.get("ajustes_margen", "")
        if ajustes:
            pieza, pendientes = edicion_logo.restaurar(pieza, ajustes, con_marco)
            piezas[0] = pieza
            if pendientes:
                self.bloqueo = idioma.trad("Hay ajustes de margen de otro contorno. Recuperá la configuración original o deshacé esos ajustes.")
        limites = self._limites_logo if con_marco else pieza.limites()
        if con_marco and ajustes:
            recortes = [datos[0] for _, tipo, datos in pieza.ents[1:] if tipo == "poly"]
            if recortes:
                xy = np.concatenate(recortes)
                limites = (*xy.min(axis=0), *xy.max(axis=0))
        x0, y0, x1, y1 = limites
        minimo = self._separacion_minima(v, espesor)
        self.extra["medida_dibujo"] = idioma.trad("Dibujo {ancho} × {alto} mm · Separación mínima {minimo} mm",
                                                  ancho=fmt(x1 - x0), alto=fmt(y1 - y0), minimo=fmt(minimo))
        self.marcas_separacion = separacion_logo.revisar(pieza, minimo, self.solo_exportar_si(v))
        if self.marcas_separacion:
            self.notas.append(idioma.trad("⚠ Tocá una marca roja para ajustar el margen de ese tramo."))
            if v.get("modo_separacion") == SEPARACION[1] and not self.bloqueo:
                self.bloqueo = idioma.trad("Quedan zonas sin corregir. Ajustá el dibujo o elegí «Como está».")
        if v["tolerancia"] <= 0:
            self.extra["tolerancia"] = idioma.trad("automática") + (f" ({fmt(round(self._tol_usada))})"
                                                       if self._tol_usada is not None else "")
        return piezas

    def _ajustar_silueta(self, pieza, v, espesor):
        """Da la medida a la silueta terminada y permite mover sus huecos dentro del exterior."""
        from shapely.geometry import MultiPolygon, Polygon
        eje = self._eje_escala(v)
        if eje is not None:
            b = pieza.limites()
            factor = v["medida_logo"] / (b[eje + 2] - b[eje])
            pieza.ents = [(capa, tipo, ([(round(x * factor, 4), round(y * factor, 4)) for x, y in pts], cerrado))
                          for capa, tipo, (pts, cerrado) in pieza.ents]
        if v.get("modo_separacion") == SEPARACION[1] and len(pieza.ents) > 1:
            marco, *huecos = [Polygon(datos[0]) for _, _, datos in pieza.ents]
            G = MultiPolygon(huecos)
            corregidos = separacion_logo.corregir(G, self._separacion_minima(v, espesor), 0, marco, ())
            if corregidos is not G:
                pieza.ents = pieza.ents[:1]
                for p in _poligonos(corregidos):
                    pieza.poly([(round(x, 4), round(y, 4)) for x, y in list(p.exterior.coords)[:-1]])

    # ---- dibujos de la interfaz
    def icono_opcion(self, clave, opcion, cv, w, h):
        if clave == "color":
            pal = paleta(getattr(self, "_payload_ui", "")) if getattr(self, "_payload_ui", "") else []
            k = int(opcion) - 1
            if k < len(pal):
                r, g, b = pal[k][0]
                cv.create_rectangle(6, 6, w - 6, h - 6, fill=f"#{r:02x}{g:02x}{b:02x}", outline=TEMA.FIG_MUESTRA_BORDE)
                cv.create_text(w / 2, h / 2, text=f"{round(pal[k][1] * 100)} %",
                               fill=TEMA.FIG_MUESTRA_TXT_CLARO if (0.3 * r + 0.59 * g + 0.11 * b) < 140 else TEMA.FIG_MUESTRA_TXT_OSCURO,
                               font=("Segoe UI", 8))
            else:
                cv.create_text(w / 2, h / 2, text="—", fill=TEMA.FIG_MUESTRA_BORDE)
            return
        if clave == "marco" and opcion == "Ninguno":
            dibujar(cv, figura_muestra(), w, h, pad=8)
            return
        super().icono_opcion(clave, opcion, cv, w, h)

    def opcion_visible(self, clave, opcion, crudo):
        """La grilla de colores muestra solo los que tiene la imagen."""
        if clave != "color":
            return True
        try:
            return int(opcion) <= max(1, len(paleta(crudo.get("imagen", "")))) if crudo.get("imagen") else \
                opcion == "1"
        except Exception:
            return opcion == "1"

    def icono(self, cv, w, h):
        dibujar(cv, figura_muestra(), w, h)

    @staticmethod
    def cargar_archivo(ruta):
        """La interfaz lo llama al elegir la imagen: texto a guardar en el parámetro."""
        return cargar_imagen(ruta)

    @staticmethod
    def texto_imagen(payload):
        """Lo que se muestra al lado del botón: nombre y tamaño de la imagen guardada."""
        if not payload:
            return idioma.trad("Sin imagen")
        try:
            w, h = imagen(payload)[2]
            return f"{nombre_de(payload)}  ·  {w} × {h} px"
        except Exception:
            return idioma.trad("Imagen dañada: elegila de nuevo")


GENERADORES = [Logo()]
