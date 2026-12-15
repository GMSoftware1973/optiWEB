"""Tolvas (módulo de herrería / calderería), sin interfaz.

Tolva sobre patas, a medida: el usuario pone la capacidad y las restricciones y se calculan medidas, desarrollos de
chapa (partidos para que entren en la plancha), patas, riostras y lista de corte. Dos modelos:
  - «rect»: cuerpo recto (prisma A × B) + fondo tronco-piramidal (boca a × b, centrada o corrida).
  - «circ»: cuerpo cilíndrico (Ø D) + fondo tronco-cónico (boca Ø d, concéntrica o excéntrica).
Sin tapa. Alto del cuerpo = 0 → tolva que es solo el fondo.

Sigue el patrón de escaleras.py: `normalizar_item`, `calculo(it)` (medidas, volumen, ángulos), `generar(it, perfiles)`
→ `portones.Resultado` (vista frontal) + `R.planta` + `R.chapas_gen` (PiezaGen de cuerpo / fondo / placas) + `R.datos`,
y `calcular` = `portones.calcular(..., generador=generar)` + chapas juntadas entre ítems + costos.

Medidas: lados y diámetros EXTERIORES; los desarrollos se calculan sobre el espesor neutro. La capacidad se calcula con
las medidas exteriores (diferencia < 1 % con chapa de 2-3 mm). NO se verifica la estructura (AVISO_ESTRUCTURA).
"""
import datetime
import math

import barras
import idioma
import portones as P
from desarrollos.base import PiezaGen, fmt
from plano import _num, _t, aviso_medidas
from desarrollos.tronco_cono import TroncoCono
from desarrollos.tronco_piramide import TroncoPiramide, corridas, vertices
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points

VERSION = 1                 # formato de los datos de tolvas dentro del .nesting
MODELOS = (("rect", idioma.trad("Rectangular / cuadrada")), ("circ", idioma.trad("Circular")))
UNIDADES = (("l", idioma.trad("Litros")), ("kg", idioma.trad("Kilos")))
MODOS = (("lado", idioma.trad("Fijo el lado / diámetro")), ("altura", idioma.trad("Fijo la altura máxima")))
RIOSTRAS = (("no", idioma.trad("Sin riostras")), ("anillo", idioma.trad("Anillo horizontal")), ("cruces", idioma.trad("Cruces")))
TEXTO = dict(MODELOS + UNIDADES + MODOS + RIOSTRAS)
# a granel, kg/m³ (tabla aprobada por Max, 4-nov-2026); «Otro» = densidad a mano
# el nombre del material es dato (se guarda en el ítem): se muestra con idioma.trad_var
DENSIDADES = ((idioma.marca("Maíz"), 720.0), (idioma.marca("Soya"), 750.0), (idioma.marca("Trigo"), 780.0), (idioma.marca("Sorgo"), 730.0), (idioma.marca("Cebada"), 620.0),
              (idioma.marca("Arroz con cáscara"), 580.0), (idioma.marca("Girasol"), 400.0), (idioma.marca("Avena"), 430.0), (idioma.marca("Poroto / frijol"), 770.0),
              (idioma.marca("Otro"), 0.0))
ANGULO_MIN = 45.0           # ° mínimo de pared del fondo (editable)
MAX_BANDAS = 30             # tope de anillos / virolas al partir el cuerpo
MAX_PARTES_CONO = 12
AVISO_ESTRUCTURA = (idioma.trad("No se verifica la estructura (patas, soldaduras, pandeo ni cargas): las medidas de las patas y "
                    "riostras son del usuario. Revisalas con un cálculo estructural antes de fabricar."))
CODIGO_CHAPA = {"cuerpo": "C", "fondo": "F", "placa": "B"}

ITEM_DEF = {"nombre": idioma.trad("Tolva"), "cantidad": 1, "modelo": "rect",
            "cap": 1000.0, "unidad": "l", "material": "Maíz", "dens": 0.0,
            "modo": "lado", "lado_a": 1000.0, "lado_b": 1000.0, "diametro": 1000.0, "altura_max": 0.0,
            "alt_boca": 500.0, "boca_a": 200.0, "boca_b": 200.0, "boca_d": 200.0, "corr_x": 0.0, "corr_y": 0.0,
            "ang_min": ANGULO_MIN, "ang_esquinas": False, "esp_cuerpo": 2.0, "esp_fondo": 2.0,
            "plancha_l": 3000.0, "plancha_a": 1500.0, "margen": 10.0, "muesca": 5.0,
            "perfil_pata": "", "n_patas": 4, "solape": 150.0,
            "riostra": "no", "perfil_riostra": "", "alt_riostra": 300.0,
            "placa_lado": 0.0, "placa_esp": 6.0, "placa_agujeros": 0, "placa_agujero_d": 12.0}
NUMEROS = ("cap", "dens", "lado_a", "lado_b", "diametro", "altura_max", "alt_boca", "boca_a", "boca_b", "boca_d",
           "corr_x", "corr_y", "ang_min", "esp_cuerpo", "esp_fondo", "plancha_l", "plancha_a", "margen", "muesca",
           "solape", "alt_riostra", "placa_lado", "placa_esp", "placa_agujero_d")
ENTEROS = ("cantidad", "n_patas", "placa_agujeros")
OPCIONES = {"modelo": MODELOS, "unidad": UNIDADES, "modo": MODOS, "riostra": RIOSTRAS,
            "material": tuple((n, n) for n, _ in DENSIDADES)}


def normalizar_item(d):
    """Ítem completo y con tipos correctos a partir de un dict (claves faltantes o de más toleradas)."""
    out = dict(ITEM_DEF)
    for k, v in (d or {}).items():
        if k in out:
            out[k] = v
    for k in NUMEROS:
        try:
            out[k] = float(str(out[k]).replace(",", "."))
        except (TypeError, ValueError):
            out[k] = ITEM_DEF[k]
    for k in ENTEROS:
        try:
            out[k] = int(float(str(out[k]).replace(",", ".")))
        except (TypeError, ValueError):
            out[k] = ITEM_DEF[k]
    for k, ops in OPCIONES.items():
        if out[k] not in dict(ops):
            out[k] = ITEM_DEF[k]
    for k in ("perfil_pata", "perfil_riostra"):
        out[k] = str(out[k] or "")
    out["cantidad"] = max(1, out["cantidad"])
    out["n_patas"] = 4 if out["modelo"] == "rect" else (3 if out["n_patas"] <= 3 else 4)
    out["placa_agujeros"] = out["placa_agujeros"] if out["placa_agujeros"] in (0, 2, 4) else 0
    out["ang_min"] = min(max(out["ang_min"], 5.0), 89.0)
    out["ang_esquinas"] = out["ang_esquinas"] in (True, "1")
    out["nombre"] = str(out["nombre"] or "").strip() or idioma.trad("Tolva {modelo}", modelo=TEXTO[out["modelo"]].lower())
    return out


def densidad(it):
    """kg/m³ del material (0 si «Otro» sin densidad)."""
    return it["dens"] if it["material"] == "Otro" else dict(DENSIDADES).get(it["material"], 0.0)


# ------------------------------------------------------------------ cálculo
def _vol_piramide(A, B, a, b, h):
    """Prismatoide: V = h/6 (A1 + A2 + 4 Am). Exacto aunque la boca no sea semejante ni esté centrada."""
    return h / 6 * (A * B + a * b + 4 * (A + a) / 2 * (B + b) / 2)


def _vol_cono(D, d, h):
    R, r = D / 2, d / 2
    return math.pi * h / 3 * (R * R + R * r + r * r)


def _corridas_aristas(runs):
    return [math.hypot(runs[i - 1], r) for i, r in enumerate(runs)]


def _fondo_rect(it, A, B):
    a, b, x, y = it["boca_a"], it["boca_b"], it["corr_x"], it["corr_y"]
    runs = corridas(A, B, a, b, x, y)
    if min(runs) < -1e-9:
        raise ValueError(idioma.trad("la boca de salida se sale del cuerpo: hay una pared en voladizo (achicá la boca o el corrimiento, o agrandá el lado)"))
    corrida = max(_corridas_aristas(runs) if it["ang_esquinas"] else runs)
    hf = corrida * math.tan(math.radians(it["ang_min"]))
    return {"runs": runs, "hf": hf, "Vf": _vol_piramide(A, B, a, b, hf) if hf > 0 else 0.0, "area": A * B}


def _fondo_circ(it, D):
    d, e = it["boca_d"], abs(it["corr_x"])
    runs = [(D - d) / 2 + e, (D - d) / 2 - e]
    if min(runs) < -1e-9:
        raise ValueError(idioma.trad("la boca de salida se sale del cuerpo: hay una pared en voladizo (achicá la boca o la excentricidad, o agrandá el diámetro)"))
    hf = max(runs) * math.tan(math.radians(it["ang_min"]))
    return {"runs": runs, "hf": hf, "Vf": _vol_cono(D, d, hf) if hf > 0 else 0.0, "area": math.pi * D * D / 4}


def _resolver_altura(it, vreq):
    """Modo «fijo la altura máxima»: el lado (rect, con la relación B/A pedida) o el diámetro mínimo con el que entra
    la capacidad. El volumen no es monótono (el fondo crece con el lado), así que se recorre desde el mínimo posible
    y se toma el primer cruce; después se afina por bisección."""
    rect = it["modelo"] == "rect"
    disp = it["altura_max"] - it["alt_boca"]
    if disp <= 0:
        raise ValueError(idioma.trad("la altura máxima tiene que ser mayor que la altura de la boca al piso"))
    if rect:
        rel = it["lado_b"] / it["lado_a"]
        lo = max(it["boca_a"] + 2 * abs(it["corr_x"]), (it["boca_b"] + 2 * abs(it["corr_y"])) / rel, 10.0)

        def fondo(t):
            return _fondo_rect(it, t, t * rel)
    else:
        lo = max(it["boca_d"] + 2 * abs(it["corr_x"]), 10.0)

        def fondo(t):
            return _fondo_circ(it, t)

    def total(t):
        f = fondo(t)
        return f["Vf"] + f["area"] * (disp - f["hf"]), f["hf"]

    v0, hf0 = total(lo)
    if hf0 > disp + 1e-9:
        raise ValueError(idioma.trad("con esa boca y ese ángulo el fondo solo ya necesita {v1} mm de altura total (la máxima es {altura_max} mm): subí la altura máxima o bajá el ángulo mínimo", v1=fmt(hf0 + it['alt_boca']), altura_max=fmt(it['altura_max'])))
    if v0 >= vreq:
        return lo
    mejor, t = v0, lo
    while True:
        prev, t = t, t + 1.0
        v, hf = total(t)
        if hf > disp:
            break
        mejor = max(mejor, v)
        if v >= vreq:
            a, b = prev, t
            for _ in range(60):
                m = (a + b) / 2
                if total(m)[0] >= vreq:
                    b = m
                else:
                    a = m
            return b
        if t > 100000:
            break
    raise ValueError(idioma.trad("con {altura_max} mm de altura máxima no se llega a {v1} l: lo más que entra con esa boca y ese ángulo es {v2} l (subí la altura máxima o bajá el ángulo mínimo)", altura_max=fmt(it['altura_max']), v1=fmt(vreq / 1e6), v2=fmt(mejor / 1e6)))


def calculo(it):
    """Medidas, volúmenes, ángulos y avisos de un ítem (sin geometría de piezas). Levanta ValueError si no se puede."""
    it = normalizar_item(it)
    rect = it["modelo"] == "rect"
    dens = densidad(it)
    if it["unidad"] == "kg":
        if dens <= 0:
            raise ValueError(idioma.trad("cargá la densidad del material (o elegí uno de la tabla)"))
        vreq_l = it["cap"] / dens * 1000
    else:
        vreq_l = it["cap"]
    if vreq_l <= 0:
        raise ValueError(idioma.trad("la capacidad tiene que ser mayor que cero"))
    vreq = vreq_l * 1e6
    for k, txt in (("alt_boca", idioma.trad("la altura de la boca")), ("esp_cuerpo", idioma.trad("el espesor del cuerpo")),
                   ("esp_fondo", idioma.trad("el espesor del fondo"))):
        if it[k] <= 0:
            raise ValueError(idioma.trad("{txt} tiene que ser mayor que cero", txt=txt))
    if (it["boca_a"] <= 0 or it["boca_b"] <= 0) if rect else it["boca_d"] < 0:
        raise ValueError(idioma.trad("la boca de salida tiene que ser mayor que cero"))
    avisos = []
    if it["modo"] == "altura":
        if it["altura_max"] <= 0:
            raise ValueError(idioma.trad("poné la altura máxima total"))
        tam = _resolver_altura(it, vreq)
    else:
        tam = it["lado_a"] if rect else it["diametro"]
    if rect:
        if it["lado_a"] <= 0 or it["lado_b"] <= 0:
            raise ValueError(idioma.trad("los lados tienen que ser mayores que cero"))
        A = tam
        B = it["lado_b"] if it["modo"] == "lado" else tam * it["lado_b"] / it["lado_a"]
        f = _fondo_rect(it, A, B)
    else:
        if it["diametro"] <= 0:
            raise ValueError(idioma.trad("el diámetro tiene que ser mayor que cero"))
        A = B = tam
        f = _fondo_circ(it, tam)
    hf, vf, area = f["hf"], f["Vf"], f["area"]
    hc = (vreq - vf) / area
    if hc < 0:
        hc = 0.0
        avisos.append(idioma.trad("El fondo solo ya tiene {v1} l, más que los {vreq_l} l pedidos: el cuerpo recto queda en 0. Achicá el lado / diámetro o bajá el ángulo mínimo si querés ajustar la capacidad.", v1=fmt(vf / 1e6), vreq_l=fmt(vreq_l)))
    vc = hc * area
    vtot = vf + vc
    alto_total = it["alt_boca"] + hf + hc
    if it["modo"] == "lado" and it["altura_max"] > 0 and alto_total > it["altura_max"] + 1e-6:
        avisos.append(idioma.trad("El alto total es {alto_total} mm: pasa los {altura_max} mm de altura máxima. Probá un lado / diámetro más grande.", alto_total=fmt(alto_total), altura_max=fmt(it['altura_max'])))
    runs = f["runs"]
    if rect:
        ang_caras = [math.degrees(math.atan2(hf, r)) for r in runs]
        ang_aristas = [math.degrees(math.atan2(hf, r)) for r in _corridas_aristas(runs)]
        if hf > 0 and min(ang_aristas) < it["ang_min"] - 1e-6:
            avisos.append(idioma.trad("Las aristas del fondo quedan a {v1}°, por debajo de {ang_min}°. Activá «Cumplir también en las esquinas» para recalcular el fondo.",
                                      v1=fmt(min(ang_aristas)), ang_min=fmt(it["ang_min"])))
    else:
        ang_caras = [math.degrees(math.atan2(hf, r)) for r in runs]
        ang_aristas = []
    return {"it": it, "rect": rect, "A": A, "B": B, "D": A if not rect else None, "hf": hf, "hc": hc, "H0": it["alt_boca"],
            "alto_total": alto_total, "runs": runs, "ang_caras": ang_caras, "ang_aristas": ang_aristas,
            "Vf": vf, "Vc": vc, "Vtot": vtot, "Vreq": vreq, "area_cuerpo": area, "dens": dens, "avisos": avisos}


# ------------------------------------------------------------------ geometría de las piezas
def poligono(pieza):
    """Polígono (shapely) del contorno de corte mayor de una PiezaGen; los arcos con bulge se muestrean cada 1°."""
    mejor = None
    for capa, tipo, d in pieza.ents:
        if capa != "CORTE" or tipo not in ("poly", "lwbulge"):
            continue
        if tipo == "poly":
            pts = list(d[0])
        else:
            pts = []
            for i, (x, y, b) in enumerate(d):
                x2, y2 = d[(i + 1) % len(d)][:2]
                pts.append((x, y))
                if abs(b) > 1e-12:
                    pts += _arco((x, y), (x2, y2), b)
        pg = Polygon(pts)
        if mejor is None or pg.area > mejor.area:
            mejor = pg
    return mejor


def _arco(p0, p1, b):
    """Puntos intermedios del arco p0 → p1 con bulge b (cada ~1°)."""
    th = 4 * math.atan(b)
    c = math.dist(p0, p1)
    if c < 1e-12:
        return []
    r = abs(c / (2 * math.sin(th / 2)))
    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    ux, uy = (p1[0] - p0[0]) / c, (p1[1] - p0[1]) / c
    h = r * math.cos(th / 2) * (1 if th > 0 else -1)
    cx, cy = mx - uy * h, my + ux * h
    a0 = math.atan2(p0[1] - cy, p0[0] - cx)
    n = max(2, int(math.ceil(abs(th) / math.radians(1))))
    return [(cx + r * math.cos(a0 + th * k / n), cy + r * math.sin(a0 + th * k / n)) for k in range(1, n)]


def dims_rect(pg):
    """Lados (mayor, menor) del rectángulo mínimo girado que envuelve el polígono."""
    pts = list(pg.minimum_rotated_rectangle.exterior.coords)[:4]
    a, b = math.dist(pts[0], pts[1]), math.dist(pts[1], pts[2])
    return max(a, b), min(a, b)


def entra(pg, it):
    """«Entra en la plancha»: el rectángulo mínimo girado cabe en la plancha menos el margen de cada lado."""
    w, h = dims_rect(pg)
    L, A = sorted((it["plancha_l"] - 2 * it["margen"], it["plancha_a"] - 2 * it["margen"]), reverse=True)
    return w <= L + 1e-6 and h <= A + 1e-6


def _agrupar(piezas):
    """Junta las piezas congruentes (mismo área y perímetro): [(pieza, cantidad, polígono)]."""
    out = {}
    for p in piezas:
        pg = poligono(p)
        k = (round(pg.area, 1), round(pg.length, 1))
        if k in out:
            out[k][1] += 1
        else:
            out[k] = [p, 1, pg]
    return [tuple(v) for v in out.values()]


def _nota(it, pieza):
    return pieza.con_muescas(it["muesca"], it["muesca"]) if it["muesca"] > 0 else pieza


def _rect_pieza(nombre, w, h, pliegues=()):
    pg = PiezaGen(nombre)
    pg.poly(P.rect_pts(0, 0, w, h))
    for x in pliegues:
        pg.line((x, 0), (x, h), "PLEGADO")
    return pg


def _cuerpo_pieza_entra(w, h, it):
    return entra(Polygon(P.rect_pts(0, 0, w, h)), it)


def partir_cuerpo(k, it):
    """Cómo partir el cuerpo recto para que entre en la plancha: lista de (pieza, cantidad, polígono) y avisos.
    Rectangular: 1 pieza plegada (3 pliegues + 1 soldadura) → 2 en L → 4 caras; si el alto no entra, anillos
    (virolas). Circular: paneles verticales y, si el alto pasa la plancha, virolas. Se elige la menor cantidad de
    piezas (después, la menor cantidad de anillos)."""
    hc = k["hc"]
    if hc <= 1e-9:
        return [], []
    tc = it["esp_cuerpo"]
    if k["rect"]:
        An, Bn = k["A"] - tc, k["B"] - tc
        armados = [(idioma.trad("1 pieza plegada"), [(2 * (An + Bn), (An, An + Bn, 2 * An + Bn), 1)]),
                   (idioma.trad("2 piezas en L"), [(An + Bn, (An,), 2)]),
                   (idioma.trad("4 caras"), [(An, (), 2), (Bn, (), 2)])]
        nom = idioma.trad("Cuerpo {a}x{b}", a=fmt(k['A']), b=fmt(k['B']))
    else:
        Dn = k["A"] - tc
        armados = [(idioma.trad_n("{n} panel", "{n} paneles", n), [(math.pi * Dn / n, (), n)]) for n in range(1, 13)]
        nom = idioma.trad("Cuerpo Ø{d}", d=fmt(k['A']))
    mejor = None
    for desc, filas in armados:
        for nb in range(1, MAX_BANDAS + 1):
            hb = hc / nb
            if all(_cuerpo_pieza_entra(w, hb, it) for w, _, _ in filas):
                total = sum(c for _, _, c in filas) * nb
                if mejor is None or (total, nb) < (mejor[0], mejor[1]):
                    mejor = (total, nb, desc, filas)
                break
    avisos = []
    if mejor is None:
        desc, filas = armados[-1]
        mejor, hb = (0, 1, desc, filas), hc
        avisos.append(idioma.trad("El cuerpo no entra en la plancha de {plancha_l} × {plancha_a} mm aunque se parta en {desc}: usá una plancha más grande o un cuerpo más chico.", plancha_l=fmt(it['plancha_l']), plancha_a=fmt(it['plancha_a']), desc=desc))
    _, nb, desc, filas = mejor
    hb = hc / nb
    out = []
    for w, plg, cant in filas:
        pz = _nota(it, _rect_pieza(f"{nom} h{fmt(hb)}", w, hb, plg))
        out.append((pz, cant * nb, poligono(pz)))
    k["armado_cuerpo"] = desc + (", " + idioma.trad("{n} anillos", n=nb) if nb > 1 else "")
    k["bandas_cuerpo"], k["piezas_anillo"] = nb, sum(c for _, _, c in filas)
    return out, avisos


def partir_fondo(k, it):
    """Fondo: lista de (pieza, cantidad, polígono) y avisos. Rectangular: 1 pieza con pliegues → 2 mitades → 4 caras
    (con el arranque que mejor entra). Circular: la menor cantidad de partes que entra."""
    hf = k["hf"]
    if hf <= 1e-9:
        return [], []
    tf = it["esp_fondo"]
    avisos = []
    if k["rect"]:
        g = TroncoPiramide()
        base = {"A": k["A"], "B": k["B"], "a": it["boca_a"], "b": it["boca_b"], "x": it["corr_x"], "y": it["corr_y"],
                "h": hf}
        mejor = None
        for partes in (1, 2, 4):
            for ini in range(4):
                try:
                    ps = g.generar(dict(base, partes=partes, inicio=ini), tf)
                except ValueError:
                    continue
                pgs = [poligono(p) for p in ps]
                if all(entra(pg, it) for pg in pgs):
                    area = sum(dims_rect(pg)[0] * dims_rect(pg)[1] for pg in pgs)
                    if mejor is None or area < mejor[0]:
                        mejor = (area, partes, ps, ini)
            if mejor:
                break
        if mejor is None:
            ps = g.generar(dict(base, partes=4, inicio=0), tf)
            mejor = (0, 4, ps, 0)
            avisos.append(idioma.trad("Una cara del fondo no entra en la plancha de {plancha_l} × {plancha_a} mm aunque se arme con 4 caras sueltas: usá una plancha más grande.", plancha_l=fmt(it['plancha_l']), plancha_a=fmt(it['plancha_a'])))
        k["armado_fondo"] = {1: idioma.trad("1 pieza plegada"), 2: idioma.trad("2 mitades"), 4: idioma.trad("4 caras sueltas")}[mejor[1]]
        k["partes_fondo"], k["inicio_fondo"] = mejor[1], mejor[3]
        piezas = [_nota(it, p) for p in mejor[2]]
    else:
        g = TroncoCono()
        base = {"d1": k["A"], "d2": it["boca_d"], "h": hf, "exc": abs(it["corr_x"]), "costura": 180}
        mejor = None
        for partes in range(1, MAX_PARTES_CONO + 1):
            ps = g.generar(dict(base, partes=partes), tf)
            if all(entra(poligono(p), it) for p in ps):
                mejor = (partes, ps)
                break
        if mejor is None:
            ps = g.generar(dict(base, partes=MAX_PARTES_CONO), tf)
            mejor = (MAX_PARTES_CONO, ps)
            avisos.append(idioma.trad("El fondo no entra en la plancha de {plancha_l} × {plancha_a} mm aunque se parta en {MAX_PARTES_CONO}: usá una plancha más grande.", plancha_l=fmt(it['plancha_l']), plancha_a=fmt(it['plancha_a']), MAX_PARTES_CONO=MAX_PARTES_CONO))
        k["armado_fondo"] = idioma.trad_n("{n} parte", "{n} partes", mejor[0])
        k["partes_fondo"] = mejor[0]
        piezas = mejor[1]
    return _agrupar(piezas), avisos


def placa_base(it):
    """Placa base de cada pata (cuadrada, con agujeros en las esquinas): PiezaGen o None."""
    L = it["placa_lado"]
    if L <= 0:
        return None
    pg = PiezaGen(idioma.trad("Placa base {L}x{L}", L=fmt(L)))
    pg.poly(P.rect_pts(0, 0, L, L))
    n = it["placa_agujeros"]
    if n:
        m = max(15.0, L * 0.2)
        pos = [(m, m), (L - m, L - m), (L - m, m), (m, L - m)][:n]
        for x, y in pos:
            pg.circle(x, y, it["placa_agujero_d"] / 2)
    return pg


# ------------------------------------------------------------------ generar
def _perfil(perfiles, nombre, que):
    p = perfiles.get(nombre)
    if p is None:
        raise ValueError(idioma.trad("elegí el perfil de {que}", que=que))
    return p


def _agregar(R, pf, largo, corte, cant, uso, dibujo):
    """Pieza de barra a la lista de corte y sus formas (una por unidad) al dibujo."""
    R.piezas.append(P.Pieza(pf, round(largo, 1), corte, cant, uso))
    for pts in dibujo:
        R.formas.append(("BARRA", pts, P.clave(pf, round(largo, 1), corte)))


def _poli_circulo(cx, cy, r, n=72):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


ESQUINAS = ((1, 1), (-1, 1), (-1, -1), (1, -1))


def _angulares_esquina(A, B, pata):
    """Contornos de las patas con el vértice interior en el vértice del cuerpo."""
    a, b, t = pata.a, pata.b or pata.a, pata.t
    seccion = ((0, 0), (a, 0), (a, t), (t, t), (t, b), (0, b))
    return [[(sx * (A / 2 + t - x), sy * (B / 2 + t - y)) for x, y in seccion] for sx, sy in ESQUINAS]


def _tramo_angular(A, B, pata, j):
    """Une las puntas de las alas de un lado, a mitad del espesor."""
    sx, sy = ESQUINAS[j]
    nx, ny = ESQUINAS[(j + 1) % len(ESQUINAS)]
    t = pata.t
    if sy == ny:
        x, y = A / 2 + t - pata.a, sy * (B / 2 + t / 2)
        return (sx * x, y), (nx * x, y), 2 * x
    x, y = sx * (A / 2 + t / 2), B / 2 + t - (pata.b or pata.a)
    return (x, sy * y), (x, ny * y), 2 * y


def _patas_cilindro(diametro, pata, n):
    """Secciones orientadas con la cara interior tangente al cilindro."""
    a, b, t = pata.a, pata.b or pata.a, pata.t
    huecos = []
    if pata.forma == "angulo":
        borde = [(-a / 2, 0), (a / 2, 0), (a / 2, t), (-a / 2 + t, t), (-a / 2 + t, b), (-a / 2, b)]
        apoyo = t / 2                  # el eje de las riostras parte dentro del ala que toca el cuerpo
    elif pata.forma in ("tubo_red", "macizo_red"):
        b = a
        borde = _poli_circulo(0, b / 2, a / 2)
        if pata.forma == "tubo_red":
            huecos.append(_poli_circulo(0, b / 2, a / 2 - t))
        apoyo = b / 2
    else:
        borde = P.rect_pts(-a / 2, 0, a, b)
        if pata.forma == "tubo":
            huecos.append(P.rect_pts(-a / 2 + t, t, a - 2 * t, b - 2 * t))
        apoyo = b / 2
    centros, apoyos, secciones = [], [], []
    for j in range(n):
        angulo = 2 * math.pi * ((9 if n == 4 else 18) + j * (72 // n)) / 72
        c, s = math.cos(angulo), math.sin(angulo)

        def situar(x, y):
            r = diametro / 2 + y
            return c * r - s * x, s * r + c * x

        centros.append(situar(0, b / 2))
        apoyos.append(situar(0, apoyo))
        secciones.append({"borde": [situar(*p) for p in borde], "huecos": [[situar(*p) for p in h] for h in huecos]})
    return centros, apoyos, secciones


def _tramo_cilindro(apoyos, contornos, j):
    """Recorta el eje de la riostra contra los contornos reales de las dos patas."""
    vecino = (j + 1) % len(apoyos)
    p0, p1 = apoyos[j], apoyos[vecino]
    eje = LineString((p0, p1))
    a = nearest_points(Point(p1), eje.intersection(contornos[j]))[1]
    b = nearest_points(Point(p0), eje.intersection(contornos[vecino]))[1]
    return (a.x, a.y), (b.x, b.y), eje.project(b) - eje.project(a)


def generar(it, perfiles):
    """Vista frontal (Resultado de portones, la que cuenta en `verificar`) + planta (R.planta) + chapas a cortar
    (R.chapas_gen) + datos del cálculo (R.datos). Levanta ValueError si faltan datos o no se puede armar."""
    it = normalizar_item(it)
    k = calculo(it)
    rect, A, B, hf, hc, H0 = k["rect"], k["A"], k["B"], k["hf"], k["hc"], k["H0"]
    avisos = list(k["avisos"])
    n = it["n_patas"]
    pata = _perfil(perfiles, it["perfil_pata"], idioma.trad("las patas")) if n else None
    ap = pata.a if pata else 0.0
    angular_esquina = rect and pata is not None and pata.forma == "angulo"
    secciones = [{"borde": pts, "huecos": []} for pts in _angulares_esquina(A, B, pata)] if angular_esquina else []
    R = P.Resultado(vano=(0, 0))
    R.chapas_gen, R.datos, R.planta = [], k, None
    R.barras_3d = []

    # --- chapas
    sold_mm = 0.0
    cuerpo, av = partir_cuerpo(k, it)
    avisos += av
    fondo, av = partir_fondo(k, it)
    avisos += av
    area_cuerpo = area_fondo = 0.0
    for tipo, lista, esp in (("cuerpo", cuerpo, it["esp_cuerpo"]), ("fondo", fondo, it["esp_fondo"])):
        for pz, cant, pg in lista:
            w, h = dims_rect(pg)
            extra = k.get("armado_cuerpo" if tipo == "cuerpo" else "armado_fondo", "")
            R.chapas_gen.append({"tipo": tipo, "pieza": pz, "cant": cant, "esp": esp, "medidas": (w, h),
                                 "desc": f"{extra}; {fmt(pg.area / 1e4)} dm²"})
            if tipo == "cuerpo":
                area_cuerpo += pg.area * cant
            else:
                area_fondo += pg.area * cant
    if area_cuerpo:
        R.chapas.append((area_cuerpo, 1.0, it["esp_cuerpo"]))
    if area_fondo:
        R.chapas.append((area_fondo, 1.0, it["esp_fondo"]))
    plc = placa_base(it) if n else None
    if plc is not None:
        L = it["placa_lado"]
        R.chapas_gen.append({"tipo": "placa", "pieza": plc, "cant": n, "esp": it["placa_esp"], "medidas": (L, L),
                             "desc": idioma.trad("{n} agujeros Ø{d}", n=it['placa_agujeros'], d=fmt(it['placa_agujero_d']))})
        R.chapas.append((L * L * n - math.pi / 4 * it["placa_agujero_d"] ** 2 * it["placa_agujeros"] * n, 1.0,
                         it["placa_esp"]))
    # soldadura de las chapas entre sí (aprox.): costuras verticales del cuerpo, anillos, costuras del fondo y unión
    perim = 2 * (A + B) if rect else math.pi * A
    if hc > 0 and cuerpo:
        sold_mm += k["piezas_anillo"] * hc + (k["bandas_cuerpo"] - 1) * perim
    if hf > 0:
        if rect:                                           # las costuras caen en las aristas donde corta el desarrollo
            sup, inf = vertices(A, B, it["boca_a"], it["boca_b"], it["corr_x"], it["corr_y"], hf)
            por = 4 // k["partes_fondo"]
            sold_mm += sum(math.dist(sup[(k["inicio_fondo"] + j * por) % 4], inf[(k["inicio_fondo"] + j * por) % 4])
                           for j in range(k["partes_fondo"]))
        else:                                              # aprox.: la generatriz media × cantidad de partes
            sold_mm += math.hypot(hf, (A - it["boca_d"]) / 2) * k["partes_fondo"]
        if hc > 0:
            sold_mm += perim                               # unión cuerpo - fondo

    # --- patas
    solape = min(it["solape"], hc)
    if n:
        if it["solape"] > hc + 1e-9:
            avisos.append(idioma.trad("El cuerpo recto mide {hc} mm: el solape de las patas queda en {solape} mm (se pidieron {solape2} mm).", hc=fmt(hc), solape=fmt(solape), solape2=fmt(it['solape']))
                          + (" " + idioma.trad("Sin cuerpo recto las patas solo tocan el borde del fondo.") if hc <= 0 else ""))
        z_cuerpo = H0 + hf
        largo_pata = z_cuerpo + solape - (it["placa_esp"] if plc is not None else 0.0)
        if largo_pata <= 0:
            raise ValueError(idioma.trad("el largo de las patas da cero o negativo: revisá la altura de la boca"))
        if angular_esquina:
            bp, tp = pata.b or ap, pata.t
            pos = [(sx * ((A - ap) / 2 + tp), sy * ((B - bp) / 2 + tp)) for sx, sy in ESQUINAS]
        elif rect:
            pos = [(sx * (A / 2 + ap / 2), sy * (B / 2 + ap / 2)) for sx, sy in ESQUINAS]
        else:
            pos, apoyos, secciones = _patas_cilindro(A, pata, n)
    else:
        largo_pata, pos = 0.0, []
    salida_pata = pata.t if angular_esquina else ap
    W = A + 2 * salida_pata
    fondo_planta = B + 2 * salida_pata
    cx, cy = W / 2, fondo_planta / 2
    if not rect and secciones:
        xs, ys = zip(*(p for sec in secciones for p in sec["borde"]))
        cx, cy = max(A / 2, -min(xs)), max(B / 2, -min(ys))
        W, fondo_planta = cx + max(A / 2, max(xs)), cy + max(B / 2, max(ys))
    z_base = it["placa_esp"] if plc is not None else 0.0
    R.vano = (W, k["alto_total"])

    # --- vista frontal
    if hc > 0:
        R.formas.append(("CHAPA", P.rect_pts(cx - A / 2, H0 + hf, A, hc), None))
    if hf > 0:
        a_sup = A
        if rect:
            a_inf, x_inf = it["boca_a"], it["corr_x"]
        else:
            a_inf, x_inf = it["boca_d"], it["corr_x"]
        R.formas.append(("CHAPA", [(cx - a_sup / 2, H0 + hf), (cx + a_sup / 2, H0 + hf),
                                   (cx + x_inf + a_inf / 2, H0), (cx + x_inf - a_inf / 2, H0)], None))
    if n:
        if secciones:
            dib = []
            for sec in secciones:
                xs = [x for x, _ in sec["borde"]]
                dib.append(P.rect_pts(cx + min(xs), z_base, max(xs) - min(xs), largo_pata))
        else:
            dib = [P.rect_pts(cx + px - ap / 2, z_base, ap, largo_pata) for px, _ in pos]
        _agregar(R, pata, largo_pata, P.RECTO, n, idioma.marca("pata"), dib)
        R.barras_3d.extend((pata, (x, y, z_base), (x, y, z_base + largo_pata), secciones[j] if secciones else None)
                           for j, (x, y) in enumerate(pos))
        R.juntas.append((pata, n))
        if plc is not None:
            R.juntas.append((pata, n))
            for px, _ in pos:
                R.formas.append(("CHAPA", P.rect_pts(cx + px - it["placa_lado"] / 2, 0, it["placa_lado"], z_base), None))
    # --- riostras
    if n and it["riostra"] != "no":
        rio = _perfil(perfiles, it["perfil_riostra"], idioma.trad("las riostras"))
        z1 = it["alt_riostra"]
        if it["riostra"] == "cruces" and z1 >= H0:
            raise ValueError(idioma.trad("las cruces van entre la altura de la riostra y la boca: bajá la altura de la riostra"))
        if not 0 < z1 < z_cuerpo:
            raise ValueError(idioma.trad("la altura de la riostra tiene que quedar entre el piso y el cuerpo"))
        # Las riostras del cilindro terminan en las secciones orientadas de las patas.
        contornos = [Polygon(sec["borde"]) for sec in secciones] if not rect else []
        for j in range(n):
            if not rect:
                a, b, luz = _tramo_cilindro(apoyos, contornos, j)
                lo, hi = sorted((a[0], b[0]))
                ancho_canto = rio.b or rio.a
            elif angular_esquina:
                a, b, luz = _tramo_angular(A, B, pata, j)
                lo, hi = sorted((a[0], b[0]))
                ancho_canto = pata.t
            else:
                p0, p1 = pos[j], pos[(j + 1) % n]
                distancia = math.dist(p0, p1)
                luz = distancia - ap
                margen = ap / (2 * distancia)
                a = tuple(x + (y - x) * margen for x, y in zip(p0, p1))
                b = tuple(y - (y - x) * margen for x, y in zip(p0, p1))
                lo, hi = sorted((p0[0], p1[0]))
                ancho_canto = ap
            if luz <= 0:
                raise ValueError(idioma.trad("el perfil de las patas es más ancho que la separación entre ellas"))
            if hi - lo < ancho_canto:
                lo, hi = (lo + hi - ancho_canto) / 2, (lo + hi + ancho_canto) / 2
            if it["riostra"] == "anillo":
                _agregar(R, rio, luz, P.RECTO, 1, idioma.marca("riostra anillo"),
                         [P.rect_pts(cx + lo, z1 - rio.a / 2, hi - lo, rio.a)])
                R.juntas.append((rio, 2))
                R.barras_3d.append((rio, (*a, z1), (*b, z1), None))
            else:
                dz = H0 - z1
                ang = math.degrees(math.atan2(dz, luz))
                diag = math.hypot(luz, dz)
                th = rio.a / 2
                d1 = [(cx + lo, z1 - th), (cx + hi, H0 - th), (cx + hi, H0 + th), (cx + lo, z1 + th)]
                d2 = [(cx + lo, H0 - th), (cx + hi, z1 - th), (cx + hi, z1 + th), (cx + lo, H0 + th)]
                _agregar(R, rio, diag, ((round(ang, 1), 0), (round(ang, 1), 0), "P"), 2, idioma.marca("riostra cruz"), [d1, d2])
                R.juntas.append((rio, 4))
                R.barras_3d.extend(((rio, (*a, z1), (*b, H0), None), (rio, (*a, H0), (*b, z1), None)))
    R.placa_3d = ({"centros": pos, "lado": it["placa_lado"], "espesor": z_base,
                   "agujeros": [d for _, tipo, d in plc.ents if tipo == "circle"]} if plc is not None else None)
    R.soldadura_extra_mm = sold_mm
    R.avisos = avisos
    u = R.u = max(110.0, max(W, k["alto_total"]) / 12)       # el texto de las cotas tiene alto fijo en pantalla

    # --- cotas de la vista frontal (desde el piso) y de la planta
    alto = k["alto_total"]
    zs = []
    for z in (H0, H0 + hf, alto):
        if z > 1e-6 and not any(abs(z - q) < 1e-6 for q in zs):
            zs.append(z)
    R.cotas = [P.Cota("V", 0.0, zs, W + u, base=W, tipo="ordenada", lado=1),
               P.Cota("H", cx - A / 2, [cx + A / 2], alto + u, base=alto, tipo="lineal", lado=1, general=True),
               P.Cota("H", 0.0, [W], -2.2 * u, base=0.0, tipo="lineal", lado=-1, general=True)]
    boca = it["boca_a"] if rect else it["boca_d"]
    if boca > 1e-6:
        R.cotas.append(P.Cota("H", cx + it["corr_x"] - boca / 2, [cx + it["corr_x"] + boca / 2], -u, base=H0,
                              tipo="lineal", lado=-1))
    if n:
        izq = [z for z in ((it["alt_riostra"] if it["riostra"] != "no" else None), z_base + largo_pata) if z]
        R.cotas.append(P.Cota("V", 0.0, sorted(izq), -u, base=0.0, tipo="ordenada", lado=-1))

    # --- planta (solo dibujo)
    PL = P.Resultado(vano=(W, fondo_planta))
    if rect:
        PL.formas.append(("CHAPA", P.rect_pts(cx - A / 2, cy - B / 2, A, B), None))
        PL.formas.append(("MARCO", P.rect_pts(cx + it["corr_x"] - it["boca_a"] / 2, cy + it["corr_y"] - it["boca_b"] / 2,
                                                it["boca_a"], it["boca_b"]), None))
    else:
        PL.formas.append(("CHAPA", _poli_circulo(cx, cy, A / 2), None))
        PL.formas.append(("MARCO", _poli_circulo(cx + it["corr_x"], cy, it["boca_d"] / 2), None))
    for j, (px, py) in enumerate(pos):
        pts = ([(cx + x, cy + y) for x, y in secciones[j]["borde"]] if secciones else
               P.rect_pts(cx + px - ap / 2, cy + py - ap / 2, ap, ap))
        PL.formas.append(("BARRA", pts, None))
    PL.u = u
    PL.cotas = [P.Cota("H", cx - A / 2, [cx + A / 2], -u, base=0.0, tipo="lineal", lado=-1, general=True),
                P.Cota("H", 0.0, [W], -2.2 * u, base=0.0, tipo="lineal", lado=-1, general=True),
                P.Cota("V", cy - B / 2, [cy + B / 2], W + u, base=W, tipo="lineal", lado=1, general=True)]
    bb = it["boca_b"] if rect else it["boca_d"]
    if bb > 1e-6:
        c0 = cy + (it["corr_y"] if rect else 0.0)
        PL.cotas.append(P.Cota("V", c0 - bb / 2, [c0 + bb / 2], -u, base=0.0, tipo="lineal", lado=-1))
    R.planta = PL

    # --- pesos
    kg_chapa = sum(a * e * P.DENSIDAD for a, _, e in R.chapas)
    kg_barras = sum(p.perfil.kg_m() * p.largo * p.cant / 1000 for p in R.piezas)
    vacio = kg_chapa + kg_barras
    grano = k["Vtot"] / 1e9 * k["dens"] if k["dens"] > 0 else None
    k.update({"largo_pata": largo_pata, "solape_real": solape, "ancho_total": W, "kg_chapa": kg_chapa,
              "kg_barras": kg_barras, "peso_vacio": vacio, "peso_grano": grano,
              "peso_lleno": vacio + grano if grano is not None else None,
              "carga_pata": (vacio + grano) / n if (grano is not None and n) else None,
              "area_chapa": area_cuerpo + area_fondo, "aviso_estructura": AVISO_ESTRUCTURA,
              "soldadura_chapas_mm": sold_mm})
    return R


# ------------------------------------------------------------------ trabajo completo
def contornos_3d(k):
    """Bordes del cuerpo y fondo, en mm y con el mismo eje vertical que el plano."""
    it = k["it"]
    z0, union = k["H0"], k["H0"] + k["hf"]
    if k["rect"]:
        sup, inf = vertices(k["A"], k["B"], it["boca_a"], it["boca_b"], it["corr_x"], it["corr_y"], union)
        boca = [(x, y, z0) for x, y, _ in inf]
    else:
        sup = [(x, y, union) for x, y in _poli_circulo(0, 0, k["D"] / 2)]
        boca = [(x, y, z0) for x, y in _poli_circulo(it["corr_x"], 0, it["boca_d"] / 2)]
    arriba = [(x, y, k["alto_total"]) for x, y, _ in sup]
    contornos = []
    if k["hc"] > 0:
        contornos.append({"base": sup, "tope": arriba, "espesor": it["esp_cuerpo"], "tipo": "cuerpo"})
    if k["hf"] > 0:
        contornos.append({"base": boca, "tope": sup, "espesor": it["esp_fondo"], "tipo": "fondo"})
    return contornos


def calcular(items, perfiles, corte=3.0, costos=None, margen=1.0):
    """portones.calcular con el generador de tolvas + chapas a cortar (juntadas entre ítems, × cantidad, con código
    C1 cuerpo / F1 fondo / B1 placa base) y avisos de cada ítem. costos: {soldadura_m, pintura_m2, chapa_kg}."""
    c = P.calcular(items, perfiles, corte, None, margen, generador=generar, normalizar=normalizar_item)
    chapas = {}
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        c["avisos"] = [f"{it['nombre']}: {a[0].upper() + a[1:]}" for a in R.avisos] + c["avisos"]
        for ch in R.chapas_gen:
            w, hh = ch["medidas"]
            clave = (ch["tipo"], round(w, 1), round(hh, 1), round(ch["esp"], 2), ch["desc"])
            f = chapas.setdefault(clave, {"tipo": ch["tipo"], "pieza": ch["pieza"], "cant": 0, "esp": ch["esp"],
                                          "medidas": (w, hh), "desc": ch["desc"], "items": set()})
            f["cant"] += ch["cant"] * it["cantidad"]
            f["items"].add(it["nombre"])
    orden = {"cuerpo": 0, "fondo": 1, "placa": 2}
    lista, cuenta = [], {}
    for f in sorted(chapas.values(), key=lambda f: (orden[f["tipo"]], -f["medidas"][0])):
        cuenta[f["tipo"]] = cuenta.get(f["tipo"], 0) + 1
        f["codigo"] = f"{CODIGO_CHAPA[f['tipo']]}{cuenta[f['tipo']]}"
        f["pieza"].nombre = f"{f['codigo']} {f['pieza'].nombre}"
        lista.append(f)
    c["chapas"] = lista
    c["tipo_trabajo"] = "tolvas"
    if costos is not None:
        c["costos"] = costear(c, costos, margen)
    return c


def costear(c, costos, margen=1.0):
    """Acero (barras), chapa por kg, soldadura por metro y pintura por m²; precio = costo × margen."""
    def v(k):
        try:
            return max(0.0, float(costos.get(k) or 0))
        except (TypeError, ValueError):
            return 0.0
    r = P.costear(c, {"soldadura_m": v("soldadura_m"), "pintura_m2": v("pintura_m2"), "chapa_m2": 0}, margen)
    r["chapa"] = c["kg_chapa"] * v("chapa_kg")
    r["costo"] = r["acero"] + r["chapa"] + r["soldadura"] + r["pintura"]
    r["precio"] = r["costo"] * r["margen"]
    return r


def verificar(c):
    """Controles de portones (piezas dibujadas = lista de corte, barras = pedido) + de la tolva: el volumen del
    cuerpo + fondo da la capacidad, el área de las chapas de la lista da la de las piezas, y toda chapa entra en la
    plancha elegida."""
    problemas = P.verificar(c)
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        k = R.datos
        if k["hc"] > 0 and abs(k["Vtot"] - k["Vreq"]) > 1e-6 * k["Vreq"]:
            problemas.append(idioma.trad("{nombre}: el volumen no da la capacidad pedida.", nombre=it['nombre']))
        a_lista = sum(poligono(ch["pieza"]).area * ch["cant"] for ch in R.chapas_gen if ch["tipo"] != "placa")
        if abs(a_lista - k["area_chapa"]) > 1e-6 * max(a_lista, 1.0):
            problemas.append(idioma.trad("{nombre}: el área de las chapas no coincide con la lista.", nombre=it['nombre']))
        for ch in R.chapas_gen:
            if ch["tipo"] != "placa" and not entra(poligono(ch["pieza"]), it) and not any(
                    ("no entra" in x or idioma.trad("no entra") in x) for x in R.avisos):
                problemas.append(idioma.trad("{nombre}: una chapa no entra en la plancha y no se avisó.", nombre=it['nombre']))
    return problemas


# ------------------------------------------------------------------ ventana
def texto_excel(c):
    """Lista de corte (barras y chapas) para pegar en Excel."""
    lin = [P.texto_excel(c), "", idioma.trad("Chapa\tPieza\tMedidas (mm)\tEspesor (mm)\tCantidad\tDetalle")]
    for f in c["chapas"]:
        w, hh = f["medidas"]
        lin.append(f"{f['codigo']}\t{f['pieza'].nombre[len(f['codigo']) + 1:]}\t{P._fmt(w)} x {P._fmt(hh)}\t"
                   f"{P._fmt(f['esp'])}\t{f['cant']}\t{f['desc']}")
    return "\n".join(lin)


def miniatura(modelo):
    """Tolva de muestra para las tarjetas de la ventana (perfil de ejemplo): None si no se pudo armar."""
    pf = P.Perfil("p", "tubo", 50, 50, 2)
    it = normalizar_item({"modelo": modelo, "cap": 600, "lado_a": 900, "lado_b": 900, "diametro": 900, "boca_a": 200,
                          "boca_b": 200, "boca_d": 200, "alt_boca": 500, "perfil_pata": "p", "perfil_riostra": "p"})
    try:
        return generar(it, {"p": pf})
    except ValueError:
        return None


def lineas_resumen(c, proyecto=""):
    ln = [idioma.trad("Proyecto: {proyecto}", proyecto=proyecto)] if proyecto else []
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        k = R.datos
        dim = f"{_num(k['A'], 0)} x {_num(k['B'], 0)} mm" if k["rect"] else f"Ø {_num(k['A'], 0)} mm"
        ln.append(idioma.trad("{nombre} x{cantidad}: {v1}, {v2} l · {dim} · alto total {alto_total} mm (boca {H0} + fondo {hf} + cuerpo {hc}) · patas: {n_patas} de {largo_pata} mm", nombre=it['nombre'], cantidad=it['cantidad'], v1=TEXTO[it['modelo']].lower(), v2=_num(k['Vtot'] / 1e6, 0), dim=dim, alto_total=_num(k['alto_total'], 0), H0=_num(k['H0'], 0), hf=_num(k['hf'], 0), hc=_num(k['hc'], 0), n_patas=it['n_patas'], largo_pata=_num(k['largo_pata'], 0)))
    ln.append(idioma.trad("Piezas de barra: {piezas}   ·   Marcas: {n}   ·   Barras: {n_barras}   ·   Chapas: {v1}   ·   Peso: {kg_neto} kg   ·   Soldadura: {sold_m} m   ·   Pintura: {pint_m2} m²", piezas=c['piezas'], n=len(c['filas']), n_barras=c['n_barras'], v1=sum(f['cant'] for f in c['chapas']), kg_neto=_num(c['kg_neto'], 1), sold_m=_num(c['sold_m'], 1), pint_m2=_num(c['pint_m2'], 2)))
    return ln


# ------------------------------------------------------------------ DXF
def exportar_dxf(c, ruta, separacion=800.0):
    """Vista frontal y planta de cada tolva en DXF R12 (dxf_salida): piezas de barra en la capa <CAPA>_<MARCA> con el
    color de la marca, chapas en CHAPA, piso en PISO, cotas en COTAS (líneas y texto), letras en MARCAS."""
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

    def vista(R, dx, dy, marcas_tex):
        for cota in R.cotas:
            lineas, textos = P.trazos_cota(cota, 0.28 * R.u, R.u, girado=True)
            for x1, y1, x2, y2 in lineas:
                msp.add_line((x1 + dx, y1 + dy), (x2 + dx, y2 + dy), dxfattribs={"layer": capa("COTAS", 3)})
            for tx, ty, txt, al, ang in textos:
                texto(txt, tx + dx, ty + dy, 0.28 * R.u, "COTAS", al, 3, ang)
        for nom_capa, pts, k in R.formas:
            f = c["marcas"].get(k)
            layer = capa(f"{nom_capa}_{f['marca']}", f["aci"]) if f else capa(nom_capa, 9 if nom_capa == "CHAPA" else 7)
            msp.add_lwpolyline([(px + dx, py + dy) for px, py in pts], close=True, dxfattribs={"layer": layer})
            if f and marcas_tex is not None and f["marca"] not in marcas_tex:
                marcas_tex.add(f["marca"])
                bx, by = [p[0] for p in pts], [p[1] for p in pts]
                texto(f["marca"], (min(bx) + max(bx)) / 2 + dx, (min(by) + max(by)) / 2 + dy, 40, "MARCAS")

    x = 0.0
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        xmin, ymin, xmax, ymax = P.limites(R, cotas=True)
        pxmin, pymin, pxmax, pymax = P.limites(R.planta, cotas=True)
        dx = x - xmin
        vista(R, dx, 0.0, set())
        fx0, _, fx1, _ = P.limites(R)
        msp.add_line((fx0 - 0.2 * R.u + dx, 0.0), (fx1 + 0.2 * R.u + dx, 0.0), dxfattribs={"layer": capa("PISO", 8)})
        dyp = ymin - separacion - pymax
        vista(R.planta, x - pxmin, dyp, None)
        texto(f"{it['nombre']}  x{it['cantidad']}  - " + idioma.trad("vista frontal"), (xmin + xmax) / 2 + dx,
              ymax + 120, 70, "TEXTOS")
        texto(idioma.trad("Planta"), (pxmin + pxmax) / 2 + x - pxmin, pymax + dyp + 120, 70, "TEXTOS")
        x += max(xmax - xmin, pxmax - pxmin) + separacion
    return dxf_salida.guardar(doc, ruta)


def exportar_chapas_dxf(c, ruta, separacion=20.0):
    """Las chapas a cortar en un DXF R12 para «Desde DXF» (varias piezas): solo CORTE (contornos, arcos y agujeros),
    cada pieza repetida según su cantidad (el programa junta las iguales y suma la cantidad). Sin textos ni
    pliegues / marcas (los pliegues van al plano de plegado)."""
    import ezdxf
    import dxf_salida
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 4
    doc.layers.add("CORTE", color=7)
    msp = doc.modelspace()
    at = {"layer": "CORTE"}
    y = 0.0
    for f in c["chapas"]:
        x0, y0, x1, y1 = poligono(f["pieza"]).bounds
        w, hh = x1 - x0, y1 - y0
        por_fila = max(1, int(6000 // (w + separacion)))
        for i in range(f["cant"]):
            fila, col = divmod(i, por_fila)
            ox, oy = col * (w + separacion) - x0, y + fila * (hh + separacion) - y0
            for capa, tipo, d in f["pieza"].ents:
                if capa != "CORTE":
                    continue
                if tipo == "poly":
                    msp.add_lwpolyline([(px + ox, py + oy) for px, py in d[0]], close=d[1], dxfattribs=at)
                elif tipo == "lwbulge":
                    msp.add_lwpolyline([(px + ox, py + oy, bu) for px, py, bu in d], format="xyb", close=True,
                                       dxfattribs=at)
                elif tipo == "circle":
                    msp.add_circle((d[0] + ox, d[1] + oy), d[2], dxfattribs=at)
        y += math.ceil(f["cant"] / por_fila) * (hh + separacion) + 4 * separacion
    return dxf_salida.guardar(doc, ruta)


def guardar_plano_chapas(c, ruta, pie=""):
    """Plano de plegado de las chapas (plano.py): una hoja por chapa con pliegues, medidas y datos."""
    import plano
    hojas = []
    for f in c["chapas"]:
        doc = f["pieza"].a_doc()
        w, hh = f["medidas"]
        extra = [(idioma.trad("Espesor"), f"{_num(f['esp'])} mm"), (idioma.trad("Detalle"), f["desc"]), (idioma.trad("Tolvas"), ", ".join(sorted(f["items"])))]
        extra.append((idioma.trad("Medidas"), idioma.trad("{w} × {h} mm (espesor neutro)", w=_num(w, 1), h=_num(hh, 1))))
        if f["tipo"] != "placa":
            extra.append((idioma.trad("Aviso"), idioma.trad("Verificá el armado y las uniones antes de cortar.")))
        hojas.append(plano.hoja(f["pieza"].nombre, f["cant"], list(doc.modelspace()), extra=extra))
    plano.guardar_plano(ruta, hojas, pie)


# ------------------------------------------------------------------ PDF
TITULO_PDF = idioma.trad("Tolvas - lista de corte")


def guardar_pdf(ruta, c, proyecto="", empresa="", pie=""):
    """Un solo PDF: resumen, lista de corte de barras (marca, ángulos a despuntar, croquis), chapas, barras de cada
    perfil y una hoja por escalera con la vista lateral y la planta acotadas."""
    from fpdf import FPDF
    HW, HH, MG = P.HOJA_W, P.HOJA_H, P.MARGEN
    AN = HW - 2 * MG
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    pdf.set_title(_t(TITULO_PDF))
    pdf.set_creator(_t(pie or "optiMAX"))
    pag = {"n": 0}

    def hoja():
        pag["n"] += 1
        pdf.add_page()
        texto(MG, MG, AN - 70, 7, TITULO_PDF, 14, "B", (20, 20, 20))
        texto(HW - MG - 70, MG, 70, 7, empresa or idioma.trad("Lista de corte"), 9, "", (110, 110, 110), "R")
        pdf.set_draw_color(150, 150, 150)
        pdf.set_line_width(0.3)
        pdf.line(MG, MG + 9, HW - MG, MG + 9)
        texto(MG, HH - 10, AN, 5, f"{pie}   ·   {datetime.date.today().strftime('%d/%m/%Y')}", 8, "", (25, 25, 25))
        texto(MG, HH - 10, AN, 5, idioma.trad("Página {n}", n=pag['n']), 8, "", (25, 25, 25), "R")
        aviso_medidas(pdf, MG, HH - 15, AN)
        return MG + 13

    def texto(x, y, w, h, txt, tam=9, neg="", color=(25, 25, 25), al="L"):
        pdf.set_font("Helvetica", neg, tam)
        pdf.set_text_color(*color)
        pdf.set_xy(x, y)
        pdf.cell(w, h, _t(txt), align=al)

    def chip(x, y, f, lado=4.6):
        pdf.set_fill_color(*P.rgb(f["color"]))
        pdf.set_draw_color(*P._oscuro(f["color"]))
        pdf.set_line_width(0.2)
        pdf.rect(x, y, lado * 1.6, lado, "DF")
        texto(x, y + 0.1, lado * 1.6, lado - 0.2, f["marca"], 8, "B", (15, 15, 15), "C")

    def poligono(pts, X, Y):
        for i in range(len(pts)):
            (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % len(pts)]
            pdf.line(X(x1), Y(y1), X(x2), Y(y2))

    y = hoja()
    for t in lineas_resumen(c, proyecto):
        texto(MG, y, AN, 5, t, 8.5, "B" if t.startswith(idioma.trad("Piezas de barra: {piezas}", piezas="")[:6]) else "")
        y += 5
    texto(MG, y, AN, 4.5, idioma.trad("Largo punta a punta: cortar a escuadra a ese largo y después despuntar. Ángulos medidos desde "
                          "la escuadra (0° = recto). Trapecio: puntas largas del mismo lado; paralelos: en lados "
                          "opuestos (ver croquis)."), 7.8, "I", (100, 100, 100))
    y += 7
    cols = [(idioma.trad("Marca"), 14, "C"), (idioma.trad("Perfil"), 58, "L"), (idioma.trad("Largo (mm)"), 24, "R"), (idioma.trad("Corte"), 46, "L"),
            (idioma.trad("Croquis"), 34, "C"), (idioma.trad("Cant."), 16, "R"), (idioma.trad("Uso"), AN - 192, "L")]

    def cabecera(y, cs=cols):
        pdf.set_fill_color(235, 238, 243)
        pdf.rect(MG, y, AN, 6, "F")
        x = MG
        for tt, w, al in cs:
            texto(x + 1, y + 0.5, w - 2, 5, tt, 8.5, "B", (25, 25, 25), al)
            x += w
        return y + 6.5

    y = cabecera(y)
    for i, f in enumerate(c["filas"]):
        if y + 7 > HH - 16:
            y = cabecera(hoja())
        if i % 2:
            pdf.set_fill_color(246, 247, 249)
            pdf.rect(MG, y, AN, 7, "F")
        x = MG
        chip(x + 3, y + 1.2, f)
        x += cols[0][1]
        for (tt, w, al), v in zip(cols[1:4], [f["perfil"].nombre, barras.med(f["largo"], 1), P.texto_corte(f["corte"])]):
            texto(x + 1, y + 1, w - 2, 5, v, 8.5, "B" if tt == idioma.trad("Largo (mm)") else "", (25, 25, 25), al)
            x += w
        pdf.set_draw_color(40, 40, 40)
        pdf.set_line_width(0.25)
        poligono(P.croquis(f["corte"], cols[4][1] - 8, 3.6), lambda v, x0=x + 4: x0 + v, lambda v, y0=y + 1.7: y0 + 3.6 - v)
        x += cols[4][1]
        texto(x + 1, y + 1, cols[5][1] - 2, 5, str(f["cant"]), 8.5, "B", (25, 25, 25), "R")
        x += cols[5][1]
        texto(x + 2, y + 1, cols[6][1] - 3, 5, ", ".join(sorted(idioma.trad_var(u) for u in f["usos"])), 8, "", (70, 70, 70))
        y += 7
    # chapas
    cch = [(idioma.trad("Chapa"), 14, "C"), (idioma.trad("Pieza"), 70, "L"), (idioma.trad("Medidas (mm)"), 40, "R"), (idioma.trad("Espesor"), 20, "R"),
           (idioma.trad("Cant."), 16, "R"), (idioma.trad("Detalle"), AN - 160, "L")]
    if y + 20 > HH - 16:
        y = hoja()
    y += 4
    texto(MG, y, AN, 6, idioma.trad("Chapas (al nesting: «Chapas al nesting…» → DXF para «Desde DXF»; pliegues en el plano de plegado)"),
          10, "B")
    y = cabecera(y + 7, cch)
    for i, f in enumerate(c["chapas"]):
        if y + 7 > HH - 16:
            y = cabecera(hoja(), cch)
        w, hh = f["medidas"]
        vals = [f["codigo"], f["pieza"].nombre[len(f["codigo"]) + 1:], f"{barras.med(w, 1)} × {barras.med(hh, 1)}",
                _num(f["esp"]), str(f["cant"]), f["desc"]]
        x = MG
        for (tt, cw, al), v in zip(cch, vals):
            texto(x + 1, y + 1, cw - 2, 5, v, 8.5, "B" if tt in (idioma.trad("Chapa"), idioma.trad("Cant.")) else "", (25, 25, 25), al)
            x += cw
        y += 7
    for av in c["avisos"]:
        if y + 6 > HH - 16:
            y = hoja()
        texto(MG, y + 1, AN, 5, "! " + av, 8.5, "B", (180, 30, 30))
        y += 5.5
    if y + 12 > HH - 16:
        y = hoja()
    texto(MG, y + 2, AN, 4, AVISO_ESTRUCTURA, 7.8, "I", (180, 30, 30))
    y += 8
    # barras de cada perfil
    for g in c["grupos"]:
        if not g["patrones"]:
            continue
        p = g["perfil"]
        y = hoja() if y + 40 > HH - 16 else y + 6
        texto(MG, y, AN, 6, idioma.trad_n("{perfil}:  {n} barra de {largo} mm   ·   aprovechamiento {ap} %",
                                          "{perfil}:  {n} barras de {largo} mm   ·   aprovechamiento {ap} %",
                                          g['n_barras'], perfil=p.nombre, largo=_num(p.largo, 0),
                                          ap=_num(g['aprovechamiento'] * 100, 1)), 11, "B")
        y += 8
        esc = AN / p.largo
        for kk, pt in enumerate(g["patrones"], 1):
            if y + 22 > HH - 16:
                y = hoja()
            texto(MG, y, 100, 5, idioma.trad("Patrón {k}: {n} barras iguales", k=kk, n=pt['n']) if pt["n"] > 1
                  else idioma.trad("Patrón {k}: 1 barra", k=kk), 9, "B")
            texto(MG + 100, y, AN - 100, 5, " + ".join(f"{m} {barras.med(v)}" for v, m in pt["piezas"])
                  + "   " + idioma.trad("(sobrante {mm})", mm=barras.med(pt['sobrante'])), 8.5, "", (90, 90, 90), "R")
            yb, x = y + 6, MG
            for largo, m in pt["piezas"]:
                f = next(ff for ff in c["filas"] if ff["marca"] == m)
                w = largo * esc
                pdf.set_fill_color(*P.rgb(f["color"]))
                pdf.set_draw_color(60, 60, 60)
                pdf.set_line_width(0.25)
                pdf.rect(x, yb, w, 10, "DF")
                txt = f"{m} {barras.med(largo)}"
                pdf.set_font("Helvetica", "B", 8.5)
                if pdf.get_string_width(_t(txt)) > w - 0.6:
                    txt = m
                texto(x, yb + 3, w, 4, txt, 8.5, "B", (15, 15, 15), "C")
                x += (largo + c["corte"]) * esc
            y += 22
    # vista lateral y planta de cada escalera
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        y = hoja()
        k = R.datos
        dim = f"{_num(k['A'], 0)} x {_num(k['B'], 0)} mm" if k["rect"] else f"Ø {_num(k['A'], 0)} mm"
        texto(MG, y, AN, 6, f"{it['nombre']}  x{it['cantidad']}   ·   {TEXTO[it['modelo']]}   ·   {_num(k['Vtot'] / 1e6, 0)} l   ·   "
                            f"{dim}   ·   " + idioma.trad("alto {mm} mm", mm=_num(k['alto_total'], 0)), 11, "B")
        zona_y0, zona_y1 = y + 9, HH - 18
        for Rv, x0, x1, titulo in ((R, MG, MG + AN * 0.6, idioma.trad("Vista frontal")),
                                   (R.planta, MG + AN * 0.62, MG + AN, idioma.trad("Planta"))):
            texto(x0, zona_y0, x1 - x0, 5, titulo, 9, "B", (80, 80, 80))
            xmin, ymin, xmax, ymax = P.limites(Rv, cotas=True)
            zw, zh = x1 - x0 - 4, zona_y1 - zona_y0 - 10
            s = min(zw / (xmax - xmin), zh / (ymax - ymin))
            ox = x0 + 2 + (zw - (xmax - xmin) * s) / 2
            oy = zona_y0 + 8 + zh - (zh - (ymax - ymin) * s) / 2
            X = lambda v, ox=ox, xmin=xmin, s=s: ox + (v - xmin) * s
            Y = lambda v, oy=oy, ymin=ymin, s=s: oy - (v - ymin) * s
            mejor = {}
            for nom_capa, pts, kk in Rv.formas:
                f = c["marcas"].get(kk)
                pdf.set_draw_color(*(P._oscuro(f["color"], 0.25) if f else (120, 120, 120)))
                pdf.set_line_width(0.3 if nom_capa == "MARCO" else 0.2)
                poligono(pts, X, Y)
                if f and Rv is R:
                    bx, by = [X(p[0]) for p in pts], [Y(p[1]) for p in pts]
                    area = (max(bx) - min(bx)) * (max(by) - min(by))
                    if f["marca"] not in mejor or area > mejor[f["marca"]][0]:
                        mejor[f["marca"]] = (area, ((min(bx) + max(bx)) / 2, (min(by) + max(by)) / 2), f)
            for _, (cx, cy), f in mejor.values():
                chip(cx - 3.7, cy - 2.3, f)
            th = 1.76 / s
            pdf.set_draw_color(30, 110, 60)
            pdf.set_line_width(0.15)
            for cota in Rv.cotas:
                lineas, textos = P.trazos_cota(cota, th, Rv.u)
                for xa, ya, xb, yb in lineas:
                    pdf.line(X(xa), Y(ya), X(xb), Y(yb))
                for tx, ty, txt, al, _ in textos:
                    w = len(txt) * 1.2 + 2
                    x_t = X(tx) - w / 2 if al == "C" else (X(tx) if al == "L" else X(tx) - w)
                    texto(x_t, Y(ty) - 1.2, w, 2.4, txt, 5, "", (20, 90, 45), al)
        datos = (idioma.trad("Chapa: cuerpo {c} mm, fondo {f} mm   ·   patas {n}", c=_num(it['esp_cuerpo']),
                             f=_num(it['esp_fondo']), n=it['n_patas'])
                 + ("   ·   " + idioma.trad("riostras: {r}", r=TEXTO[it['riostra']].lower()) if it["riostra"] != "no" else "")
                 + "   ·   " + idioma.trad("paredes del fondo a {a}°", a=' / '.join(_num(a, 1) for a in k['ang_caras'])))
        texto(MG, HH - 19.5, AN, 4, datos, 7.5, "I", (100, 100, 100))
        texto(MG, HH - 23.5, AN, 4, AVISO_ESTRUCTURA, 6.5, "I", (180, 30, 30))
    pdf.output(ruta)
