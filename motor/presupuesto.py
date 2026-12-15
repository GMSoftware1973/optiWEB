"""
Presupuesto del trabajo en PDF (PRO): piezas, material, tiempo, costos y precio.

Dos versiones:
  - interna (para el taller): costos de chapa y corte, tiempo, margen, aprovechamiento;
  - para el cliente: solo cantidades y precios (oculta costos, margen y datos de la distribución).
Encabezado con los datos de la empresa (Ajustes del sistema). Los datos salen de Solucion.presupuesto().
Solo usa líneas, rectángulos y texto: anda con fpdf2 y con el «fpdf» viejo (PyFPDF 1.7).
"""
import datetime

import idioma

from plano import _num, _t, AVISO_MEDIDAS

HOJA_W, HOJA_H, MARGEN = 210.0, 297.0, 14.0           # A4 vertical, mm
ANCHO = HOJA_W - 2 * MARGEN
GRIS, TEXTO, SUAVE, ZEBRA, ACENTO = (110, 110, 110), (25, 25, 25), (150, 150, 150), (242, 244, 247), (30, 90, 200)


def dinero(v, moneda="", dec=2):
    """«Bs 1.234,50» (o «—» si no hay dato)."""
    if v is None:
        return "—"
    s = idioma.miles(v, dec)
    return f"{moneda} {s}" if moneda else s


def horas(minutos):
    """«2 h 05 min» / «—»."""
    if minutos is None:
        return "—"
    m = int(round(minutos))
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def guardar_presupuesto(ruta, datos, trabajo, material, empresa=None, moneda="", cliente="", para_cliente=False,
                        pie=""):
    """datos: Solucion.presupuesto(). trabajo: nombre del trabajo. material: nombre del material.
    empresa: {nombre, nit, telefono, direccion, email, validez (días)}. para_cliente: oculta costos."""
    from fpdf import FPDF
    empresa = empresa or {}
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    pdf.set_title(_t(idioma.trad("Presupuesto {trabajo}", trabajo=trabajo)))
    pdf.set_creator(_t(pie or "optiMAX"))
    hoy = datetime.date.today()
    pdf.add_page()
    y = _encabezado(pdf, empresa, hoy)
    y = _trabajo(pdf, y, datos["tot"], trabajo, material, cliente, para_cliente)
    y = _tabla(pdf, y, datos, moneda, para_cliente, empresa, hoy)
    y = _totales(pdf, y, datos["tot"], moneda, para_cliente, empresa, hoy)
    _notas(pdf, y, datos["tot"], para_cliente, empresa, hoy)
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(*SUAVE)
    pdf.set_xy(MARGEN, HOJA_H - 10)
    pdf.cell(ANCHO, 4, _t(pie), align="C")
    pdf.output(ruta)


# ------------------------------------------------------------------ partes
def _encabezado(pdf, emp, hoy):
    y = MARGEN
    pdf.set_text_color(*TEXTO)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_xy(MARGEN, y)
    pdf.cell(ANCHO * 0.62, 7, _t(emp.get("nombre") or idioma.trad("Presupuesto")))
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(*ACENTO)
    pdf.set_xy(MARGEN, y)
    pdf.cell(ANCHO, 7, _t("PRESUPUESTO"), align="R")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(*GRIS)
    datos = [f"NIT {emp['nit']}" if emp.get("nit") else "", emp.get("telefono", ""), emp.get("email", "")]
    lineas = [" · ".join(d for d in datos if d), emp.get("direccion", "")]
    yy = y + 8
    for ln in [x for x in lineas if x]:
        pdf.set_xy(MARGEN, yy)
        pdf.cell(ANCHO * 0.62, 4, _t(ln))
        yy += 4.2
    pdf.set_xy(MARGEN, y + 8)
    pdf.cell(ANCHO, 4, _t(idioma.trad("Fecha: {f}", f=hoy.strftime('%d/%m/%Y'))), align="R")
    yy = max(yy, y + 13)
    pdf.set_draw_color(*SUAVE)
    pdf.set_line_width(0.3)
    pdf.line(MARGEN, yy + 2, HOJA_W - MARGEN, yy + 2)
    return yy + 6


def _trabajo(pdf, y, tot, trabajo, material, cliente, para_cliente):
    filas = [(idioma.trad("Trabajo"), trabajo)]
    if cliente:
        filas.append((idioma.trad("Cliente"), cliente))
    filas.append((idioma.trad("Material"), material))
    if not para_cliente:
        filas.append((idioma.trad("Planchas"), idioma.trad("{n} de {w} × {h} mm · aprovechamiento {ap} %", n=tot['planchas'],
                                                           w=_num(tot['W'], 0), h=_num(tot['H'], 0),
                                                           ap=_num(tot['aprovechamiento'] * 100, 1))))
    for etq, val in filas:
        pdf.set_xy(MARGEN, y)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*GRIS)
        pdf.cell(24, 5, _t(etq))
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*TEXTO)
        pdf.cell(ANCHO - 24, 5, _t(val))
        y += 5.6
    return y + 3


def _columnas(moneda, para_cliente):
    """[(título, ancho relativo, alineación, función(fila) → texto)]"""
    d = lambda k: (lambda f: dinero(f[k], ""))
    if para_cliente:
        return [(idioma.trad("Pieza"), 0.52, "L", lambda f: f["nombre"]), (idioma.trad("Cant."), 0.1, "R", lambda f: str(f["n"])),
                (idioma.trad("Precio unit.") + f" ({moneda})" if moneda else idioma.trad("Precio unit."), 0.19, "R", d("precio_u")),
                (idioma.trad("Subtotal") + f" ({moneda})" if moneda else idioma.trad("Subtotal"), 0.19, "R", d("precio"))]
    return [(idioma.trad("Pieza"), 0.25, "L", lambda f: f["nombre"]), (idioma.trad("Cant."), 0.06, "R", lambda f: str(f["n"])),
            (idioma.trad("kg c/u"), 0.075, "R", lambda f: _num(f["kg_u"], 2)),
            (idioma.trad("m corte"), 0.085, "R", lambda f: _num(f["mm_u"] / 1000, 2)),
            (idioma.trad("min c/u"), 0.075, "R", lambda f: "—" if f["min_u"] is None else _num(f["min_u"], 1)),
            (idioma.trad("Chapa c/u"), 0.105, "R", d("chapa_u")), (idioma.trad("Corte c/u"), 0.09, "R", d("corte_u")),
            (idioma.trad("Precio c/u"), 0.11, "R", d("precio_u")), (idioma.trad("Total"), 0.15, "R", d("precio"))]


def _recortar(pdf, txt, ancho):
    txt = _t(txt)
    if pdf.get_string_width(txt) <= ancho:
        return txt
    while txt and pdf.get_string_width(txt + "...") > ancho:
        txt = txt[:-1]
    return txt + "..."


def _cabecera_tabla(pdf, y, cols):
    pdf.set_fill_color(*ACENTO)
    pdf.rect(MARGEN, y, ANCHO, 6.5, style="F")
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(255, 255, 255)
    x = MARGEN
    for tit, rel, al, _ in cols:
        w = ANCHO * rel
        pdf.set_xy(x + 1.2, y + 0.8)
        pdf.cell(w - 2.4, 5, _t(tit), align=al)
        x += w
    return y + 6.5


def _tabla(pdf, y, datos, moneda, para_cliente, empresa, hoy):
    cols = _columnas(moneda, para_cliente)
    if moneda and not para_cliente:
        pdf.set_font("Helvetica", "I", 7.5)
        pdf.set_text_color(*GRIS)
        pdf.set_xy(MARGEN, y - 4.5)
        pdf.cell(ANCHO, 4, _t(idioma.trad("Importes en {moneda}", moneda=moneda)), align="R")
    y = _cabecera_tabla(pdf, y, cols)
    alto = 6.0
    for i, f in enumerate(datos["filas"]):
        if y + alto > HOJA_H - 30:                       # no entra: sigue en otra hoja
            pdf.add_page()
            y = _cabecera_tabla(pdf, MARGEN, cols)
        if i % 2:
            pdf.set_fill_color(*ZEBRA)
            pdf.rect(MARGEN, y, ANCHO, alto, style="F")
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(*TEXTO)
        x = MARGEN
        for _, rel, al, fn in cols:
            w = ANCHO * rel
            pdf.set_xy(x + 1.2, y + 0.6)
            pdf.cell(w - 2.4, alto - 1.2, _recortar(pdf, fn(f), w - 2.4), align=al)
            x += w
        y += alto
    pdf.set_draw_color(*SUAVE)
    pdf.set_line_width(0.3)
    pdf.line(MARGEN, y, HOJA_W - MARGEN, y)
    return y + 4


def _totales(pdf, y, tot, moneda, para_cliente, empresa, hoy):
    if para_cliente:
        filas = [(idioma.trad("Cantidad de piezas"), str(tot["piezas"])),
                 (idioma.trad("Peso aproximado"), f"{_num(tot['kg_piezas'], 1)} kg")]
    else:
        filas = [(idioma.trad("Cantidad de piezas"), idioma.trad("{n} ({tipos} tipos)", n=tot['piezas'], tipos=tot['tipos'])),
                 (idioma.trad("Peso de las piezas"), f"{_num(tot['kg_piezas'], 2)} kg"),
                 (idioma.trad("Chapa usada"), idioma.trad("{kg} kg · sobrante reutilizable {sob} kg", kg=_num(tot['kg_chapa'], 2), sob=_num(tot['kg_sobrante'], 2))),
                 (idioma.trad("Metros de corte"), idioma.trad("{m} m · {n} perforaciones", m=_num(tot['mm'] / 1000, 2), n=tot['perf'])),
                 (idioma.trad("Recorrido en vacío"), f"{_num(tot['vacio'] / 1000, 2)} m"),
                 (idioma.trad("Tiempo de corte estimado"), horas(tot["minutos"])),
                 (idioma.trad("Costo de chapa"), dinero(tot["costo_chapa"], moneda)),
                 (idioma.trad("Costo de corte"), dinero(tot["costo_corte"], moneda)
                  + (f"  ({dinero(tot['costo_hora'], moneda)}/h)" if tot["costo_corte"] is not None else "")),
                 (idioma.trad("Costo total"), dinero(tot["costo"], moneda)),
                 (idioma.trad("Margen"), f"× {_num(tot['margen'], 2)}")]
    alto = 5.4 * len(filas) + 14
    if y + alto > HOJA_H - 26:
        pdf.add_page()
        y = MARGEN
    x0, w0 = MARGEN + ANCHO * 0.38, ANCHO * 0.62
    for etq, val in filas:
        pdf.set_xy(x0, y)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*GRIS)
        pdf.cell(w0 * 0.45, 5, _t(etq))
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*TEXTO)
        pdf.cell(w0 * 0.55, 5, _t(val), align="R")
        y += 5.4
    y += 1.5
    pdf.set_fill_color(*ACENTO)
    pdf.rect(x0, y, w0, 9, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_xy(x0 + 2, y + 2)
    pdf.cell(w0 * 0.45, 5, _t(idioma.trad("TOTAL") if para_cliente else idioma.trad("PRECIO TOTAL")))
    pdf.cell(w0 * 0.55 - 4, 5, _t(dinero(tot["precio"], moneda)), align="R")
    return y + 14


def _notas(pdf, y, tot, para_cliente, empresa, hoy):
    notas = []
    validez = int(empresa.get("validez") or 0)
    if validez > 0:
        hasta = hoy + datetime.timedelta(days=validez)
        notas.append(idioma.trad_n("Presupuesto válido por {n} día (hasta el {v2}).", "Presupuesto válido por {n} días (hasta el {v2}).",
                                    validez, v2=hasta.strftime('%d/%m/%Y')))
    if not para_cliente:
        notas.append(idioma.trad("Documento interno. Tiempo estimado: metros / velocidad de corte + pausa por perforación + recorrido en vacío (no incluye aceleraciones ni carga de planchas). La chapa se reparte entre las piezas por peso, descontando el sobrante reutilizable."))
        if tot["minutos"] is None:
            notas.append(idioma.trad("El material no tiene velocidad de corte cargada: sin tiempo ni costo de corte."))
        notas.append(idioma.trad_var(AVISO_MEDIDAS))                     # solo en el interno: el del cliente lo lee el cliente del taller
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*GRIS)
    for n in notas:
        pdf.set_xy(MARGEN, y)
        pdf.multi_cell(ANCHO, 4, _t(n))
        y = pdf.get_y() + 1.5
    return y
