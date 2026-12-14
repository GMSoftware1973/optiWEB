"""Paleta única de optiMAX (fase 1 de PLAN_INTEGRACION.md).

TODOS los colores de la pantalla salen de acá: para cambiar un color de la interfaz se cambia en este archivo y
en ningún otro. `test_tema.py` falla si aparece un color «#rrggbb» escrito en otro archivo del programa.

Organización: por **rol** (para qué se usa el color), no por tono. Un mismo tono puede tener dos roles distintos
(por ejemplo el blanco del texto sobre un botón y el blanco del fondo de un dibujo): así se pueden separar después
sin buscar por todo el programa.

Fuera de este archivo quedan, a propósito:
- la ventana «Activar PRO» (no se toca: ver test_licencia_intacta.py) y licencia.py / pagos*.py;
- los colores de los PDF (plano.py, presupuesto.py, portones / tolvas / escaleras): son documentos impresos, no pantalla;
- las pruebas (test_*.py).

Este módulo no importa customtkinter: lo pueden usar los motores (portones.py, desarrollos/) sin cargar la interfaz.
Un color de pantalla puede ser un texto «#rrggbb» o un par («claro», «oscuro») como los acepta customtkinter.
"""

# ---------------------------------------------------------------- paleta principal (la que reciben las ventanas)
# Las claves son las de siempre (PALETAS["optimax"] de nesting.py): las ventanas las leen como T["ACCENT"], etc.
PALETA = dict(
    # superficies
    BG="#f1f2f2",               # fondo de la ventana
    PANEL="#ffffff",            # paneles
    CARD="#ffffff",             # tarjetas y recuadros
    CARD2="#e9edeb",            # tarjeta secundaria, botones neutros
    SOMBRA="#e3e6e4",
    ZEBRA="#f0f3f1",            # renglones alternados de las tablas
    TIP="#ffffff",              # cartelito al pasar el mouse
    CAMPO="#ffffff",            # fondo de los campos de texto (= paneles salvo en grafito)
    BORDE="#d3dcd6",
    BORDE_SEG="#c5ced6",
    # texto
    TXT="#202725",
    TXT_ACCION="#202725",       # texto sobre el botón amarillo (oscuro en todas las paletas)
    SUB="#52615a",
    MUTED="#5d6a63",
    # interacción
    ACCENT="#176b46",           # acción principal, selección, foco
    ACCENT_H="#105337",
    ACCENT_TXT="#176b46",       # texto de acento sobre fondo claro
    ACCION="#ffbc37",           # botón de acción amarillo («Abrir», «Calcular»)
    ACCION_H="#edab25",
    MENTA="#d8f0df",            # resaltado al pasar el mouse
    MENTA_H="#c3e5cd",
    # estados
    VERDE="#177145",            # correcto
    ROJO="#c62828",             # borrar, detener
    ROJO_H="#a52222",
    ERROR="#ba2626",
    AMBAR="#9a520d",            # avisos y marca PRO
    # chapa y plancha
    CHAPA="#42494f",
    CHAPA_BORDE="#a8b5c0",
    SOBRANTE_F="#3e6654",
    SOBRANTE_TXT="#def5e4",
    PLANO="#42494f",
    PLANO_TXT="#e5f0f9",
    CAPAS={"CORTE": "#e5f0f9", "MARCAS": "#ff9e88", "PLEGADO": "#ffce73"},
    # recuadros de resumen (indicadores)
    INDICADOR="#3c4752",
    INDICADOR_TXT="#ffffff",
    INDICADOR_SUB="#d4dce3",
    INDICADOR_FALTA="#ffaaaa",  # «n / total» cuando no entran todas las piezas
    # botón PRO
    PRO_BTN="#9a6212",
    PRO_BTN_H="#7e500e",
)

# ---------------------------------------------------------------- roles sueltos
TXT_SOBRE_ACENTO = "#ffffff"        # texto e íconos sobre un botón o sello de color lleno
PRO_TXT = "#ffffff"                 # texto del botón PRO
MOD_OFF = "#a3abb5"                 # ícono / texto de un botón apagado
ICONO_CLARO = "#ffffff"             # color por defecto de los íconos de módulo
BASE_OSCURA = "#000000"             # con lo que se oscurece un color para el borde (mezclas)
MODO = "light"                      # modo de customtkinter («dark» con la paleta oscura)

# menús (fase 3: barra de menús y clic derecho, como SignForge)
MENU_FONDO = "#ffffff"              # fondo del menú desplegable / contextual
MENU_TXT = "#151a17"
MENU_HOVER = "#d8f0df"              # renglón bajo el mouse (la menta de la paleta)
MENU_BORDE = "#105337"              # borde fino del menú (acento oscuro)
MENU_LINEA = "#cbd2d5"              # separadores
MENU_APAGADO = "#9aa5a0"            # opción que no se puede usar ahora
DIVISOR_PANELES = "#d3dcd6"         # tirador entre los paneles ajustables
SELECCION_PIEZA = "#176b46"         # borde de la pieza elegida en la lista
BARRA_HERRAMIENTAS = "#e9edeb"      # columna de herramientas a la izquierda (chapa, Carteles; 10-dic-2026)
BARRA_HERRAMIENTAS_LINEA = "#d3dcd6"  # separadores de la columna

# Medidas lógicas compartidas por los espacios de trabajo.
RADIO_CONTROL = 2
ALTO_HERRAMIENTA = 30
ANCHO_HERRAMIENTA = 34
ALTO_ESTADO = 26
ALTO_CAMPO = 26
FUENTE_CONTROL = 12
FUENTE_ESTADO = 11

# barra de arriba (cabecera oscura)
CAB_FONDO = "#23272a"
CAB_BORDE = "#46534d"
CAB_GRUPO = "#2d3531"
CAB_BOTON = "#363e3a"
CAB_HOVER = "#45514b"
CAB_TEXTO = "#ffffff"
CAB_ICONO = "#c3d0c8"               # íconos de los botones de la cabecera
CAB_TEXTO_OSCURA = CAB_TEXTO          # letras de la barra oscura (la miniatura de Ajustes → Colores)
CAB_AVISO = "#7a4e00"               # «Sin guardar» en el recuadro del trabajo con la barra clara
BARRA_CLARA = False                 # barra de arriba blanca con letras negras (Ajustes → Colores, 10-dic-2026)
# botón de la DEMO en la cabecera («Versión DEMO · Activar PRO»)
DEMO_BORDE = "#60614d"
DEMO_TXT = "#ffde85"
DEMO_HOVER = "#4b523d"

# pantalla de Inicio
INICIO_FONDO = "#f8faf9"
INICIO_SEPARADOR = "#e6b34a"
INICIO_ICONO_MODULOS = "#ff3131"
INICIO_PIE = "#212629"
INICIO_PIE_TXT = "#ebf1ed"

# controles
SEGMENTO_APAGADO = "#515b61"        # CTkSegmentedButton sin elegir
SEGMENTO_APAGADO_H = "#414b50"
ACCION_VERDE = "#16a34a"            # botón «Actualizar pieza» si la paleta no trae ACCION
ACCION_VERDE_H = "#15803d"
ACCION_SUAVE = ("#e8f1ff", "#102546")   # botón «Subir mi logo» (claro / oscuro)
# secciones con paleta vieja (sin ACCION): claro / oscuro
SECCION_BORDE = ("#a5b2c2", "#47535f")
SECCION_FONDO = ("#ffffff", "#272d35")
SECCION_LINEA = ("#d6dee7", "#394450")
AYUDA_ACENTO = "#2a72d6"            # botón «?» si la ventana no pasa su paleta
AYUDA_ACENTO_H = "#2468c9"

# ---------------------------------------------------------------- dibujos en pantalla
FONDO_DIBUJO = "#ffffff"            # fondo de las vistas de portones / escaleras / tolvas
MINIATURA_FONDO = "#e9edf2"         # fondo de las miniaturas de Crear pieza
COLORES_PIEZAS = ["#4FC3F7", "#81C784", "#FFB74D", "#BA68C8", "#E57373",
                  "#4DB6AC", "#FFD54F", "#7986CB", "#F06292", "#AED581"]   # piezas en la plancha
# marcas de rejas y portones: (color, semilla) — el orden es el de siempre (lo usa portones.py)
COLORES_MARCAS = (("#e15759", 1), ("#4e79a7", 5), ("#59a14f", 3), ("#f28e2b", 30), ("#b07aa1", 6), ("#76b7b2", 4),
                  ("#edc948", 2), ("#9c755f", 34), ("#ff9da7", 221), ("#2f7f8f", 150), ("#8cd17d", 92), ("#d37295", 230),
                  ("#a0cbe8", 141), ("#86754d", 42))
# vista monocromática (relleno, borde) por capa, en cada módulo
MONO_PORTONES = {"CHAPA": ("#d9dee4", "#9aa3ad"), "BARRA": ("#a9bccd", "#4d6378"), "TRAVESANO": ("#6f8396", "#2f3d4a"),
                 "MARCO": ("#3f5163", "#1d2833")}
MONO_ESCALERAS = {"CHAPA": ("#c9d1da", "#7d8894"), "BARRA": ("#a9bccd", "#4d6378"), "TRAVESANO": ("#6f8396", "#2f3d4a"),
                  "MARCO": ("#53667a", "#1d2833")}
MONO_TOLVAS = {"CHAPA": ("#d9dee4", "#9aa3ad"), "MARCO": ("#8fa3b6", "#3f5163"), "BARRA": ("#a9bccd", "#4d6378"),
               "TRAVESANO": ("#6f8396", "#2f3d4a")}
MARCA_SELLO = "#ffffff"             # círculo de la letra de marca
MARCA_TXT = "#1d2833"               # letra de marca en el dibujo
TXT_SOBRE_COLOR = "#111111"         # texto sobre un relleno de color (barras, guillotina, lista de portones)
# barras y guillotina
BARRA_BORDE = "#3a3f48"
BARRA_SOBRANTE = "#e4e7ec"
BARRA_SOBRANTE_CLARO = "#eceff3"
BARRA_SOBRANTE_TXT = "#555a63"
PLANCHA_GUILLOTINA = "#e4e7ec"
CORTE_GUILLOTINA = "#dc2626"
CORTE_GUILLOTINA_SELLO = "#fee2e2"
CORTE_GUILLOTINA_TXT = "#7f1d1d"
# Crear pieza
CAPAS_CREAR = {"CORTE": "#7fb2ff", "MARCAS": "#ff6b6b", "PLEGADO": "#ffd166"}
PRO_ETIQUETA = "#f2a93b"            # «PRO» si la paleta no trae AMBAR
ERROR_CREAR = "#ff8a8a"             # errores si la paleta no trae ERROR
SEPARACION_MAL = "#ff786b"          # separación de logo menor que el mínimo
SEPARACION_BIEN = "#69d6a7"
GUIA_LOGO = "#929ca8"               # bordes de referencia del logo
ERROR_LOGO = "#d13b2c"
# vista 3D de escaleras (escaleras3d.py → la página de vista3d/)
ESCALERA_3D = {"MARCO": "#a65507", "TRAVESANO": "#d97706", "BARRA": "#f4b54f", "CHAPA": "#f7deb0"}
ESCALERA_3D_OTRA = "#cccccc"
# Pieza desde una foto
TRAZO_SOBRE_FOTO = "#36e5ff"
ARCO_FOTO = "#367fcc"
# miniaturas de las figuras (Generador.icono)
FIG_CUERPO = "#f2a33a"
FIG_CUERPO2 = "#d9862a"
FIG_BOCA = "#6f8cff"
FIG_LINEA = "#2b2f36"
FIG_CHAPA = "#c9d1db"               # chapa en las miniaturas de letras y paneles
FIG_MUESTRA_BORDE = "#8a96a3"       # muestras de color del logo
FIG_MUESTRA_TXT_CLARO = "#ffffff"
FIG_MUESTRA_TXT_OSCURO = "#1f2937"
# imágenes 3D del catálogo (Pillow, RGB)
CATALOGO_FONDO = (233, 237, 242)
CATALOGO_ACERO = (112, 140, 178)
CATALOGO_INTERIOR = (34, 62, 120)   # interior de caños y bocas


def paleta():
    """Copia de la paleta principal + los roles que usan las ventanas de módulo (lo que antes armaba nesting.py)."""
    return dict(PALETA)

# ---- Carteles (lo que era SignForge; carteles/ui/paleta.py los toma de acá con el mismo nombre)
CARTELES = dict(
    PANEL="#ffffff",
    CARD="#edf2ef",
    TILE="#f7f9f8",
    TEXT="#202725",
    SUB="#52615a",
    MUTED="#5d6a63",
    BORDER="#d3dcd6",
    ACCENT="#176b46",
    ACCENT_HOVER="#105337",
    ACCENT_INK="#176b46",       # texto / ícono de acento sobre fondo de panel (más claro en la paleta oscura)
    ACTION="#ffbc37",
    ACTION_HOVER="#edab25",
    ERROR="#ba2626",
    DEMO_RED="#ab2b32",
    DEMO_RED_HOVER="#842128",
    DEMO_YELLOW="#ffe36b",
    WARNING="#886014",
    WARNING_HIGHLIGHT="#f5ab35",
    ERROR_HIGHLIGHT="#ef6161",
    WARNING_BG="#fff3da",
    ERROR_BG="#fbe9e8",
    STEEL="#394449",
    CUT="#e7eff3",
    CUT_VOID="#344045",
    DIMENSION="#d4dce3",
    COTA="#e2eaf0",
    RULER_BG="#293238",
    RULER_EDGE="#75858f",
    CUT_VIEW="#273238",
    CUT_OUTER_LINE="#e8eef2",
    CUT_INNER_LINE="#79d6f1",
    CUT_BRIDGE="#70d9a2",
    HEADER="#23272a",
    HEADER_BORDER="#46534d",
    HEADER_BUTTON="#363e3a",
    HEADER_HOVER="#45514b",
    HEADER_INK="#ffffff",
    MINT="#d8f0df",
    MINT_HOVER="#c3e5cd",
    BRIDGE_GUIDE="#2a72d6",
    GRID_MINOR="#414e53",
    GRID_MAJOR="#4a585e",
    AXIS="#829395",
    ALIGN="#319d79",
    ALIGN_LABEL="#acebd3",
    LAYOUT_ACTIVE="#168562",
    LAYOUT_INACTIVE="#7c9f9b",
    SELECTION_EDGE="#65e8af",
    SELECTION_HALO="#123e30",
    FRAME_INK="#304b47",
    SLIDER_TRACK="#939ba2",  # Pista del deslizador en el tema claro de optiMAX.
    WORK_BG="#e9edee",
    WORK_LINE="#cbd2d5",
    WORK_ROW="#f2f4f5",
    WORK_HOVER="#e5eaec",
    WORK_SELECTED="#e4f0ea",
    WORK_SELECTED_INK="#174d39",
    CONTEXT_MENU_INK="#151a17",
    COMMAND_BUTTON="#2b3134",
    COMMAND_HOVER="#3e484d",
    COMMAND_INK="#edf2f4",
    COMMAND_DISABLED="#9ba4a8",
    COMMAND_DIVIDER="#4b565b",
)


# ---------------------------------------------------------------- colores elegidos por el usuario (Ajustes → Colores)
# 9-dic-2026 (pedido de Max): unos pocos ROLES; cada uno arrastra a los colores de arriba que cumplen ese papel. El
# usuario elige una de las PALETAS_LISTAS (no cada color). Se guarda en colores.json (en la carpeta de datos: %APPDATA%\NestingCNC instalado, junto al .py como
# script) y se aplican AL IMPORTAR este módulo, antes de que las ventanas lean sus colores: un cambio se ve al reiniciar.
# Sin colores.json (o con un archivo roto) todo queda exactamente como arriba.
# Rol = (clave, destinos con el color tal cual, destinos «mouse encima» (más oscuros), destinos tenues (mezcla con blanco)).
# Un destino es (diccionario, clave) o (None, nombre de una constante de este módulo).
ROLES = (
    ("acento", (("PALETA", "ACCENT"), ("PALETA", "ACCENT_TXT"), (None, "SELECCION_PIEZA"), ("CARTELES", "ACCENT"),
                ("CARTELES", "ACCENT_INK"), (None, "AYUDA_ACENTO")),
     (("PALETA", "ACCENT_H"), (None, "MENU_BORDE"), ("CARTELES", "ACCENT_HOVER"), (None, "AYUDA_ACENTO_H")),
     (("PALETA", "MENTA"), (None, "MENU_HOVER"), ("CARTELES", "MINT"), ("CARTELES", "WORK_SELECTED"))),
    ("accion", (("PALETA", "ACCION"), ("CARTELES", "ACTION")),
     (("PALETA", "ACCION_H"), ("CARTELES", "ACTION_HOVER")), ()),
    ("fondo", (("PALETA", "BG"), (None, "INICIO_FONDO")), (), ()),
    ("paneles", (("PALETA", "PANEL"), ("PALETA", "CARD"), ("PALETA", "TIP"), ("PALETA", "CAMPO"), ("CARTELES", "PANEL"),
                 (None, "MENU_FONDO")),
     (), ()),
    ("texto", (("PALETA", "TXT"), ("PALETA", "TXT_ACCION"), ("CARTELES", "TEXT"), (None, "MENU_TXT"),
               ("CARTELES", "CONTEXT_MENU_INK")), (), ()),
    ("texto2", (("PALETA", "SUB"), ("PALETA", "MUTED"), ("CARTELES", "SUB"), ("CARTELES", "MUTED")), (), ()),
    ("cabecera", ((None, "CAB_FONDO"), ("CARTELES", "HEADER")), (), ()),
    ("iconos", ((None, "CAB_ICONO"),), (), ()),
    ("aviso", (("PALETA", "AMBAR"), ("PALETA", "PRO_BTN"), ("CARTELES", "WARNING")), (("PALETA", "PRO_BTN_H"),), ()),
    ("error", (("PALETA", "ERROR"), ("PALETA", "ROJO"), ("CARTELES", "ERROR")), (("PALETA", "ROJO_H"),), ()),
    ("correcto", (("PALETA", "VERDE"),), (), ()),
    ("plancha", (("PALETA", "CHAPA"), ("PALETA", "PLANO")), (), ()),
    ("trabajo", (("CARTELES", "WORK_BG"),), (), ()),
    ("estado", ((None, "INICIO_PIE"),), (), ()),
)
# la cabecera arrastra sus botones y bordes, un poco más claros que el fondo de la barra
_CABECERA_CLARA = ((None, "CAB_GRUPO", .07), (None, "CAB_BOTON", .11), (None, "CAB_HOVER", .19), (None, "CAB_BORDE", .2),
                   ("CARTELES", "HEADER_BUTTON", .11), ("CARTELES", "HEADER_HOVER", .19), ("CARTELES", "HEADER_BORDER", .2))
MEZCLA_CLARA = "#ffffff"              # con lo que se aclara un color (mezclas)


def _rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mezcla(c1, c2, t):
    """c1 llevado una fracción t hacia c2 («#rrggbb»)."""
    a, b = _rgb(c1), _rgb(c2)
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def es_color(c):
    return isinstance(c, str) and len(c) == 7 and c[0] == "#" and all(x in "0123456789abcdefABCDEF" for x in c[1:])


def contraste(c1, c2):
    """Relación de contraste WCAG entre dos colores (1 a 21; 4,5 = texto legible)."""
    def lum(c):
        r, g, b = (x / 255 for x in _rgb(c))
        r, g, b = ((x / 12.92) if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in (r, g, b))
        return .2126 * r + .7152 * g + .0722 * b
    l1, l2 = sorted((lum(c1), lum(c2)), reverse=True)
    return (l1 + .05) / (l2 + .05)


def _leer_destino(d):
    base, clave = d
    return (globals()[base] if base else globals())[clave]


def _poner(d, valor):
    base, clave = d
    (globals()[base] if base else globals())[clave] = valor


FABRICA = {clave: _leer_destino(dest[0]) for clave, dest, *_ in ROLES}   # los colores de optiMAX, antes de lo del usuario
_FABRICA_TODO = {d: _leer_destino(d) for _c, a, b, c in ROLES for d in a + b + c}
_FABRICA_TODO.update({d[:2]: _leer_destino(d[:2]) for d in _CABECERA_CLARA})


# Paletas listas para elegir (9-dic, Max: «dos / tres paletas definidas… que se pueda seleccionar, no cada cosa en
# particular»). Cada una = los roles que cambia (lo que no nombra queda de fábrica). «original» = la de siempre.
PALETAS_LISTAS = {
    "original": {},
    "azul": {"acento": "#1f5fbf", "fondo": "#f1f3f7", "texto": "#1e2633", "texto2": "#4d5a6c", "cabecera": "#15213a",
             "iconos": "#c9d6f2", "trabajo": "#e8edf5", "estado": "#15213a", "correcto": "#1d7a4c"},
    # grafito (10-dic-2026, Max: la de SignForge rediseñado, estilo Gravit Designer; la de todos por defecto y reemplaza a
    # «oscura»): paneles #26292d, acento azul #2d6fd0, texto de acento #6fb1ff, barra de arriba #17191b, lienzo #15171a.
    # «_extra» = colores que no son de ningún rol (superficies, bordes, tenues, textos de acento sobre fondo oscuro, los
    # de Carteles con el nombre de SignForge) y el modo de customtkinter
    "grafito": {"acento": "#2d6fd0", "fondo": "#15171a", "paneles": "#26292d", "texto": "#e8eaed", "texto2": "#a6adb4",
                "cabecera": "#17191b", "iconos": "#c9ced4", "aviso": "#e6b450", "error": "#ff8a80", "correcto": "#4cc38a",
                "plancha": "#2f3338", "trabajo": "#1d1f22", "estado": "#17191b",
                "_extra": {
                    (None, "MODO"): "dark",
                    ("PALETA", "ACCENT_H"): "#255cad", ("CARTELES", "ACCENT_HOVER"): "#255cad",
                    ("PALETA", "TXT_ACCION"): "#202725", ("PALETA", "ACCENT_TXT"): "#6fb1ff", ("CARTELES", "ACCENT_INK"): "#6fb1ff",
                    ("PALETA", "CARD2"): "#2f3338", ("PALETA", "SOMBRA"): "#111315", ("PALETA", "ZEBRA"): "#2a2d31",
                    ("PALETA", "BORDE"): "#41464c", ("PALETA", "BORDE_SEG"): "#4b5257", ("PALETA", "CAMPO"): "#1e2124",
                    ("PALETA", "MENTA"): "#2b3a4f", ("PALETA", "MENTA_H"): "#33465f",
                    ("PALETA", "PRO_BTN"): "#9a6212", ("PALETA", "PRO_BTN_H"): "#7e500e",
                    ("PALETA", "ROJO"): "#c62828", ("PALETA", "ROJO_H"): "#a52222",
                    ("PALETA", "INDICADOR"): "#2f3338",
                    (None, "BARRA_HERRAMIENTAS"): "#212427", (None, "BARRA_HERRAMIENTAS_LINEA"): "#33373c",
                    (None, "SELECCION_PIEZA"): "#6cb6ff", (None, "MENU_HOVER"): "#2b3a4f",
                    (None, "MENU_LINEA"): "#41464c", (None, "MENU_APAGADO"): "#7d858c",
                    (None, "MENU_BORDE"): "#41464c", (None, "DIVISOR_PANELES"): "#33373c",
                    (None, "SEGMENTO_APAGADO"): "#41464c", (None, "SEGMENTO_APAGADO_H"): "#4b5257",
                    ("CARTELES", "CARD"): "#2f3338", ("CARTELES", "TILE"): "#2a2d31", ("CARTELES", "BORDER"): "#41464c",
                    ("CARTELES", "MINT"): "#2b3a4f", ("CARTELES", "MINT_HOVER"): "#33465f",
                    ("CARTELES", "WARNING_BG"): "#3b3222", ("CARTELES", "ERROR_BG"): "#3f2626",
                    ("CARTELES", "HEADER_BORDER"): "#2c3034", ("CARTELES", "HEADER_BUTTON"): "#26292d",
                    ("CARTELES", "HEADER_HOVER"): "#33373c", ("CARTELES", "SLIDER_TRACK"): "#4a5057",
                    ("CARTELES", "FRAME_INK"): "#a9cdf5", ("CARTELES", "ALIGN"): "#3f9be0",
                    ("CARTELES", "ALIGN_LABEL"): "#b9d6f5", ("CARTELES", "LAYOUT_ACTIVE"): "#4a9eff",
                    ("CARTELES", "LAYOUT_INACTIVE"): "#7d93ab", ("CARTELES", "SELECTION_EDGE"): "#6cb6ff",
                    ("CARTELES", "SELECTION_HALO"): "#13304f", ("CARTELES", "STEEL"): "#1b1e21",
                    ("CARTELES", "CUT_VIEW"): "#15171a", ("CARTELES", "CUT_VOID"): "#22262a",
                    ("CARTELES", "RULER_BG"): "#1e2124", ("CARTELES", "RULER_EDGE"): "#5b636b",
                    ("CARTELES", "GRID_MINOR"): "#25292d", ("CARTELES", "GRID_MAJOR"): "#2f3439",
                    ("CARTELES", "AXIS"): "#6c767f",
                    ("CARTELES", "WORK_LINE"): "#383c41", ("CARTELES", "WORK_ROW"): "#2c2f34",
                    ("CARTELES", "WORK_HOVER"): "#363a40", ("CARTELES", "WORK_SELECTED"): "#2d4766",
                    ("CARTELES", "WORK_SELECTED_INK"): "#cfe3ff",
                    ("CARTELES", "COMMAND_BUTTON"): "#26292d", ("CARTELES", "COMMAND_HOVER"): "#33373c",
                    ("CARTELES", "COMMAND_DISABLED"): "#6f777f", ("CARTELES", "COMMAND_DIVIDER"): "#41464c",
                    ("CARTELES", "WARNING"): "#e6b450",
                }},
    "rojo": {"acento": "#a8261f", "fondo": "#f5f1f0", "texto": "#2a2120", "texto2": "#665452", "cabecera": "#2e1a1a",
             "iconos": "#ecc9c5", "trabajo": "#f0eae9", "estado": "#2e1a1a", "error": "#7d1414"},
}

PALETAS_LISTAS = {k: PALETAS_LISTAS[k] for k in ("grafito", "original", "azul", "rojo")}     # orden de las tarjetas
PALETA_DEFECTO = "grafito"      # la de todos sin colores.json (10-dic-2026, decisión de Max)
VIEJAS = {"oscura": "grafito"}   # nombres de antes guardados en colores.json
for _p in PALETAS_LISTAS.values():          # lo que tocan los «_extra» también vuelve a fábrica en aplicar()
    _FABRICA_TODO.update({d: _leer_destino(d) for d in _p.get("_extra", {})})

# Barra de menú (10-dic-2026, Max: como la «Configuración» de SignForge): oscura (la de la paleta) o clara = blanca con
# letras negras, con cualquier paleta. Se aplica después de la paleta y pisa solo lo de la barra de arriba.
BARRAS = {
    "oscura": {},
    "clara": {(None, "BARRA_CLARA"): True,
              (None, "CAB_FONDO"): "#ffffff", (None, "CAB_BORDE"): "#d5dadd", (None, "CAB_GRUPO"): "#f4f6f7",
              (None, "CAB_BOTON"): "#eef1f3", (None, "CAB_HOVER"): "#e2e6e9", (None, "CAB_TEXTO"): "#15191c",
              (None, "CAB_ICONO"): "#3b4248",
              (None, "DEMO_BORDE"): "#d9b25c", (None, "DEMO_TXT"): "#8a5a00", (None, "DEMO_HOVER"): "#f7ecd4",
              ("CARTELES", "HEADER"): "#ffffff", ("CARTELES", "HEADER_BORDER"): "#d5dadd",
              ("CARTELES", "HEADER_BUTTON"): "#eef1f3", ("CARTELES", "HEADER_HOVER"): "#e2e6e9",
              ("CARTELES", "HEADER_INK"): "#15191c"},
}
BARRA_DEFECTO = "oscura"
_FABRICA_TODO.update({d: _leer_destino(d) for d in BARRAS["clara"]})


def colores_de(paleta):
    """Los 14 roles de una paleta lista (los que no nombra, de fábrica)."""
    return {**FABRICA, **{k: v for k, v in PALETAS_LISTAS.get(paleta, {}).items() if k in FABRICA}}


def ruta_colores():
    """colores.json en la carpeta de datos (la misma de config_nesting.json). OPTIMAX_COLORES = otra ruta (pruebas)."""
    import os
    import sys
    if os.environ.get("OPTIMAX_COLORES"):
        return os.environ["OPTIMAX_COLORES"]
    if getattr(sys, "frozen", False):
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "NestingCNC", "colores.json")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "colores.json")


def _leer_colores():
    import json
    try:
        with open(ruta_colores(), encoding="utf-8") as fh:
            datos = json.load(fh)
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def leer_paleta():
    """La paleta elegida en colores.json (`PALETA_DEFECTO` si no hay archivo o no se entiende; «oscura» = grafito)."""
    nombre = _leer_colores().get("paleta")
    nombre = VIEJAS.get(nombre, nombre)
    return nombre if nombre in PALETAS_LISTAS else PALETA_DEFECTO


def leer_barra():
    """La barra de menú elegida en colores.json (`BARRA_DEFECTO` = oscura si no hay o no se entiende)."""
    nombre = _leer_colores().get("barra")
    return nombre if nombre in BARRAS else BARRA_DEFECTO


def aplicar(colores, barra=BARRA_DEFECTO):
    """Pone los roles elegidos en las constantes de arriba (los que no vienen quedan de fábrica) y después la barra
    de menú (`BARRAS`)."""
    for d, v in _FABRICA_TODO.items():
        _poner(d, v)
    for clave, dest, hover, tenue in ROLES:
        c = colores.get(clave)
        if not c or c == FABRICA[clave]:
            continue
        for d in dest:
            _poner(d, c)
        for d in hover:
            _poner(d, mezcla(c, BASE_OSCURA, .18))
        for d in tenue:
            _poner(d, mezcla(c, MEZCLA_CLARA, .84))
        if clave == "cabecera":
            for base, k, t in _CABECERA_CLARA:
                _poner((base, k), mezcla(c, MEZCLA_CLARA, t))
    for d, v in colores.get("_extra", {}).items():
        _poner(d, v)
    for d, v in BARRAS.get(barra, {}).items():
        _poner(d, v)


def guardar_paleta(nombre, barra=None):
    """Guarda la paleta y la barra de menú elegidas (`barra` None = la guardada); las de fábrica (grafito, barra
    oscura) borran el archivo."""
    import json
    import os
    barra = leer_barra() if barra is None else barra
    if nombre not in PALETAS_LISTAS or barra not in BARRAS:
        raise ValueError(nombre)
    ruta = ruta_colores()
    if nombre == PALETA_DEFECTO and barra == BARRA_DEFECTO:
        if os.path.exists(ruta):
            os.remove(ruta)
        return
    datos = {"paleta": nombre}
    if barra != BARRA_DEFECTO:
        datos["barra"] = barra
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(datos, fh)


PALETA_ELEGIDA = leer_paleta()      # la de colores.json al arrancar (la que se ve en pantalla)
BARRA_ELEGIDA = leer_barra()
aplicar(PALETAS_LISTAS[PALETA_ELEGIDA], BARRA_ELEGIDA)
