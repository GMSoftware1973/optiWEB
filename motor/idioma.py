"""Idiomas de optiMAX: español (el del código), inglés y portugués de Brasil.

Uso:
    from idioma import trad
    trad("Guardar")                               → «Save» en inglés, «Salvar» en portugués, «Guardar» en español
    trad("Plancha {n} de {t}", n=2, t=5)          → con datos: llaves de str.format, nunca f-strings adentro
    trad_n("{n} pieza", "{n} piezas", n)          → singular / plural según la regla del idioma

Reglas (ver PLAN_IDIOMAS.md en el Project):
- El texto fuente es el español que se ve hoy. Si un texto no tiene traducción, se muestra en español.
- Lo que se GUARDA (proyectos, configuración, valores internos de los desplegables) no se traduce nunca.
- Capas del DXF (CORTE, MARCAS, PLEGADO…), ids, páginas y anclas de la ayuda: no se traducen.
- Traducciones en idiomas/en.json y idiomas/pt.json: {"texto en español": "traducción"}.
  NO_DISTRIBUIR/extraer_textos.py junta los trad(...) del código y dice qué falta.
- El idioma se elige al arrancar (cambiarlo pide reiniciar, como el modo claro / oscuro):
  variable de entorno OPTIMAX_IDIOMA → «idioma» de config_nesting.json → idioma de Windows (si ACTIVO).
- Números: coma decimal y punto de miles en español y portugués; punto decimal y coma de miles en inglés.
  Las medidas son siempre en mm.
"""
import json
import os
import re
import sys

# Encendido (22-nov): pestaña Idioma en Ajustes y detección del idioma de Windows. Con False, siempre español.
ACTIVO = True

IDIOMAS = {"es": "Español", "en": "English", "pt": "Português (Brasil)"}
# Los que se pueden elegir y detectar. El inglés estuvo congelado (22-nov) y se completó en la fase 2 de OPTIMAX2027
# (8-dic): se ofrece, y un Windows en otro idioma (ni español ni portugués) arranca en inglés.
DISPONIBLES = ("es", "pt", "en")
BASE = "es"                       # idioma del código fuente
CARPETA = "idiomas"               # junto al .py / dentro del ejecutable (--add-data "idiomas;idiomas")

_tablas = {}                      # código → {español: traducción}
_actual = BASE
_tabla = {}


# ------------------------------------------------------------------ carpetas
def _carpeta_datos():
    """Donde está config_nesting.json: igual que nesting._carpeta_app (%APPDATA%\\NestingCNC instalado; junto al .py
    como script). No crea la carpeta."""
    if getattr(sys, "frozen", False):
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "NestingCNC")
    return os.path.dirname(os.path.abspath(__file__))


def _carpeta_idiomas():
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, CARPETA)


# ------------------------------------------------------------------ tablas
def tabla(codigo):
    """Traducciones de un idioma ({} para el español o si falta / está roto el archivo). Las vacías no cuentan."""
    if codigo == BASE or codigo not in IDIOMAS:
        return {}
    if codigo not in _tablas:
        d = {}
        try:
            with open(os.path.join(_carpeta_idiomas(), codigo + ".json"), encoding="utf-8") as fh:
                crudo = json.load(fh)
            if isinstance(crudo, dict):
                d = {str(k): str(v) for k, v in crudo.items() if isinstance(v, str) and v.strip()}
        except Exception:
            d = {}
        _tablas[codigo] = d
    return _tablas[codigo]


def guardado():
    """Idioma elegido en Ajustes (config_nesting.json → «idioma») o None si nunca se eligió."""
    try:
        with open(os.path.join(_carpeta_datos(), "config_nesting.json"), encoding="utf-8") as fh:
            c = json.load(fh).get("idioma")
    except Exception:
        return None
    return c if c in DISPONIBLES else None


def de_windows(lang_id):
    """LANGID de Windows (GetUserDefaultUILanguage) → código: español 0x0A, portugués 0x16; cualquier otro, inglés."""
    primario = int(lang_id) & 0x3FF
    return {0x0A: "es", 0x16: "pt"}.get(primario, "en")


def de_locale(nombre):
    """«es_BO.UTF-8», «pt_BR», «en_US»… → código; otro idioma → inglés; vacío / «C» / «POSIX» → español."""
    n = (nombre or "").strip().lower()
    if not n or n in ("c", "posix") or n.startswith(("c.", "posix.")):
        return BASE
    for c in ("es", "pt", "en"):
        if n.startswith(c):
            return c
    return "en"


def detectar():
    """Idioma del sistema (primer arranque, si nunca se eligió uno)."""
    try:
        if sys.platform == "win32":
            import ctypes
            return de_windows(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        return de_locale(os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG"))
    except Exception:
        return BASE


def inicial():
    """Idioma con el que arranca el programa."""
    env = os.environ.get("OPTIMAX_IDIOMA", "").strip().lower()
    if env in IDIOMAS:
        return env
    if not ACTIVO:
        return BASE
    d = detectar()
    return guardado() or (d if d in DISPONIBLES else BASE)


def fijar(codigo):
    """Cambia el idioma en uso (al arrancar; en las pruebas también entre una y otra)."""
    global _actual, _tabla
    _actual = codigo if codigo in IDIOMAS else BASE
    _tabla = tabla(_actual)
    return _actual


def actual():
    return _actual


# ------------------------------------------------------------------ textos
def trad(texto, **datos):
    """Traducción de un texto en español (o el mismo texto si no la hay); con datos, str.format(**datos)."""
    t = _tabla.get(texto, texto)
    if datos:
        try:
            return t.format(**datos)
        except (KeyError, IndexError, ValueError):
            return texto.format(**datos)          # traducción con llaves mal puestas: mejor el español que un error
    return t


def singular(n, codigo=None):
    """¿Va en singular? Español / inglés: solo 1. Portugués de Brasil: 0 y 1 («0 peça»)."""
    codigo = codigo or _actual
    try:
        n = abs(float(n))
    except (TypeError, ValueError):
        return False
    return n <= 1 if codigo == "pt" else n == 1


def trad_n(uno, varios, n, **datos):
    """Singular o plural según la cantidad. {n} queda disponible para el texto."""
    return trad(uno if singular(n) else varios, n=n, **datos)


def marca(texto):
    """Marca un texto para traducir SIN traducirlo todavía (tablas y constantes que se arman al importar: nombres de
    opciones que además son datos guardados). Se traduce al mostrarlo con trad(variable) / visibles(...)."""
    return texto


def marcas(coleccion):
    """Como marca(), para una lista, tupla o dict entero de textos (opciones de un desplegable, rótulos por forma…):
    el extractor junta todos los textos de adentro. Devuelve lo mismo."""
    return coleccion


def trad_var(texto, **datos):
    """trad() de un texto que está en una variable (marcado con marca() donde se definió). El extractor no lo
    revisa: el texto tiene que estar marcado en otro lado."""
    return trad(texto, **datos)


def visibles(claves):
    """Opciones de un desplegable: valores internos (español, los que se guardan) → textos a mostrar."""
    return [trad(k) for k in claves]


def interno(claves, visible):
    """Texto elegido en un desplegable → su valor interno (el español). Si no se encuentra, el mismo texto."""
    for k in claves:
        if visible == k or visible == trad(k):
            return k
    return visible


def trad_en(codigo, texto, **datos):
    """Texto en OTRO idioma (ej. el aviso «se aplica al reiniciar» en el idioma recién elegido)."""
    t = tabla(codigo).get(texto, texto)
    return t.format(**datos) if datos else t


# ------------------------------------------------------------------ números
def sep_decimal(codigo=None):
    return "." if (codigo or _actual) == "en" else ","


def sep_miles(codigo=None):
    return "," if (codigo or _actual) == "en" else "."


def local(s, codigo=None):
    """Número ya escrito con punto decimal y sin miles («2.5», «1e-05») → con el separador del idioma («2,5»)."""
    s = str(s)
    return s if sep_decimal(codigo) == "." else s.replace(".", ",")


def corto(v, dec=2, codigo=None):
    """Sin ceros de más: 2.50 → «2,5», 400.0 → «400» (sin separador de miles)."""
    t = f"{float(v):.{dec}f}"
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return local(t, codigo)


def miles(v, dec=0, recortar=False, codigo=None):
    """Con separador de miles: «1.234,50» (es / pt) o «1,234.50» (en). recortar = sin ceros de más."""
    t = f"{float(v):,.{dec}f}"                       # «1,234.50»
    if recortar and "." in t:
        t = t.rstrip("0").rstrip(".")
    if sep_decimal(codigo) == ",":
        t = t.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return t


_MILES_EN = re.compile(r"[-+]?\d{1,3}(,\d{3})+")


def leer_num(texto, codigo=None):
    """Número escrito por el usuario → float. Acepta coma o punto decimal en cualquier idioma:
    «2,5» «2.5» «1.234,5» «1,234.5» «−3». En español y portugués «1,000» es 1 (como siempre); en inglés es
    ambiguo (¿mil o uno?) y da ValueError con el aviso. Vacío o letras: ValueError."""
    s = str(texto).strip().replace("−", "-").replace(" ", "").replace(" ", "")
    if "," in s and "." in s:                        # el último separador es el decimal
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        if (codigo or _actual) == "en" and _MILES_EN.fullmatch(s):
            raise ValueError(trad("«{t}»: número ambiguo. Usá punto para los decimales (ej.: 2.5) y no "
                                  "escribas separador de miles.", t=texto))
        s = s.replace(",", ".")
    return float(s)


fijar(inicial())
# los procesos de cálculo (multiprocessing, spawn en Windows) usan el mismo idioma que el programa que los lanzó,
# aunque se haya elegido otro en Ajustes que todavía no se aplicó
os.environ.setdefault("OPTIMAX_IDIOMA", _actual)
