"""
Plano de armado en PDF: una página por pieza con marcas o líneas de plegado.

El DXF que va a la mesa lleva solo la capa CORTE; las marcas (MARCAS) y los pliegues (PLEGADO) se
dibujan acá, a escala normalizada (imprimir al 100 %), con las medidas generales y los datos de la pieza.
Usa fpdf2 (pip install fpdf2). Solo dibuja con líneas y texto, así anda también con el «fpdf» viejo
(PyFPDF 1.7), que usa el mismo nombre de módulo y no tiene trazos cortados, polilíneas ni texto girado.
"""
import datetime
import math

import idioma

from ezdxf import path as ezpath

CAPAS_PLANO = ("CORTE", "MARCAS", "PLEGADO")
COLOR = {"CORTE": (20, 20, 20), "MARCAS": (215, 40, 40), "PLEGADO": (30, 90, 220)}
NOMBRE_CAPA = {"CORTE": idioma.trad("Corte"), "MARCAS": idioma.trad("Marcas de armado"), "PLEGADO": idioma.trad("Líneas de plegado")}
ESCALAS = (1, 2, 2.5, 5, 10, 15, 20, 25, 50, 75, 100, 150, 200, 250, 500, 1000)
HOJA_W, HOJA_H, MARGEN = 297.0, 210.0, 12.0            # A4 apaisada, mm
ZONA = (92.0, 30.0, HOJA_W - MARGEN, HOJA_H - 18.0)   # área del dibujo: x0, y0, x1, y1
# Aviso al pie de todos los PDF para el usuario (no en el presupuesto para el cliente): 4 mm, de HOJA_H − 15 a − 11
# en español (las pruebas lo comparan); se muestra traducido con idioma.trad_var(AVISO_MEDIDAS)
AVISO_MEDIDAS = idioma.marca("Verificá todas las medidas antes de cortar o fabricar. GMSoftware (optiMAX) no se "
                             "responsabiliza por errores de medida, material o fabricación derivados del uso de este "
                             "documento.")


def trazos(entidades, escala=1.0):
    """[(capa, [(x, y), ...])] de las entidades de las capas CORTE / MARCAS / PLEGADO, en mm."""
    out = []
    for e in entidades:
        capa = e.dxf.layer.upper()
        capa = capa if capa in CAPAS_PLANO else "CORTE"
        try:
            pts = [(v.x * escala, v.y * escala) for v in ezpath.make_path(e).flattening(0.05)]
        except Exception:
            continue
        if len(pts) >= 2:
            out.append((capa, pts))
    return out


def tiene_marcas(entidades):
    """True si alguna entidad está en MARCAS o PLEGADO (la pieza necesita plano)."""
    return any(e.dxf.layer.upper() in ("MARCAS", "PLEGADO") for e in entidades)


def datos_origen(origen):
    """Figura y parámetros de una pieza creada en la app, como [(etiqueta, valor)]."""
    if not origen or not origen.get("gen"):
        return []
    if origen["gen"] == "cartel_sfg":
        return [(idioma.trad("Figura"), idioma.trad("Cartel"))]
    try:
        import desarrollos
        g = next((x for x in desarrollos.cargar() if x.id == origen["gen"]), None)
    except Exception:
        g = None
    if g is None:
        return [(idioma.trad("Figura"), str(origen["gen"]))]
    out = [(idioma.trad("Figura"), idioma.trad_var(g.nombre))]
    params = origen.get("params") or {}
    for p in g.params:
        if p.clave in params:
            val = params[p.clave]
            val = _num(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else idioma.trad_var(str(val))
            uni = idioma.trad_var(p.unidad) if p.unidad else ""
            out.append((idioma.trad_var(p.etiqueta), val + ("" if not uni else uni if uni == "°" else f" {uni}")))
    if g.usa_espesor and origen.get("espesor"):
        out.append((idioma.trad("Espesor de cálculo"), _num(origen["espesor"]) + " mm"))
    if origen.get("muesca"):
        out.append((idioma.trad("Muescas en V en pliegues"), f"{_num(origen['muesca'])} × {_num(origen['muesca'])} mm"))
    return out


def hoja(nombre, cantidad, entidades, escala=1.0, origen=None, extra=()):
    """Una página del plano: trazos de la pieza, medidas generales, figura y parámetros (si se creó en la
    app) y datos extra [(etiqueta, valor)]."""
    tr = trazos(entidades, escala)
    pts = [p for c, ps in tr if c == "CORTE" for p in ps]
    datos = []
    if pts:
        w = max(p[0] for p in pts) - min(p[0] for p in pts)
        h = max(p[1] for p in pts) - min(p[1] for p in pts)
        datos.append((idioma.trad("Medidas generales"), f"{_num(w, 1)} × {_num(h, 1)} mm"))
    return {"nombre": nombre, "cantidad": int(cantidad), "trazos": tr,
            "datos": datos + datos_origen(origen) + list(extra)}


def escala_normal(ancho, alto, zona_w, zona_h):
    """Menor denominador N de ESCALAS para que la pieza (ancho × alto mm) entre a 1:N en la zona."""
    for n in ESCALAS:
        if ancho / n <= zona_w and alto / n <= zona_h:
            return n
    return max(ancho / zona_w, alto / zona_h)


def guardar_plano(ruta, hojas, pie=""):
    """hojas: [{nombre, cantidad, trazos, datos: [(etiqueta, valor)]}]. pie: texto del pie de página."""
    from fpdf import FPDF
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    pdf.set_title(_t(idioma.trad("Plano de armado")))
    pdf.set_creator(_t(pie or "optiMAX"))
    fecha = datetime.date.today().strftime("%d/%m/%Y")
    for i, h in enumerate(hojas, 1):
        pdf.add_page()
        _encabezado(pdf, h)
        _datos(pdf, h)
        _dibujo(pdf, h)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(120, 120, 120)
        pdf.set_xy(MARGEN, HOJA_H - 10)
        pdf.cell(HOJA_W - 2 * MARGEN, 5, _t(f"{pie}   ·   {fecha}"), align="L")
        pdf.set_xy(MARGEN, HOJA_H - 10)
        pdf.cell(HOJA_W - 2 * MARGEN, 5, _t(idioma.trad("Página {i} de {n}", i=i, n=len(hojas))), align="R")
        aviso_medidas(pdf, MARGEN, HOJA_H - 15, HOJA_W - 2 * MARGEN)
    pdf.output(ruta)


def aviso_medidas(pdf, x, y, w):
    """Línea de aviso al pie (arriba de la fecha y el número de página): el usuario revisa las medidas; GMSoftware
    no se responsabiliza. A 7 pt el texto mide unos 200 mm (medido en el PDF): en un ancho menor se achica la letra en
    proporción. Solo funciones básicas de FPDF (sin get_string_width: el plano corre también con el «fpdf» viejo)."""
    tam = min(7.0, 7.0 * w / 205.0)
    pdf.set_font("Helvetica", "I", tam)
    pdf.set_text_color(110, 110, 110)
    pdf.set_xy(x, y)
    pdf.cell(w, 4, _t(idioma.trad_var(AVISO_MEDIDAS)), align="C")


# ------------------------------------------------------------------ partes de la página
def _encabezado(pdf, h):
    pdf.set_text_color(20, 20, 20)
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_xy(MARGEN, MARGEN)
    pdf.cell(HOJA_W - 2 * MARGEN - 60, 7, _t(h["nombre"]))
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(110, 110, 110)
    pdf.set_xy(HOJA_W - MARGEN - 60, MARGEN)
    pdf.cell(60, 7, _t(idioma.trad("Plano de armado")), align="R")
    pdf.set_draw_color(150, 150, 150)
    pdf.set_line_width(0.3)
    pdf.line(MARGEN, MARGEN + 9, HOJA_W - MARGEN, MARGEN + 9)


def _datos(pdf, h):
    x, y, w = MARGEN, ZONA[1], ZONA[0] - MARGEN - 6
    filas = [(idioma.trad("Cantidad"), str(h.get("cantidad", 1)))] + list(h.get("datos", []))
    for etq, val in filas:
        pdf.set_xy(x, y)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(110, 110, 110)
        pdf.multi_cell(w, 3.6, _t(etq))
        y = pdf.get_y()
        pdf.set_xy(x, y)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(20, 20, 20)
        pdf.multi_cell(w, 4.2, _t(val))
        y = pdf.get_y() + 1.6
    # referencias
    y += 3
    for capa in CAPAS_PLANO:
        if not any(c == capa for c, _ in h["trazos"]):
            continue
        _lapiz(pdf, capa)
        _trazo(pdf, [(x, y + 2), (x + 12, y + 2)], capa == "PLEGADO")
        pdf.set_xy(x + 15, y)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(w - 15, 4, _t(NOMBRE_CAPA[capa]))
        y += 5.5
    pdf.set_xy(x, y + 2)
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.set_text_color(120, 120, 120)
    pdf.multi_cell(w, 3.4, _t(idioma.trad("Marcas y pliegues no van en el DXF de corte. Medidas en mm.")))


def _dibujo(pdf, h):
    corte = [p for c, pts in h["trazos"] if c == "CORTE" for p in pts] or [p for _, pts in h["trazos"] for p in pts]
    if not corte:
        return
    minx, maxx = min(p[0] for p in corte), max(p[0] for p in corte)
    miny, maxy = min(p[1] for p in corte), max(p[1] for p in corte)
    ancho, alto = maxx - minx, maxy - miny
    zw, zh = ZONA[2] - ZONA[0] - 14, ZONA[3] - ZONA[1] - 16      # lugar para las cotas
    n = escala_normal(ancho, alto, zw, zh)
    e = 1.0 / n
    ox = ZONA[0] + (zw - ancho * e) / 2
    oy = ZONA[1] + 6 + (zh - alto * e) / 2 + alto * e             # y del PDF crece hacia abajo
    T = lambda p: (ox + (p[0] - minx) * e, oy - (p[1] - miny) * e)
    for capa in ("CORTE", "PLEGADO", "MARCAS"):                   # marcas arriba de todo
        _lapiz(pdf, capa)
        for c, pts in h["trazos"]:
            if c == capa:
                _trazo(pdf, [T(p) for p in pts], capa == "PLEGADO")
    # cotas generales
    pdf.set_draw_color(90, 90, 90)
    pdf.set_line_width(0.2)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(40, 40, 40)
    x0, x1, yb = ox, ox + ancho * e, oy + 7
    pdf.line(x0, oy + 2, x0, yb + 1.5); pdf.line(x1, oy + 2, x1, yb + 1.5); pdf.line(x0, yb, x1, yb)
    _flechas(pdf, (x0, yb), (x1, yb))
    pdf.set_xy((x0 + x1) / 2 - 20, yb + 0.6)
    pdf.cell(40, 4, _t(_num(ancho, 1)), align="C")
    y0, y1, xd = oy - alto * e, oy, x1 + 7
    pdf.line(x1 + 2, y0, xd + 1.5, y0); pdf.line(x1 + 2, y1, xd + 1.5, y1); pdf.line(xd, y0, xd, y1)
    _flechas(pdf, (xd, y0), (xd, y1))
    pdf.set_xy(xd + 1.5, (y0 + y1) / 2 - 2)                       # al costado, sin girar
    pdf.cell(20, 4, _t(_num(alto, 1)), align="L")
    # escala
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(20, 20, 20)
    pdf.set_xy(ZONA[0], ZONA[1] - 6)
    esc = idioma.trad("Escala 1:{n}", n=_num(n)) if n in ESCALAS else idioma.trad("Escala aprox. 1:{n}", n=_num(n))
    pdf.cell(ZONA[2] - ZONA[0], 5, _t(esc + "  " + idioma.trad("(imprimir al 100 %)")), align="R")


def _lapiz(pdf, capa):
    pdf.set_draw_color(*COLOR[capa])
    pdf.set_line_width(0.35 if capa == "CORTE" else 0.25)


def _trazo(pdf, pts, cortado=False, guion=2.0, hueco=1.2):
    """Polilínea con pdf.line; cortado: trazos de 'guion' mm separados 'hueco' mm (sigue a lo largo de
    toda la polilínea, también en las curvas)."""
    if not cortado:
        for a, b in zip(pts, pts[1:]):
            pdf.line(a[0], a[1], b[0], b[1])
        return
    periodo, s = guion + hueco, 0.0                   # s: posición dentro del período
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        t = 0.0
        while t < L - 1e-9:
            en_guion = s < guion
            paso = min((guion - s) if en_guion else (periodo - s), L - t)
            if en_guion:
                f0, f1 = t / L, (t + paso) / L
                pdf.line(a[0] + (b[0] - a[0]) * f0, a[1] + (b[1] - a[1]) * f0,
                         a[0] + (b[0] - a[0]) * f1, a[1] + (b[1] - a[1]) * f1)
            t += paso
            s = (s + paso) % periodo


def _flechas(pdf, a, b, largo=1.8, abre=0.6):
    d = math.dist(a, b)
    if d < 1e-9:
        return
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    for p, s in ((a, 1), (b, -1)):
        for lado in (1, -1):
            pdf.line(p[0], p[1], p[0] + s * ux * largo - lado * uy * abre, p[1] + s * uy * largo + lado * ux * abre)


# ------------------------------------------------------------------ texto
_REEMPLAZOS = {"→": "->", "…": "...", "—": "-", "–": "-", "≤": "<=", "≥": ">=", "“": '"', "”": '"', "’": "'"}


def _t(s):
    """Texto apto para las fuentes base del PDF (latin-1): ñ, tildes, Ø, ×, ° pasan; el resto se reemplaza."""
    s = "".join(_REEMPLAZOS.get(c, c) for c in str(s))
    return s.encode("latin-1", "replace").decode("latin-1")


def _num(v, dec=2):
    """Número con coma decimal, sin ceros de más: 400 → «400», 2.5 → «2,5»."""
    return idioma.miles(v, dec, recortar=True)
