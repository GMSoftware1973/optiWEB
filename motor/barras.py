"""
Corte de barras (ángulos, tubos, perfiles): reparto de piezas lineales en barras de largo fijo con el menor
desperdicio, y lista de corte en PDF.

Regla del corte: en una barra con n piezas hay n − 1 cortes entre piezas (el último corte lo hace el sobrante, no se
descuenta), así que  Σ largos + (n − 1) × corte ≤ barra,  o sea  Σ (largo + corte) ≤ barra + corte.
El PDF solo usa líneas, rectángulos y texto (anda con fpdf2 y con el «fpdf» viejo).
"""
import datetime
import math
import re

import idioma

from plano import _num, _t, aviso_medidas

EPS = 1e-6
LIMITE_NODOS = 400_000                # tope de la búsqueda exacta (por cantidad de barras probada)


def med(v, dec=2):
    """Medida para mostrar: «1.000», «2.500,5» (sin ceros de más; punto de miles, coma decimal)."""
    return idioma.miles(v, dec, recortar=True)


# ------------------------------------------------------------------ lectura de la lista
def _numero(txt):
    """«2,5» / «2.5» / «1 000,5» / «1.000» (miles) → float. Lanza ValueError si no es un número."""
    s = txt.strip().replace(" ", "").replace(" ", "")
    if re.fullmatch(r"[1-9]\d{0,2}(\.\d{3})+", s):         # «1.000» / «12.500»: punto de miles
        s = s.replace(".", "")
    elif "," in s and "." in s:                            # 1.234,5 (punto de miles) o 1,234.5
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    else:
        s = s.replace(",", ".")
    return float(s)


def leer_texto(texto):
    """Lista pegada de Excel o CSV: una pieza por línea, «largo cantidad». Separadores: tabulador, «;», espacios
    o coma (la coma solo separa si no hay otro separador; «2,5» solo es un largo con decimal).
    Devuelve ([(largo, cantidad)], [avisos]). Ignora la fila de títulos y las líneas vacías."""
    piezas, avisos = [], []
    for n, linea in enumerate(texto.splitlines(), 1):
        linea = linea.strip()
        if not linea:
            continue
        if "\t" in linea:
            campos = linea.split("\t")
        elif ";" in linea:
            campos = linea.split(";")
        elif re.search(r"\s", linea):
            campos = linea.split()
        else:
            campos = linea.split(",")
        campos = [c for c in (c.strip() for c in campos) if c != ""]
        if not campos:
            continue
        try:
            largo = _numero(campos[0])
            cant = 1 if len(campos) < 2 else _numero(campos[1])
        except ValueError:
            if not piezas:                                  # fila de títulos («Largo», «Cantidad»)
                continue
            avisos.append(idioma.trad("Línea {n}: «{v1}» no se entiende (se ignora).", n=n, v1=linea[:30]))
            continue
        if largo <= 0 or cant <= 0 or abs(cant - round(cant)) > 1e-9:
            avisos.append(idioma.trad("Línea {n}: largo y cantidad tienen que ser positivos y la cantidad entera (se ignora).", n=n))
            continue
        piezas.append((largo, int(round(cant))))
    return piezas, avisos


def leer_archivo(ruta):
    """CSV / TXT exportado de Excel (UTF-8 o Windows-1252)."""
    for cod in ("utf-8-sig", "cp1252"):
        try:
            with open(ruta, encoding=cod) as fh:
                return leer_texto(fh.read())
        except UnicodeDecodeError:
            continue
    raise ValueError(idioma.trad("No se pudo leer el archivo."))


def leer_xlsx(ruta):
    """Primera hoja de un .xlsx (sin librerías extra: un .xlsx es un zip de XML). Devuelve ([(largo, cantidad)], avisos).
    Toma las dos primeras columnas con datos (A y B)."""
    import xml.etree.ElementTree as ET
    import zipfile
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    try:
        z = zipfile.ZipFile(ruta)
    except (zipfile.BadZipFile, OSError) as e:
        raise ValueError(idioma.trad("No es un archivo de Excel (.xlsx) válido ({e}).", e=e))
    with z:
        compartidas = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                compartidas.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        hojas = sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
        if not hojas:
            raise ValueError(idioma.trad("El archivo de Excel no tiene hojas."))
        filas = []
        for fila in ET.fromstring(z.read(hojas[0])).iter("{%s}row" % ns["m"]):
            celdas = {}
            for c in fila.findall("m:c", ns):
                col = re.match(r"[A-Z]+", c.get("r", "")).group(0)
                v = c.find("m:v", ns)
                if c.get("t") == "s" and v is not None:
                    txt = compartidas[int(v.text)]
                elif c.get("t") == "inlineStr":
                    txt = "".join(t.text or "" for t in c.iter("{%s}t" % ns["m"]))
                else:
                    txt = v.text if v is not None and v.text is not None else ""
                celdas[col] = txt
            cols = sorted(celdas, key=lambda x: (len(x), x))[:2]
            if cols:
                filas.append("\t".join(celdas[k] for k in cols))
    return leer_texto("\n".join(filas))


def sumar_filas(filas, nuevas):
    """Agrega piezas [(largo, cantidad)] a la lista de filas en el orden de carga: si el largo ya está, suma la cantidad
    en esa fila (no ordena). Devuelve una lista nueva de [largo, cantidad]."""
    out = [[l, int(c)] for l, c in filas]
    for largo, cant in nuevas:
        for f in out:
            if abs(f[0] - largo) < 1e-6:
                f[1] += int(cant)
                break
        else:
            out.append([float(largo), int(cant)])
    return out


def recortar(filas, tope):
    """Tope de la DEMO: deja las primeras piezas de la lista hasta sumar `tope` (contando las cantidades; la cantidad
    es el último dato de cada fila). Sirve para barras [largo, cant] y guillotina [alto, largo, cant].
    Devuelve (filas nuevas, piezas quitadas)."""
    out, resto, quitadas = [], int(tope), 0
    for f in filas:
        c = int(f[-1])
        n = min(c, resto)
        quitadas += c - n
        if n > 0:
            out.append(list(f[:-1]) + [n])
            resto -= n
    return out, quitadas


def cota(piezas, barra, corte):
    """Mínimo teórico de barras (por largo total): ceil(Σ (largo + corte) / (barra + corte)). 0 si no hay piezas."""
    tam = sum((l + corte) * c for l, c in piezas)
    return max(1, math.ceil(tam / (barra + corte) - 1e-9)) if tam > 0 and barra > 0 else 0


def juntar(piezas):
    """[(largo, cantidad)] con los largos repetidos sumados, de mayor a menor."""
    acc = {}
    for largo, cant in piezas:
        k = round(largo, 4)
        acc[k] = acc.get(k, 0) + int(cant)
    return sorted(acc.items(), reverse=True)


# ------------------------------------------------------------------ optimización
def optimizar(piezas, barra, corte):
    """Reparte las piezas en el mínimo de barras que encuentra.

    piezas: [(largo, cantidad)]. barra: largo de la barra. corte: ancho del corte (lo que se come la sierra).
    Devuelve un dict: barras (lista de listas de largos, de mayor a menor), patrones [{piezas, n, sobrante}],
    y totales (ver resumen()). Lanza ValueError si una pieza no entra en la barra."""
    if barra <= 0:
        raise ValueError(idioma.trad("El largo de la barra tiene que ser mayor que cero."))
    if corte < 0:
        raise ValueError(idioma.trad("El ancho de corte no puede ser negativo."))
    lista = juntar(piezas)
    if not lista:
        raise ValueError(idioma.trad("No hay piezas para cortar."))
    for largo, _ in lista:
        if largo > barra + EPS:
            raise ValueError(idioma.trad("La pieza de {largo} mm no entra en una barra de {barra} mm.", largo=med(largo), barra=med(barra)))
    items = [largo for largo, cant in lista for _ in range(cant)]          # de mayor a menor
    cap = barra + corte
    tam = [l + corte for l in items]
    cota = max(1, math.ceil(sum(tam) / cap - 1e-9))                          # mínimo teórico
    mejor = _ffd(tam, cap)
    if len(mejor) > cota:
        # búsqueda exacta (con tope) para cada cantidad de barras entre la cota y la heurística
        for m in range(cota, len(mejor)):
            sol = _exacta(tam, cap, m)
            if sol is not None:
                mejor = sol
                break
    barras = _concentrar([[tam[i] for i in b] for b in mejor], cap)
    barras = [sorted([t - corte for t in b], reverse=True) for b in barras]
    return _armar(barras, lista, barra, corte, cota)


def _ffd(tam, cap):
    """First Fit Decreasing: devuelve barras como listas de índices (tam ya viene de mayor a menor)."""
    barras, libre = [], []
    for i, t in enumerate(tam):
        for j, lb in enumerate(libre):
            if t <= lb + EPS:
                barras[j].append(i)
                libre[j] -= t
                break
        else:
            barras.append([i])
            libre.append(cap - t)
    return barras


def _exacta(tam, cap, m):
    """¿Entran todas las piezas en m barras? Búsqueda en profundidad con poda. None si no (o si se acaba el tope)."""
    n = len(tam)
    if sum(tam) > m * cap + EPS:
        return None
    libre = [cap] * m
    asign = [[] for _ in range(m)]
    sufijo = [0.0] * (n + 1)
    for i in range(n - 1, -1, -1):
        sufijo[i] = sufijo[i + 1] + tam[i]
    nodos = [0]

    def rec(i):
        if i == n:
            return True
        nodos[0] += 1
        if nodos[0] > LIMITE_NODOS:
            return False
        vistos = set()
        for j in range(m):
            lb = libre[j]
            if tam[i] > lb + EPS:
                continue
            clave = round(lb, 6)
            if clave in vistos:                               # barras con el mismo hueco: una sola vale
                continue
            vistos.add(clave)
            libre[j] -= tam[i]
            asign[j].append(i)
            # poda: el espacio libre total tiene que alcanzar para lo que falta
            if sum(libre) + EPS >= sufijo[i + 1] and rec(i + 1):
                return True
            libre[j] += tam[i]
            asign[j].pop()
            if nodos[0] > LIMITE_NODOS:
                return False
            if abs(lb - cap) < EPS:                             # barra vacía: probar otra vacía no cambia nada
                break
        return False

    return [list(a) for a in asign if a] if rec(0) else None


def _concentrar(barras, cap):
    """Sin cambiar la cantidad de barras, junta el sobrante en un solo retazo largo (sirve más que varios cortos).
    1) vacía la barra más libre moviendo sus piezas a las demás mientras entren;
    2) mejora: prueba pasar una pieza a otra barra o intercambiar dos piezas entre barras, y se queda con el cambio
       si el retazo más grande crece (o, empatando, si el sobrante queda más concentrado)."""
    barras = [list(b) for b in barras]
    for _ in range(200):
        barras.sort(key=lambda b: sum(b))
        movido = False
        origen = barras[0]
        for t in sorted(origen, reverse=True):
            destinos = sorted(barras[1:], key=lambda b: -sum(b))
            for d in destinos:
                if sum(d) + t <= cap + EPS:
                    d.append(t)
                    origen.remove(t)
                    movido = True
                    break
        if not movido or not origen:
            break
    barras = [b for b in barras if b]

    def calidad():
        libres = [cap - sum(b) for b in barras]
        return (max(libres), sum(x * x for x in libres))

    for _ in range(500):
        actual, mejora = calidad(), False
        for i, a in enumerate(barras):
            for j, b in enumerate(barras):
                if i == j or mejora:
                    continue
                for ta in set(a):
                    if sum(b) + ta <= cap + EPS:                        # mover ta de a hacia b
                        a.remove(ta); b.append(ta)
                        q = calidad()
                        if a and (q[0] > actual[0] + EPS or (q[0] > actual[0] - EPS and q[1] > actual[1] + EPS)):
                            mejora = True
                            break
                        a.append(ta); b.remove(ta)
                    for tb in set(b):                                    # intercambiar ta (de a) por tb (de b)
                        if sum(a) - ta + tb <= cap + EPS and sum(b) - tb + ta <= cap + EPS and ta != tb:
                            a.remove(ta); b.remove(tb); a.append(tb); b.append(ta)
                            q = calidad()
                            if q[0] > actual[0] + EPS or (q[0] > actual[0] - EPS and q[1] > actual[1] + EPS):
                                mejora = True
                                break
                            a.remove(tb); b.remove(ta); a.append(ta); b.append(tb)
                    if mejora:
                        break
        barras = [b for b in barras if b]
        if not mejora:
            break
    return barras


def _armar(barras, lista, barra, corte, cota):
    barras = sorted(barras, key=lambda b: (-len(b), [-x for x in b]))
    grupos = {}
    for b in barras:
        grupos.setdefault(tuple(b), []).append(b)
    patrones = []
    for pat, lst in grupos.items():
        usado = sum(pat) + (len(pat) - 1) * corte
        patrones.append({"piezas": list(pat), "n": len(lst), "sobrante": barra - usado})
    patrones.sort(key=lambda p: (-p["n"], -len(p["piezas"])))
    util = sum(sum(b) for b in barras)
    n = len(barras)
    cortes = sum(len(b) - 1 for b in barras)
    res = {
        "barra": barra, "corte": corte, "barras": barras, "patrones": patrones, "pedidas": lista,
        "n_barras": n, "cota": cota, "piezas": sum(len(b) for b in barras),
        "mm_util": util, "mm_total": barra * n, "mm_corte": cortes * corte,
        "mm_sobrante": barra * n - util - cortes * corte,
        "aprovechamiento": util / (barra * n),
        "retazo": max(p["sobrante"] for p in patrones),
    }
    return res


def costear(res, precio_barra, kg_m=0.0, reparto=False):
    """Precio de cada pedazo cortado. Cada pieza paga la parte de la barra que consume (largo + corte):
    precio_barra × (largo + corte) / (barra + corte). El sobrante queda aparte como desperdicio; con reparto=True
    se reparte entre todas las piezas (cada pieza paga más, y la suma de las piezas = costo de las barras).
    Devuelve {total, filas [{largo, cant, unit, subtotal, kg}], piezas, sobrante, kg_total}."""
    precio_barra = float(precio_barra or 0)
    cap = res["barra"] + res["corte"]
    total = precio_barra * res["n_barras"]
    consumo = sum((l + res["corte"]) * c for l, c in res["pedidas"])
    filas = []
    for largo, cant in res["pedidas"]:
        c = largo + res["corte"]
        unit = total * c / consumo if reparto and consumo > 0 else precio_barra * c / cap
        filas.append({"largo": largo, "cant": cant, "unit": unit, "subtotal": unit * cant,
                      "kg": kg_m * largo / 1000 if kg_m else 0.0})
    piezas = sum(f["subtotal"] for f in filas)
    return {"total": total, "filas": filas, "piezas": piezas, "sobrante": max(0.0, total - piezas),
            "kg_total": sum(f["kg"] * f["cant"] for f in filas), "reparto": bool(reparto)}


def verificar(res, piezas):
    """Controles: ninguna barra se pasa de largo y las piezas cortadas son exactamente las pedidas.
    Devuelve [] si todo está bien o la lista de problemas."""
    problemas = []
    cuenta = {}
    for b in res["barras"]:
        if sum(b) + (len(b) - 1) * res["corte"] > res["barra"] + 1e-6:
            problemas.append(idioma.trad("Una barra se pasa de largo."))
        for x in b:
            k = round(x, 4)
            cuenta[k] = cuenta.get(k, 0) + 1
    pedido = dict(juntar(piezas))
    if {k: v for k, v in cuenta.items()} != pedido:
        problemas.append(idioma.trad("Las piezas cortadas no coinciden con las pedidas."))
    return problemas


# ------------------------------------------------------------------ PDF
PALETA = [(166, 206, 255), (255, 214, 153), (178, 232, 186), (255, 182, 193), (214, 196, 255), (255, 244, 153),
          (160, 232, 226), (255, 196, 160), (203, 223, 145), (240, 190, 240), (190, 215, 235), (230, 210, 180)]
HOJA_W, HOJA_H, MARGEN = 297.0, 210.0, 12.0
ANCHO = HOJA_W - 2 * MARGEN


def colores(res):
    """{largo: (r, g, b)}: un color por largo distinto (mayor primero)."""
    return {largo: PALETA[i % len(PALETA)] for i, (largo, _) in enumerate(res["pedidas"])}


def guardar_pdf(ruta, res, trabajo="", perfil="", empresa="", precio_barra=None, moneda="", pie="", costos=None):
    """Lista de corte: una franja por patrón (barras iguales agrupadas) con la medida de cada tramo, y el resumen
    de piezas pedidas contra cortadas."""
    from fpdf import FPDF
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    titulo = idioma.trad("Lista de corte de barras") + (f" - {trabajo}" if trabajo else "")
    pdf.set_title(_t(titulo))
    pdf.set_creator(_t(pie or "optiMAX"))
    col = colores(res)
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

    y = hoja()
    # resumen
    ln = [(idioma.trad("Perfil: {perfil}", perfil=perfil) + "   ·   " if perfil else "") +
          idioma.trad("Barra: {barra} mm   ·   Corte: {corte} mm", barra=_num(res['barra'], 0), corte=med(res['corte'])),
          idioma.trad("Barras necesarias: {n}   ·   Piezas: {piezas}   ·   Aprovechamiento: {ap} %   ·   "
                      "Sobrante total: {sob} m   ·   Retazo mayor: {ret} mm", n=res['n_barras'], piezas=res['piezas'],
                      ap=_num(res['aprovechamiento'] * 100, 1), sob=_num(res['mm_sobrante'] / 1000, 2),
                      ret=_num(res['retazo'], 0))]
    if precio_barra:
        t = idioma.trad("Costo de las barras: {n} × {precio} = {total}", n=res['n_barras'],
                        precio=_dinero(precio_barra, moneda), total=_dinero(precio_barra * res['n_barras'], moneda))
        if costos and not costos["reparto"]:
            t += "   ·   " + idioma.trad("en piezas {piezas}   ·   sobrante {sobrante}", piezas=_dinero(costos['piezas'], moneda), sobrante=_dinero(costos['sobrante'], moneda))
        ln.append(t)
    pdf.set_text_color(25, 25, 25)
    for i, t in enumerate(ln):
        pdf.set_font("Helvetica", "B" if i == 1 else "", 9.5)
        pdf.set_xy(MARGEN, y)
        pdf.cell(ANCHO, 5, _t(t))
        y += 5.2
    y += 3
    esc = ANCHO / res["barra"]
    alto_b, paso = 11.0, 27.0
    for k, p in enumerate(res["patrones"], 1):
        if y + paso > HOJA_H - 16:
            y = hoja()
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(25, 25, 25)
        pdf.set_xy(MARGEN, y)
        rot = (idioma.trad("Patrón {k}: {n} barras iguales", k=k, n=p['n']) if p["n"] > 1
               else idioma.trad("Patrón {k}: 1 barra", k=k))
        pdf.cell(100, 5, _t(rot))
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(90, 90, 90)
        pdf.set_xy(MARGEN + 100, y)
        pdf.cell(ANCHO - 100, 5, _t(" + ".join(med(x) for x in p["piezas"]) + "   " + idioma.trad("(sobrante {mm})", mm=med(p['sobrante']))),
                 align="R")
        yb, x = y + 6, MARGEN
        pdf.set_draw_color(60, 60, 60)
        pdf.set_line_width(0.25)
        for j, largo in enumerate(p["piezas"]):
            w = largo * esc
            pdf.set_fill_color(*col.get(round(largo, 4), (220, 220, 220)))
            pdf.rect(x, yb, w, alto_b, "DF")
            pdf.set_text_color(15, 15, 15)
            txt = med(largo)
            fs = 9.0 if w >= 14 else 7.0 if w >= 9 else 5.5
            pdf.set_font("Helvetica", "B", fs)
            if pdf.get_string_width(_t(txt)) <= w - 0.6 or fs <= 5.5:
                pdf.set_xy(x, yb + alto_b / 2 - 2)
                pdf.cell(w, 4, _t(txt), align="C")
            x += (largo + res["corte"]) * esc
        # sobrante (hueco de la barra sin piezas), rayado simple
        x_fin_pz = MARGEN + (sum(p["piezas"]) + (len(p["piezas"]) - 1) * res["corte"]) * esc
        if p["sobrante"] > EPS:
            pdf.set_fill_color(235, 235, 235)
            pdf.rect(x_fin_pz, yb, p["sobrante"] * esc, alto_b, "DF")
            w = p["sobrante"] * esc
            if w > 12:
                pdf.set_font("Helvetica", "", 7.5)
                pdf.set_text_color(110, 110, 110)
                pdf.set_xy(x_fin_pz, yb + alto_b / 2 - 2)
                pdf.cell(w, 4, _t(_num(p["sobrante"], 0)), align="C")
        y += paso
    # piezas pedidas contra cortadas
    if y + 14 + 5.5 * (len(res["pedidas"]) + 2) > HOJA_H - 16:
        y = hoja()
    y += 2
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(25, 25, 25)
    pdf.set_xy(MARGEN, y)
    pdf.cell(ANCHO, 5, _t(idioma.trad("Control de piezas")))
    y += 6.5
    cortadas = {}
    for b in res["barras"]:
        for x in b:
            cortadas[round(x, 4)] = cortadas.get(round(x, 4), 0) + 1
    cols = [(idioma.trad("Largo (mm)"), 40), (idioma.trad("Pedidas"), 30), (idioma.trad("Cortadas"), 30), (idioma.trad("Control"), 30)]
    extra = {}
    if costos:
        extra = {round(f["largo"], 4): f for f in costos["filas"]}
        cols += [(idioma.trad("Precio c/u"), 38), (idioma.trad("Subtotal"), 38)]
        if costos["kg_total"]:
            cols += [(idioma.trad("kg c/u"), 26)]
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_fill_color(235, 238, 243)
    x = MARGEN
    for t, w in cols:
        pdf.set_xy(x, y)
        pdf.cell(w, 5.5, _t(t), border=0, fill=True, align="C")
        x += w
    y += 5.5
    for largo, cant in res["pedidas"]:
        pdf.set_font("Helvetica", "", 8.5)
        x = MARGEN
        pdf.set_fill_color(*col.get(largo, (220, 220, 220)))
        pdf.rect(x, y + 0.6, 3.5, 4, "F")
        hecho = cortadas.get(round(largo, 4), 0)
        vals = [med(largo), str(cant), str(hecho), "OK" if hecho == cant else "REVISAR"]
        fx = extra.get(round(largo, 4))
        if fx:
            vals += [_dinero(fx["unit"], moneda), _dinero(fx["subtotal"], moneda)]
            if costos["kg_total"]:
                vals += [_num(fx["kg"], 2)]
        for (t, w), val in zip(cols, vals):
            corr = 4 if t == idioma.trad("Largo (mm)") else 0
            pdf.set_xy(x + corr, y)
            pdf.cell(w - corr, 5.5, _t(val), align="C")
            x += w
        y += 5.5
    if costos:
        pdf.set_font("Helvetica", "B", 8.5)
        x = MARGEN + sum(w for _, w in cols[:4])
        pdf.set_xy(x, y)
        pdf.cell(cols[4][1], 5.5, _t(idioma.trad("Total piezas")), align="R")
        pdf.set_xy(x + cols[4][1], y)
        pdf.cell(cols[5][1], 5.5, _t(_dinero(costos["piezas"], moneda)), align="C")
    pdf.output(ruta)


def _dinero(v, moneda=""):
    s = idioma.miles(v, 2)
    return f"{moneda} {s}" if moneda else s
