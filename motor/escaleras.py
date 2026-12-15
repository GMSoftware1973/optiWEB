"""
Escaleras metálicas (herrería): recta, recta con descanso, en L y en U (media vuelta). Vista lateral (desarrollada) y planta, lista de corte con
marcas, barras por perfil, chapas para el nesting (peldaños plegados, largueros dentados, chapa del descanso). Sin interfaz.
En la interfaz, la lista y el PDF la zanca se llama «larguero» (como se dice en Bolivia); las claves internas siguen
con «zanca» (perfil_zanca, esp_zanca, tipo «zanca» de las chapas) para no romper proyectos guardados.

Cálculo: n contrahuellas = la menor cantidad que no pasa la contrahuella máxima (c = altura / n, todas iguales);
n − 1 huellas en la recta (n − 2 en la L: el descanso hace de pisada). Regla de comodidad 2c + h entre 600 y 650 mm
(se avisa si no). Coordenadas de la vista lateral: x = recorrido (subiendo), y = altura; el primer escalón arranca en
x = 0 y la losa de arriba empieza en el último. Con descanso (recta con descanso, L, U), el descanso va entre los
dos tramos y el segundo tramo sigue a continuación en la vista lateral (desarrollada en la L y la U); la planta muestra
el giro. Escalones del 1.er tramo (n1): 0 = automático (la mitad). Descanso: recta con descanso = ancho × largo elegido (mínimo el ancho); L = cuadrado del ancho; U = ancho ×
(2 anchos + separación entre tramos).

Zanca (las dos de cada tramo):
  - «perfil»: tubo / perfil inclinado (cara «a» de la sección = alto, «b» = ancho en planta). Pie a nivel del piso
    en el primer tramo y a plomo en el borde del descanso en el segundo. Cabeza a plomo contra la losa o el marco.
    Cada peldaño apoya en dos escuadras
    de ángulo soldadas a la cara interior de las zancas. La zanca se ubica lo más alto posible sin pasar la nariz de
    los peldaños, de modo que la escuadra quede entera dentro de la zanca; si el perfil es bajo para la huella se avisa.
  - «chapa»: chapa recortada en diente de sierra (sigue huellas y contrahuellas) con una banda de ancho fijo debajo;
    el peldaño se suelda entre las dos zancas, a ras del diente. Si no entra en la plancha (plancha_l × plancha_a
    menos el margen) se parte en la menor cantidad de partes, cortadas a plomo en una contrahuella (empalme a tope).
Peldaño: chapa plegada en bandeja (pestaña delantera y trasera hacia abajo), entre zancas. Desarrollo sobre el espesor
neutro con radio interior 0: cada pliegue de 90° descuenta un espesor (capa PLEGADO + muescas en V en el DXF).

Baranda simple: pasamanos paralelo a la línea de narices (cara superior a «alto» sobre la nariz) y parantes verticales.
Piezas de barra con largo PUNTA A PUNTA y ángulos desde la escuadra (igual que portones.py; marcas, barras y costos
salen de portones.calcular). Todo en mm. El PDF solo usa líneas, rectángulos y texto (fpdf2 y el «fpdf» viejo).
"""
import datetime
import math

import barras
import idioma
import portones as P
from desarrollos.base import PiezaGen
from plano import _num, _t, aviso_medidas

VERSION = 1                 # formato de los datos de escaleras dentro del .nesting
TIPOS = (("recta", idioma.marca("Escalera recta")), ("recta_descanso", idioma.marca("Escalera recta con descanso")),
         ("l", idioma.marca("Escalera en L con descanso")), ("u", idioma.marca("Escalera en U (media vuelta)")))
CON_DESCANSO = ("recta_descanso", "l", "u")
RECTAS = ("recta", "recta_descanso")         # sin giro: la baranda va del lado elegido («lado»)
ZANCAS = (("perfil", "Tubo o perfil + escuadras"), ("chapa", "Chapa dentada"))
BARANDAS = (("no", "Sin baranda"), ("un_lado", "De un lado"), ("ambos", "De los dos lados"))
LADOS = (("der", "Derecha"), ("izq", "Izquierda"))
TEXTO = dict(TIPOS + ZANCAS + BARANDAS)
DEMO_TIPOS = ("recta",)
BLONDEL = (600.0, 650.0)    # 2 contrahuellas + 1 huella (mm)
HOLGURA_ESCUADRA = 1.0      # mm a cada lado entre la escuadra y las pestañas del peldaño
LUZ_DESCANSO = 700.0        # mm: luz máxima de la chapa del descanso entre travesaños del marco
TOL_ENCUENTRO = 0.2         # mm: un contacto tangente no cuenta como apoyo contra la cara del marco
AJUSTE_FINO = 5.0           # mm máximos de cambio en huella, descanso y dimensiones en planta
FRENTES = {f"perfil_{uso}": f"frente_{uso}" for uso in ("zanca", "escuadra", "descanso", "pasamanos", "parante")}

ITEM_DEF = {"nombre": "Escalera", "cantidad": 1, "tipo": "recta", "altura": 2800.0, "ancho": 900.0,
            "ch_max": 180.0, "huella": 280.0, "largo_max": 0.0, "n1": 0, "giro": "izq", "largo_desc": 0.0, "ojo": 0.0,
            "zanca": "perfil", "perfil_zanca": "", "perfil_escuadra": "", "esp_zanca": 6.35, "banda": 160.0,
            "esp_peldano": 2.0, "pest_del": 40.0, "pest_tras": 30.0, "muesca": 5.0, "holgura": 3.0,
            "perfil_descanso": "", "patas": 2, "plancha_l": 3000.0, "plancha_a": 1500.0, "margen": 10.0,
            "baranda": "no", "lado": "der", "perfil_pasamanos": "", "perfil_parante": "", "alto_baranda": 900.0,
            "sep_parantes": 1000.0, "bajar_arranque": 0.0, **dict.fromkeys(FRENTES.values(), "a")}
NUMEROS = ("altura", "ancho", "ch_max", "huella", "largo_max", "largo_desc", "ojo", "esp_zanca", "banda", "esp_peldano", "pest_del",
           "pest_tras", "muesca", "holgura", "alto_baranda", "sep_parantes", "plancha_l", "plancha_a", "margen",
           "bajar_arranque")
ENTEROS = ("cantidad", "n1", "patas")
OPCIONES = {"tipo": TIPOS, "zanca": ZANCAS, "baranda": BARANDAS, "giro": LADOS, "lado": LADOS}
CODIGO_CHAPA = {"peldano": "P", "zanca": "L", "descanso": "D"}


def normalizar_item(d):
    """Ítem completo y con tipos correctos a partir de un dict (claves faltantes o viejas toleradas)."""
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
    for k, frente in FRENTES.items():
        out[k] = str(out[k] or "")
        out[frente] = "b" if out[frente] == "b" else "a"
    out["cantidad"] = max(1, out["cantidad"])
    out["patas"] = max(0, min(4, out["patas"]))
    out["nombre"] = str(out["nombre"] or "").strip() or TEXTO[out["tipo"]]
    return out


def demo_permite(it):
    """¿La DEMO puede dibujar este ítem? (solo la recta)"""
    return it["tipo"] in DEMO_TIPOS


# ------------------------------------------------------------------ cálculo de la escalera
def calculo(it):
    """Escalones y tramos. Devuelve un dict o levanta ValueError con el motivo."""
    H, W, ch, h = it["altura"], it["ancho"], it["ch_max"], it["huella"]
    t = it["esp_peldano"]
    if H < 300:
        raise ValueError("la altura de piso a piso tiene que ser de al menos 300 mm")
    if W < 400:
        raise ValueError("el ancho tiene que ser de al menos 400 mm")
    if not 100 <= ch <= 250:
        raise ValueError("la contrahuella máxima tiene que estar entre 100 y 250 mm")
    if not 150 <= h <= 450:
        raise ValueError("la huella tiene que estar entre 150 y 450 mm")
    if not 0.5 <= t <= 12:
        raise ValueError("el espesor del peldaño tiene que estar entre 0,5 y 12 mm")
    for k, txt in (("pest_del", "delantera"), ("pest_tras", "trasera")):
        if it[k] and not 3 * t <= it[k] <= h / 2:
            raise ValueError(f"la pestaña {txt} tiene que ser 0 (sin pestaña) o estar entre {_num(3 * t, 1)} y "
                             f"{_num(h / 2, 0)} mm")
    n = math.ceil(H / ch - 1e-9)
    c = H / n
    th = math.atan2(c, h)
    avisos = []
    tipo = it["tipo"]
    desc = None                                         # descanso: (largo en el sentido de la marcha, ancho)
    if tipo in CON_DESCANSO:
        if n < 4:
            raise ValueError("la escalera con descanso necesita al menos 4 escalones")
        n1 = it["n1"] if it["n1"] > 0 else n // 2        # 0 = automático: el descanso a mitad de altura
        if not 2 <= n1 <= n - 2:
            raise ValueError(f"el primer tramo tiene que tener entre 2 y {n - 2} escalones (son {n} en total)")
        ojo = it["ojo"] if tipo == "u" else 0.0
        if not 0 <= ojo <= 600:
            raise ValueError("la separación entre tramos tiene que estar entre 0 y 600 mm")
        dx = W
        if tipo == "recta_descanso" and it["largo_desc"] > 0:
            if it["largo_desc"] < W - 1e-6:
                raise ValueError(f"el descanso tiene que medir al menos el ancho de la escalera ({_num(W, 0)} mm)")
            dx = it["largo_desc"]
        desc = (dx, 2 * W + ojo if tipo == "u" else W)
        L1, L2 = (n1 - 1) * h, (n - n1 - 1) * h
        tramos = [{"m": n1, "xb": 0.0, "yb": 0.0}, {"m": n - n1, "xb": L1 + dx, "yb": n1 * c}]
        largo_plan = {"recta_descanso": (L1 + dx + L2, W), "l": (L1 + W, W + L2),
                      "u": (max(L1, L2) + W, 2 * W + ojo)}[tipo]
        if tipo == "recta_descanso" and it["largo_max"] > 0 and largo_plan[0] > it["largo_max"] + 1e-6:
            avisos.append(f"no entra en el largo disponible: necesita {_num(largo_plan[0], 0)} mm (huellas + descanso) "
                          f"y hay {_num(it['largo_max'], 0)} mm.")
    else:
        if n < 2:
            raise ValueError("la escalera necesita al menos 2 escalones")
        tramos = [{"m": n, "xb": 0.0, "yb": 0.0}]
        largo_plan = ((n - 1) * h, W)
        if it["largo_max"] > 0 and largo_plan[0] > it["largo_max"] + 1e-6:
            avisos.append(f"no entra en el largo disponible: necesita {_num(largo_plan[0], 0)} mm de huellas y hay "
                          f"{_num(it['largo_max'], 0)} mm (achicá la huella o subí la contrahuella máxima).")
    for tr in tramos:
        tr["L"] = (tr["m"] - 1) * h
        tr["x_fin"] = tr["xb"] + tr["L"]
    bl = 2 * c + h
    if not BLONDEL[0] <= bl <= BLONDEL[1]:
        avisos.append(f"2 contrahuellas + 1 huella = {_num(bl, 0)} mm: lo cómodo es entre {_num(BLONDEL[0], 0)} y "
                      f"{_num(BLONDEL[1], 0)} mm" + (" (escalera empinada)." if bl > BLONDEL[1] else "."))
    return {"n": n, "c": c, "h": h, "theta": math.degrees(th), "tan": c / h, "cos": math.cos(th),
            "sin": math.sin(th), "tramos": tramos, "x_total": tramos[-1]["x_fin"], "blondel": bl,
            "largo_plan": largo_plan, "peldanos": sum(tr["m"] - 1 for tr in tramos), "avisos": avisos,
            "descanso": desc}


def desarrollo_peldano(it):
    """(desarrollo, [posiciones de los pliegues desde el canto delantero]) del peldaño plegado: espesor neutro con
    radio interior 0 (cada pliegue de 90° descuenta un espesor). Las pestañas en 0 = sin pestaña."""
    t, h, pf, pt = it["esp_peldano"], it["huella"], it["pest_del"], it["pest_tras"]
    pliegues = (pf > 0) + (pt > 0)
    front = pf - t / 2 if pf > 0 else 0.0
    top = h - t / 2 * pliegues
    rear = pt - t / 2 if pt > 0 else 0.0
    pos = ([front] if pf > 0 else []) + ([front + top] if pt > 0 else [])
    return front + top + rear, pos


def seccion_peldano(x0, top, it):
    """Contorno del peldaño en la vista lateral (bandeja de espesor t)."""
    t, h, pf, pt = it["esp_peldano"], it["huella"], it["pest_del"], it["pest_tras"]
    x1 = x0 + h
    pts = [(x0, top - (pf or t)), (x0, top), (x1, top), (x1, top - (pt or t))]
    pts += [(x1 - t, top - (pt or t))] if pt else []
    pts += [(x1 - t, top - t)] if pt else []
    pts += [(x0 + t, top - t)] if pf else []
    pts += [(x0 + t, top - pf)] if pf else []
    return pts


def _area(pts):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))) / 2


def entra(pts, it):
    """«Entra en la plancha»: el rectángulo mínimo girado del polígono cabe en la plancha menos el margen de cada lado
    (igual que tolvas.entra)."""
    from shapely.geometry import Polygon
    r = list(Polygon(pts).minimum_rotated_rectangle.exterior.coords)[:4]
    a, b = math.dist(r[0], r[1]), math.dist(r[1], r[2])
    L, A = sorted((it["plancha_l"] - 2 * it["margen"], it["plancha_a"] - 2 * it["margen"]), reverse=True)
    return max(a, b) <= L + 1e-6 and min(a, b) <= A + 1e-6


def partir_larguero(pts, m, h, it):
    """Larguero dentado (pts con el pie en x = 0, m contrahuellas) en la menor cantidad de partes que entren en la
    plancha, cortadas a plomo en una contrahuella (x = j·huella, del rincón del diente al borde de abajo): empalme a
    tope. Devuelve ([partes], entra): una sola parte si ya entra; entra = False si ni con un diente por parte."""
    if entra(pts, it):
        return [pts], True
    from shapely.geometry import Polygon, box
    pol = Polygon(pts)
    y0, y1 = min(y for _, y in pts) - 1, max(y for _, y in pts) + 1
    partes = [pts]
    for n_p in range(2, m):                              # cortes posibles: j = 1 … m − 2
        js = sorted({min(m - 2, max(1, round(i * (m - 1) / n_p))) for i in range(1, n_p)})
        xs = [-1.0] + [j * h for j in js] + [(m - 1) * h + 1.0]
        partes = []
        for xa, xb in zip(xs, xs[1:]):
            g = pol.intersection(box(xa, y0, xb, y1))
            # el corte coincide con una contrahuella: puede venir el polígono + ese tramo de línea suelto
            gs = [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area > 1e-6]
            if len(gs) != 1:
                partes = None
                break
            g = gs[0]
            partes.append([(round(x, 6), round(y, 6)) for x, y in list(g.exterior.coords)[:-1]])
        if partes is None:
            partes = [pts]
            continue
        if all(entra(q, it) for q in partes):
            return partes, True
    return partes, False


def _perfil(it, perfiles, clave, que=None):
    p = perfiles.get(it[clave])
    if p is None and que:
        raise ValueError(f"elegí el perfil de {que}")
    if p is not None and p.forma == "tubo" and it[FRENTES[clave]] == "b":
        return P.girar_perfil(p)
    return p


def _capa(R, capa):
    """Cambia la capa de la última forma agregada (pieza_inclinada siempre dibuja en BARRA)."""
    R.formas[-1] = (capa,) + tuple(R.formas[-1][1:])
    return R.formas[-1][2]


# ------------------------------------------------------------------ generar
def _posicion_larguero(c, h, t, pz, pe):
    tn = c / h
    D = pz.a * math.hypot(1, tn)
    g = HOLGURA_ESCUADRA
    lo = -t - (t + g) * tn                 # la cara de arriba no baja de la escuadra adelante
    hi = D - pe.a - t - (h - t - g) * tn    # la cara de abajo no sube de la escuadra atrás
    return D, lo, hi, max(lo, min(0.0, hi))


def _contacto_arranque(c, t, D, u, alto_marco):
    # Alturas relativas a la cara superior del descanso.
    return min(c + u, -t) - max(c + u - D, -t - alto_marco)


def _apoyo_escuadra(h, t, tn, D, u, alto_escuadra):
    """Largo de la escuadra cuya altura completa coincide con la cara lateral del perfil."""
    inicio = t + HOLGURA_ESCUADRA
    desde = max(inicio, (-t - u) / tn)
    hasta = min(h - inicio, (D - t - alto_escuadra - u) / tn)
    return max(0.0, hasta - desde)


def generar(it, perfiles):
    """Vista lateral (Resultado de portones: formas, piezas, juntas, chapas, cotas) + planta (R.planta) + chapas a
    cortar (R.chapas_gen) + datos del cálculo (R.datos). Levanta ValueError si faltan datos o no se puede armar."""
    it = normalizar_item(it)
    k = calculo(it)
    c, h, tn, cs = k["c"], k["h"], k["tan"], k["cos"]
    H, W, t = it["altura"], it["ancho"], it["esp_peldano"]
    R = P.Resultado(vano=(k["x_total"], H))
    R.avisos = list(k["avisos"])
    R.planta = P.Resultado(vano=(k["largo_plan"][0], k["largo_plan"][1]))
    R.chapas_gen, R.losas, R.datos, R.planta_pas = [], [], k, []
    # 3D (29-nov): por cada forma de la vista lateral, su tramo y dónde va a lo ancho (y0, y1; y = 0 el lado derecho
    # subiendo, como la planta). piezas_3d() la lleva a su lugar con el giro del tramo.
    R.f3d = []

    def f3(n_tr, y0, y1, **x):
        R.f3d.append(dict(tr=n_tr, y=(float(y0), float(y1)), **x))
    pl = []                                             # formas de la planta (capa, pts, clave), en coordenadas «izq»
    R.u = max(60.0, min(150.0, k["x_total"] / 30))

    perfil_z = it["zanca"] == "perfil"
    if perfil_z:
        pz = _perfil(it, perfiles, "perfil_zanca", "los largueros")
        pe = _perfil(it, perfiles, "perfil_escuadra", "las escuadras")
        bz = pz.b or pz.a
    else:
        pz = pe = None
        bz = it["esp_zanca"]
        if not 2 <= bz <= 25:
            raise ValueError("el espesor de la chapa del larguero tiene que estar entre 2 y 25 mm")
        if not 60 <= it["banda"] <= 600:
            raise ValueError("el ancho de la banda del larguero tiene que estar entre 60 y 600 mm")
    lp = W - 2 * bz - 2 * it["holgura"]
    if lp < 200:
        raise ValueError("el ancho es muy chico para los largueros elegidos")
    baranda = it["baranda"] != "no"
    if baranda:
        pp = _perfil(it, perfiles, "perfil_pasamanos", "el pasamanos")
        ppar = _perfil(it, perfiles, "perfil_parante", "los parantes")
        A = it["alto_baranda"]
        if not 600 <= A <= 1500:
            raise ValueError("el alto de la baranda tiene que estar entre 600 y 1500 mm")
        if it["sep_parantes"] < 150:
            raise ValueError("la separación de los parantes tiene que ser de al menos 150 mm")
    tipo = it["tipo"]
    con_desc = k["descanso"] is not None
    pm = (_perfil(it, perfiles, "perfil_descanso") or pz) if con_desc else None
    if con_desc and pm is None:
        raise ValueError("elegí el perfil del marco del descanso")

    # --- ubicación de la zanca de perfil respecto de la línea de narices (u: corrimiento vertical de la cara de arriba)
    u = 0.0
    if perfil_z:
        D, lo, hi, u = _posicion_larguero(c, h, t, pz, pe)
        g = HOLGURA_ESCUADRA
        largo_e = h - 2 * t - 2 * g
        if hi < lo:
            dentro = _apoyo_escuadra(h, t, tn, D, u, pe.a)
            if dentro < 0.5 * largo_e:
                a_min = math.ceil(cs * (pe.a + (h - 2 * t - 2 * g) * tn) / 10) * 10
                R.avisos.append(f"el larguero de {_num(pz.a, 0)} mm es bajo para esta huella: la escuadra apoya "
                                f"{_num(dentro, 0)} de {_num(largo_e, 0)} mm; conviene un perfil de al menos "
                                f"{_num(a_min, 0)} mm de alto.")
        R.datos["u"] = u

    def nl(tr, x):                                       # línea de narices (cara de arriba de los peldaños)
        return tr["yb"] + c + (x - tr["xb"]) * tn

    # --- tramos
    bajar = it["bajar_arranque"] if perfil_z and con_desc else 0.0
    if bajar and (not math.isfinite(bajar) or bajar < 0
                  or _apoyo_escuadra(h, t, tn, D, u - bajar, pe.a) < 0.5 * largo_e):
        bajar = 0.0
        R.avisos.append(idioma.trad("El ajuste anterior del larguero ya no es compatible con las medidas actuales."))
    sold = 0.0
    zancas_pl = []
    for n_tr, tr in enumerate(k["tramos"]):
        xb, yb, m, xf = tr["xb"], tr["yb"], tr["m"], tr["x_fin"]
        u_tr = u - bajar if n_tr else u
        # zancas
        if perfil_z:
            s = -k["sin"] * xb + cs * (yb + c + u_tr - D / 2)
            pie = (-1, 0, -xb) if n_tr else (0, -1, -yb)
            planos = [pie, (1, 0, xf)]
            if n_tr:
                contacto = _contacto_arranque(c, t, D, u_tr, pm.a)
                k["falta_encastre"] = contacto <= TOL_ENCUENTRO
                k["bajar_arranque"] = bajar
                if contacto <= TOL_ENCUENTRO:
                    R.avisos.append(idioma.trad("El larguero del segundo tramo no toca el marco en el arranque. Revisá el perfil o la unión."))
            for lado_ in range(2):
                if P.pieza_inclinada(R, pz, s, k["theta"], planos, "larguero") is None:
                    raise ValueError("el larguero queda muy corto")
                kz = _capa(R, "MARCO")
                f3(n_tr, *((0.0, bz) if lado_ == 0 else (W - bz, W)), tipo="larguero")
            x_pie = xb if n_tr else xb - (c + u) / tn    # el segundo tramo parte del borde del descanso
            zancas_pl.append((n_tr, x_pie, xf, kz))
        else:
            B = it["banda"]
            pie = yb - t - pm.a if n_tr else yb
            pts = [(xb, pie)]
            for j in range(1, m):
                pts += [(xb + (j - 1) * h, yb + j * c), (xb + j * h, yb + j * c)]
            if con_desc and n_tr == 0:
                ultima = yb + (m - 1) * c
                marco_alto = yb + m * c - t
                if ultima <= marco_alto - pm.a + TOL_ENCUENTRO:
                    # El remate sube dentro de la última huella, por fuera del ancho del peldaño.
                    pts[-1:] = [(xf - (marco_alto - ultima) / tn, ultima), (xf, marco_alto)]
            # En el extremo se conserva la banda inferior. La losa se encuentra a la altura del último peldaño.
            y_b = yb + (m - 1) * c - B / cs
            if y_b > yb + 1e-6 and B / k["sin"] < tr["L"]:
                pts += [(xf, y_b), (xb + B / k["sin"], yb)]
            else:
                pts += [(xf, yb)]
            local = [(x - xb, y - yb) for x, y in pts]
            partes, cabe = partir_larguero(local, m, h, it)
            if len(partes) == 1:
                R.chapas.append((_area(pts), 2.0, bz))     # 2 zancas (area × 2 × espesor)
                pg = PiezaGen("Larguero dentado")
                y_min = min(y for _, y in local)
                pg.poly([(x, y - y_min) for x, y in local])
                cg = {"tipo": "zanca", "pieza": pg, "cant": 2, "esp": bz,
                      "medidas": (tr["L"], max(y for _, y in local) - y_min),
                      "desc": f"{m} contrahuellas, banda {_num(B, 0)} mm"}
                R.chapas_gen.append(cg)
                for lado_ in range(2):
                    R.formas.append(("MARCO", pts, None))
                    f3(n_tr, *((0.0, bz) if lado_ == 0 else (W - bz, W)), tipo="larguero", chapa=cg)
            else:                                        # no entra en la plancha: partes con empalme a tope
                for i, q in enumerate(partes, 1):
                    R.chapas.append((_area(q), 2.0, bz))
                    qx, qy = min(x for x, _ in q), min(y for _, y in q)
                    pg = PiezaGen("Larguero dentado")
                    pg.poly([(x - qx, y - qy) for x, y in q])
                    cg = {"tipo": "zanca", "pieza": pg, "cant": 2, "esp": bz,
                          "medidas": (max(x for x, _ in q) - qx, max(y for _, y in q) - qy),
                          "desc": f"parte {i} de {len(partes)} (empalme a tope) · {m} contrahuellas, "
                                  f"banda {_num(B, 0)} mm"}
                    R.chapas_gen.append(cg)
                    for lado_ in range(2):
                        R.formas.append(("MARCO", [(x + xb, y + yb) for x, y in q], None))
                        f3(n_tr, *((0.0, bz) if lado_ == 0 else (W - bz, W)), tipo="larguero", chapa=cg,
                           parte=i > 1)
                sold += 2 * 2 * (len(partes) - 1) * B / cs   # empalmes: 2 largueros, de los dos lados
            if len(partes) > 1 and cabe:
                R.avisos.append(f"el larguero dentado no entra en la plancha de {_num(it['plancha_l'], 0)} × "
                                f"{_num(it['plancha_a'], 0)} mm: sale en {len(partes)} partes con empalme a tope "
                                f"(cortadas a plomo en una contrahuella; soldar de los dos lados y reforzar).")
            if not cabe:
                R.avisos.append(f"el larguero dentado no entra en la plancha de {_num(it['plancha_l'], 0)} × "
                                f"{_num(it['plancha_a'], 0)} mm ni partido diente por diente: usá una plancha más "
                                f"grande o una banda más angosta.")
            zancas_pl.append((n_tr, xb, xf, None))
        # peldaños (y escuadras)
        dv, _ = desarrollo_peldano(it)
        for j in range(1, m):
            x0, top = xb + (j - 1) * h, yb + j * c
            R.formas.append(("CHAPA", seccion_peldano(x0, top, it), None))
            f3(n_tr, bz + it["holgura"], W - bz - it["holgura"], tipo="peldano", chapa="peldano")
            if perfil_z:
                g = HOLGURA_ESCUADRA
                le = h - 2 * t - 2 * g
                ke = P.clave(pe, le, P.RECTO)
                for lado_ in range(2):
                    R.formas.append(("BARRA", P.rect_pts(x0 + t + g, top - t - pe.a, le, pe.a), ke))
                    f3(n_tr, bz, W - bz, tipo="escuadra", lado=lado_, perfil=pe)
                R.piezas.append(P.Pieza(pe, round(le, 1), P.RECTO, 2, "escuadra"))
                R.juntas.append((pe, 2))
                # El descenso cambia solo el contacto de las escuadras con el larguero superior.
                apoyo = _apoyo_escuadra(h, t, tn, D, u_tr, pe.a) if n_tr and bajar else le
                sold += 2 * (le + apoyo)
            else:
                sold += 2 * (h + it["pest_del"] + it["pest_tras"])
        R.chapas.append((lp * dv, float(m - 1), t))
        # baranda
        if baranda:
            lados = 2 if it["baranda"] == "ambos" else 1
            bp = pp.b or pp.a
            wpar = ppar.b or ppar.a
            for lado in range(lados):
                exterior = lado == 0
                if tipo in RECTAS:                       # a lo ancho, como la planta
                    y0p = 0.0 if (it["lado"] == "der") == exterior else W - bp
                else:
                    y0p = 0.0 if exterior else W - bp
                # el 2.º tramo arranca una huella antes (sobre el descanso) para llegar a la altura de la baranda del
                # descanso: en la recta con descanso de los dos lados; en la L y la U, del lado de afuera
                atras = n_tr == 1 and (tipo == "recta_descanso" or (tipo in ("l", "u") and exterior))
                xs = xb - h if atras else xb
                s = -k["sin"] * xs + cs * (nl(tr, xs) + A - pp.a / (2 * cs))
                if P.pieza_inclinada(R, pp, s, k["theta"], [(-1, 0, -xs), (1, 0, xf)], "pasamanos") is None:
                    raise ValueError("el pasamanos queda muy corto")
                _capa(R, "TRAVESANO")
                f3(n_tr, y0p, y0p + bp, tipo="pasamanos", perfil=pp)
                e = max(50.0, ppar.a)
                if perfil_z:
                    n_par = max(2, math.ceil((tr["L"] - 2 * e) / it["sep_parantes"] - 1e-9) + 1)
                    xs_par = [xb + e + i * (tr["L"] - 2 * e) / (n_par - 1) for i in range(n_par)]
                    pisos = [(tn, -1, tn * xb - yb - c - u_tr)] * n_par
                else:
                    paso = max(1, int(it["sep_parantes"] // h))
                    js = list(range(1, m, paso))
                    if js[-1] != m - 1:
                        js.append(m - 1)
                    xs_par = [xb + (j - 0.5) * h for j in js]
                    pisos = [(0, -1, -(yb + j * c)) for j in js]
                techo = (-tn, 1, yb + c - xb * tn + A - pp.a / cs)
                for xp, piso in zip(xs_par, pisos):
                    if P.pieza_inclinada(R, ppar, -xp, 90.0, [piso, techo], "parante") is None:
                        raise ValueError("los parantes quedan muy cortos (subí el alto de la baranda)")
                    _capa(R, "BARRA")
                    f3(n_tr, y0p + bp / 2 - wpar / 2, y0p + bp / 2 + wpar / 2, tipo="parante", perfil=ppar)
                R.planta_pas.append((n_tr, "ext" if exterior else "int", xs, xf, xs_par))

    # --- descanso (recta con descanso, L y U): marco a inglete, travesaños, chapa, patas y baranda
    if con_desc:
        dx, wy = k["descanso"]                           # largo en el sentido de la marcha × ancho del descanso
        tr1 = k["tramos"][0]
        xd, yd = tr1["x_fin"], tr1["m"] * c
        am, bm = pm.a, pm.b or pm.a
        ym = yd - t - am
        kx, ky = P.clave(pm, dx, P.INGLETE), P.clave(pm, wy, P.INGLETE)
        for (x0, w, kk), yy in zip(((xd, dx, kx), (xd, dx, kx), (xd, bm, ky), (xd + dx - bm, bm, ky)),
                                   ((0.0, bm), (wy - bm, wy), (0.0, wy), (0.0, wy))):   # laterales + de canto
            R.formas.append(("MARCO", P.rect_pts(x0, ym, w, am), kk))
            f3(0, *yy, tipo="marco descanso", grupo="marco descanso")   # a inglete: las esquinas se pisan en la caja
        R.piezas.append(P.Pieza(pm, round(dx, 1), P.INGLETE, 2, "marco descanso"))
        R.piezas.append(P.Pieza(pm, round(wy, 1), P.INGLETE, 2, "marco descanso"))
        R.juntas.append((pm, 4))
        n_t = max(0, math.ceil(max(dx, wy) / LUZ_DESCANSO - 1e-9) - 1)    # cruzan el lado corto
        if n_t:
            lt = min(dx, wy) - 2 * bm
            kt = P.clave(pm, lt, P.RECTO)
            for i in range(n_t):
                if dx >= wy:                             # cruzan el sentido de la marcha: se ven de canto
                    R.formas.append(("TRAVESANO", P.rect_pts(xd + (i + 1) * dx / (n_t + 1) - bm / 2, ym, bm, am), kt))
                    f3(0, bm, wy - bm, tipo="travesaño descanso")
                else:                                    # van en el sentido de la marcha: se ven enteros
                    R.formas.append(("TRAVESANO", P.rect_pts(xd + bm, ym, lt, am), kt))
                    yt = (i + 1) * wy / (n_t + 1) - bm / 2
                    f3(0, yt, yt + bm, tipo="travesaño descanso")
            R.piezas.append(P.Pieza(pm, round(lt, 1), P.RECTO, n_t, "travesaño descanso"))
            R.juntas.append((pm, 2 * n_t))
        R.chapas.append((dx * wy, 1.0, t))
        pg = PiezaGen("Chapa del descanso")
        pg.poly(P.rect_pts(0, 0, dx, wy))
        cg = {"tipo": "descanso", "pieza": pg, "cant": 1, "esp": t, "medidas": (dx, wy), "desc": "plana, sobre el marco"}
        R.chapas_gen.append(cg)
        R.formas.append(("CHAPA", P.rect_pts(xd, yd - t, dx, t), None))
        f3(0, 0.0, wy, tipo="chapa descanso", chapa=cg)
        if not entra(P.rect_pts(0, 0, dx, wy), it):
            R.avisos.append(f"la chapa del descanso ({_num(dx, 0)} × {_num(wy, 0)} mm) no entra en la plancha de "
                            f"{_num(it['plancha_l'], 0)} × {_num(it['plancha_a'], 0)} mm: hay que partirla sobre un "
                            f"travesaño.")
        sold += dx + wy
        if it["patas"]:
            lpat = ym
            fondo_pata = bm if pm.forma == "tubo" else am
            kp = P.clave(pm, lpat, P.RECTO)
            for i in range(it["patas"]):                 # como en la planta: las 2 primeras al fondo, el resto adelante
                R.formas.append(("BARRA", P.rect_pts(xd + dx - pm.a if i < 2 else xd, 0, pm.a, lpat), kp))
                f3(0, *((0.0, fondo_pata) if i % 2 == 0 else (wy - fondo_pata, wy)), tipo="pata descanso")
            R.piezas.append(P.Pieza(pm, round(lpat, 1), P.RECTO, it["patas"], "pata descanso"))
            R.juntas.append((pm, 2 * it["patas"]))
        else:
            R.avisos.append("el descanso no tiene patas: tiene que ir empotrado o colgado de la estructura.")
        if baranda:
            bp = pp.b or pp.a
            ya = yd + A - pp.a
            e45 = ((0, 0), (45, 0), "")
            wpar = ppar.b or ppar.a
            # cada tramo de pasamanos: (largo, corte, (forma, a0, a1…), (y0, y1) a lo ancho, como la planta)
            if tipo == "l":                              # afuera: el lado que sigue al 1.er tramo y el del fondo
                segs = [(dx, e45, ("tira", xd, xd + dx), (0.0, bp)), (wy - h, e45, ("canto", xd + dx - bp), (0.0, wy - h))]
                esquinas = [(0.0, wpar)]
            elif tipo == "u":                            # afuera: costado del 1.er tramo, fondo y costado del 2.º
                segs = [(dx, e45, ("tira", xd, xd + dx), (0.0, bp)),
                        (wy, ((45, 0), (45, 0), "T"), ("canto", xd + dx - bp), (0.0, wy)),
                        (dx - h, e45, ("tira", xd + h, xd + dx), (wy - bp, wy))]
                esquinas = [(0.0, wpar), (wy - wpar, wy)]
            else:                                        # recta con descanso: sigue de largo por los costados
                ys_d = [0.0, W - bp] if it["baranda"] == "ambos" else [0.0 if it["lado"] == "der" else W - bp]
                segs = [(dx - h, P.RECTO, ("tira", xd, xd + dx - h), (y0, y0 + bp)) for y0 in ys_d]
                esquinas = []
            xq = []                                      # parantes: (x0, (y0, y1))
            for largo, corte, (forma, a0, *a1), yy in segs:
                if largo < 50:
                    continue
                if forma == "tira":
                    R.formas.append(("TRAVESANO", P.rect_pts(a0, ya, a1[0] - a0, pp.a), P.clave(pp, largo, corte)))
                else:
                    R.formas.append(("TRAVESANO", P.rect_pts(a0, ya, bp, pp.a), P.clave(pp, largo, corte)))
                f3(0, *yy, tipo="pasamanos descanso", perfil=pp, grupo="pasamanos")
                R.piezas.append(P.Pieza(pp, round(largo, 1), corte, 1, "pasamanos descanso"))
                R.juntas.append((pp, 2))
                n_i = max(0, math.ceil(largo / it["sep_parantes"] - 1e-9) - 1)
                yc = (yy[0] + yy[1]) / 2
                for i in range(n_i):
                    if forma == "tira":
                        xq.append((a0 + (i + 1) * (a1[0] - a0) / (n_i + 1) - ppar.a / 2, (yc - wpar / 2, yc + wpar / 2)))
                    else:
                        yi = yy[0] + (i + 1) * (yy[1] - yy[0]) / (n_i + 1)
                        xq.append((xd + dx - ppar.a, (yi - wpar / 2, yi + wpar / 2)))
            xq += [(xd + dx - ppar.a, yy) for yy in esquinas]
            if xq:
                lpar = A - pp.a
                kq = P.clave(ppar, lpar, P.RECTO)
                for x0, yy in xq:
                    R.formas.append(("BARRA", P.rect_pts(x0, yd, ppar.a, lpar), kq))
                    f3(0, *yy, tipo="parante descanso", perfil=ppar)
                R.piezas.append(P.Pieza(ppar, round(lpar, 1), P.RECTO, len(xq), "parante descanso"))
                R.juntas.append((ppar, 2 * len(xq)))

    # --- peldaño (chapa plegada)
    dv, pos = desarrollo_peldano(it)
    pg = PiezaGen("Peldaño plegado")
    pg.poly(P.rect_pts(0, 0, lp, dv))
    for y in pos:
        pg.line((0, y), (lp, y), "PLEGADO")
    if it["muesca"] > 0 and pos:
        pg = pg.con_muescas(it["muesca"], it["muesca"])
    R.chapas_gen.insert(0, {"tipo": "peldano", "pieza": pg, "cant": k["peldanos"], "esp": t, "medidas": (lp, dv),
                            "var": it["muesca"] if pos else 0.0,
                            "desc": f"{len(pos)} pliegue{'s' if len(pos) != 1 else ''}: pestañas "
                                    f"{_num(it['pest_del'], 0)} / {_num(it['pest_tras'], 0)} mm, huella "
                                    f"{_num(h, 0)} mm"})
    R.soldadura_extra_mm = sold
    if len(R.f3d) != len(R.formas):                      # cada forma lateral con su lugar en 3D
        raise AssertionError(f"3D: {len(R.f3d)} lugares para {len(R.formas)} formas")

    # --- losas, cotas y planta
    xt = k["x_total"]
    x0_piso = min([0.0] + [x for _, pts, _ in R.formas for x, y in pts if y < 1e-6]) - 300
    R.losas = [((x0_piso, 0.0), (xt + 600, 0.0)), ((xt, H), (xt + 600, H)), ((xt, H), (xt, H - 200))]
    puntos = [xt] if not con_desc else [k["tramos"][0]["x_fin"], k["tramos"][1]["xb"], xt]
    R.cotas = [P.Cota("H", 0.0, puntos, -1.2 * R.u - 60, base=0.0, tipo="ordenada" if con_desc else "lineal",
                      lado=-1, general=True),
               P.Cota("V", 0.0, [H], xt + 600 + R.u, base=xt + 600, tipo="lineal", lado=1, general=True)]
    _planta(R, it, k, bz, zancas_pl, pl, baranda)
    return R


def _planta(R, it, k, bz, zancas_pl, pl, baranda):
    """Planta: largueros, peldaños, descanso y baranda. Se arma con el giro a la izquierda y se espeja para «der».
    Recta con descanso: el 2.º tramo sigue en línea. L: gira 90°. U: vuelve en sentido contrario, del otro lado
    del ojo (separación entre tramos)."""
    W, h, hol = it["ancho"], k["h"], it["holgura"]
    tipo = it["tipo"]
    tr = k["tramos"]
    L1 = tr[0]["x_fin"]
    dx, wy = k["descanso"] or (0.0, W)

    def T(n_tr, x, y):
        """Punto de un tramo (x: recorrido de la vista lateral; y: a lo ancho, 0 = lado derecho subiendo) → planta."""
        if n_tr == 0 or tipo == "recta_descanso":
            return (x, y)
        xb2 = tr[1]["xb"]
        if tipo == "l":
            return (L1 + W - y, W + (x - xb2))
        return (L1 - (x - xb2), wy - y)                  # U

    def rect(n_tr, x0, x1, y0, y1):
        return [T(n_tr, x0, y0), T(n_tr, x1, y0), T(n_tr, x1, y1), T(n_tr, x0, y1)]

    for n_tr, x0, x1, key in zancas_pl:
        for y0 in (0.0, W - bz):
            pl.append(("MARCO", rect(n_tr, x0, x1, y0, y0 + bz), key))
    for n_tr, t_ in enumerate(tr):
        for j in range(1, t_["m"]):
            x0 = t_["xb"] + (j - 1) * h
            pl.append(("CHAPA", rect(n_tr, x0, x0 + h, bz + hol, W - bz - hol), None))
    if k["descanso"]:
        pl.append(("CHAPA", P.rect_pts(L1, 0, dx, wy), None))
        pm = next((p.perfil for p in R.piezas if p.uso == "marco descanso"), None)
        if pm is not None:
            bm, a = pm.b or pm.a, pm.a
            kx, ky = P.clave(pm, dx, P.INGLETE), P.clave(pm, wy, P.INGLETE)
            for r_, kk in (((L1, 0, dx, bm), kx), ((L1, wy - bm, dx, bm), kx), ((L1, 0, bm, wy), ky),
                           ((L1 + dx - bm, 0, bm, wy), ky)):
                pl.append(("MARCO", P.rect_pts(*r_), kk))
            fondo_pata = bm if pm.forma == "tubo" else a
            esquinas = [(L1 + dx - a, 0), (L1 + dx - a, wy - fondo_pata), (L1, 0),
                        (L1, wy - fondo_pata)][:it["patas"]]
            for x, y in esquinas:
                pl.append(("BARRA", P.rect_pts(x, y, a, fondo_pata), None))
    if baranda:
        pp = next(p.perfil for p in R.piezas if p.uso == "pasamanos")
        ppar = next(p.perfil for p in R.piezas if p.uso == "parante")
        bp = pp.b or pp.a
        a_par, b_par = (ppar.a, ppar.b) if ppar.forma == "tubo" and P.se_puede_girar(ppar) else (bp, bp)
        for n_tr, cual, xs, xf, xs_par in R.planta_pas:
            if tipo in RECTAS:
                lado_der = (it["lado"] == "der") == (cual == "ext")
                y0 = 0.0 if lado_der else W - bp
            else:
                y0 = 0.0 if cual == "ext" else W - bp
            pl.append(("TRAVESANO", rect(n_tr, xs, xf, y0, y0 + bp), None))
            for xp in xs_par:
                yc = y0 + bp / 2
                pl.append(("BARRA", rect(n_tr, xp - a_par / 2, xp + a_par / 2, yc - b_par / 2, yc + b_par / 2), None))
        if tipo == "l":
            pl += [("TRAVESANO", P.rect_pts(L1, 0, dx, bp), None), ("TRAVESANO", P.rect_pts(L1 + dx - bp, 0, bp, wy - h), None)]
        elif tipo == "u":
            pl += [("TRAVESANO", P.rect_pts(L1, 0, dx, bp), None), ("TRAVESANO", P.rect_pts(L1 + dx - bp, 0, bp, wy), None),
                   ("TRAVESANO", P.rect_pts(L1 + h, wy - bp, dx - h, bp), None)]
        elif tipo == "recta_descanso":
            ys = [0.0, W - bp] if it["baranda"] == "ambos" else [0.0 if it["lado"] == "der" else W - bp]
            pl += [("TRAVESANO", P.rect_pts(L1, y0, dx - h, bp), None) for y0 in ys]
    if tipo in ("l", "u") and it["giro"] == "der":       # espejo: el segundo tramo sale hacia el otro lado
        ancho = W if tipo == "l" else wy
        pl = [(capa, [(x, ancho - y) for x, y in pts], key) for capa, pts, key in pl]
    R.planta.formas = pl
    xs = [x for _, pts, _ in pl for x, _ in pts]
    ys = [y for _, pts, _ in pl for _, y in pts]
    R.planta.u = R.u
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    R.planta.vano = (x1, y1)
    k["planta_total"] = (x1 - x0, y1 - y0)
    R.planta.cotas = [P.Cota("H", x0, [x1], y0 - 1.2 * R.u, base=y0, tipo="lineal", lado=-1, general=True),
                      P.Cota("V", y0, [y1], x1 + 1.2 * R.u, base=x1, tipo="lineal", lado=1,
                             general=True)]


# ------------------------------------------------------------------ trabajo completo
def proponer_encastre(it, perfiles):
    """Busca un ajuste para el arranque del segundo tramo y devuelve un ítem para confirmar."""
    import escaleras3d as E3

    it = normalizar_item(it)
    if it["zanca"] != "perfil" or it["tipo"] not in CON_DESCANSO:
        return None
    original = generar(it, perfiles)
    k0 = original.datos
    if not k0["falta_encastre"]:
        return None

    pz = _perfil(it, perfiles, "perfil_zanca")
    pe = _perfil(it, perfiles, "perfil_escuadra")
    pm = _perfil(it, perfiles, "perfil_descanso") or pz
    W, t = it["ancho"], it["esp_peldano"]
    dx0 = k0["descanso"][0]
    c, n, h0 = k0["c"], k0["n"], k0["h"]
    planta0 = k0["largo_plan"]
    # En una unión nueva buscamos al menos un espesor de solape con el marco.
    solape = max(TOL_ENCUENTRO, pz.t, pm.t)
    candidatos = []
    # Se conserva la cantidad de escalones. Solo se explora la vecindad de la huella original.
    for i in range(-int(AJUSTE_FINO * 10), int(AJUSTE_FINO * 10) + 1):
        h = h0 + i / 10
        if not max(150.0, 2 * max(it["pest_del"], it["pest_tras"])) <= h <= 450.0:
            continue
        D, _, _, u = _posicion_larguero(c, h, t, pz, pe)
        bajar = max(0.0, math.ceil((c + u + t - D + solape + 0.001) * 100) / 100)
        if _contacto_arranque(c, t, D, u - bajar, pm.a) < solape:
            continue
        if bajar and _apoyo_escuadra(h, t, c / h, D, u - bajar, pe.a) < (h - 2 * (t + HOLGURA_ESCUADRA)) / 2:
            continue
        dx = dx0
        if it["tipo"] == "recta_descanso":
            tope = min(planta0[0], it["largo_max"]) if it["largo_max"] > 0 else planta0[0]
            dx = min(dx0, round(tope - (n - 2) * h, 4))
            if dx + 1e-6 < max(W, dx0 - AJUSTE_FINO):
                continue
        candidatos.append((abs(h - h0) + abs(dx - dx0), bajar, h, dx))

    for _, bajar, h, dx in sorted(candidatos):
        ajuste = dict(it, huella=h, bajar_arranque=bajar)
        if dx != dx0:
            ajuste["largo_desc"] = dx
        try:
            R = generar(ajuste, perfiles)
        except ValueError:
            continue
        if any(not -1e-6 <= medida0 - medida <= AJUSTE_FINO + 1e-6
               for medida0, medida in zip(planta0, R.datos["largo_plan"])):
            continue
        if R.avisos or R.datos["falta_encastre"] or any(p.largo > p.perfil.largo for p in R.piezas):
            continue
        piezas, losa = E3.piezas_3d(R, ajuste)
        if not E3.revisar(piezas, losa, ajuste, R.datos):
            return ajuste, original.datos, R.datos
    return None


def calcular(items, perfiles, corte=3.0, costos=None, margen=1.0):
    """portones.calcular con el generador de escaleras + chapas a cortar (juntadas entre ítems, × cantidad, con
    código P1 / Z1 / D1) y avisos de cada ítem. costos: {soldadura_m, pintura_m2, chapa_kg} (None = no se costea)."""
    c = P.calcular(items, perfiles, corte, None, margen, generador=generar, normalizar=normalizar_item)
    chapas = {}
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        c["avisos"] = [f"{it['nombre']}: {a[0].upper() + a[1:]}" for a in R.avisos] + c["avisos"]
        for ch in R.chapas_gen:
            w, hh = ch["medidas"]
            clave = (ch["tipo"], round(w, 1), round(hh, 1), round(ch["esp"], 2), ch["desc"], ch.get("var"))
            f = chapas.setdefault(clave, {"tipo": ch["tipo"], "pieza": ch["pieza"], "cant": 0, "esp": ch["esp"],
                                          "medidas": (w, hh), "desc": ch["desc"], "items": set()})
            f["cant"] += ch["cant"] * it["cantidad"]
            f["items"].add(it["nombre"])
            ch["_fila"] = f                              # la vista 3D muestra el código (P1, L1, D1) de cada chapa
    orden = {"peldano": 0, "zanca": 1, "descanso": 2}
    lista, cuenta = [], {}
    # los largueros dentados en el orden en que se generan (parte 1, 2… de abajo hacia arriba); el resto por tamaño
    for f in sorted(chapas.values(), key=lambda f: (orden[f["tipo"]], 0 if f["tipo"] == "zanca" else -f["medidas"][0])):
        cuenta[f["tipo"]] = cuenta.get(f["tipo"], 0) + 1
        f["codigo"] = f"{CODIGO_CHAPA[f['tipo']]}{cuenta[f['tipo']]}"
        f["pieza"].nombre = f"{f['codigo']} {f['pieza'].nombre}"
        lista.append(f)
    c["chapas"] = lista
    c["tipo_trabajo"] = "escaleras"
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
    """Controles de portones (piezas dibujadas = lista de corte, barras = pedido) + de la escalera: la suma de
    contrahuellas da la altura, las huellas dan el recorrido y la cantidad de peldaños cuadra con las chapas."""
    problemas = P.verificar(c)
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        k = R.datos
        if abs(k["n"] * k["c"] - it["altura"]) > 1e-6:
            problemas.append(f"{it['nombre']}: las contrahuellas no suman la altura.")
        rec = sum(tr["L"] for tr in k["tramos"]) + (k["descanso"][0] if k["descanso"] else 0)
        if abs(rec - k["x_total"]) > 1e-6:
            problemas.append(f"{it['nombre']}: las huellas no suman el recorrido.")
        pel = sum(1 for capa, _, key in R.formas if capa == "CHAPA" and key is None) - bool(k["descanso"])
        if pel != k["peldanos"] or next(ch["cant"] for ch in R.chapas_gen if ch["tipo"] == "peldano") != pel:
            problemas.append(f"{it['nombre']}: los peldaños dibujados no coinciden con las chapas.")
    return problemas


def lineas_resumen(c, proyecto=""):
    ln = [f"Proyecto: {proyecto}"] if proyecto else []
    for it, R in zip(c["items"], c["resultados"]):
        if R is None:
            continue
        k = R.datos
        ln.append(f"{it['nombre']} x{it['cantidad']}: {TEXTO[it['tipo']].lower()}, altura {_num(it['altura'], 0)} · "
                  f"ancho {_num(it['ancho'], 0)} mm · {k['n']} contrahuellas de {_num(k['c'], 1)} · huella "
                  f"{_num(k['h'], 0)} · 2c+h = {_num(k['blondel'], 0)} · {_num(k['theta'], 1)}° · "
                  f"{k['peldanos']} peldaños · larguero: {TEXTO[it['zanca']].lower()}")
    ln.append(f"Piezas de barra: {c['piezas']}   ·   Marcas: {len(c['filas'])}   ·   Barras: {c['n_barras']}   ·   "
              f"Chapas: {sum(f['cant'] for f in c['chapas'])}   ·   Peso: {_num(c['kg_neto'], 1)} kg   ·   "
              f"Soldadura: {_num(c['sold_m'], 1)} m   ·   Pintura: {_num(c['pint_m2'], 2)} m²")
    return ln


def texto_excel(c):
    """Lista de corte (barras y chapas) para pegar en Excel."""
    lin = [P.texto_excel(c), "", "Chapa\tPieza\tMedidas (mm)\tEspesor (mm)\tCantidad\tDetalle"]
    for f in c["chapas"]:
        w, hh = f["medidas"]
        lin.append(f"{f['codigo']}\t{f['pieza'].nombre[len(f['codigo']) + 1:]}\t{P._fmt(w)} x {P._fmt(hh)}\t"
                   f"{P._fmt(f['esp'])}\t{f['cant']}\t{f['desc']}")
    return "\n".join(lin)


def miniatura(tipo):
    """Escalera de muestra para las tarjetas de la ventana (perfiles de ejemplo)."""
    pz, pe = P.Perfil("z", "tubo", 160, 60, 3), P.Perfil("e", "angulo", 40, 40, 4)
    it = normalizar_item({"tipo": tipo, "altura": 2400 if tipo == "recta" else 2800, "ancho": 900, "n1": 7,
                          "perfil_zanca": "z", "perfil_escuadra": "e", "perfil_descanso": "z"})
    try:
        return generar(it, {"z": pz, "e": pe})
    except ValueError:
        return None


# ------------------------------------------------------------------ DXF
def exportar_dxf(c, ruta, separacion=800.0):
    """Vista lateral y planta de cada ítem en DXF R12 (dxf_salida): piezas de barra en la capa <CAPA>_<MARCA> con el
    color de la marca, chapas en CHAPA, piso y losa en PISO, cotas en COTAS (líneas y texto), letras en MARCAS."""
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
        for (x1, y1), (x2, y2) in R.losas:
            msp.add_line((x1 + dx, y1), (x2 + dx, y2), dxfattribs={"layer": capa("PISO", 8)})
        dyp = ymin - separacion - pymax
        vista(R.planta, x - pxmin, dyp, None)
        texto(f"{it['nombre']}  x{it['cantidad']}  - vista lateral (desarrollada)", (xmin + xmax) / 2 + dx,
              ymax + 120, 70, "TEXTOS")
        texto("Planta", (pxmin + pxmax) / 2 + x - pxmin, pymax + dyp + 120, 70, "TEXTOS")
        x += max(xmax - xmin, pxmax - pxmin) + separacion
    return dxf_salida.guardar(doc, ruta)


def exportar_chapas_dxf(c, ruta, separacion=20.0):
    """Las chapas a cortar en DXF R12 para «Desde DXF» (varias piezas): solo CORTE, cada pieza repetida según su
    cantidad (el programa junta las iguales y suma la cantidad). Sin textos ni pliegues (van al plano de plegado).
    Un archivo por espesor (cada espesor es otra plancha y otro trabajo de chapa): con un solo espesor va a `ruta`;
    con varios, «<ruta sin .dxf> - <espesor> mm.dxf». Devuelve [(espesor, ruta)] de menor a mayor espesor."""
    import os
    import ezdxf
    import dxf_salida
    espesores = sorted({round(f["esp"], 2) for f in c["chapas"]})
    base, ext = os.path.splitext(ruta)
    salidas = []
    for esp in espesores:
        doc = ezdxf.new("R2000")
        doc.header["$INSUNITS"] = 4
        doc.layers.add("CORTE", color=7)
        msp = doc.modelspace()
        y = 0.0
        for f in c["chapas"]:
            if round(f["esp"], 2) != esp:
                continue
            cont = [d for capa, tipo, d in f["pieza"].ents if capa == "CORTE" and tipo == "poly"]
            xs = [p[0] for d in cont for p in d[0]]
            ys = [p[1] for d in cont for p in d[0]]
            w, hh = max(xs) - min(xs), max(ys) - min(ys)
            por_fila = max(1, int(6000 // (w + separacion)))
            for i in range(f["cant"]):
                fila, col = divmod(i, por_fila)
                ox, oy = col * (w + separacion) - min(xs), y + fila * (hh + separacion) - min(ys)
                for d in cont:
                    msp.add_lwpolyline([(px + ox, py + oy) for px, py in d[0]], close=d[1],
                                       dxfattribs={"layer": "CORTE"})
            y += math.ceil(f["cant"] / por_fila) * (hh + separacion) + 4 * separacion
        destino = ruta if len(espesores) == 1 else f"{base} - {_num(esp)} mm{ext or '.dxf'}"
        salidas.append((esp, dxf_salida.guardar(doc, destino)))
    return salidas


def guardar_plano_chapas(c, ruta, pie=""):
    """Plano de plegado de las chapas (plano.py): una hoja por chapa con pliegues, medidas y datos."""
    import plano
    hojas = []
    for f in c["chapas"]:
        doc = f["pieza"].a_doc()
        w, hh = f["medidas"]
        extra = [("Espesor", f"{_num(f['esp'])} mm"), ("Detalle", f["desc"]), ("Escaleras", ", ".join(sorted(f["items"])))]
        if f["tipo"] == "peldano":
            extra.append(("Desarrollo", f"{_num(w, 1)} × {_num(hh, 1)} mm (espesor neutro, radio interior 0)"))
            ys = sorted({round(d[0][1], 1) for capa, tipo, d in f["pieza"].ents if capa == "PLEGADO"})
            if ys:
                extra.append(("Pliegues desde el canto delantero", " · ".join(_num(y, 1) for y in ys) + " mm"))
        hojas.append(plano.hoja(f["pieza"].nombre, f["cant"], list(doc.modelspace()), extra=extra))
    plano.guardar_plano(ruta, hojas, pie)


# ------------------------------------------------------------------ PDF
TITULO_PDF = "Escaleras - lista de corte"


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
        texto(HW - MG - 70, MG, 70, 7, empresa or "Lista de corte", 9, "", (110, 110, 110), "R")
        pdf.set_draw_color(150, 150, 150)
        pdf.set_line_width(0.3)
        pdf.line(MG, MG + 9, HW - MG, MG + 9)
        texto(MG, HH - 10, AN, 5, f"{pie}   ·   {datetime.date.today().strftime('%d/%m/%Y')}", 8, "", (25, 25, 25))
        texto(MG, HH - 10, AN, 5, f"Página {pag['n']}", 8, "", (25, 25, 25), "R")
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
        texto(MG, y, AN, 5, t, 8.5, "B" if t.startswith("Piezas") else "")
        y += 5
    texto(MG, y, AN, 4.5, "Largo punta a punta: cortar a escuadra a ese largo y después despuntar. Ángulos medidos desde "
                          "la escuadra (0° = recto). Trapecio: puntas largas del mismo lado; paralelos: en lados "
                          "opuestos (ver croquis).", 7.8, "I", (100, 100, 100))
    y += 7
    cols = [("Marca", 14, "C"), ("Perfil", 58, "L"), ("Largo (mm)", 24, "R"), ("Corte", 46, "L"),
            ("Croquis", 34, "C"), ("Cant.", 16, "R"), ("Uso", AN - 192, "L")]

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
            texto(x + 1, y + 1, w - 2, 5, v, 8.5, "B" if tt.startswith("Largo") else "", (25, 25, 25), al)
            x += w
        pdf.set_draw_color(40, 40, 40)
        pdf.set_line_width(0.25)
        poligono(P.croquis(f["corte"], cols[4][1] - 8, 3.6), lambda v, x0=x + 4: x0 + v, lambda v, y0=y + 1.7: y0 + 3.6 - v)
        x += cols[4][1]
        texto(x + 1, y + 1, cols[5][1] - 2, 5, str(f["cant"]), 8.5, "B", (25, 25, 25), "R")
        x += cols[5][1]
        texto(x + 2, y + 1, cols[6][1] - 3, 5, ", ".join(sorted(f["usos"])), 8, "", (70, 70, 70))
        y += 7
    # chapas
    cch = [("Chapa", 14, "C"), ("Pieza", 70, "L"), ("Medidas (mm)", 40, "R"), ("Espesor", 20, "R"),
           ("Cant.", 16, "R"), ("Detalle", AN - 160, "L")]
    if y + 20 > HH - 16:
        y = hoja()
    y += 4
    texto(MG, y, AN, 6, "Chapas (al nesting: «Exportar chapas» → DXF para «Desde DXF»; pliegues en el plano de plegado)",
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
            texto(x + 1, y + 1, cw - 2, 5, v, 8.5, "B" if tt in ("Chapa", "Cant.") else "", (25, 25, 25), al)
            x += cw
        y += 7
    for av in c["avisos"]:
        if y + 6 > HH - 16:
            y = hoja()
        texto(MG, y + 1, AN, 5, "! " + av, 8.5, "B", (180, 30, 30))
        y += 5.5
    # barras de cada perfil
    for g in c["grupos"]:
        if not g["patrones"]:
            continue
        p = g["perfil"]
        y = hoja() if y + 40 > HH - 16 else y + 6
        texto(MG, y, AN, 6, f"{p.nombre}:  {g['n_barras']} barra{'s' if g['n_barras'] != 1 else ''} de "
                            f"{_num(p.largo, 0)} mm   ·   aprovechamiento {_num(g['aprovechamiento'] * 100, 1)} %", 11, "B")
        y += 8
        esc = AN / p.largo
        for kk, pt in enumerate(g["patrones"], 1):
            if y + 22 > HH - 16:
                y = hoja()
            texto(MG, y, 100, 5, f"Patrón {kk}: {pt['n']} barra{'s' if pt['n'] != 1 else ''}"
                                 + (" iguales" if pt["n"] > 1 else ""), 9, "B")
            texto(MG + 100, y, AN - 100, 5, " + ".join(f"{m} {barras.med(v)}" for v, m in pt["piezas"])
                  + f"   (sobrante {barras.med(pt['sobrante'])})", 8.5, "", (90, 90, 90), "R")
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
        texto(MG, y, AN, 6, f"{it['nombre']}  x{it['cantidad']}   ·   {TEXTO[it['tipo']]}   ·   {k['n']} × "
                            f"{_num(k['c'], 1)} mm / huella {_num(k['h'], 0)} mm", 11, "B")
        zona_y0, zona_y1 = y + 9, HH - 18
        for Rv, x0, x1, titulo in ((R, MG, MG + AN * 0.6, "Vista lateral (desarrollada)"),
                                   (R.planta, MG + AN * 0.62, MG + AN, "Planta")):
            texto(x0, zona_y0, x1 - x0, 5, titulo, 9, "B", (80, 80, 80))
            xmin, ymin, xmax, ymax = P.limites(Rv, cotas=True)
            zw, zh = x1 - x0 - 4, zona_y1 - zona_y0 - 10
            s = min(zw / (xmax - xmin), zh / (ymax - ymin))
            ox = x0 + 2 + (zw - (xmax - xmin) * s) / 2
            oy = zona_y0 + 8 + zh - (zh - (ymax - ymin) * s) / 2
            X = lambda v, ox=ox, xmin=xmin, s=s: ox + (v - xmin) * s
            Y = lambda v, oy=oy, ymin=ymin, s=s: oy - (v - ymin) * s
            if Rv is R:
                pdf.set_draw_color(150, 150, 150)
                pdf.set_line_width(0.3)
                for (xa, ya), (xb, yb) in R.losas:
                    pdf.line(X(xa), Y(ya), X(xb), Y(yb))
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
        datos = f"Larguero: {TEXTO[it['zanca']].lower()}   ·   peldaño plegado de {_num(it['esp_peldano'])} mm"
        if it["baranda"] != "no":
            datos += f"   ·   baranda {TEXTO[it['baranda']].lower()}, {_num(it['alto_baranda'], 0)} mm sobre la nariz"
        texto(MG, HH - 19.5, AN, 4, datos, 7.5, "I", (100, 100, 100))
    pdf.output(ruta)
