"""Corte de guillotina (cizalla, sierra de paneles): rectángulos en planchas con cortes de lado a lado.

El motor arma, por plancha, un árbol de cortes: cada corte atraviesa por completo el rectángulo que corta y lo parte
en dos. Así lo que sale se puede cortar de verdad en una cizalla. Se prueban muchos órdenes y reglas de colocación
(en cantidad que depende del tiempo disponible) y se queda con la solución que usa menos planchas y, a igualdad, deja
el retazo más grande.

Medidas: la plancha es «largo» (X) × «ancho» (Y). Una pieza es «alto» × «largo»: sin girar, su largo va sobre el X
de la plancha (la veta corre a lo largo de la plancha). Con giro permitido también se prueba al revés.
El ancho del corte (kerf) se pierde en cada corte. El refilado es el margen que se descarta en los cuatro bordes.
"""
import datetime
import math
import random
import time

import barras
import idioma
from barras import med, _t, _num, _dinero, PALETA, MARGEN, ANCHO, HOJA_W, HOJA_H
from plano import aviso_medidas

EPS = 1e-6
MIN_SOBRA = 1.0                        # una franja de menos de 1 mm no es un retazo
TOL_RETAZO = 0.05                      # se acepta hasta 5 % menos de retazo mayor a cambio de menos cortes


class _Nodo:
    """Rectángulo del árbol: libre (sobrante), pieza, o corte (lo parte en dos)."""
    __slots__ = ("x", "y", "w", "h", "tipo", "pieza", "rot", "orient", "linea", "longitud", "hijos")

    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.tipo, self.pieza, self.rot = "libre", None, False
        self.orient, self.linea, self.longitud, self.hijos = None, 0.0, 0.0, None


# ------------------------------------------------------------------ lectura de la lista
def _numeros(trozo):
    return [barras._numero(t) for t in trozo]


def leer_texto(texto):
    """Lista pegada de Excel / CSV / texto: «alto  largo  cantidad» por línea (también «1200 x 600  5»).
    Con solo dos números la cantidad es 1. Devuelve ([(alto, largo, cantidad)], avisos)."""
    import re
    piezas, avisos = [], []
    for n, linea in enumerate(str(texto).splitlines(), 1):
        t = linea.strip()
        if not t:
            continue
        t = re.sub(r"(?<=\d)\s*[x×X]\s*(?=\d)", " ", t)
        if "\t" in t or ";" in t:
            partes = [p for p in re.split(r"[\t;]+", t) if p.strip()]
        else:
            partes = [p for p in re.split(r"\s+", t) if p]
        try:
            v = _numeros(partes[:3])
        except ValueError:
            if not piezas and n <= 3:                      # fila de títulos
                continue
            avisos.append(idioma.trad("Línea {n}: «{v1}» no se entiende.", n=n, v1=t[:30]))
            continue
        if len(v) < 2:
            avisos.append(idioma.trad("Línea {n}: faltan datos.", n=n))
            continue
        alto, largo = v[0], v[1]
        cant = v[2] if len(v) > 2 else 1.0
        if alto <= 0 or largo <= 0 or cant <= 0 or abs(cant - round(cant)) > 1e-9:
            avisos.append(idioma.trad("Línea {n}: medidas mayores que cero y cantidad entera.", n=n))
            continue
        piezas.append((alto, largo, int(round(cant))))
    return piezas, avisos


def sumar_filas(filas, nuevas):
    """Agrega [(alto, largo, cant)] en el orden de carga; si la medida ya está, suma la cantidad."""
    out = [[a, l, int(c)] for a, l, c in filas]
    for alto, largo, cant in nuevas:
        for f in out:
            if abs(f[0] - alto) < 1e-6 and abs(f[1] - largo) < 1e-6:
                f[2] += int(cant)
                break
        else:
            out.append([float(alto), float(largo), int(cant)])
    return out


def leer_xlsx(ruta):
    """Primeras tres columnas de la primera hoja de un .xlsx (alto, largo, cantidad)."""
    import io
    import xml.etree.ElementTree as ET
    import zipfile
    with zipfile.ZipFile(ruta) as z:
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        comp = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                comp.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        hoja = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
        filas = []
        for r in ET.fromstring(z.read(hoja)).iter("{%s}row" % ns["m"]):
            celdas = {}
            for c in r.findall("m:c", ns):
                ref = "".join(ch for ch in c.get("r", "") if ch.isalpha())
                v = c.find("m:v", ns)
                if v is None:
                    continue
                val = comp[int(v.text)] if c.get("t") == "s" else v.text
                col = 0
                for ch in ref:
                    col = col * 26 + ord(ch.upper()) - 64
                celdas[col] = val
            filas.append("\t".join(str(celdas.get(i, "")) for i in (1, 2, 3)).rstrip("\t"))
    return leer_texto("\n".join(filas))


# ------------------------------------------------------------------ colocación
def _orden_corte(nodo, pw, ph, regla, k, maxc):
    """Cómo cortar la pieza (pw × ph) fuera del rectángulo libre: 'V' = primero un corte vertical, 'H' = primero uno
    horizontal. Devuelve None si no se puede (algún corte superaría el largo máximo de la cizalla)."""
    rw, rh = nodo.w, nodo.h
    lw, lh = rw - pw, rh - ph

    def ok(largo):
        return maxc <= 0 or largo <= maxc + EPS

    # V primero: corte vertical de largo rh (si sobra ancho) y luego horizontal de largo pw (si sobra alto)
    v_ok = (lw <= EPS or ok(rh)) and (lh <= EPS or ok(pw))
    h_ok = (lh <= EPS or ok(rw)) and (lw <= EPS or ok(ph))
    if not v_ok and not h_ok:
        return None
    if v_ok != h_ok:
        return "V" if v_ok else "H"
    if regla == "V":
        return "V"
    if regla == "H":
        return "H"
    if regla in ("A", "B"):
        a = "V" if lw < lh else "H"
        return a if regla == "A" else ("H" if a == "V" else "V")
    # C / D: el resto más grande de una pieza (mayor o menor retazo único)
    area_v = max(lw - k, 0) * rh + pw * max(lh - k, 0)           # restos si se corta V primero (suma)
    mayor_v = max(max(lw - k, 0) * rh, pw * max(lh - k, 0))
    mayor_h = max(rw * max(lh - k, 0), max(lw - k, 0) * ph)
    if regla == "C":
        return "V" if mayor_v >= mayor_h else "H"
    return "V" if mayor_v < mayor_h else "H"


def _partir(nodo, pw, ph, orden, k, idx, rot):
    """Convierte el rectángulo libre en cortes + pieza. Devuelve los rectángulos libres nuevos."""
    libres = []
    x, y, rw, rh = nodo.x, nodo.y, nodo.w, nodo.h

    def pieza(n, x0, y0):
        n.tipo, n.pieza, n.rot = "pieza", idx, rot
        n.x, n.y, n.w, n.h = x0, y0, pw, ph

    def libre(x0, y0, w0, h0):
        if w0 >= MIN_SOBRA and h0 >= MIN_SOBRA:
            n = _Nodo(x0, y0, w0, h0)
            libres.append(n)
            return n
        return None

    def cortar(n, orient, linea, longitud, a, b):
        n.tipo, n.orient, n.linea, n.longitud, n.hijos = "corte", orient, linea, longitud, [a, b]

    if orden == "V":
        if rw - pw > EPS:
            strip = _Nodo(x, y, pw, rh)
            resto = libre(x + pw + k, y, rw - pw - k, rh)
            cortar(nodo, "V", x + pw, rh, strip, resto)
        else:
            strip = nodo
        if rh - ph > EPS:
            p = _Nodo(x, y, pw, ph)
            pieza(p, x, y)
            arriba = libre(x, y + ph + k, pw, rh - ph - k)
            cortar(strip, "H", y + ph, pw, p, arriba)
        else:
            pieza(strip, x, y)
    else:
        if rh - ph > EPS:
            franja = _Nodo(x, y, rw, ph)
            resto = libre(x, y + ph + k, rw, rh - ph - k)
            cortar(nodo, "H", y + ph, rw, franja, resto)
        else:
            franja = nodo
        if rw - pw > EPS:
            p = _Nodo(x, y, pw, ph)
            pieza(p, x, y)
            derecha = libre(x + pw + k, y, rw - pw - k, ph)
            cortar(franja, "V", x + pw, ph, p, derecha)
        else:
            pieza(franja, x, y)
    return libres


def _puntaje(modo, nodo, pw, ph):
    lw, lh = nodo.w - pw, nodo.h - ph
    if modo == "area":
        return nodo.w * nodo.h - pw * ph
    if modo == "corto":
        return min(lw, lh)
    if modo == "largo":
        return max(lw, lh)
    return -(nodo.w * nodo.h - pw * ph)                         # peor ajuste


def _empaquetar(items, W, H, k, maxc, rotar, modo, regla):
    """Una pasada: coloca las piezas (idx, ancho_x, alto_y) en el orden dado. Devuelve la lista de planchas
    [{raiz, libres, piezas}] o None si alguna pieza no se puede colocar ni en una plancha vacía."""
    planchas = []

    def nueva():
        raiz = _Nodo(0.0, 0.0, W, H)
        pl = {"raiz": raiz, "libres": [raiz], "piezas": []}
        planchas.append(pl)
        return pl

    for idx, a, b in items:
        formas = [(a, b, False)] + ([(b, a, True)] if rotar and abs(a - b) > EPS else [])
        mejor = None
        for intento in (0, 1):
            for pi, pl in enumerate(planchas):
                for nodo in pl["libres"]:
                    for pw, ph, rot in formas:
                        if pw <= nodo.w + EPS and ph <= nodo.h + EPS:
                            orden = _orden_corte(nodo, pw, ph, regla, k, maxc)
                            if orden is None:
                                continue
                            sc = (_puntaje(modo, nodo, pw, ph), pi)
                            if mejor is None or sc < mejor[0]:
                                mejor = (sc, pl, nodo, pw, ph, rot, orden)
            if mejor is not None or intento == 1:
                break
            nueva()
        if mejor is None:
            return None
        _, pl, nodo, pw, ph, rot, orden = mejor
        pl["libres"].remove(nodo)
        pl["libres"].extend(_partir(nodo, pw, ph, orden, k, idx, rot))
        pl["piezas"].append((idx, pw, ph, rot))
    return planchas


def _calidad(planchas):
    """Menos planchas, y luego el retazo único más grande."""
    mayor = max((n.w * n.h for pl in planchas for n in pl["libres"]), default=0.0)
    return (len(planchas), -mayor)


def _contar(planchas):
    """(cortes, piezas giradas) de una solución."""
    cortes = 0
    for pl in planchas:
        pila = [pl["raiz"]]
        while pila:
            n = pila.pop()
            if n is not None and n.tipo == "corte":
                cortes += 1
                pila.extend(n.hijos)
    return cortes, sum(1 for pl in planchas for p in pl["piezas"] if p[3])


def _elegir(candidatas, tol):
    """candidatas: [(retazo, cortes, giradas, planchas)] con la misma cantidad de planchas. Entre las que dejan un
    retazo de al menos (1 − tol) × el mejor, gana la de menos cortes, después la de menos piezas giradas y después la
    del retazo más grande (un retazo apenas mayor no justifica un plan con más cortes y la plancha desordenada)."""
    tope = max(c[0] for c in candidatas) * (1 - tol)
    validas = [c for c in candidatas if c[0] >= tope - EPS]
    return min(validas, key=lambda c: (c[1], c[2], -c[0]))[3]


# ------------------------------------------------------------------ resultado
def _cortes_de(raiz):
    """Cortes de una plancha en orden de trabajo: por etapas (todos los de una etapa antes que los siguientes)."""
    out, cola, etapa = [], [(raiz, 1)], 1
    actual = []
    while cola:
        nodo, e = cola.pop(0)
        if nodo is None or nodo.tipo != "corte":
            continue
        a, b = nodo.hijos
        actual.append({"etapa": e, "orient": nodo.orient, "linea": nodo.linea, "longitud": nodo.longitud,
                       "x": nodo.x, "y": nodo.y, "w": nodo.w, "h": nodo.h})
        cola.append((a, e + 1))
        cola.append((b, e + 1))
    out = sorted(actual, key=lambda c: c["etapa"])
    for n, c in enumerate(out, 1):
        c["n"] = n
        c["desde"] = (c["linea"] - c["x"]) if c["orient"] == "V" else (c["linea"] - c["y"])
    return out


def _armar(planchas, piezas, dims, W, H, k, trim, maxc, rotar, avisos, plancha_total):
    pl_out = []
    util = 0.0
    for pl in planchas:
        # posiciones: se recorren las hojas del árbol
        hojas = []

        def rec(n):
            if n is None:
                return
            if n.tipo == "pieza":
                hojas.append(n)
            elif n.tipo == "corte":
                rec(n.hijos[0])
                rec(n.hijos[1])
        rec(pl["raiz"])
        ps = [{"idx": n.pieza, "x": n.x + trim[0], "y": n.y + trim[1], "w": n.w, "h": n.h, "rot": n.rot} for n in hojas]
        libres = []

        def rec2(n):
            if n is None:
                return
            if n.tipo == "libre":
                libres.append({"x": n.x + trim[0], "y": n.y + trim[1], "w": n.w, "h": n.h})
            elif n.tipo == "corte":
                rec2(n.hijos[0])
                rec2(n.hijos[1])
        rec2(pl["raiz"])
        cortes = _cortes_de(pl["raiz"])
        for c in cortes:
            c["x"] += trim[0]
            c["y"] += trim[1]
            c["linea"] += trim[0] if c["orient"] == "V" else trim[1]
        util += sum(p["w"] * p["h"] for p in ps)
        pl_out.append({"piezas": ps, "libres": libres, "cortes": cortes})
    n = len(pl_out)
    retazo = max(((r["w"], r["h"]) for p in pl_out for r in p["libres"]), key=lambda t: t[0] * t[1], default=(0, 0))
    area_pieza = sum(a * b * c for a, b, c in piezas)
    ref = []
    if trim[0] > 0:
        ref += [{"orient": "V", "linea": trim[0], "longitud": plancha_total[1]},
                {"orient": "V", "linea": plancha_total[0] - trim[0], "longitud": plancha_total[1]}]
    if trim[1] > 0:
        ref += [{"orient": "H", "linea": trim[1], "longitud": plancha_total[0]},
                {"orient": "H", "linea": plancha_total[1] - trim[1], "longitud": plancha_total[0]}]
    res = {"cortes_refilado": ref, "planchas": pl_out, "n_planchas": n, "W": plancha_total[0], "H": plancha_total[1], "corte": k,
           "refilado": trim[0] if trim[0] == trim[1] else max(trim), "trim": trim, "max_corte": maxc, "rotar": rotar,
           "piezas_lista": [(a, b, c) for a, b, c in piezas], "dims": dims, "avisos": avisos,
           "piezas": sum(len(p["piezas"]) for p in pl_out), "area_util": util,
           "aprovechamiento": util / (n * plancha_total[0] * plancha_total[1]) if n else 0.0,
           "retazo": retazo, "cota": max(1, math.ceil(area_pieza / ((W) * (H)) - 1e-9)) if area_pieza else 0}
    return res


def optimizar(piezas, largo_plancha, ancho_plancha, corte=0.0, refilado=0.0, max_corte=0.0, rotar=True,
              limite_s=3.0, semilla=1):
    """piezas: [(alto, largo, cantidad)]. Devuelve el resultado (ver _armar) o lanza ValueError con un mensaje claro.
    Gana la solución con menos planchas; entre esas, la de menos cortes que deje un retazo mayor de al menos
    (1 − TOL_RETAZO) × el mejor encontrado (ver _elegir).
    max_corte: largo máximo de corte de la cizalla (0 = sin límite)."""
    if largo_plancha <= 0 or ancho_plancha <= 0:
        raise ValueError(idioma.trad("La plancha tiene que tener largo y ancho mayores que cero."))
    if corte < 0 or refilado < 0:
        raise ValueError(idioma.trad("El ancho de corte y el refilado no pueden ser negativos."))
    lista = [(a, b, c) for a, b, c in piezas if c > 0]
    if not lista:
        raise ValueError(idioma.trad("No hay piezas para cortar."))
    avisos = []
    # refilado: cada par de cortes de borde tiene que caber en la cizalla
    trim = [refilado, refilado]
    if refilado > 0 and max_corte > 0:
        if largo_plancha > max_corte + EPS:
            trim[1] = 0.0                                    # los cortes a lo largo (largo de plancha) no se pueden
            avisos.append(idioma.trad("El refilado de los lados largos ({largo_plancha} mm) supera el largo de corte de la cizalla ({max_corte} mm): no se aplica.", largo_plancha=med(largo_plancha), max_corte=med(max_corte)))
        if ancho_plancha > max_corte + EPS:
            trim[0] = 0.0
            avisos.append(idioma.trad("El refilado de los lados cortos ({ancho_plancha} mm) supera el largo de corte de la cizalla ({max_corte} mm): no se aplica.", ancho_plancha=med(ancho_plancha), max_corte=med(max_corte)))
    W, H = largo_plancha - 2 * trim[0], ancho_plancha - 2 * trim[1]
    if W <= 0 or H <= 0:
        raise ValueError(idioma.trad("El refilado es mayor que la plancha."))
    items = []
    for alto, largo, cant in lista:
        for _ in range(cant):
            items.append((len(items), largo, alto))
    dims = [(alto, largo) for alto, largo, cant in lista for _ in range(cant)]
    if len(items) > 4000:
        raise ValueError(idioma.trad("Demasiadas piezas (máximo 4000)."))
    # cada pieza tiene que entrar sola en una plancha vacía (con el largo de cizalla)
    for idx, a, b in items:
        formas = [(a, b)] + ([(b, a)] if rotar and abs(a - b) > EPS else [])
        if not any(pw <= W + EPS and ph <= H + EPS and _orden_corte(_Nodo(0, 0, W, H), pw, ph, "V", corte, max_corte)
                   for pw, ph in formas):
            alto, largo = dims[idx]
            motivo = (idioma.trad("no entra en la plancha") if not any(pw <= W + EPS and ph <= H + EPS for pw, ph in formas)
                      else idioma.trad("necesita un corte más largo que la cizalla"))
            if rotar:
                raise ValueError(idioma.trad("La pieza de {alto} × {largo} mm {motivo}.", alto=med(alto), largo=med(largo),
                                             motivo=motivo))
            raise ValueError(idioma.trad("La pieza de {alto} × {largo} mm {motivo} (el giro está desactivado).",
                                         alto=med(alto), largo=med(largo), motivo=motivo))
    rng = random.Random(semilla)
    llaves = [lambda t: t[1] * t[2], lambda t: max(t[1], t[2]), lambda t: min(t[1], t[2]),
              lambda t: t[1], lambda t: t[2], lambda t: t[1] + t[2]]
    modos, reglas = ("area", "corto", "largo", "peor"), ("V", "H", "A", "B", "C", "D")
    n_min, frente = None, []                    # soluciones con menos planchas que no son peores en todo que otra
    t0 = time.perf_counter()
    corridas = 0
    combos = [(m, r, o) for o in range(len(llaves)) for m in modos for r in reglas]
    rng.shuffle(combos)
    while True:
        if corridas < len(combos):
            m, r, o = combos[corridas]
            orden = sorted(items, key=llaves[o], reverse=True)
        else:                                               # órdenes al azar, parecidos a los buenos
            m, r, o = rng.choice(modos), rng.choice(reglas), rng.randrange(len(llaves))
            f = llaves[o]
            orden = sorted(items, key=lambda t: f(t) * (1 + rng.random() * 0.35), reverse=True)
        corridas += 1
        pls = _empaquetar(orden, W, H, corte, max_corte, rotar, m, r)
        if pls is not None:
            n, menos_retazo = _calidad(pls)
            if n_min is None or n < n_min:
                n_min, frente = n, []
            if n == n_min:
                c = (-menos_retazo,) + _contar(pls)
                if not any(f[0] >= c[0] - EPS and f[1] <= c[1] and f[2] <= c[2] for f in frente):
                    frente = [f for f in frente if not (c[0] >= f[0] - EPS and c[1] <= f[1] and c[2] <= f[2])]
                    frente.append(c + (pls,))
        if (time.perf_counter() - t0 > limite_s and corridas >= 24) or corridas >= 4000:
            break
    if not frente:
        raise ValueError(idioma.trad("No se pudo acomodar alguna pieza con esos límites de cizalla."))
    area_pieza = sum(a * b * c for a, b, c in lista)
    mejor = _elegir(frente, TOL_RETAZO)
    res = _armar(mejor, lista, dims, W, H, corte, trim, max_corte, rotar, avisos, (largo_plancha, ancho_plancha))
    res["corridas"] = corridas
    res["cota"] = max(1, math.ceil(area_pieza / (W * H) - 1e-9))
    return res


# ------------------------------------------------------------------ verificación
def verificar(res, piezas):
    """Control independiente: todas las piezas, dentro de la plancha, sin pisarse (con el ancho de corte entre
    ellas), cada corte dentro del largo de la cizalla y las hojas del árbol coinciden con las piezas.
    Devuelve la lista de problemas (vacía si está bien)."""
    err = []
    k, W, H = res["corte"], res["W"], res["H"]
    t = res["trim"]
    pedidas = {}
    for a, b, c in piezas:
        pedidas[(round(a, 4), round(b, 4))] = pedidas.get((round(a, 4), round(b, 4)), 0) + c
    hechas = {}
    for n, pl in enumerate(res["planchas"], 1):
        ps = pl["piezas"]
        for p in ps:
            alto, largo = res["dims"][p["idx"]]
            clave = (round(alto, 4), round(largo, 4))
            hechas[clave] = hechas.get(clave, 0) + 1
            ok_dim = (abs(p["w"] - largo) < 1e-6 and abs(p["h"] - alto) < 1e-6) or \
                     (res["rotar"] and abs(p["w"] - alto) < 1e-6 and abs(p["h"] - largo) < 1e-6)
            if not ok_dim:
                err.append(idioma.trad("Plancha {n}: una pieza no tiene su medida.", n=n))
            if (p["x"] < t[0] - 1e-6 or p["y"] < t[1] - 1e-6 or p["x"] + p["w"] > W - t[0] + 1e-6
                    or p["y"] + p["h"] > H - t[1] + 1e-6):
                err.append(idioma.trad("Plancha {n}: una pieza queda fuera de la plancha.", n=n))
        for i in range(len(ps)):
            for j in range(i + 1, len(ps)):
                a, b = ps[i], ps[j]
                sep_x = max(a["x"] - (b["x"] + b["w"]), b["x"] - (a["x"] + a["w"]))
                sep_y = max(a["y"] - (b["y"] + b["h"]), b["y"] - (a["y"] + a["h"]))
                if max(sep_x, sep_y) < k - 1e-6:
                    err.append(idioma.trad("Plancha {n}: dos piezas se pisan o no dejan lugar al corte.", n=n))
        for c in pl["cortes"]:
            if res["max_corte"] > 0 and c["longitud"] > res["max_corte"] + 1e-6:
                err.append(idioma.trad("Plancha {n}: el corte {n2} ({longitud} mm) supera la cizalla.", n=n, n2=c['n'], longitud=med(c['longitud'])))
    if pedidas != hechas:
        err.append(idioma.trad("No coinciden las piezas pedidas con las cortadas."))
    return err


# ------------------------------------------------------------------ precio
def costear(res, precio_plancha, kg_m2=0.0, reparto=False):
    """Precio de cada pieza: la parte de la plancha que ocupa (con la mitad del corte que la rodea)."""
    precio_plancha = float(precio_plancha or 0)
    area_pl = res["W"] * res["H"]
    total = precio_plancha * res["n_planchas"]
    k = res["corte"]
    tipos, filas = {}, []
    for alto, largo, cant in res["piezas_lista"]:
        a = (alto + k) * (largo + k)
        tipos[(alto, largo)] = a
    consumo = sum(tipos[(al, lg)] * c for al, lg, c in res["piezas_lista"])
    for alto, largo, cant in res["piezas_lista"]:
        a = tipos[(alto, largo)]
        unit = total * a / consumo if reparto and consumo > 0 else precio_plancha * a / area_pl
        filas.append({"alto": alto, "largo": largo, "cant": cant, "unit": unit, "subtotal": unit * cant,
                      "kg": kg_m2 * alto * largo / 1e6 if kg_m2 else 0.0})
    piezas = sum(f["subtotal"] for f in filas)
    return {"total": total, "filas": filas, "piezas": piezas, "sobrante": max(0.0, total - piezas),
            "kg_total": sum(f["kg"] * f["cant"] for f in filas), "reparto": bool(reparto)}


# ------------------------------------------------------------------ plan de cortes
def colores(res):
    """{(alto, largo): (r, g, b)}: un color por medida distinta."""
    return {(a, l): PALETA[i % len(PALETA)] for i, (a, l, _) in enumerate(res["piezas_lista"])}


def texto_corte(c, prefijo=None):
    """«Corte 3 · vertical · a 1.205 mm del borde del tramo · largo 1.490 mm»."""
    if prefijo is None:
        prefijo = idioma.trad("Corte ")
    if c["orient"] == "V":
        t = idioma.trad("{n} · vertical · a {desde} mm del borde izquierdo del tramo · largo {largo} mm",
                        n=c['n'], desde=med(c['desde']), largo=med(c['longitud']))
    else:
        t = idioma.trad("{n} · horizontal · a {desde} mm del borde inferior del tramo · largo {largo} mm",
                        n=c['n'], desde=med(c['desde']), largo=med(c['longitud']))
    return prefijo + t


def lineas_refilado(res):
    out = []
    for r in res.get("cortes_refilado", []):
        d = idioma.trad("vertical") if r["orient"] == "V" else idioma.trad("horizontal")
        out.append(idioma.trad("Refilado · {d} · a {linea} mm del borde · largo {longitud} mm", d=d, linea=med(r['linea']), longitud=med(r['longitud'])))
    return out


def guardar_pdf(ruta, res, trabajo="", material="", empresa="", precio_plancha=None, moneda="", pie="", costos=None):
    """Plan de cortes: una hoja por plancha con el dibujo, los cortes numerados en el orden de trabajo y la lista de
    cortes; al final el control de piezas y el precio de cada una. Solo funciones básicas de FPDF."""
    from fpdf import FPDF
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    titulo = idioma.trad("Plan de cortes - guillotina") + (f" - {trabajo}" if trabajo else "")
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
        pdf.cell(70, 7, _t(empresa or idioma.trad("Plan de cortes")), align="R")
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

    ref = lineas_refilado(res)
    n = res["n_planchas"]
    for k, pl in enumerate(res["planchas"], 1):
        y = hoja()
        if k == 1:
            ln = [(idioma.trad("Material: {material}", material=material) + "   ·   " if material else "") +
                  idioma.trad("Plancha: {w} × {h} mm   ·   Corte: {corte} mm   ·   Refilado: {ref} mm   ·   Cizalla: {ciz}",
                              w=med(res['W']), h=med(res['H']), corte=med(res['corte']), ref=med(res['refilado']),
                              ciz=idioma.trad("hasta {mx} mm", mx=med(res['max_corte'])) if res["max_corte"] > 0
                              else idioma.trad("sin límite")),
                  idioma.trad("Planchas: {n}   ·   Piezas: {piezas}   ·   Aprovechamiento: {ap} %", n=n,
                              piezas=res['piezas'], ap=_num(res['aprovechamiento'] * 100, 1))
                  + ("   ·   " + idioma.trad("Costo de las planchas: {n} × {precio} = {total}", n=n,
                                             precio=_dinero(precio_plancha, moneda),
                                             total=_dinero(precio_plancha * n, moneda)) if precio_plancha else "")]
            pdf.set_text_color(25, 25, 25)
            for i, t in enumerate(ln):
                pdf.set_font("Helvetica", "B" if i == 1 else "", 9.5)
                pdf.set_xy(MARGEN, y)
                pdf.cell(ANCHO, 5, _t(t))
                y += 5.2
            y += 2
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(25, 25, 25)
        pdf.set_xy(MARGEN, y)
        pdf.cell(ANCHO, 5, _t(idioma.trad("Plancha {k} de {n}   ·   {piezas} piezas   ·   {cortes} cortes", k=k, n=n, piezas=len(pl['piezas']), cortes=len(pl['cortes']))))
        y += 6.5
        W, H = res["W"], res["H"]
        esc = min(ANCHO / W, 100.0 / H)
        ox, oy = MARGEN, y
        pdf.set_draw_color(60, 60, 60)
        pdf.set_line_width(0.3)
        pdf.set_fill_color(240, 240, 240)
        pdf.rect(ox, oy, W * esc, H * esc, "DF")
        for p in pl["piezas"]:
            alto, largo = (p["h"], p["w"]) if not p["rot"] else (p["w"], p["h"])
            pdf.set_fill_color(*col.get((alto, largo), col.get((largo, alto), (220, 220, 220))))
            px, py = ox + p["x"] * esc, oy + (H - p["y"] - p["h"]) * esc
            pdf.rect(px, py, p["w"] * esc, p["h"] * esc, "DF")
            txt = f"{med(alto)}x{med(largo)}"
            fs = 7.0
            pdf.set_font("Helvetica", "B", fs)
            while fs > 4.0 and pdf.get_string_width(_t(txt)) > p["w"] * esc - 0.8:
                fs -= 0.5
                pdf.set_font("Helvetica", "B", fs)
            if pdf.get_string_width(_t(txt)) <= p["w"] * esc - 0.8 and p["h"] * esc > 3.5:
                pdf.set_text_color(15, 15, 15)
                pdf.set_xy(px, py + p["h"] * esc / 2 - 1.5)
                pdf.cell(p["w"] * esc, 3, _t(txt), align="C")
        pdf.set_draw_color(200, 30, 30)
        pdf.set_line_width(0.35)
        pdf.set_font("Helvetica", "B", 6)
        pdf.set_text_color(200, 30, 30)
        for c in pl["cortes"]:
            if c["orient"] == "V":
                cx = ox + c["linea"] * esc
                y1, y2 = oy + (H - c["y"] - c["h"]) * esc, oy + (H - c["y"]) * esc
                pdf.line(cx, y1, cx, y2)
                pdf.set_xy(cx - 3, y1 + 0.3)
            else:
                cy = oy + (H - c["linea"]) * esc
                x1, x2 = ox + c["x"] * esc, ox + (c["x"] + c["w"]) * esc
                pdf.line(x1, cy, x2, cy)
                pdf.set_xy(x1 + 0.3, cy - 3)
            pdf.cell(6, 3, str(c["n"]), align="C")
        y = oy + H * esc + 4
        # lista de cortes en tres columnas
        lineas = ([ref[i] for i in range(len(ref))] if k == 1 else []) + [texto_corte(c, "") for c in pl["cortes"]]
        i = 0
        while i < len(lineas):
            filas = max(1, int((HOJA_H - 16 - y) / 4.0))   # el aviso del pie empieza en − 15
            bloque = lineas[i:i + filas * 3]
            colw = ANCHO / 3
            pdf.set_font("Helvetica", "", 7.2)
            pdf.set_text_color(40, 40, 40)
            for j, t in enumerate(bloque):
                pdf.set_xy(MARGEN + (j // filas) * colw, y + (j % filas) * 4.0)
                pdf.cell(colw - 1, 4, _t(t))
            i += filas * 3
            if i < len(lineas):
                y = hoja()
    # control y precios
    y = hoja()
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(25, 25, 25)
    pdf.set_xy(MARGEN, y)
    pdf.cell(ANCHO, 5, _t(idioma.trad("Control de piezas")))
    y += 6.5
    hechas = {}
    for pl in res["planchas"]:
        for p in pl["piezas"]:
            d = res["dims"][p["idx"]]
            hechas[d] = hechas.get(d, 0) + 1
    cols = [(idioma.trad("Alto (mm)"), 34), (idioma.trad("Largo (mm)"), 34), (idioma.trad("Pedidas"), 26), (idioma.trad("Cortadas"), 26), (idioma.trad("Control"), 26)]
    extra = {}
    if costos:
        extra = {(f["alto"], f["largo"]): f for f in costos["filas"]}
        cols += [(idioma.trad("Precio c/u"), 38), (idioma.trad("Subtotal"), 38)]
        if costos["kg_total"]:
            cols += [(idioma.trad("kg c/u"), 26)]
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_fill_color(235, 238, 243)
    x = MARGEN
    for t, w in cols:
        pdf.set_xy(x, y)
        pdf.cell(w, 5.5, _t(t), fill=True, align="C")
        x += w
    y += 5.5
    for alto, largo, cant in res["piezas_lista"]:
        if y > HOJA_H - 22:
            y = hoja()
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(25, 25, 25)
        hecho = hechas.get((alto, largo), 0)
        vals = [med(alto), med(largo), str(cant), str(hecho), "OK" if hecho == cant else "REVISAR"]
        fx = extra.get((alto, largo))
        if fx:
            vals += [_dinero(fx["unit"], moneda), _dinero(fx["subtotal"], moneda)]
            if costos["kg_total"]:
                vals += [_num(fx["kg"], 2)]
        x = MARGEN
        for (t, w), val in zip(cols, vals):
            pdf.set_xy(x, y)
            pdf.cell(w, 5.5, _t(val), align="C")
            x += w
        y += 5.5
    if costos:
        pdf.set_font("Helvetica", "B", 8.5)
        x = MARGEN + sum(w for _, w in cols[:5])
        pdf.set_xy(x, y)
        pdf.cell(cols[5][1], 5.5, _t(idioma.trad("Total piezas")), align="R")
        pdf.set_xy(x + cols[5][1], y)
        pdf.cell(cols[6][1], 5.5, _t(_dinero(costos["piezas"], moneda)), align="C")
    pdf.output(ruta)
