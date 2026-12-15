"""
Rejas y portones (herrería): elevación paramétrica, lista de corte con marcas y barras por perfil. Sin interfaz.

Tipos: reja de ventana (también sirve de panel de cerco), portón batiente de 1 y 2 hojas, portón corredizo. Relleno:
barrotes verticales u horizontales, diagonales (espejadas en la hoja derecha), rombos, cuadrícula, cruz (X) por tramo o chapa ciega, con
travesaños / montantes opcionales (del perfil que se elija; por defecto, el del marco). Armado con travesaños: «a tope» (el relleno se corta
en cada tramo y apoya contra el travesaño) o «barrotes pasantes» (el relleno va entero de marco a marco y el travesaño
queda superpuesto, soldado en cada cruce). La cruz es siempre por tramo; rombos y cuadrícula llevan las dos familias de
barras superpuestas (enteras), soldadas en cada cruce. Marco a inglete 45°.

Piezas inclinadas: largo PUNTA A PUNTA (el que se corta a escuadra antes de despuntar) y el ángulo de cada extremo
medido DESDE LA ESCUADRA (0° = recto). Con los dos extremos en ángulo: «trapecio» = las puntas largas quedan del mismo
lado (como el marco a inglete); «paralelos» = puntas en lados opuestos. Son piezas distintas aunque tengan los mismos
ángulos. Un extremo que llega a una esquina (la cruz de punta a punta, diagonales junto a las esquinas) lleva dos cortes:
«en punta». Recortes de menos de MIN_RECORTE en las esquinas se descartan.

Cotas de armado (vista previa con «Cotas», DXF capa COTAS y PDF): medidas acumuladas desde el canto exterior izquierdo /
inferior de cada hoja hasta la cara de cada pieza (lo que se marca con la cinta): travesaños, barrotes y, en las piezas
inclinadas, dónde apoya cada una sobre el marco o el travesaño; más vano, hojas y holguras.

Cada pieza distinta (perfil + largo + corte) lleva una marca (letra y color) en el dibujo, la lista, las barras, el DXF y
el PDF. Barras en modo Despuntar: cada pieza se corta a escuadra al largo punta a punta, así que se reusa
barras.optimizar una vez por perfil y las marcas se reparten después por largo (piezas de igual largo son
intercambiables al cortar). Las piezas más largas que la barra se avisan (requieren empalme).

Todo en mm. Portado del prototipo portones_param.py de Max (29-oct-2026). El PDF solo usa líneas, rectángulos y texto
(anda con fpdf2 y con el «fpdf» viejo).

28-nov-2026: igual que la PWA (optiMAX Taller, portones/motor.js): perfil girado (botón «Frente»), marco de ángulo
(travesaños, relleno y chapa adentro de la L, hasta las alas), travesaño doble con franja (hueca o con barrotes), chapa
en paños a lo ancho, chapa atrás / a tope de los travesaños, cuadrícula / rombos en el mismo plano, travesaño adelante /
atrás (dibujo y 3D) y la reja de ventana con hueco (sobresale / holgura; en el .nesting va la medida de la reja). Se
valida exacto contra la PWA con tools/volcar_portones.py del repo optimax-pwa.
"""
import datetime
import math
import re
from dataclasses import dataclass, field

import barras
import idioma
import tema as TEMA
from plano import _num, _t, aviso_medidas

DENSIDAD = 7.85e-6          # kg/mm³ (acero)
MIN_RECORTE = 30.0          # mm: piezas inclinadas más cortas (puntas en las esquinas) no se ponen
VERSION = 1                 # formato de los datos de portones dentro del .nesting

TIPOS = (("reja_ventana", idioma.marca("Reja de ventana")), ("batiente_1", idioma.marca("Portón batiente 1 hoja")), ("batiente_2", idioma.marca("Portón batiente 2 hojas")),
         ("corredizo", idioma.marca("Portón corredizo")))
RELLENOS = (("verticales", idioma.marca("Barrotes verticales")), ("horizontales", idioma.marca("Barrotes horizontales")),
            ("diagonales", idioma.marca("Diagonales")), ("rombos", idioma.marca("Rombos")), ("cuadricula", idioma.marca("Cuadrícula")),
            ("cruz", idioma.marca("Cruz (X) por tramo")), ("chapa", idioma.marca("Chapa ciega")))
ARMADOS = (("a_tope", idioma.marca("A tope (mismo plano)")), ("pasantes", idioma.marca("Barrotes pasantes")))
FORMAS = (("tubo", idioma.marca("Tubo cuadrado / rectangular")), ("tubo_red", idioma.marca("Tubo redondo")),
          ("macizo_cuad", idioma.marca("Macizo cuadrado")), ("macizo_red", idioma.marca("Macizo redondo")),
          ("planchuela", idioma.marca("Planchuela")), ("angulo", idioma.marca("Ángulo")))
TEXTO = dict(TIPOS + RELLENOS + ARMADOS + FORMAS)
PORTONES = ("batiente_1", "batiente_2", "corredizo")
VIEJOS = {"panel_cerco": "reja_ventana"}    # tipos que se sacaron (el panel de cerco se calculaba igual que la reja)
# DEMO (28-nov, igual que la PWA): dibuja y muestra cualquier reja o portón; la lista de corte, las barras, el peso y
# las cotas solo en la reja de ventana dentro de DEMO_LADOS (demo_permite, en cualquier orientación)
DEMO_TIPOS = ("reja_ventana",)
DEMO_LADOS = (1500.0, 1000.0)
DEMO_MUESTRA = {"tipo": "reja_ventana", "nombre": idioma.trad("Reja de ventana"), "ancho": 800.0, "alto": 800.0}
# medidas de muestra por tipo (como la PWA): al cambiar de tipo, si las medidas eran las de muestra pasan a las del nuevo
MEDIDAS_MUESTRA = {"reja_ventana": (800.0, 800.0), "batiente_1": (3000.0, 2000.0), "batiente_2": (3000.0, 2000.0),
                   "corredizo": (3000.0, 2000.0)}

ITEM_DEF = {"nombre": idioma.trad("Portón"), "cantidad": 1, "tipo": "batiente_2", "ancho": 3000.0, "alto": 2000.0,
            "perfil_marco": "", "perfil_relleno": "", "perfil_trav": "",          # perfil_trav "" = el del marco
            "relleno": "verticales", "luz_max": 100.0, "angulo": 45.0, "n_trav": 1, "armado": "a_tope", "holg_lat": 10.0, "holg_centro": 10.0, "luz_piso": 30.0,
            "solape": 100.0, "esp_chapa": 1.5,
            # 28-nov: lo que la PWA tenía y la PC no (ahora iguales; ver la PWA, portones/motor.js)
            "trav_lado": "adelante",      # pasantes: el travesaño adelante o atrás de los barrotes (dibujo y 3D)
            "chapa_trav": "atras",        # chapa ciega: travesaños atrás de la chapa (una chapa) o a tope (un paño por tramo)
            "cruce": "cruzadas",          # cuadrícula / rombos: familias superpuestas o en el mismo plano (en tramos)
            # cara de frente de cada perfil: «a» = la 1.ª medida (40 en 40×20×2), «b» = la 2.ª (botón «Frente»)
            "frente_marco": "a", "frente_trav": "a", "frente_relleno": "a",
            # reja de ventana: ancho / alto = el HUECO; cuánto sobresale a los costados (cada lado), arriba y abajo
            # (sobrepuesta) o, si todo es 0, la holgura en el hueco (adentro)
            "sob_lat": 0.0, "sob_arr": 0.0, "sob_abj": 0.0, "holg_hueco": 0.0,
            # portones: travesaño doble centrado en el alto, a tope, con la franja libre entre caras y n_franja
            # barrotes cortos repartidos en el ancho (0 = hueca); con «Horizontales» no va (son montantes)
            "trav_modo": "repartidos", "franja": 200.0, "n_franja": 0,
            # portones con chapa ciega: paños a lo ancho (parantes = n_panos − 1, con el perfil de los travesaños)
            "n_panos": 1,
            # modelo de la galería del que se partió ("" = sin elegir; «libre» = diseño libre); el cálculo no lo usa
            "modelo": ""}
MAX_TRAV = 10
MAX_FRANJA = 30
MAX_PANOS = 10
GIRADO = "\x02g"           # marca del perfil girado (botón «Frente») pegada al nombre en la clave de la pieza


def medidas_al_cambiar_tipo(it, tipo):
    """{ancho, alto} de muestra del tipo nuevo si las del ítem eran las de muestra del tipo anterior; si no, None."""
    antes, nuevas = MEDIDAS_MUESTRA.get(it.get("tipo")), MEDIDAS_MUESTRA.get(tipo)
    if not antes or not nuevas or float(it.get("ancho", 0)) != antes[0] or float(it.get("alto", 0)) != antes[1]:
        return None
    return {"ancho": nuevas[0], "alto": nuevas[1]}


def reja_sobrepuesta(it):
    """Reja de ventana: ¿va sobrepuesta (sobresale de algún lado) o adentro del hueco?"""
    return it["tipo"] == "reja_ventana" and (it["sob_lat"] > 0 or it["sob_arr"] > 0 or it["sob_abj"] > 0)


def reja_hoja(it):
    """Hoja de la reja de ventana (x0, y0, w, h) respecto del hueco (0, 0 = abajo a la izquierda del hueco)."""
    if reja_sobrepuesta(it):
        return (-it["sob_lat"], -it["sob_abj"], it["ancho"] + 2 * it["sob_lat"], it["alto"] + it["sob_arr"] + it["sob_abj"])
    h = it["holg_hueco"] if it["tipo"] == "reja_ventana" else 0.0
    return (h, h, it["ancho"] - 2 * h, it["alto"] - 2 * h)


def medida_reja(it):
    """(ancho, alto) de lo que se fabrica (reja de ventana: la hoja; portones: el vano)."""
    return tuple(reja_hoja(it)[2:]) if it["tipo"] == "reja_ventana" else (it["ancho"], it["alto"])


def item_para_archivo(it):
    """Ítem para el .nesting: en la reja de ventana ancho / alto = la reja que se fabrica (como la PWA y las versiones
    anteriores del programa, que no conocen el hueco); los datos del hueco van aparte."""
    it = normalizar_item(it)
    if it["tipo"] != "reja_ventana":
        return it
    w, h = medida_reja(it)
    return dict(it, ancho=w, alto=h)


def item_de_archivo(it):
    """Lo inverso de item_para_archivo: con los datos del hueco guardados, ancho / alto vuelven a ser el hueco."""
    it = normalizar_item(it)
    if it["tipo"] != "reja_ventana":
        return it
    if reja_sobrepuesta(it):
        return dict(it, ancho=it["ancho"] - 2 * it["sob_lat"], alto=it["alto"] - it["sob_arr"] - it["sob_abj"])
    return dict(it, ancho=it["ancho"] + 2 * it["holg_hueco"], alto=it["alto"] + 2 * it["holg_hueco"])


def usa_doble(it):
    """¿Lleva travesaño doble? Solo portones y con los travesaños horizontales (no con «Horizontales»: montantes)."""
    return it["tipo"] in PORTONES and it["relleno"] != "horizontales"


def es_doble(it):
    return usa_doble(it) and it["trav_modo"] == "doble"


def usa_panos(it):
    """¿Se eligen los paños a lo ancho? Solo portones con chapa ciega."""
    return it["tipo"] in PORTONES and it["relleno"] == "chapa"


def panos(it):
    return it["n_panos"] if usa_panos(it) else 1


def chapa_a_tope(it):
    """Chapa en paños a tope (un paño por tramo o celda): elegido, o forzado por el travesaño doble o los parantes."""
    return it["relleno"] == "chapa" and ((it["chapa_trav"] == "a_tope" and it["n_trav"] > 0) or es_doble(it)
                                         or panos(it) > 1)


def son_pasantes(it):
    """Barrotes pasantes (no con el travesaño doble: va a tope y la franja queda libre)."""
    return usa_armado(it["relleno"]) and it["n_trav"] > 0 and it["armado"] == "pasantes" and not es_doble(it)


def usa_cruce(relleno):
    """Rellenos con dos familias que se cruzan (opción «Cruce»)."""
    return relleno in ("cuadricula", "rombos")


def texto_armado(it):
    """Texto del armado para títulos («travesaño doble, franja 200 mm, 6 barrotes», «3 paños a lo ancho»), o ""."""
    out = []
    if es_doble(it):
        if it["n_franja"] > 0:
            out.append(idioma.trad_n("travesaño doble, franja {franja} mm, {n} barrote",
                                     "travesaño doble, franja {franja} mm, {n} barrotes", it["n_franja"],
                                     franja=idioma.corto(it["franja"], 1)))
        else:
            out.append(idioma.trad("travesaño doble, franja {franja} mm libre", franja=idioma.corto(it["franja"], 1)))
    if panos(it) > 1:
        out.append(idioma.trad("{n} paños a lo ancho", n=it["n_panos"]))
    return ", ".join(out)

# marcas: color de pantalla y color AutoCAD (ACI) para el DXF
PALETA = TEMA.COLORES_MARCAS
# corte de una pieza: (extremo, extremo, configuración). Extremo = (ángulo, 0) si es un corte simple o (a, b) con a < b
# si va en punta (dos cortes). Configuración «T» trapecio / «P» paralelos, solo con dos cortes simples en ángulo.
RECTO = ((0, 0), (0, 0), "")
INGLETE = ((45, 0), (45, 0), "T")


def usa_luz(relleno):
    return relleno not in ("chapa", "cruz")


def usa_angulo(relleno):
    return relleno in ("diagonales", "rombos")


def usa_armado(relleno):
    return relleno not in ("chapa", "cruz")


# ------------------------------------------------------------------ perfiles
@dataclass(frozen=True)
class Perfil:
    nombre: str
    forma: str          # ver FORMAS
    a: float            # cara vista en la elevación (diámetro en los redondos, ancho en la planchuela)
    b: float = 0.0      # profundidad (espesor en la planchuela, la otra ala en el ángulo)
    t: float = 0.0      # espesor de pared (tubos y ángulo)
    largo: float = 6000.0       # barra que se compra
    precio: float = 0.0         # por barra
    kg_m_dato: float = 0.0      # de Ajustes (0 = se calcula con las medidas)
    girado: bool = False        # botón «Frente»: la 2.ª medida de frente (ver girar_perfil)
    rotulo: str = ""            # nombre para la lista de corte del perfil girado («… · 20 de frente»)

    def area(self):
        a, b, t, f = self.a, self.b or self.a, self.t, self.forma
        if f == "tubo":
            return a * b - max(a - 2 * t, 0) * max(b - 2 * t, 0)
        if f == "tubo_red":
            return math.pi / 4 * (a * a - max(a - 2 * t, 0) ** 2)
        if f == "macizo_red":
            return math.pi * a * a / 4
        if f == "angulo":
            return t * (a + b - t)
        return a * b                                        # macizo cuadrado, planchuela

    def kg_m(self):
        return self.kg_m_dato or self.area() * DENSIDAD * 1000

    def perimetro(self):
        if self.forma in ("tubo_red", "macizo_red"):
            return math.pi * self.a
        return 2 * (self.a + (self.b or self.a))

    @property
    def pulgadas(self):
        return es_pulgadas(self.nombre)


def es_pulgadas(nombre):
    s = str(nombre).lower()
    return '"' in s or "”" in s or "pulg" in s


_NUM = r'(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?)\s*(?:"|”|pulg\.?)?'
CALIBRES = {10: 3.4, 11: 3.0, 12: 2.6, 13: 2.3, 14: 1.9, 16: 1.5, 18: 1.2, 20: 0.9, 22: 0.7, 24: 0.6}


def _valor(tok):
    tok = tok.strip()
    pulg = bool(re.search(r'("|”|pulg)', tok))
    tok = re.sub(r'("|”|pulg\.?)', "", tok).strip()
    m = re.fullmatch(r"(\d+)\s+(\d+)/(\d+)", tok)
    if m:
        v = int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    elif re.fullmatch(r"(\d+)/(\d+)", tok):
        n, d = tok.split("/")
        v = int(n) / int(d)
    else:
        v = float(tok.replace(",", "."))
    return v * 25.4 if pulg else v


def _numeros(txt):
    """Primer grupo de medidas «40x40x2», «Ø1" × 2», «1 1/2"» del texto, en mm. «1 1/2 x 3/16"» (la marca de
    pulgadas solo al final) es todo en pulgadas."""
    s = re.sub(r"[ØøΦ⌀]", " ", str(txt))
    m = re.search(rf"{_NUM}(?:\s*[x×X*]\s*{_NUM})*", s)
    if not m:
        return []
    toks = [t for t in re.split(r"\s*[x×X*]\s*", m.group(0)) if t.strip()]
    marca = [bool(re.search(r'("|”|pulg)', t)) for t in toks]
    if len(toks) > 1 and marca[-1] and not any(marca[:-1]):
        toks = [t + '"' for t in toks[:-1]] + toks[-1:]
    try:
        return [_valor(t) for t in toks]
    except (ValueError, ZeroDivisionError):
        return []


def _calibre(txt):
    m = re.search(r"(?:\bcal(?:ibre)?\.?\s*|#)(\d{1,2})\b", str(txt).lower())
    return CALIBRES.get(int(m.group(1))) if m else None


def leer_medidas(forma, txt):
    """(a, b, t) en mm a partir de un texto («40x40x2», «Ø12», «1 1/2" cal.16»), o None si no se entiende."""
    n, g = _numeros(txt), _calibre(txt)
    a = b = t = None
    if forma in ("tubo", "angulo"):
        if len(n) >= 3:
            a, b, t = n[:3]
        elif len(n) == 2:
            a, b, t = n[0], n[0], n[1]
        elif len(n) == 1 and g:
            a, b, t = n[0], n[0], g
    elif forma == "tubo_red":
        if len(n) >= 2:
            a, b, t = n[0], n[0], n[1]
        elif len(n) == 1 and g:
            a, b, t = n[0], n[0], g
    elif forma == "macizo_cuad":
        if n:
            a, b, t = n[0], (n[1] if len(n) > 1 else n[0]), 0.0
    elif forma == "macizo_red":
        if n:
            a, b, t = n[0], n[0], 0.0
    elif forma == "planchuela":
        if len(n) >= 2:
            a, b = max(n[:2]), min(n[:2])
            t = 0.0
    if a is None or a <= 0 or b <= 0 or t < 0:
        return None
    if forma in ("tubo", "tubo_red") and not 0 < t < min(a, b) / 2:
        return None
    if forma == "angulo" and not 0 < t < min(a, b):
        return None
    return float(a), float(b), float(t)


def _fmt(v):
    return idioma.corto(v, 2)


def texto_medidas(forma, a, b, t):
    if forma == "tubo_red":
        return f"Ø{_fmt(a)}×{_fmt(t)}"
    if forma == "macizo_red":
        return f"Ø{_fmt(a)}"
    if forma in ("macizo_cuad", "planchuela"):
        return f"{_fmt(a)}×{_fmt(b)}"
    return f"{_fmt(a)}×{_fmt(b)}×{_fmt(t)}"


def deducir_forma(nombre):
    s = str(nombre).lower()
    if "ángulo" in s or "angulo" in s or "angular" in s:
        return "angulo"
    if "planchuela" in s or "pletina" in s or "platina" in s:
        return "planchuela"
    if "tubo" in s or "caño" in s:
        return "tubo_red" if ("redondo" in s or "ø" in s or "⌀" in s) else "tubo"
    if "redondo" in s or "ø" in s or "⌀" in s:
        return "macizo_red"
    if "macizo" in s or "cuadrado" in s:
        return "macizo_cuad"
    return ""


def deducir_perfil(nombre):
    """(forma, medidas) que se leen del nombre («Tubo cuadrado 40×40×2» → tubo, 40×40×2), o ("", "")."""
    forma = deducir_forma(nombre)
    med = leer_medidas(forma, nombre) if forma else None
    return (forma, texto_medidas(forma, *med)) if med else ("", "")


def se_puede_girar(p):
    """True si el perfil tiene dos caras distintas que pueden ir de frente (tubo rectangular, ángulo de alas distintas,
    planchuela, macizo rectangular)."""
    return p is not None and p.forma not in ("tubo_red", "macizo_red") and p.b > 0 and abs(p.a - p.b) > 1e-9


def girar_perfil(p):
    """Perfil con la 2.ª medida de frente (botón «Frente»): mismo nombre, así la compra de barras se junta con el sin
    girar; «girado» separa las piezas en la lista de corte (otro corte: el inglete cruza la otra cara)."""
    if not se_puede_girar(p) or p.girado:
        return p
    return Perfil(p.nombre, p.forma, p.b, p.a, p.t, p.largo, p.precio, p.kg_m_dato, girado=True,
                  rotulo=idioma.trad("{nombre} · {medida} de frente", nombre=p.nombre, medida=idioma.corto(p.b, 2)))


def rotulo(p):
    """Nombre del perfil para la lista de corte (el girado dice qué cara va de frente)."""
    return p.rotulo or p.nombre


def perfil_de(m):
    """Perfil de un material de barras (dict de materiales_barras.json) o None si le faltan forma o medidas."""
    forma = str(m.get("forma") or "")
    if forma not in TEXTO:
        return None
    med = leer_medidas(forma, m.get("medidas") or "")
    if not med:
        return None
    try:
        return Perfil(str(m.get("nombre") or "Perfil"), forma, *med, largo=float(m.get("largo") or 6000.0),
                      precio=float(m.get("precio") or 0.0), kg_m_dato=float(m.get("kg_m") or 0.0))
    except (TypeError, ValueError):
        return None


def perfiles_de(materiales):
    out = {}
    for m in materiales or []:
        p = perfil_de(m)
        if p is not None:
            out[p.nombre] = p
    return out


def kg_m_medidas(forma, medidas):
    """kg/m calculado con las medidas (0 si no se entienden)."""
    med = leer_medidas(forma, medidas) if forma in TEXTO else None
    return round(Perfil("x", forma, *med).kg_m(), 3) if med else 0.0


def material_de(p):
    """Perfil → dict como los de materiales_barras.json (para guardarlo dentro del proyecto)."""
    return {"nombre": p.nombre, "largo": p.largo, "precio": p.precio, "kg_m": p.kg_m_dato, "forma": p.forma,
            "medidas": texto_medidas(p.forma, p.a, p.b, p.t)}


# ------------------------------------------------------------------ ítems
def normalizar_item(d):
    """Ítem completo y con tipos correctos (tolera claves faltantes o de más)."""
    out = dict(ITEM_DEF)
    for k, v in (d or {}).items():
        if k not in ITEM_DEF:
            continue
        base = ITEM_DEF[k]
        try:
            if isinstance(base, str):
                out[k] = str(v)
            elif isinstance(base, int):
                out[k] = int(round(float(v)))
            else:
                out[k] = float(v)
        except (TypeError, ValueError):
            pass
    out["tipo"] = VIEJOS.get(out["tipo"], out["tipo"])
    if out["tipo"] not in dict(TIPOS):
        out["tipo"] = ITEM_DEF["tipo"]
    if out["relleno"] not in dict(RELLENOS):
        out["relleno"] = ITEM_DEF["relleno"]
    if out["armado"] not in dict(ARMADOS):
        out["armado"] = ITEM_DEF["armado"]
    out["cantidad"] = max(1, out["cantidad"])
    out["n_trav"] = max(0, min(MAX_TRAV, out["n_trav"]))
    if out["trav_modo"] != "doble":
        out["trav_modo"] = "repartidos"
    if es_doble(out):
        out["n_trav"] = 2                               # el doble son dos travesaños (así lo abre una PC vieja)
    out["n_franja"] = max(0, min(MAX_FRANJA, out["n_franja"]))
    out["n_panos"] = max(1, min(MAX_PANOS, out["n_panos"]))
    if out["trav_lado"] != "atras":
        out["trav_lado"] = "adelante"
    if out["chapa_trav"] != "a_tope":
        out["chapa_trav"] = "atras"
    if out["cruce"] != "plano":
        out["cruce"] = "cruzadas"
    for k in ("frente_marco", "frente_trav", "frente_relleno"):
        if out[k] != "b":
            out[k] = "a"
    out["nombre"] = out["nombre"].strip() or idioma.trad_var(TEXTO[out["tipo"]])
    return out


# ------------------------------------------------------------------ modelo
@dataclass
class Pieza:
    perfil: Perfil
    largo: float
    corte: tuple        # (ángulo menor, ángulo mayor, "T" trapecio | "P" paralelos | "")
    cant: int
    uso: str


@dataclass
class Cota:
    """Cota de la elevación. eje «H» mide en x, «V» mide en y. «lineal»: de origen a puntos[0]; «ordenada»: medidas
    acumuladas desde origen hasta cada punto. pos: coordenada (perpendicular al eje) de la línea de cota; base: donde
    están las piezas (de ahí salen las líneas de referencia; None = la cota va sobre la línea donde apoyan las piezas);
    lado: hacia dónde va el texto (+1 arriba / derecha, −1 abajo / izquierda); general: vano, hojas y holguras."""
    eje: str
    origen: float
    puntos: list
    pos: float
    base: float = None
    tipo: str = "ordenada"
    lado: int = -1
    general: bool = False

    def valores(self):
        """[(coordenada del texto, texto)]: la lineal en el medio, la ordenada en cada punto."""
        if self.tipo == "lineal":
            p = self.puntos[0]
            return [((self.origen + p) / 2, barras.med(abs(p - self.origen), 1))]
        return [(p, barras.med(p - self.origen, 1)) for p in self.puntos]


@dataclass
class Resultado:
    vano: tuple
    hojas: list = field(default_factory=list)       # (x0, y0, ancho, alto, nombre)
    piezas: list = field(default_factory=list)
    formas: list = field(default_factory=list)      # (capa, [(x, y), ...], clave de pieza o None)
    juntas: list = field(default_factory=list)      # (perfil, cantidad de uniones)
    chapas: list = field(default_factory=list)      # (ancho, alto, espesor)
    franjas: list = field(default_factory=list)     # (x0, y0, ancho, alto) de la franja del doble con barrotes
    soldadura_extra_mm: float = 0.0
    luces: list = field(default_factory=list)
    herrajes: list = field(default_factory=list)
    avisos: list = field(default_factory=list)
    cotas: list = field(default_factory=list)        # Cota (ver _cotas)
    u: float = 100.0                                 # separación entre filas de cotas (mm)


def distribuir(libre, ancho_barra, luz_max):
    """Mínima cantidad de barrotes para que todas las luces sean iguales y <= luz_max. Devuelve (n, luz)."""
    if libre <= luz_max:
        return 0, libre
    n = math.ceil((libre - luz_max) / (ancho_barra + luz_max) - 1e-9)
    return n, (libre - n * ancho_barra) / (n + 1)


def clave(perfil, largo, corte):
    """Identifica una pieza de la lista de corte (mismo perfil, largo y corte = misma marca). El perfil girado lleva
    GIRADO pegado al nombre (otra marca; la vista 3D lo lee)."""
    return (perfil.nombre + (GIRADO if perfil.girado else ""), round(largo, 1), corte)


def rect_pts(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def _rect(R, capa, x, y, w, h, perfil=None, largo=None):
    R.formas.append((capa, rect_pts(x, y, w, h), clave(perfil, largo, RECTO) if perfil else None))


# Un semiplano es (nx, ny, c) y representa nx*x + ny*y <= c.
def planos_rect(x0, y0, w, h):
    return [(-1, 0, -x0), (1, 0, x0 + w), (0, -1, -y0), (0, 1, y0 + h)]


def recortar_poligono(poly, planos):
    """Sutherland–Hodgman: recorta un polígono convexo con una lista de semiplanos."""
    for nx, ny, c in planos:
        out = []
        for i in range(len(poly)):
            P, Q = poly[i], poly[(i + 1) % len(poly)]
            fp = nx * P[0] + ny * P[1] - c
            fq = nx * Q[0] + ny * Q[1] - c
            if fp <= 0:
                out.append(P)
            if (fp < 0 < fq) or (fq < 0 < fp):
                t = fp / (fp - fq)
                out.append((P[0] + t * (Q[0] - P[0]), P[1] + t * (Q[1] - P[1])))
        poly = out
        if not poly:
            break
    return poly


def recortar_linea(p0, d, planos):
    """Recorta la recta p0 + t·d. Devuelve (tmin, tmax, plano_inicio, plano_fin) o None."""
    tmin, tmax, pmin, pmax = -1e9, 1e9, None, None
    for pl in planos:
        nx, ny, c = pl
        den = nx * d[0] + ny * d[1]
        num = c - (nx * p0[0] + ny * p0[1])
        if abs(den) < 1e-12:
            if num < 0:
                return None
            continue
        t = num / den
        if den > 0 and t < tmax:
            tmax, pmax = t, pl
        elif den < 0 and t > tmin:
            tmin, pmin = t, pl
    if tmax - tmin <= 1e-6 or pmin is None or pmax is None:
        return None
    return tmin, tmax, pmin, pmax


def _extremo(d, n, plano):
    """(ángulo desde la escuadra, lado de la punta larga: +1 / −1 / 0) del corte de la barra (eje d, normal n) contra
    el semiplano. La punta larga queda del lado +n si la normal del plano apunta hacia −n (y al revés)."""
    nx, ny, _ = plano
    nd, nn = nx * d[0] + ny * d[1], nx * n[0] + ny * n[1]
    ang = round(math.degrees(math.atan2(abs(nn), abs(nd))))
    return ang, (0 if ang == 0 else (1 if nn < 0 else -1))


def _corte_extremo(p0, d, n, a, planos, fin):
    """Corte de un extremo de la franja (fin=True: el de adelante): ("S", ángulo, lado) si los dos bordes de la barra
    terminan contra el mismo plano, o ("D", a, b) si terminan contra planos distintos (extremo en punta)."""
    pls = []
    for e in (1, -1):
        r = recortar_linea((p0[0] + e * a / 2 * n[0], p0[1] + e * a / 2 * n[1]), d, planos)
        if r is not None and (r[3] if fin else r[2]) not in pls:
            pls.append(r[3] if fin else r[2])
    if len(pls) != 2:
        r = recortar_linea(p0, d, planos)
        if r is not None and (r[3] if fin else r[2]) not in pls:
            pls.append(r[3] if fin else r[2])
    if len(pls) >= 2:
        a1, a2 = _extremo(d, n, pls[0])[0], _extremo(d, n, pls[1])[0]
        if a1 != a2 or pls[0][:2] != pls[1][:2]:
            return ("D", min(a1, a2), max(a1, a2))
    return ("S",) + _extremo(d, n, pls[0])


def clave_corte(e0, e1):
    """Clave del corte a partir de los dos extremos (ver RECTO)."""
    t0 = (e0[1], 0) if e0[0] == "S" else (e0[1], e0[2])
    t1 = (e1[1], 0) if e1[0] == "S" else (e1[1], e1[2])
    cfg = ""
    if e0[0] == e1[0] == "S" and e0[1] and e1[1]:
        cfg = "T" if e0[2] == e1[2] else "P"
    return (min(t0, t1), max(t0, t1), cfg)


def _texto_ext(e):
    return f"{e[0]}°" if e[1] == 0 else idioma.trad("punta {a}°+{b}°", a=e[0], b=e[1])


def texto_corte(corte):
    """«Recto», «45° / 45° trapecio», «11° / 39° paralelos», «0° / 30°», «punta 33°+57° / punta 33°+57°»."""
    e0, e1, cfg = corte
    if e0 == (0, 0) and e1 == (0, 0):
        return idioma.trad("Recto")
    return f"{_texto_ext(e0)} / {_texto_ext(e1)}" + {"T": " " + idioma.trad("trapecio"),
                                                       "P": " " + idioma.trad("paralelos")}.get(cfg, "")


def croquis(corte, L=1.0, h=0.25):
    """Contorno esquemático de la pieza (fuera de escala, con los ángulos reales): primer extremo a la izquierda con la
    punta larga abajo; en «paralelos» la del segundo queda arriba; un extremo en punta, con la punta a media altura.
    [(x, y)] con y hacia arriba."""
    e0, e1, cfg = corte
    tope = L * 0.3

    def off(ang, alto):
        return min(alto * math.tan(math.radians(ang)), tope)

    if e0[1]:                                           # en punta
        izq = [(off(e0[0], h / 2), 0.0), None, (off(e0[1], h / 2), h)]
        izq[1] = (0.0, h / 2)
    else:
        izq = [(0.0, 0.0), (off(e0[0], h), h)]
    if e1[1]:
        der = [(L - off(e1[0], h / 2), 0.0), (L, h / 2), (L - off(e1[1], h / 2), h)]
    elif cfg == "P":
        der = [(L - off(e1[0], h), 0.0), (L, h)]
    else:
        der = [(L, 0.0), (L - off(e1[0], h), h)]
    return [izq[0]] + der + list(reversed(izq[1:]))


def pieza_inclinada(R, perfil, s, theta, planos, uso, prueba=False):
    """Barra de ancho perfil.a cuyo eje es la recta n·p = s (θ en grados desde la horizontal), recortada por 'planos'.
    Registra pieza, polígono y uniones. Devuelve el segmento del eje (o None si no hay pieza). prueba=True: solo dice
    si la pieza va (True / None), sin registrar nada."""
    th = math.radians(theta)
    d = (math.cos(th), math.sin(th))
    n = (-d[1], d[0])
    a, L = perfil.a, 1e5
    p0 = (s * n[0], s * n[1])
    franja = [(p0[0] + sg * a / 2 * n[0] + sl * L * d[0], p0[1] + sg * a / 2 * n[1] + sl * L * d[1])
              for sg, sl in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
    poly = recortar_poligono(franja, planos)
    eje = recortar_linea(p0, d, planos)
    if len(poly) < 3 or eje is None:
        return None
    proy = [d[0] * x + d[1] * y for x, y in poly]
    largo = max(proy) - min(proy)                     # punta a punta
    if largo < max(MIN_RECORTE, 2 * a):
        return None
    if prueba:
        return True
    tmin, tmax, _, _ = eje
    corte = clave_corte(_corte_extremo(p0, d, n, a, planos, False), _corte_extremo(p0, d, n, a, planos, True))
    R.formas.append(("BARRA", poly, clave(perfil, largo, corte)))
    R.piezas.append(Pieza(perfil, round(largo, 1), corte, 1, uso))
    R.juntas.append((perfil, 2))
    return ((p0[0] + tmin * d[0], p0[1] + tmin * d[1]), (p0[0] + tmax * d[0], p0[1] + tmax * d[1]))


class _Segs(list):
    """Segmentos de una familia de barras + la posición (sobre la normal) de cada barra puesta."""
    offsets = None


def familia_diagonal(R, perfil, theta, luz, bay, uso, recorte=None):
    """Barras paralelas a θ dentro del tramo, con luz perpendicular 'luz', centradas en el tramo. recorte: el tramo
    agrandado hasta las alas del marco de ángulo (la barra va si va en el tramo y se recorta con el agrandado)."""
    x0, y0, w, h = bay
    th = math.radians(theta)
    n = (-math.sin(th), math.cos(th))
    ss = [n[0] * x + n[1] * y for x, y in ((x0, y0), (x0 + w, y0), (x0, y0 + h), (x0 + w, y0 + h))]
    smin, smax = min(ss), max(ss)
    c, paso = (smin + smax) / 2, luz + perfil.a
    segs = _Segs()
    segs.offsets = []
    for k in range(math.floor((smin - c) / paso), math.ceil((smax - c) / paso) + 1):
        if recorte and not pieza_inclinada(R, perfil, c + k * paso, theta, planos_rect(*bay), uso, True):
            continue
        seg = pieza_inclinada(R, perfil, c + k * paso, theta, planos_rect(*(recorte or bay)), uso)
        if seg:
            segs.append(seg)
            segs.offsets.append(c + k * paso)
    return segs


def familia_cortada(R, perfil, theta, luz, bay, uso, recorte, theta1, offs1):
    """Rombos en el mismo plano: la familia theta en tramos entre las barras de la otra familia (theta1, en las
    posiciones offs1), con el corte en ángulo contra cada barra. Mismas posiciones que familia_diagonal."""
    x0, y0, w, h = bay
    th, th1 = math.radians(theta), math.radians(theta1)
    n, n1 = (-math.sin(th), math.cos(th)), (-math.sin(th1), math.cos(th1))
    ss = [n[0] * x + n[1] * y for x, y in ((x0, y0), (x0 + w, y0), (x0, y0 + h), (x0 + w, y0 + h))]
    smin, smax = min(ss), max(ss)
    c, paso, a2 = (smin + smax) / 2, luz + perfil.a, perfil.a / 2
    cortes = sorted(offs1)
    segs = []
    for k in range(math.floor((smin - c) / paso), math.ceil((smax - c) / paso) + 1):
        s = c + k * paso
        if not pieza_inclinada(R, perfil, s, theta, planos_rect(*bay), uso, True):
            continue                                    # la barra no va
        base = planos_rect(*(recorte or bay))
        for i in range(len(cortes) + 1):
            pl = list(base)
            if i > 0:
                pl.append((-n1[0], -n1[1], -(cortes[i - 1] + a2)))
            if i < len(cortes):
                pl.append((n1[0], n1[1], cortes[i] - a2))
            seg = pieza_inclinada(R, perfil, s, theta, pl, uso)
            if seg:
                segs.append(seg)
    return segs


def cruces(segs_a, segs_b):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    n = 0
    for p1, p2 in segs_a:
        for q1, q2 in segs_b:
            if (orient(p1, p2, q1) * orient(p1, p2, q2) < 0 and
                    orient(q1, q2, p1) * orient(q1, q2, p2) < 0):
                n += 1
    return n


def demo_max(otro):
    """Máximo de un lado de la reja en la DEMO, según el otro lado (vale en cualquier orientación)."""
    mayor, menor = DEMO_LADOS
    return mayor if otro <= menor else menor


def demo_permite(it):
    """¿La DEMO ve la lista de corte, las barras y las cotas? (reja de ventana, la reja dentro de DEMO_LADOS)"""
    it = normalizar_item(it)
    a, b = sorted(medida_reja(it), reverse=True)
    return it["tipo"] in DEMO_TIPOS and a <= DEMO_LADOS[0] + 1e-9 and b <= DEMO_LADOS[1] + 1e-9


def hojas_de(it):
    """(x0, y0, ancho, alto, nombre) de cada hoja."""
    t = it["tipo"]
    if t == "reja_ventana":
        return [tuple(reja_hoja(it)) + (idioma.marca("Hoja"),)]
    h = it["alto"] - it["luz_piso"]
    if t == "batiente_1":
        return [(it["holg_lat"], it["luz_piso"], it["ancho"] - 2 * it["holg_lat"], h, idioma.marca("Hoja"))]
    if t == "batiente_2":
        w = (it["ancho"] - 2 * it["holg_lat"] - it["holg_centro"]) / 2
        return [(it["holg_lat"], it["luz_piso"], w, h, idioma.marca("Hoja izq.")),
                (it["holg_lat"] + w + it["holg_centro"], it["luz_piso"], w, h, idioma.marca("Hoja der."))]
    # corredizo: la hoja cubre el vano y sobrepasa el lado de cierre en el solape
    return [(0.0, it["luz_piso"], it["ancho"] + it["solape"], h, idioma.marca("Hoja"))]


def _ampliar(z, lados):
    (x, y, w, h), (e_l, e_b, e_r, e_t) = z, lados
    return (x - e_l, y - e_b, w + e_l + e_r, h + e_b + e_t)


def hoja(x0, y0, W, H, it, pm, pr, nombre, R, espejo=False, pt=None):
    """Una hoja: marco (pm), travesaños o montantes (pt; None = el del marco) y relleno (pr)."""
    pt = pt or pm
    a = pm.a
    iw, ih = W - 2 * a, H - 2 * a
    if iw <= 0 or ih <= 0:
        raise ValueError(idioma.trad("{nombre}: el marco no deja espacio interior", nombre=idioma.trad_var(nombre)))
    R.hojas.append((x0, y0, W, H, nombre))

    # marco a inglete (se dibuja con la forma real del corte a 45°)
    x1, y1 = x0 + W, y0 + H
    kh, kv = clave(pm, W, INGLETE), clave(pm, H, INGLETE)
    R.formas += [
        ("MARCO", [(x0, y0), (x1, y0), (x1 - a, y0 + a), (x0 + a, y0 + a)], kh),   # inferior
        ("MARCO", [(x0 + a, y1 - a), (x1 - a, y1 - a), (x1, y1), (x0, y1)], kh),   # superior
        ("MARCO", [(x0, y0), (x0 + a, y0 + a), (x0 + a, y1 - a), (x0, y1)], kv),   # izquierdo
        ("MARCO", [(x1 - a, y0 + a), (x1, y0), (x1, y1), (x1 - a, y1 - a)], kv),   # derecho
    ]
    R.piezas.append(Pieza(pm, round(W, 1), INGLETE, 2, idioma.marca("marco horizontal")))
    R.piezas.append(Pieza(pm, round(H, 1), INGLETE, 2, idioma.marca("marco vertical")))
    R.juntas.append((pm, 4))

    ix, iy, n = x0 + a, y0 + a, it["n_trav"]
    relleno = it["relleno"]
    vertical = relleno != "horizontales"
    # marco de ángulo: la cara ancha adelante y el ala atrás; travesaños, relleno y chapa van adentro de la L, apoyados
    # detrás de la cara, hasta las alas: cada extremo que toca el marco se alarga e = a − t. La distribución y lo que
    # se ve de frente no cambian.
    e = a - pm.t if pm.forma == "angulo" and 0 < pm.t < a else 0

    # travesaños (perpendiculares a los barrotes; con chapa, horizontales), de su perfil (pt), de cara interior a cara
    # interior del marco y a escuadra; los tramos se reparten con la cara vista del travesaño
    ejes_trav = []
    at = pt.a
    doble = es_doble(it)
    franja = None
    if doble:
        # travesaño doble: centrado en el alto, la franja libre entre caras; dos tramos iguales
        tramo = (ih - 2 * at - it["franja"]) / 2
        if tramo <= 0:
            raise ValueError(idioma.trad("La franja y los dos travesaños no entran en esa altura"))
        ys = [iy + tramo, iy + tramo + at + it["franja"]]
        for y in ys:
            _rect(R, "TRAVESANO", ix - e, y, iw + 2 * e, at, pt, iw + 2 * e)
            ejes_trav.append(((ix - e, y + at / 2), (ix + iw + e, y + at / 2)))
        R.piezas.append(Pieza(pt, round(iw + 2 * e, 1), RECTO, 2, idioma.marca("travesaño")))
        tramos = [(ix, iy, iw, tramo), (ix, ys[1] + at, iw, tramo)]
        franja = (ix, ys[0] + at, iw, it["franja"])
    elif vertical:
        tramo = (ih - n * at) / (n + 1)
        if tramo <= 0:
            raise ValueError(idioma.trad("Demasiados travesaños para esa altura"))
        for k in range(n):
            y = iy + (k + 1) * tramo + k * at
            _rect(R, "TRAVESANO", ix - e, y, iw + 2 * e, at, pt, iw + 2 * e)
            ejes_trav.append(((ix - e, y + at / 2), (ix + iw + e, y + at / 2)))
        if n:
            R.piezas.append(Pieza(pt, round(iw + 2 * e, 1), RECTO, n, idioma.marca("travesaño")))
        tramos = [(ix, iy + k * (tramo + at), iw, tramo) for k in range(n + 1)]
    else:
        tramo = (iw - n * at) / (n + 1)
        if tramo <= 0:
            raise ValueError(idioma.trad("Demasiados montantes para ese ancho"))
        for k in range(n):
            x = ix + (k + 1) * tramo + k * at
            _rect(R, "TRAVESANO", x, iy - e, at, ih + 2 * e, pt, ih + 2 * e)
            ejes_trav.append(((x + at / 2, iy - e), (x + at / 2, iy + ih + e)))
        if n:
            R.piezas.append(Pieza(pt, round(ih + 2 * e, 1), RECTO, n, idioma.marca("montante")))
        tramos = [(ix + k * (tramo + at), iy, tramo, ih) for k in range(n + 1)]
    if n:
        R.juntas.append((pt, 2 * n))
    # lados del marco que toca cada tramo (izq., abajo, der., arriba): los de los travesaños no se alargan
    nt = len(tramos) - 1

    def lados_tramo(k):
        if vertical:
            return (e, e if k == 0 else 0, e, e if k == nt else 0)
        return (e if k == 0 else 0, e, e if k == nt else 0, e)

    # barrotes de la franja del travesaño doble: cantidad propia, repartidos parejo en el ancho, a tope entre los dos
    if franja and it["n_franja"] > 0:
        fx, fy, fw, fh = franja
        nb = it["n_franja"]
        luz = (fw - nb * pr.a) / (nb + 1)
        if luz <= 0:
            raise ValueError(idioma.trad("Los barrotes de la franja no entran en ese ancho"))
        for i in range(nb):
            _rect(R, "BARRA", fx + luz + i * (pr.a + luz), fy, pr.a, fh, pr, fh)
        R.piezas.append(Pieza(pr, round(fh, 1), RECTO, nb, idioma.marca("barrote de la franja")))
        R.juntas.append((pr, 2 * nb))
        R.franjas.append((fx, fy, fw, fh))

    if relleno == "chapa":
        # atrás (por defecto): una sola chapa y los travesaños detrás; a tope: un paño por tramo; con paños a lo ancho:
        # parantes entre el marco y los travesaños (cortados por tramo), un paño por celda
        np_ = panos(it)
        celdas = [(z, lados_tramo(k)) for k, z in enumerate(tramos)]
        if np_ > 1:
            pw = (iw - (np_ - 1) * at) / np_
            if pw <= 0:
                raise ValueError(idioma.trad("Demasiados paños para ese ancho"))
            largos = {}
            celdas = []
            for k, (tx, ty, tw, th) in enumerate(tramos):
                e_l, e_b, e_r, e_t = lados_tramo(k)
                lp = th + e_b + e_t
                for j in range(np_):
                    cx = tx + j * (pw + at)
                    celdas.append(((cx, ty, pw, th), (e_l if j == 0 else 0, e_b, e_r if j == np_ - 1 else 0, e_t)))
                    if j < np_ - 1:
                        _rect(R, "TRAVESANO", cx + pw, ty - e_b, at, lp, pt, lp)
                largos[round(lp, 1)] = largos.get(round(lp, 1), 0) + np_ - 1
            for lp, q in largos.items():
                R.piezas.append(Pieza(pt, lp, RECTO, q, idioma.marca("parante")))
                R.juntas.append((pt, 2 * q))
        if chapa_a_tope(it):
            chapas = [_ampliar(z, l) for z, l in celdas]
        else:
            chapas = [(ix - e, iy - e, iw + 2 * e, ih + 2 * e)]
        for cx, cy, cw, ch in chapas:
            _rect(R, "CHAPA", cx, cy, cw, ch)
            R.chapas.append((cw, ch, it["esp_chapa"]))
            R.soldadura_extra_mm += 2 * (cw + ch) * 0.3     # puntos / cordones intermitentes ≈ 30 % del contorno
        return

    punto = 2 * pr.a                                    # soldadura estimada por cada cruce de piezas superpuestas
    luz_max = it["luz_max"]

    if relleno == "cruz":                               # siempre por tramo: el armado no aplica
        for k, (tx, ty, tw, th) in enumerate(tramos):
            cx, cy = tx + tw / 2, ty + th / 2
            t1 = math.degrees(math.atan2(th, tw))
            t2 = 180 - t1
            pl = planos_rect(*_ampliar((tx, ty, tw, th), lados_tramo(k)))
            r1 = math.radians(t1)
            n1 = (-math.sin(r1), math.cos(r1))
            s1 = n1[0] * cx + n1[1] * cy
            r2 = math.radians(t2)
            s2 = -math.sin(r2) * cx + math.cos(r2) * cy
            # barra 1 entera, barra 2 en dos mitades que apoyan contra la barra 1
            pieza_inclinada(R, pr, s1, t1, pl, idioma.marca("cruz entera"))
            pieza_inclinada(R, pr, s2, t2, pl + [(n1[0], n1[1], s1 - pr.a / 2)], idioma.marca("cruz media"))
            pieza_inclinada(R, pr, s2, t2, pl + [(-n1[0], -n1[1], -(s1 + pr.a / 2))], idioma.marca("cruz media"))
        return

    # a tope → el relleno se corta en cada tramo; pasantes → entero de marco a marco, travesaños superpuestos
    pasantes = it["armado"] == "pasantes" and n > 0 and not doble
    zonas = [(ix, iy, iw, ih)] if pasantes else tramos
    lados = [(e, e, e, e)] if pasantes else [lados_tramo(k) for k in range(len(tramos))]
    ejes = []

    if relleno == "diagonales":
        theta = 180 - it["angulo"] if espejo else it["angulo"]
        for k, bay in enumerate(zonas):
            s = familia_diagonal(R, pr, theta, luz_max, bay, idioma.marca("diagonal"),
                                 _ampliar(bay, lados[k]) if e else None)
            ejes += s
            if s:
                R.luces.append(luz_max)

    elif relleno == "rombos":
        for k, bay in enumerate(zonas):
            rec = _ampliar(bay, lados[k]) if e else None
            s1 = familia_diagonal(R, pr, it["angulo"], luz_max, bay, idioma.marca("rombo"), rec)
            if it["cruce"] == "plano":                  # mismo plano: la 2.ª familia en tramos (juntas, sin cruces)
                s2 = familia_cortada(R, pr, 180 - it["angulo"], luz_max, bay, idioma.marca("rombo en tramos"), rec,
                                     it["angulo"], s1.offsets)
            else:
                s2 = familia_diagonal(R, pr, 180 - it["angulo"], luz_max, bay, idioma.marca("rombo"), rec)
                R.soldadura_extra_mm += cruces(s1, s2) * punto
            ejes += list(s1) + list(s2)
            if s1 or s2:
                R.luces.append(luz_max)

    elif relleno == "cuadricula":
        for k, (tx, ty, tw, th) in enumerate(zonas):
            e_l, e_b, e_r, e_t = lados[k]
            nv, luzv = distribuir(tw, pr.a, luz_max)
            nh, luzh = distribuir(th, pr.a, luz_max)
            for i in range(nv):
                x = tx + luzv + i * (pr.a + luzv)
                _rect(R, "BARRA", x, ty - e_b, pr.a, th + e_b + e_t, pr, th + e_b + e_t)
                ejes.append(((x + pr.a / 2, ty - e_b), (x + pr.a / 2, ty + th + e_t)))
            plano = it["cruce"] == "plano" and nv > 0   # mismo plano: horizontales en tramos entre los verticales
            # tramos de cada horizontal: (x de inicio, largo)
            xs = [tx + luzv + i * (pr.a + luzv) for i in range(nv)]
            if plano:
                tramos_h = ([(tx - e_l, luzv + e_l)] + [(x + pr.a, luzv) for x in xs[:-1]]
                            + [(xs[nv - 1] + pr.a, luzv + e_r)])
            else:
                tramos_h = [(tx - e_l, tw + e_l + e_r)]
            for j in range(nh):
                y = ty + luzh + j * (pr.a + luzh)
                for hx, hl in tramos_h:
                    _rect(R, "BARRA", hx, y, hl, pr.a, pr, hl)
                    ejes.append(((hx, y + pr.a / 2), (hx + hl, y + pr.a / 2)))
            if nv:
                R.piezas.append(Pieza(pr, round(th + e_b + e_t, 1), RECTO, nv, idioma.marca("cuadrícula vertical")))
                R.juntas.append((pr, 2 * nv))
            if nh:
                por_largo = {}
                for _, hl in tramos_h:
                    por_largo[round(hl, 1)] = por_largo.get(round(hl, 1), 0) + nh
                for hl, q in por_largo.items():
                    R.piezas.append(Pieza(pr, hl, RECTO, q, idioma.marca("cuadrícula horizontal en tramos") if plano
                                          else idioma.marca("cuadrícula horizontal")))
                    R.juntas.append((pr, 2 * q))
            if not plano:
                R.soldadura_extra_mm += nv * nh * punto
            R.luces += [luzv, luzh]

    else:                                               # barrotes verticales u horizontales
        for k, (tx, ty, tw, th) in enumerate(zonas):
            e_l, e_b, e_r, e_t = lados[k]
            if vertical:
                nb, luz = distribuir(tw, pr.a, luz_max)
                largo = th + e_b + e_t
                for i in range(nb):
                    x = tx + luz + i * (pr.a + luz)
                    _rect(R, "BARRA", x, ty - e_b, pr.a, largo, pr, largo)
                    ejes.append(((x + pr.a / 2, ty - e_b), (x + pr.a / 2, ty + th + e_t)))
            else:
                nb, luz = distribuir(th, pr.a, luz_max)
                largo = tw + e_l + e_r
                for i in range(nb):
                    y = ty + luz + i * (pr.a + luz)
                    _rect(R, "BARRA", tx - e_l, y, largo, pr.a, pr, largo)
                    ejes.append(((tx - e_l, y + pr.a / 2), (tx + tw + e_r, y + pr.a / 2)))
            if nb:
                R.piezas.append(Pieza(pr, round(largo, 1), RECTO, nb, idioma.marca("barrote pasante") if pasantes
                                      else idioma.marca("barrote")))
                R.juntas.append((pr, 2 * nb))
            R.luces.append(luz)

    if pasantes:
        R.soldadura_extra_mm += cruces(ejes, ejes_trav) * punto


def generar(it, perfiles):
    """Elevación de un ítem (dict, ver ITEM_DEF) con sus perfiles {nombre: Perfil}. Lanza ValueError con un mensaje
    para el usuario si los datos no sirven."""
    it = normalizar_item(it)
    pm = perfiles.get(it["perfil_marco"])
    if pm is None:
        raise ValueError(idioma.trad("elegí el perfil del marco") if not it["perfil_marco"]
                         else idioma.trad("el perfil «{perfil_marco}» no tiene medidas (Ajustes → Barras y perfiles)", perfil_marco=it['perfil_marco']))
    # perfil del relleno: también con chapa si la franja del travesaño doble lleva barrotes; el de los travesaños,
    # también para los parantes de la chapa
    con_relleno = it["relleno"] != "chapa" or (es_doble(it) and it["n_franja"] > 0)
    con_trav = it["n_trav"] > 0 or panos(it) > 1
    pr = perfiles.get(it["perfil_relleno"])
    if pr is None and con_relleno:
        raise ValueError(idioma.trad("elegí el perfil del relleno") if not it["perfil_relleno"]
                         else idioma.trad("el perfil «{perfil_relleno}» no tiene medidas (Ajustes → Barras y perfiles)", perfil_relleno=it['perfil_relleno']))
    pt = pm
    if it["perfil_trav"] and con_trav:
        pt = perfiles.get(it["perfil_trav"])
        if pt is None:
            raise ValueError(idioma.trad("el perfil «{perfil_trav}» de los travesaños no tiene medidas (Ajustes → Barras y perfiles)", perfil_trav=it['perfil_trav']))
    # botón «Frente»: con «Igual que el marco» los travesaños siguen al marco
    marco_girado = it["frente_marco"] == "b"
    if (it["frente_trav"] == "b") if (it["perfil_trav"] and con_trav) else marco_girado:
        pt = girar_perfil(pt)
    if con_relleno and it["frente_relleno"] == "b":
        pr = girar_perfil(pr)
    if marco_girado:
        pm = girar_perfil(pm)
    if pr is None:
        pr = pm                                         # chapa: el del marco
    if it["ancho"] <= 0 or it["alto"] <= 0:
        raise ValueError(idioma.trad("el ancho y el alto tienen que ser mayores que cero"))
    if usa_luz(it["relleno"]) and it["luz_max"] <= 0:
        raise ValueError(idioma.trad("la luz máxima tiene que ser mayor que cero"))
    if usa_angulo(it["relleno"]) and not 10 <= it["angulo"] <= 80:
        raise ValueError(idioma.trad("el ángulo tiene que estar entre 10° y 80°"))
    if it["relleno"] == "chapa" and it["esp_chapa"] <= 0:
        raise ValueError(idioma.trad("el espesor de la chapa tiene que ser mayor que cero"))
    if es_doble(it) and not it["franja"] > 0:
        raise ValueError(idioma.trad("la franja entre los travesaños tiene que ser mayor que cero"))
    if it["tipo"] == "reja_ventana" and min(it["sob_lat"], it["sob_arr"], it["sob_abj"], it["holg_hueco"]) < 0:
        raise ValueError(idioma.trad("lo que sobresale y la holgura no pueden ser negativos"))
    R = Resultado(vano=(it["ancho"], it["alto"]))
    hojas = hojas_de(it)
    for x0, y0, W, H, nombre in hojas:
        if W <= 0 or H <= 0:
            raise ValueError(idioma.trad("las holguras dejan la hoja sin tamaño"))
        hoja(x0, y0, W, H, it, pm, pr, nombre, R, espejo=(nombre == "Hoja der."), pt=pt)
    t = it["tipo"]
    if t in ("batiente_1", "batiente_2"):
        bis = 3 if hojas[0][3] > 1800 else 2
        R.herrajes.append((idioma.trad("Bisagras / pomeles"), bis * len(hojas)))
        R.herrajes.append((idioma.trad("Cerradura"), 1))
        if len(hojas) == 2:
            R.herrajes.append((idioma.trad("Pasador de piso"), 1))
    elif t == "corredizo":
        R.herrajes += [(idioma.trad("Riel de piso (m)"), round((2 * it["ancho"] + it["solape"]) / 1000, 2)), (idioma.trad("Ruedas"), 2),
                       (idioma.trad("Guía superior con rodillos"), 1), (idioma.trad("Recibidor / tope"), 1), (idioma.trad("Cerradura"), 1)]
    _cotas(R, it, pm.a)
    return R


def _unicos(vals):
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > 0.05:
            out.append(v)
    return out


def _cotas(R, it, a):
    """Cotas de armado a partir de la geometría ya generada. Por hoja, medidas acumuladas desde su canto exterior
    izquierdo (x) o inferior (y) hasta la cara de cada pieza: travesaños / montantes al costado o arriba, barrotes
    abajo o al costado, y las piezas inclinadas sobre la línea donde apoyan. Después vano, hojas y holguras."""
    W, H = R.vano
    u = R.u = max(80.0, max(W, H) / 28)
    uv = 1.5 * u                                        # al costado el texto va acostado: más lugar entre filas
    tol = 1e-6
    varias = it["tipo"] in PORTONES
    # reja de ventana con otra medida que el hueco (sobrepuesta o con holgura): también se acota la reja
    con_hoja = varias or any(abs(x0) > tol or abs(y0) > tol or abs(w - W) > tol or abs(h - H) > tol
                             for x0, y0, w, h, _ in R.hojas)
    for x0, y0, w, h, nombre in R.hojas:
        lado = 1 if nombre == "Hoja der." else -1
        xl = x0 + w if lado > 0 else x0                 # costado exterior de la hoja (cotas verticales)
        dentro = [(cap, pts, k) for cap, pts, k in R.formas
                  if all(x0 - tol <= x <= x0 + w + tol and y0 - tol <= y <= y0 + h + tol for x, y in pts)]
        trav_y, trav_x, bar_x, bar_y, fran_x = [], [], [], [], []
        # el orden de las líneas importa (como la PWA): listas sin repetidos
        lineas_h, lineas_v = [y0 + a, y0 + h - a], [x0 + a, x0 + w - a]

        def sumar(lst, v):
            if v not in lst:
                lst.append(v)

        def en_franja(ys):
            """Barrotes de la franja del travesaño doble: cota aparte (no se mezclan con los de los tramos)."""
            return any(min(ys) >= fy - tol and max(ys) <= fy + fh + tol for _, fy, _, fh in R.franjas)
        inclinadas = []
        for cap, pts, k in dentro:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if cap == "TRAVESANO":
                if max(xs) - min(xs) > max(ys) - min(ys):
                    trav_y.append(min(ys))
                    sumar(lineas_h, min(ys))
                    sumar(lineas_h, max(ys))
                else:
                    trav_x.append(min(xs))
                    sumar(lineas_v, min(xs))
                    sumar(lineas_v, max(xs))
            elif cap == "BARRA" and k is not None and k[2] == RECTO:
                if max(ys) - min(ys) > max(xs) - min(xs):
                    (fran_x if en_franja(ys) else bar_x).append(min(xs))    # barrote vertical: su cara izquierda
                else:
                    bar_y.append(min(ys))                   # barrote horizontal: su cara de abajo
            elif cap == "BARRA":
                inclinadas.append(pts)
        if con_hoja:
            R.cotas.append(Cota("H", x0, [x0 + w], y0 + h + u, y0 + h, "lineal", 1, True))
            R.cotas.append(Cota("V", y0, [y0 + h], xl + lado * uv, xl, "lineal", lado, True))
        nivel = 2
        if trav_y:
            R.cotas.append(Cota("V", y0, _unicos(trav_y), xl + lado * nivel * uv, xl, "ordenada", lado))
            nivel += 1
        if trav_x:
            R.cotas.append(Cota("H", x0, _unicos(trav_x), y0 + h + 2 * u, y0 + h, "ordenada", 1))
        if bar_x:
            R.cotas.append(Cota("H", x0, _unicos(bar_x), y0 - u, y0, "ordenada", -1))
        if fran_x:
            arriba = bool(bar_x) and not trav_x
            pos = y0 - u if not bar_x else (y0 + h + 2 * u if arriba else y0 - 2 * u)
            R.cotas.append(Cota("H", x0, _unicos(fran_x), pos, y0 + h if arriba else y0, "ordenada", 1 if arriba else -1))
        if bar_y:
            R.cotas.append(Cota("V", y0, _unicos(bar_y), xl + lado * nivel * uv, xl, "ordenada", lado))
        # piezas inclinadas: dónde apoya cada una (la cara de su borde de apoyo) sobre el marco o el travesaño
        sobre = {}
        for pts in inclinadas:
            cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            for c in lineas_h:
                en = [p[0] for p in pts if abs(p[1] - c) < 1e-6]
                if len(en) >= 2:
                    sobre.setdefault(("H", c, -1 if cy > c else 1), []).append(min(en))
            for c in lineas_v:
                en = [p[1] for p in pts if abs(p[0] - c) < 1e-6]
                if len(en) >= 2:
                    sobre.setdefault(("V", c, -1 if cx > c else 1), []).append(min(en))
        for (eje, c, ld), vals in sorted(sobre.items()):
            R.cotas.append(Cota(eje, x0 if eje == "H" else y0, _unicos(vals), c, None, "ordenada", ld))
    # vano, holguras y luz al piso
    xmin = min([0.0] + [h[0] for h in R.hojas])
    xmax = max([W] + [h[0] + h[2] for h in R.hojas])
    ymin = min([0.0] + [h[1] for h in R.hojas])
    R.cotas.append(Cota("H", 0.0, [W], ymin - 2.8 * u, 0.0, "lineal", -1, True))
    R.cotas.append(Cota("V", 0.0, [H], xmin - 4 * uv, 0.0, "lineal", -1, True))
    if varias:
        arriba = H + 3 * u
        tramos = []
        if it["tipo"] in ("batiente_1", "batiente_2"):
            hs = sorted(R.hojas)
            tramos.append((0.0, hs[0][0]))
            if len(hs) == 2:
                tramos.append((hs[0][0] + hs[0][2], hs[1][0]))
            tramos.append((hs[-1][0] + hs[-1][2], W))
        else:
            tramos.append((W, W + it["solape"]))
        for o, p in tramos:
            if p - o > 1e-6:
                R.cotas.append(Cota("H", o, [p], arriba, H, "lineal", 1, True))
        if it["luz_piso"] > 0:
            R.cotas.append(Cota("V", 0.0, [it["luz_piso"]], xmax + 4 * uv, xmax, "lineal", 1, True))


def _rango(f):
    """Marco (o larguero, en escaleras) primero, después travesaños / montantes, después el relleno."""
    usos = " ".join(f["usos"])
    return (-1 if "larguero" in usos else 0 if "marco" in usos
            else 1 if ("travesaño" in usos or "montante" in usos or "parante" in usos) else 2)


def letra_marca(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


_MEMO = {}                  # barras.optimizar por (piezas, barra, corte): la vista en vivo no repite la búsqueda exacta


def optimizar_barras(pedidas, barra, corte):
    """barras.optimizar con memoria (el resultado no se modifica después)."""
    k = (tuple(pedidas), barra, corte)
    if k not in _MEMO:
        if len(_MEMO) > 64:
            _MEMO.clear()
        _MEMO[k] = barras.optimizar(pedidas, barra, corte)
    return _MEMO[k]


def calcular(items, perfiles, corte=3.0, costos=None, margen=1.0, generador=None, normalizar=None):
    """Trabajo completo: genera cada ítem, junta las piezas (× cantidad del ítem), les pone marca y arma las barras de
    cada perfil. costos: {soldadura_m, pintura_m2, chapa_m2} (None = no se costea). Devuelve un dict.
    generador / normalizar: los de otro módulo de herrería con el mismo Resultado (escaleras.py); None = portones."""
    generador, normalizar = generador or generar, normalizar or normalizar_item
    items = [normalizar(x) for x in items]
    resultados, errores, avisos = [], [], []
    acc, chapas, herrajes = {}, [], {}
    sold_mm = 0.0
    for i, it in enumerate(items):
        try:
            R = generador(it, perfiles)
        except ValueError as e:
            resultados.append(None)
            errores.append(f"{it['nombre']}: {e}.")
            continue
        resultados.append(R)
        q = it["cantidad"]
        for p in R.piezas:
            k = clave(p.perfil, p.largo, p.corte)
            f = acc.setdefault(k, {"perfil": p.perfil, "largo": round(p.largo, 1), "corte": p.corte, "cant": 0,
                                   "usos": set(), "items": set()})
            f["cant"] += p.cant * q
            f["usos"].add(p.uso)
            f["items"].add(i)
        sold_mm += (sum(pf.perimetro() * n for pf, n in R.juntas) + R.soldadura_extra_mm) * q
        chapas += [(w, h, e, q) for w, h, e in R.chapas]
        for nombre, c in R.herrajes:
            herrajes[nombre] = herrajes.get(nombre, 0) + c * q
    filas = sorted(acc.values(), key=lambda f: (_rango(f), f["perfil"].nombre, -f["largo"], f["corte"],
                                                1 if f["perfil"].girado else 0))
    marcas = {}
    for i, f in enumerate(filas):
        f["marca"] = letra_marca(i)
        f["color"], f["aci"] = PALETA[i % len(PALETA)]
        f["clave"] = clave(f["perfil"], f["largo"], f["corte"])
        marcas[f["clave"]] = f

    grupos = []
    por_perfil = {}
    for f in filas:
        por_perfil.setdefault(f["perfil"].nombre, []).append(f)
    for fs in por_perfil.values():
        perfil = fs[0]["perfil"]
        L = perfil.largo
        largas = [f for f in fs if f["largo"] > L + 1e-6]
        cortas = [f for f in fs if f["largo"] <= L + 1e-6]
        g = {"perfil": perfil, "res": None, "barras": [], "patrones": [], "largas": largas, "n_barras": 0,
             "pedidas": [(f["largo"], f["cant"]) for f in cortas]}
        if cortas:
            res = optimizar_barras(g["pedidas"], L, corte)
            cola = {}
            for f in sorted(cortas, key=lambda f: f["marca"]):
                cola.setdefault(round(f["largo"], 4), []).extend([f["marca"]] * f["cant"])
            for lst in cola.values():
                lst.reverse()                           # pop() saca en orden de marca
            g["barras"] = [[(x, cola[round(x, 4)].pop()) for x in b] for b in res["barras"]]
            pats = {}
            for b in g["barras"]:
                pats.setdefault(tuple(b), []).append(b)
            g["patrones"] = sorted(({"piezas": list(k), "n": len(v),
                                     "sobrante": L - sum(x for x, _ in k) - (len(k) - 1) * corte}
                                    for k, v in pats.items()), key=lambda p: (-p["n"], -len(p["piezas"])))
            g["res"], g["n_barras"] = res, res["n_barras"]
        for f in largas:
            avisos.append(idioma.trad_n("Marca {marca}: {n} pieza de {largo} mm no entra en la barra de {L} mm (requiere empalme).",
                                        "Marca {marca}: {n} piezas de {largo} mm no entran en la barra de {L} mm (requiere empalme).",
                                        f['cant'], marca=f['marca'], largo=barras.med(f['largo']), L=barras.med(L)))
        kg_m = perfil.kg_m()
        g["mm_neto"] = sum(f["largo"] * f["cant"] for f in fs)
        g["mm_largas"] = sum(f["largo"] * f["cant"] for f in largas)
        g["kg_neto"] = g["mm_neto"] / 1000 * kg_m
        g["kg_compra"] = (g["n_barras"] * L + g["mm_largas"]) / 1000 * kg_m
        g["costo"] = perfil.precio * (g["n_barras"] + g["mm_largas"] / L) if perfil.precio else None
        g["aprovechamiento"] = (g["mm_neto"] - g["mm_largas"]) / (g["n_barras"] * L) if g["n_barras"] else 0.0
        grupos.append(g)

    kg_chapa = sum(w * h * e * DENSIDAD * q for w, h, e, q in chapas)
    m2_chapa = sum(w * h * q for w, h, _, q in chapas) / 1e6
    pint = sum(f["perfil"].perimetro() * f["largo"] * f["cant"] for f in filas) / 1e6 + 2 * m2_chapa
    c = {"filas": filas, "marcas": marcas, "grupos": grupos, "items": items, "resultados": resultados,
         "errores": errores, "avisos": avisos, "corte": corte, "herrajes": sorted(herrajes.items()),
         "piezas": sum(f["cant"] for f in filas), "kg_chapa": kg_chapa, "m2_chapa": m2_chapa, "chapas": chapas,
         "kg_neto": sum(g["kg_neto"] for g in grupos) + kg_chapa,
         "kg_compra": sum(g["kg_compra"] for g in grupos) + kg_chapa,
         "sold_m": sold_mm / 1000, "pint_m2": pint, "n_barras": sum(g["n_barras"] for g in grupos),
         "costos": None}
    if costos is not None:
        c["costos"] = costear(c, costos, margen)
    return c


def costear(c, costos, margen=1.0):
    """Costo del trabajo: acero (barras enteras × precio por barra; los empalmes por largo), chapa, soldadura y
    pintura; precio = costo × margen."""
    def v(k):
        try:
            return max(0.0, float(costos.get(k) or 0))
        except (TypeError, ValueError):
            return 0.0
    acero = sum(g["costo"] or 0.0 for g in c["grupos"])
    sin_precio = [g["perfil"].nombre for g in c["grupos"] if g["costo"] is None]
    chapa = c["m2_chapa"] * v("chapa_m2")
    sold = c["sold_m"] * v("soldadura_m")
    pint = c["pint_m2"] * v("pintura_m2")
    costo = acero + chapa + sold + pint
    mg = float(margen or 1.0)
    return {"acero": acero, "chapa": chapa, "soldadura": sold, "pintura": pint, "costo": costo, "margen": mg,
            "precio": costo * mg, "sin_precio": sin_precio}


def verificar(c):
    """Controles: en cada ítem las piezas dibujadas coinciden con la lista de corte, y en cada perfil las barras
    cortan exactamente lo pedido. Devuelve [] si todo está bien o la lista de problemas."""
    problemas = []
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        dib, lista = {}, {}
        for _, _, k in R.formas:
            if k is not None:
                dib[k] = dib.get(k, 0) + 1
        for p in R.piezas:
            k = clave(p.perfil, p.largo, p.corte)
            lista[k] = lista.get(k, 0) + p.cant
        if dib != lista:
            problemas.append(idioma.trad("{nombre}: las piezas dibujadas no coinciden con la lista de corte.", nombre=it['nombre']))
    for g in c["grupos"]:
        if g["res"] is not None:
            problemas += [f"{g['perfil'].nombre}: {p}" for p in barras.verificar(g["res"], g["pedidas"])]
            cuenta = {}
            for b in g["barras"]:
                for _, m in b:
                    cuenta[m] = cuenta.get(m, 0) + 1
            if any(cuenta.get(f["marca"], 0) != f["cant"] for f in c["filas"]
                   if f["perfil"].nombre == g["perfil"].nombre and f not in g["largas"]):
                problemas.append(idioma.trad("{nombre}: las marcas de las barras no coinciden con la lista.", nombre=g['perfil'].nombre))
    return problemas


def texto_excel(c):
    """Lista de corte para pegar en Excel (tabulada, coma decimal)."""
    lin = [idioma.trad("Marca\tPerfil\tLargo punta a punta (mm)\tCorte\tCantidad\tUso")]
    for f in c["filas"]:
        lin.append(f"{f['marca']}\t{rotulo(f['perfil'])}\t{_fmt(f['largo'])}\t{texto_corte(f['corte'])}\t{f['cant']}\t"
                   + ", ".join(sorted(idioma.trad_var(u) for u in f["usos"])))
    lin += ["", idioma.trad("Perfil\tBarras\tLargo barra (mm)")]
    for g in c["grupos"]:
        lin.append(f"{g['perfil'].nombre}\t{g['n_barras']}\t{_fmt(g['perfil'].largo)}")
    return "\n".join(lin)


def miniatura(tipo, relleno, n_trav=None):
    """Elevación de muestra para las tarjetas de la ventana (perfiles de ejemplo)."""
    pm, pr = Perfil("m", "tubo", 60, 60, 2), Perfil("r", "tubo", 30, 30, 1.5)
    med = {"reja_ventana": (1200, 1000), "batiente_1": (1200, 1800),
           "batiente_2": (2400, 1600), "corredizo": (2400, 1500)}[tipo]
    it = normalizar_item({"tipo": tipo, "relleno": relleno, "ancho": med[0], "alto": med[1], "perfil_marco": "m",
                          "perfil_relleno": "r", "luz_max": 150, "n_trav": 1 if n_trav is None else n_trav,
                          "holg_lat": 40, "holg_centro": 40, "luz_piso": 60, "solape": 150})
    try:
        return generar(it, {"m": pm, "r": pr})
    except ValueError:
        return None


def limites(R, cotas=False):
    """(xmin, ymin, xmax, ymax) del dibujo (vano + piezas; con cotas=True, también las cotas y su texto)."""
    W, H = R.vano
    xs = [0.0, W] + [x for _, pts, _ in R.formas for x, _ in pts]
    ys = [0.0, H] + [y for _, pts, _ in R.formas for _, y in pts]
    if cotas:
        for c in R.cotas:
            (ys if c.eje == "H" else xs).append(c.pos + c.lado * (0.7 if c.eje == "H" else 1.3) * R.u)
            (xs if c.eje == "H" else ys).extend([c.origen] + c.puntos)
    return min(xs), min(ys), max(xs), max(ys)


# ------------------------------------------------------------------ cotas: líneas y textos
def trazos_cota(c, h, u, girado=False):
    """Líneas [(x1, y1, x2, y2)] y textos [(x, y, texto, al, ángulo)] de una cota, en mm del dibujo. h: alto del texto
    en esas mismas unidades (cada salida tiene su escala). al: «C» centrado en (x, y), «L» empieza en x, «R» termina
    en x. girado: en las cotas verticales el texto va a 90°, a lo largo de la línea (pantalla y DXF; el PDF básico no
    gira texto). Si los textos de una cota no entran uno al lado del otro, se alternan en dos filas."""
    def P(a, b):                                        # a: coordenada sobre el eje de la cota, b: perpendicular
        return (a, b) if c.eje == "H" else (b, a)

    lineas, textos = [], []
    pts = [c.origen] + list(c.puntos)
    lineas.append(P(min(pts), c.pos) + P(max(pts), c.pos))
    t = 0.1 * u
    for v in pts:
        if c.base is not None:                          # línea de referencia desde la pieza hasta la cota
            sg = 1 if c.pos > c.base else -1
            lineas.append(P(v, c.base + sg * 0.15 * u) + P(v, c.pos + sg * 0.15 * u))
        lineas.append(P(v - t, c.pos - t) + P(v + t, c.pos + t))      # marca a 45°
    sep = 0.35 * h + 0.06 * u
    ultimo = [-1e18, -1e18]
    a_lo_largo = c.eje == "H" or girado
    for v, txt in sorted(c.valores()):
        largo = len(txt) * 0.62 * h if a_lo_largo else 1.25 * h        # lo que ocupa el texto sobre el eje
        fila = 0 if v - ultimo[0] >= largo or c.tipo == "lineal" else (1 if v - ultimo[1] >= largo else 0)
        ultimo[fila] = v + largo
        if c.eje == "H":
            textos.append((v, c.pos + c.lado * (sep + h / 2 + fila * 1.25 * h), txt, "C", 0))
        elif girado:
            textos.append((c.pos + c.lado * (sep + h / 2 + fila * 1.25 * h), v, txt, "C", 90))
        else:
            ancho = len(txt) * 0.62 * h
            textos.append((c.pos + c.lado * (sep + fila * (ancho + sep)), v, txt, "L" if c.lado > 0 else "R", 0))
    return lineas, textos


# ------------------------------------------------------------------ DXF
def exportar_dxf(c, ruta, separacion=600.0):
    """Elevación de cada ítem en DXF R12 (dxf_salida), uno al lado del otro. Cada pieza va a la capa <TIPO>_<MARCA>
    con el color de su marca y la letra se escribe una vez por grupo y por ítem (capa MARCAS). Cotas de armado en la
    capa COTAS (líneas y textos, no entidades de cota: abren en cualquier CAD)."""
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    import dxf_salida
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()

    def capa(nombre, color):
        if nombre not in doc.layers:
            doc.layers.add(nombre, color=color)
        return nombre

    alineacion = {"C": TextEntityAlignment.MIDDLE_CENTER, "L": TextEntityAlignment.MIDDLE_LEFT,
                  "R": TextEntityAlignment.MIDDLE_RIGHT}

    def texto(txt, x, y, alto, layer, al="C", color=7, ang=0):
        t = msp.add_text(txt, dxfattribs={"layer": capa(layer, color), "height": alto, "rotation": ang})
        t.set_placement((x, y), align=alineacion[al])

    x = 0.0
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        xmin, ymin, xmax, ymax = limites(R, cotas=True)
        dx = x - xmin
        for cota in R.cotas:
            lineas, textos = trazos_cota(cota, 0.28 * R.u, R.u, girado=True)
            for x1, y1, x2, y2 in lineas:
                msp.add_line((x1 + dx, y1), (x2 + dx, y2), dxfattribs={"layer": capa("COTAS", 3)})
            for tx, ty, txt, al, ang in textos:
                texto(txt, tx + dx, ty, 0.28 * R.u, "COTAS", al, 3, ang)
        W, H = R.vano
        msp.add_lwpolyline([(px + dx, py) for px, py in rect_pts(0, 0, W, H)], close=True,
                           dxfattribs={"layer": capa("VANO", 8)})
        rotuladas = set()
        alto_l = max(20.0, min(60.0, (ymax - ymin) / 40))
        for nom_capa, pts, k in R.formas:
            f = c["marcas"].get(k)
            layer = capa(f"{nom_capa}_{f['marca']}", f["aci"]) if f else capa(nom_capa, 9 if nom_capa == "CHAPA" else 7)
            msp.add_lwpolyline([(px + dx, py) for px, py in pts], close=True, dxfattribs={"layer": layer})
            if f and f["marca"] not in rotuladas:
                rotuladas.add(f["marca"])
                bx, by = [p[0] for p in pts], [p[1] for p in pts]
                if max(by) - min(by) > max(bx) - min(bx):
                    cx, cy = (min(bx) + max(bx)) / 2, min(by) + 0.3 * (max(by) - min(by))
                else:
                    cx, cy = min(bx) + 0.3 * (max(bx) - min(bx)), (min(by) + max(by)) / 2
                texto(f["marca"], cx + dx, cy, alto_l, "MARCAS")
        texto(f"{it['nombre']}  x{it['cantidad']}  ({_fmt(W)} x {_fmt(H)} mm)", (xmin + xmax) / 2 + dx,
              ymax + 3 * alto_l, alto_l * 1.4, "TEXTOS")
        x += (xmax - xmin) + separacion
    return dxf_salida.guardar(doc, ruta)


# ------------------------------------------------------------------ PDF
HOJA_W, HOJA_H, MARGEN = 297.0, 210.0, 12.0
ANCHO = HOJA_W - 2 * MARGEN


def rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _oscuro(color, f=0.45):
    return tuple(round(v * (1 - f)) for v in rgb(color))


TITULO_PDF = idioma.trad("Rejas y portones - lista de corte")


def lineas_resumen(c, proyecto=""):
    """Líneas de arriba de la lista de corte. El nombre del proyecto (archivo .nesting) va rotulado y fuera del título:
    puede no describir lo que se corta (proyecto «Portón 2 hojas» con el ítem pasado a 1 hoja). Los ítems van todos."""
    its = "   ·   ".join(f"{it['nombre']} x{it['cantidad']} ({_num(medida_reja(it)[0], 0)} × {_num(medida_reja(it)[1], 0)})"
                         for it in c["items"])
    ln = [idioma.trad("Proyecto: {proyecto}", proyecto=proyecto)] if proyecto else []
    ln += [idioma.trad("Ítems: {its}", its=its),
           idioma.trad("Piezas: {piezas}   ·   Marcas: {marcas}   ·   Barras: {barras}   ·   Corte de sierra: {corte} mm   ·   "
                       "Peso: {kg} kg   ·   Soldadura: {sold} m   ·   Pintura: {pint} m²", piezas=c['piezas'],
                       marcas=len(c['filas']), barras=c['n_barras'], corte=barras.med(c['corte']),
                       kg=_num(c['kg_neto'], 1), sold=_num(c['sold_m'], 1), pint=_num(c['pint_m2'], 2))]
    if c["herrajes"]:
        ln.append(idioma.trad("Herrajes (sin precio): {v1}", v1=", ".join(
            f"{d}: {_num(v, 2) if isinstance(v, float) and v != int(v) else int(v)}" for d, v in c["herrajes"])))
    ch = texto_chapas(c)
    if ch:
        ln.append(idioma.trad("Chapas a cortar: {v1}", v1=ch))
    return ln


def texto_chapas(c):
    """Chapas a cortar, iguales juntas: «2 de 1.180 × 860 × 1,5 mm; 1 de …» ("" si no hay chapas)."""
    g = {}
    for w, h, e, q in c["chapas"]:
        k = f"{_num(w, 1)} × {_num(h, 1)} × {_num(e, 1)} mm"
        g[k] = g.get(k, 0) + q
    return "; ".join(idioma.trad("{n} de {medida}", n=q, medida=k) for k, q in g.items())


def texto_medidas_item(it):
    """Medidas del título de cada ítem: «vano A × B mm» o, en la reja de ventana con otra medida que el hueco, la reja
    y el hueco («reja 1.300 × 1.070 mm (hueco 1.200 × 1.000, sobresale 50 a los costados, 40 arriba, 30 abajo)»)."""
    w, h = medida_reja(it)
    if it["tipo"] != "reja_ventana" or (abs(w - it["ancho"]) < 1e-9 and abs(h - it["alto"]) < 1e-9):
        return idioma.trad("vano {w} × {h} mm", w=_num(it['ancho'], 0), h=_num(it['alto'], 0))
    hueco = idioma.trad("hueco {w} × {h}", w=_num(it['ancho'], 0), h=_num(it['alto'], 0))
    if reja_sobrepuesta(it):
        como = idioma.trad("sobresale {lat} a los costados, {arr} arriba, {abj} abajo", lat=_num(it["sob_lat"], 1),
                           arr=_num(it["sob_arr"], 1), abj=_num(it["sob_abj"], 1))
    else:
        como = idioma.trad("holgura {h} en el hueco", h=_num(it["holg_hueco"], 1))
    return idioma.trad("reja {w} × {h} mm ({hueco}, {como})", w=_num(w, 1), h=_num(h, 1), hueco=hueco, como=como)


def guardar_pdf(ruta, c, proyecto="", empresa="", pie="", elevacion=True):
    """Un solo PDF: lista de corte de todos los perfiles (con marca, ángulos a despuntar y croquis del lado), las barras
    de cada perfil con sus marcas y, si elevacion, una hoja con el dibujo de cada ítem. proyecto: nombre del proyecto
    guardado ("" = sin guardar); va en una línea propia, no en el título."""
    from fpdf import FPDF
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    titulo = TITULO_PDF
    pdf.set_title(_t(titulo))
    pdf.set_creator(_t(pie or "optiMAX"))
    pag = {"n": 0}

    def hoja():
        pag["n"] += 1
        pdf.add_page()
        pdf.set_text_color(20, 20, 20)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_xy(MARGEN, MARGEN)
        pdf.cell(ANCHO - 70, 7, _t(titulo))
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(110, 110, 110)
        pdf.set_xy(HOJA_W - MARGEN - 70, MARGEN)
        pdf.cell(70, 7, _t(empresa or idioma.trad("Lista de corte")), align="R")
        pdf.set_draw_color(150, 150, 150)
        pdf.set_line_width(0.3)
        pdf.line(MARGEN, MARGEN + 9, HOJA_W - MARGEN, MARGEN + 9)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_xy(MARGEN, HOJA_H - 10)
        pdf.cell(ANCHO, 5, _t(f"{pie}   ·   {datetime.date.today().strftime('%d/%m/%Y')}"), align="L")
        pdf.set_xy(MARGEN, HOJA_H - 10)
        pdf.cell(ANCHO, 5, _t(idioma.trad("Página {n}", n=pag['n'])), align="R")
        aviso_medidas(pdf, MARGEN, HOJA_H - 15, ANCHO)
        return MARGEN + 13

    def texto(x, y, w, h, txt, tam=9, neg="", color=(25, 25, 25), al="L"):
        pdf.set_font("Helvetica", neg, tam)
        pdf.set_text_color(*color)
        pdf.set_xy(x, y)
        pdf.cell(w, h, _t(txt), align=al)

    def chip(x, y, f, lado=4.6):
        pdf.set_fill_color(*rgb(f["color"]))
        pdf.set_draw_color(*_oscuro(f["color"]))
        pdf.set_line_width(0.2)
        pdf.rect(x, y, lado * 1.6, lado, "DF")
        texto(x, y + 0.1, lado * 1.6, lado - 0.2, f["marca"], 8, "B", (15, 15, 15), "C")

    def poligono(pts, X, Y):
        for i in range(len(pts)):
            (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % len(pts)]
            pdf.line(X(x1), Y(y1), X(x2), Y(y2))

    # --- hoja 1: resumen y lista de corte
    y = hoja()
    ln = lineas_resumen(c, proyecto)
    for t in ln:
        texto(MARGEN, y, ANCHO, 5, t, 9, "B" if t.startswith(idioma.trad("Piezas:")) else "")
        y += 5.2
    texto(MARGEN, y, ANCHO, 4.5, idioma.trad("Largo punta a punta: cortar a escuadra a ese largo y después despuntar. Ángulos medidos "
                                 "desde la escuadra (0° = recto). Trapecio: puntas largas del mismo lado; paralelos: en "
                                 "lados opuestos (ver croquis)."), 7.8, "I", (100, 100, 100))
    y += 7
    cols = [(idioma.trad("Marca"), 14, "C"), (idioma.trad("Perfil"), 58, "L"), (idioma.trad("Largo (mm)"), 24, "R"), (idioma.trad("Corte"), 46, "L"),
            (idioma.trad("Croquis"), 34, "C"), (idioma.trad("Cant."), 16, "R"), (idioma.trad("Uso"), ANCHO - 192, "L")]

    def cabecera(y):
        pdf.set_fill_color(235, 238, 243)
        pdf.rect(MARGEN, y, ANCHO, 6, "F")
        x = MARGEN
        for t, w, al in cols:
            texto(x + 1, y + 0.5, w - 2, 5, t, 8.5, "B", (25, 25, 25), al)
            x += w
        return y + 6.5

    y = cabecera(y)
    alto = 7.0
    for i, f in enumerate(c["filas"]):
        if y + alto > HOJA_H - 16:
            y = cabecera(hoja())
        if i % 2:
            pdf.set_fill_color(246, 247, 249)
            pdf.rect(MARGEN, y, ANCHO, alto, "F")
        x = MARGEN
        chip(x + 3, y + 1.2, f)
        x += cols[0][1]
        vals = [rotulo(f["perfil"]), barras.med(f["largo"], 1), texto_corte(f["corte"])]     # «· 20 de frente»
        for (t, w, al), v in zip(cols[1:4], vals):
            texto(x + 1, y + 1, w - 2, 5, v, 8.5, "B" if t == idioma.trad("Largo (mm)") else "", (25, 25, 25), al)
            x += w
        pdf.set_draw_color(40, 40, 40)
        pdf.set_line_width(0.25)
        cw = cols[4][1]
        pts = croquis(f["corte"], cw - 8, 3.6)
        poligono(pts, lambda u, x0=x + 4: x0 + u, lambda v, y0=y + 1.7: y0 + 3.6 - v)
        x += cw
        texto(x + 1, y + 1, cols[5][1] - 2, 5, str(f["cant"]), 8.5, "B", (25, 25, 25), "R")
        x += cols[5][1]
        texto(x + 2, y + 1, cols[6][1] - 3, 5, ", ".join(sorted(idioma.trad_var(u) for u in f["usos"])), 8, "", (70, 70, 70))
        y += alto
    for av in c["avisos"]:
        if y + 6 > HOJA_H - 16:
            y = hoja()
        texto(MARGEN, y + 1, ANCHO, 5, "! " + av, 8.5, "B", (180, 30, 30))
        y += 5.5

    # --- barras de cada perfil
    for g in c["grupos"]:
        if not g["patrones"]:
            continue
        p = g["perfil"]
        if y + 40 > HOJA_H - 16:
            y = hoja()
        else:
            y += 6
        texto(MARGEN, y, ANCHO, 6, idioma.trad_n("{perfil}:  {n} barra de {largo} mm   ·   aprovechamiento {ap} %",
                                                 "{perfil}:  {n} barras de {largo} mm   ·   aprovechamiento {ap} %",
                                                 g['n_barras'], perfil=p.nombre, largo=_num(p.largo, 0),
                                                 ap=_num(g['aprovechamiento'] * 100, 1)),
              11, "B")
        y += 8
        esc = ANCHO / p.largo
        alto_b, paso = 10.0, 22.0
        for k, pt in enumerate(g["patrones"], 1):
            if y + paso > HOJA_H - 16:
                y = hoja()
            texto(MARGEN, y, 100, 5, idioma.trad("Patrón {k}: {n} barras iguales", k=k, n=pt['n']) if pt["n"] > 1
                  else idioma.trad("Patrón {k}: 1 barra", k=k), 9, "B")
            texto(MARGEN + 100, y, ANCHO - 100, 5, " + ".join(f"{m} {barras.med(x)}" for x, m in pt["piezas"])
                  + "   " + idioma.trad("(sobrante {mm})", mm=barras.med(pt['sobrante'])), 8.5, "", (90, 90, 90), "R")
            yb, x = y + 6, MARGEN
            for largo, m in pt["piezas"]:
                f = next(ff for ff in c["filas"] if ff["marca"] == m)
                w = largo * esc
                pdf.set_fill_color(*rgb(f["color"]))
                pdf.set_draw_color(60, 60, 60)
                pdf.set_line_width(0.25)
                pdf.rect(x, yb, w, alto_b, "DF")
                txt = f"{m} {barras.med(largo)}"
                pdf.set_font("Helvetica", "B", 8.5)
                if pdf.get_string_width(_t(txt)) > w - 0.6:
                    txt = m
                texto(x, yb + alto_b / 2 - 2, w, 4, txt, 8.5, "B", (15, 15, 15), "C")
                x += (largo + c["corte"]) * esc
            if pt["sobrante"] > 1e-6:
                xs = MARGEN + (sum(v for v, _ in pt["piezas"]) + (len(pt["piezas"]) - 1) * c["corte"]) * esc
                pdf.set_fill_color(235, 235, 235)
                pdf.rect(xs, yb, pt["sobrante"] * esc, alto_b, "DF")
                if pt["sobrante"] * esc > 12:
                    texto(xs, yb + alto_b / 2 - 2, pt["sobrante"] * esc, 4, _num(pt["sobrante"], 0), 7.5, "",
                          (110, 110, 110), "C")
            y += paso

    # --- elevación de cada ítem
    if elevacion:
        for it, R in zip(c["items"], c["resultados"]):
            if R is None:
                continue
            y = hoja()
            arm = texto_armado(normalizar_item(it))      # «… · Chapa ciega (3 paños a lo ancho) · …»
            texto(MARGEN, y, ANCHO, 6, f"{it['nombre']}  x{it['cantidad']}   ·   {idioma.trad_var(TEXTO[it['tipo']])}   ·   "
                                       f"{idioma.trad_var(TEXTO[it['relleno']])}{f' ({arm})' if arm else ''}   ·   "
                                       + texto_medidas_item(it), 11, "B")
            xmin, ymin, xmax, ymax = limites(R, cotas=True)
            zw, zh = ANCHO - 8, HOJA_H - y - 30
            s = min(zw / (xmax - xmin), zh / (ymax - ymin))
            ox = MARGEN + 4 + (zw - (xmax - xmin) * s) / 2
            oy = y + 10 + zh - (zh - (ymax - ymin) * s) / 2
            X = lambda u: ox + (u - xmin) * s
            Y = lambda v: oy - (v - ymin) * s
            W, H = R.vano
            pdf.set_draw_color(160, 160, 160)
            pdf.set_line_width(0.2)
            poligono(rect_pts(0, 0, W, H), X, Y)
            mejor = {}
            for nom_capa, pts, k in R.formas:
                f = c["marcas"].get(k)
                pdf.set_draw_color(*(_oscuro(f["color"], 0.25) if f else (120, 120, 120)))
                pdf.set_line_width(0.3 if nom_capa in ("MARCO", "TRAVESANO") else 0.22)
                poligono(pts, X, Y)
                if f:
                    bx, by = [X(p[0]) for p in pts], [Y(p[1]) for p in pts]
                    area = (max(bx) - min(bx)) * (max(by) - min(by))
                    if max(by) - min(by) > max(bx) - min(bx):
                        cen = ((min(bx) + max(bx)) / 2, max(by) - 0.3 * (max(by) - min(by)))
                    else:
                        cen = (min(bx) + 0.3 * (max(bx) - min(bx)), (min(by) + max(by)) / 2)
                    if f["marca"] not in mejor or area > mejor[f["marca"]][0]:
                        mejor[f["marca"]] = (area, cen, f)
            for _, (cx, cy), f in mejor.values():
                chip(cx - 3.7, cy - 2.3, f)
            # cotas de armado (texto de 5 pt ≈ 1,76 mm en el papel)
            th = 1.76 / s
            pdf.set_draw_color(30, 110, 60)
            pdf.set_line_width(0.15)
            for cota in R.cotas:
                lineas, textos = trazos_cota(cota, th, R.u)
                for x1, y1, x2, y2 in lineas:
                    pdf.line(X(x1), Y(y1), X(x2), Y(y2))
                for tx, ty, txt, al, _ in textos:
                    w = len(txt) * 1.2 + 2
                    x_t = X(tx) - w / 2 if al == "C" else (X(tx) if al == "L" else X(tx) - w)
                    texto(x_t, Y(ty) - 1.2, w, 2.4, txt, 5, "", (20, 90, 45), al)
            texto(MARGEN, HOJA_H - 19.5, ANCHO, 4, idioma.trad("Cotas en mm, acumuladas desde el canto exterior izquierdo / inferior de "
                                                 "cada hoja hasta la cara de cada pieza. En las piezas inclinadas: dónde "
                                                 "apoya su borde sobre el marco o el travesaño."), 7, "I", (100, 100, 100))
    pdf.output(ruta)
