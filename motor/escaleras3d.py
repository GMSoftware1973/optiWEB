"""Escalera en 3D (29-nov, pedido de Max: «usaría la vista en 3D para validar»), sin interfaz.

piezas_3d(R, it, c) arma, a partir de la vista lateral de escaleras.generar (R.formas + R.f3d), las piezas en el
espacio: x = planta x, y = planta y, z = altura (mm). Cada forma lateral es un prisma (su contorno extruido a lo
ancho, de y0 a y1) en el marco de su tramo, que la planta lleva a su lugar (escaleras._planta: T(tramo, x, y) y el
espejo del giro «der»). La escuadra de ángulo son dos prismas (las dos alas). Los perfiles redondos se dibujan como
cilindros (para revisar se usa su prisma).

revisar(piezas, losa, k) controla el encastre:
  - piezas que se pisan (volumen común, con 0,2 mm de tolerancia);
  - piezas sin apoyo (no tocan el piso, la losa ni otra pieza que llegue a ellos; toque = a menos de la holgura + 1);
  - piezas que atraviesan el piso;
  - alturas de pisada: piso, peldaños, descanso y losa tienen que subir de a una contrahuella.
Las piezas con problema quedan marcadas (error) y van en la lista de avisos.
"""
import math

import idioma
import portones as P
import tema as TEMA

COLOR = TEMA.ESCALERA_3D
REDONDOS = ("tubo_red", "macizo_red")
TOL_PISA = 0.2            # mm: menos que esto no cuenta como que se pisan
TOL_ALTURA = 0.5          # mm
LOSA_LARGO, LOSA_ALTO = 600.0, 200.0
NOMBRE = {"larguero": idioma.marca("Larguero"), "peldano": idioma.marca("Peldaño"), "escuadra": idioma.marca("Escuadra"), "pasamanos": idioma.marca("Pasamanos"),
          "parante": idioma.marca("Parante"), "marco descanso": idioma.marca("Marco del descanso"), "travesaño descanso": idioma.marca("Travesaño del descanso"),
          "chapa descanso": idioma.marca("Chapa del descanso"), "pata descanso": idioma.marca("Pata del descanso"),
          "pasamanos descanso": idioma.marca("Pasamanos del descanso"), "parante descanso": idioma.marca("Parante del descanso")}


from plano import _num  # noqa: E402  (número con el separador del idioma)


# ------------------------------------------------------------------ marcos de los tramos
def marcos(R, it):
    """Afín de cada tramo: (a11, a12, b1, a21, a22, b2) con X = a11·x + a12·y + b1, Y = a21·x + a22·y + b2 (x =
    recorrido de la vista lateral, y = a lo ancho). Igual que escaleras._planta (T + espejo)."""
    k = R.datos
    W, tipo, tr = it["ancho"], it["tipo"], k["tramos"]
    L1 = tr[0]["x_fin"]
    wy = k["descanso"][1] if k["descanso"] else W
    out = []
    for n_tr in range(len(tr)):
        if n_tr == 0 or tipo == "recta_descanso":
            a = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
        elif tipo == "l":
            a = [0.0, -1.0, L1 + W, 1.0, 0.0, W - tr[1]["xb"]]
        else:                                            # U
            a = [-1.0, 0.0, L1 + tr[1]["xb"], 0.0, -1.0, wy]
        if tipo in ("l", "u") and it["giro"] == "der":   # espejo: Y → ancho − Y
            ancho = W if tipo == "l" else wy
            a = a[:3] + [-a[3], -a[4], ancho - a[5]]
        out.append(a)
    return out


def _mapa(af, x, y):
    return (af[0] * x + af[1] * y + af[2], af[3] * x + af[4] * y + af[5])


# ------------------------------------------------------------------ sólidos (prisma: contorno (x, z) × [y0, y1])
class Solido:
    __slots__ = ("pts", "y0", "y1", "af", "zmin", "zmax", "caja", "zs")

    def __init__(self, pts, y0, y1, af):
        self.pts = [(float(x), float(z)) for x, z in pts]
        self.y0, self.y1, self.af = min(y0, y1), max(y0, y1), af
        zs = [z for _, z in self.pts]
        self.zmin, self.zmax = min(zs), max(zs)
        self.zs = sorted(set(round(z, 6) for z in zs))
        xs = [x for x, _ in self.pts]
        esq = [_mapa(af, x, y) for x in (min(xs), max(xs)) for y in (self.y0, self.y1)]
        self.caja = (min(p[0] for p in esq), max(p[0] for p in esq), min(p[1] for p in esq), max(p[1] for p in esq),
                     self.zmin, self.zmax)

    def corte(self, z):
        """Cajas (X0, X1, Y0, Y1) del corte horizontal a la altura z."""
        cruces = []
        p = self.pts
        for (xa, za), (xb, zb) in zip(p, p[1:] + p[:1]):
            if (za <= z < zb) or (zb <= z < za):
                cruces.append(xa + (z - za) * (xb - xa) / (zb - za))
        cruces.sort()
        out = []
        for s0, s1 in zip(cruces[0::2], cruces[1::2]):
            if s1 - s0 > 1e-9:
                (X0, Y0), (X1, Y1) = _mapa(self.af, s0, self.y0), _mapa(self.af, s1, self.y1)
                out.append((min(X0, X1), max(X0, X1), min(Y0, Y1), max(Y0, Y1)))
        return out


def _cajas_cerca(a, b, e):
    return all(a[2 * i] - e < b[2 * i + 1] and b[2 * i] - e < a[2 * i + 1] for i in range(3))


def _alturas(a, b, zlo, zhi):
    zs = sorted({zlo, zhi} | {z for z in a.zs + b.zs if zlo < z < zhi})
    out = []
    for z0, z1 in zip(zs, zs[1:]):
        for i in range(3):
            out.append((z0 + (i + 0.5) * (z1 - z0) / 3, (z1 - z0) / 3))
    return out


def volumen_comun(a, b, e=TOL_PISA):
    """Volumen común de dos sólidos achicados e (mm³; aproximado por cortes horizontales)."""
    if not _cajas_cerca(a.caja, b.caja, -e):
        return 0.0
    zlo, zhi = max(a.zmin, b.zmin) + e, min(a.zmax, b.zmax) - e
    if zhi <= zlo:
        return 0.0
    v = 0.0
    for z, dz in _alturas(a, b, zlo, zhi):
        for ca in a.corte(z):
            for cb in b.corte(z):
                w = min(ca[1], cb[1]) - max(ca[0], cb[0]) - 2 * e
                h = min(ca[3], cb[3]) - max(ca[2], cb[2]) - 2 * e
                if w > 0 and h > 0:
                    v += w * h * dz
    return v


def se_tocan(a, b, tol):
    """Los dos sólidos están a menos de tol (agrandados tol; arriba y abajo se estira la última sección)."""
    if not _cajas_cerca(a.caja, b.caja, tol):
        return False
    zlo, zhi = max(a.zmin, b.zmin) - tol, min(a.zmax, b.zmax) + tol
    if zhi < zlo:
        return False
    d = 1e-6
    for z, _ in _alturas(a, b, zlo, max(zhi, zlo + 1e-6)):
        za, zb = min(max(z, a.zmin + d), a.zmax - d), min(max(z, b.zmin + d), b.zmax - d)
        for ca in a.corte(za):
            for cb in b.corte(zb):
                if (min(ca[1], cb[1]) - max(ca[0], cb[0]) > -2 * tol and
                        min(ca[3], cb[3]) - max(ca[2], cb[2]) > -2 * tol):
                    return True
    return False


def _toca_extremo(solidos, x, apoyos, tol):
    """Contacto de una cara de corte a plomo con un apoyo, con solape en ancho y altura."""
    for s in solidos:
        for (xa, za), (xb, zb) in zip(s.pts, s.pts[1:] + s.pts[:1]):
            if max(abs(xa - x), abs(xb - x)) > TOL_PISA or abs(za - zb) <= TOL_PISA:
                continue
            p0, p1 = _mapa(s.af, x, s.y0), _mapa(s.af, x, s.y1)
            normal = 0 if abs(p0[0] - p1[0]) <= TOL_PISA else 1
            lateral = 1 - normal
            for apoyo in apoyos:
                a = apoyo.caja
                if not a[2 * normal] - tol <= p0[normal] <= a[2 * normal + 1] + tol:
                    continue
                ancho = min(max(p0[lateral], p1[lateral]), a[2 * lateral + 1]) - max(
                    min(p0[lateral], p1[lateral]), a[2 * lateral])
                alto = min(max(za, zb), a[5]) - max(min(za, zb), a[4])
                if ancho > TOL_PISA and alto > TOL_PISA:
                    return True
    return False


# ------------------------------------------------------------------ piezas
def _eje_redondo(pts, y0, y1):
    """Eje de un perfil redondo: (p0, p1) en (x, y, z) del tramo. A lo largo del contorno lateral (dirección principal)
    o a lo ancho si el contorno es corto (pasamanos de canto del descanso)."""
    n = len(pts)
    cx, cz = sum(x for x, _ in pts) / n, sum(z for _, z in pts) / n
    sxx = sum((x - cx) ** 2 for x, _ in pts)
    szz = sum((z - cz) ** 2 for _, z in pts)
    sxz = sum((x - cx) * (z - cz) for x, z in pts)
    ang = 0.5 * math.atan2(2 * sxz, sxx - szz)
    ux, uz = math.cos(ang), math.sin(ang)
    pr = [(x - cx) * ux + (z - cz) * uz for x, z in pts]
    largo = max(pr) - min(pr)
    yc = (y0 + y1) / 2
    if (y1 - y0) > largo:
        return (cx, y0, cz), (cx, y1, cz)
    return ((cx + min(pr) * ux, yc, cz + min(pr) * uz), (cx + max(pr) * ux, yc, cz + max(pr) * uz))


def _info_barra(fila, tipo, perfil):
    nombre = idioma.trad_var(NOMBRE.get(tipo, tipo))
    if fila is None:
        return {"marca": "", "titulo": nombre, "detalle": P.rotulo(perfil) if perfil else ""}
    return {"marca": fila["marca"], "titulo": nombre,
            "detalle": f"{P.rotulo(fila['perfil'])} · {_num(fila['largo'], 1)} mm · {P.texto_corte(fila['corte'])}",
            "color": fila.get("color", "")}


def _info_chapa(ch, tipo):
    nombre = idioma.trad_var(NOMBRE.get(tipo, tipo))
    if ch is None:
        return {"marca": "", "titulo": nombre, "detalle": ""}
    w, h = ch["medidas"]
    cod = (ch.get("_fila") or {}).get("codigo", "")
    return {"marca": cod, "titulo": nombre,
            "detalle": f"{_num(w, 0)} × {_num(h, 0)} mm · {idioma.trad('chapa')} {_num(ch['esp'], 2)} mm · {ch['desc']}"}


def piezas_3d(R, it, c=None):
    """(piezas, losa): piezas = [{id, capa, tipo, solidos: [Solido], cil: None | (p0, p1, d), info, grupo}], losa =
    Solido de la losa de arriba (para revisar y dibujar)."""
    import escaleras as E
    it = E.normalizar_item(it)
    k = R.datos
    W, t = it["ancho"], it["esp_peldano"]
    afs = marcos(R, it)
    marcas = (c or {}).get("marcas", {})
    peldano = next((ch for ch in R.chapas_gen if ch["tipo"] == "peldano"), None)
    piezas = []
    for i, ((capa, pts, key), f) in enumerate(zip(R.formas, R.f3d)):
        af = afs[f["tr"]]
        y0, y1 = f["y"]
        tipo = f["tipo"]
        perfil = f.get("perfil")
        if key is not None and perfil is None:
            fila = marcas.get(key)
            perfil = fila["perfil"] if fila else None
        sol = []
        if tipo == "escuadra" and perfil.forma == "tubo":
            ancho = perfil.b
            ya, yb = (y0, y0 + ancho) if f["lado"] == 0 else (y1 - ancho, y1)
            sol.append(Solido(pts, ya, yb, af))
        elif tipo == "escuadra":                         # ángulo: ala contra el larguero + ala bajo el peldaño
            pe = perfil
            e = pe.t or 3.0
            b = pe.b or pe.a
            xs, zs = [x for x, _ in pts], [z for _, z in pts]
            xa, xb, za, zb = min(xs), max(xs), min(zs), max(zs)
            if f["lado"] == 0:
                ya, yb, yh = y0, y0 + e, y0 + b
                sol.append(Solido(pts, ya, yb, af))
                sol.append(Solido(P.rect_pts(xa, zb - e, xb - xa, e), y0, yh, af))
            else:
                sol.append(Solido(pts, y1 - e, y1, af))
                sol.append(Solido(P.rect_pts(xa, zb - e, xb - xa, e), y1 - b, y1, af))
        else:
            sol.append(Solido(pts, y0, y1, af))
        cil = None
        if perfil is not None and perfil.forma in REDONDOS and tipo != "escuadra":
            p0, p1 = _eje_redondo(sol[0].pts, y0, y1)
            q0, q1 = _mapa(af, p0[0], p0[1]), _mapa(af, p1[0], p1[1])
            cil = ([q0[0], q0[1], p0[2]], [q1[0], q1[1], p1[2]], perfil.a)
        if key is not None:
            info = _info_barra(marcas.get(key), tipo, perfil)
        elif f.get("chapa") is not None:
            info = _info_chapa(peldano if f["chapa"] == "peldano" else f["chapa"], tipo)
        else:
            info = {"marca": "", "titulo": idioma.trad_var(NOMBRE.get(tipo, tipo)), "detalle": ""}
        grupo = f.get("grupo") or ("pasamanos" if tipo.startswith("pasamanos") else "")
        piezas.append({"id": i, "capa": capa, "tipo": tipo, "solidos": sol, "cil": cil, "info": info, "grupo": grupo,
                       "tramo": f["tr"]})
    # losa de arriba: en el marco del último tramo, del borde (x_total) hacia adelante
    xt, H = k["x_total"], it["altura"]
    losa = Solido(P.rect_pts(xt, H - LOSA_ALTO, LOSA_LARGO, LOSA_ALTO), 0.0, W, afs[-1])
    return piezas, losa


# ------------------------------------------------------------------ revisión del encastre
def _rotulo(p):
    m = p["info"].get("marca")
    return f"{p['info']['titulo']} {m}".strip()


def revisar(piezas, losa, it, k):
    """Marca p["error"] (texto) en las piezas con problema y devuelve la lista de avisos."""
    avisos = []
    tol_toque = it["holgura"] + 1.0

    def marcar(p, txt):
        p.setdefault("errores", []).append(txt)

    # se pisan
    pisan = []
    for i, a in enumerate(piezas):
        for b in piezas[i + 1:]:
            if a["grupo"] and a["grupo"] == b["grupo"]:   # a inglete / esquinas de la baranda: se pisan en la caja
                continue
            v = sum(volumen_comun(sa, sb) for sa in a["solidos"] for sb in b["solidos"])
            if v > 1.0:
                pisan.append((a, b, v))
                marcar(a, idioma.trad("se pisa con {otro}", otro=_rotulo(b)))
                marcar(b, idioma.trad("se pisa con {otro}", otro=_rotulo(a)))
    for a, b, v in pisan[:8]:
        avisos.append(idioma.trad("{a} y {b} se pisan ({v} cm³).", a=_rotulo(a), b=_rotulo(b), v=_num(v / 1000, 1)))
    if len(pisan) > 8:
        avisos.append(idioma.trad("… y {n} cruces más.", n=len(pisan) - 8))
    # piso y losa
    for p in piezas:
        zmin = min(s.zmin for s in p["solidos"])
        if zmin < -TOL_PISA:
            marcar(p, idioma.trad("atraviesa el piso"))
            avisos.append(idioma.trad("{a} atraviesa el piso ({d} mm).", a=_rotulo(p), d=_num(-zmin, 1)))
        v = sum(volumen_comun(s, losa) for s in p["solidos"])
        if v > 1.0:
            marcar(p, idioma.trad("se mete en la losa"))
            avisos.append(idioma.trad("{a} se mete en la losa ({v} cm³).", a=_rotulo(p), v=_num(v / 1000, 1)))
    # apoyo: desde el piso y la losa, por las piezas que se tocan
    n = len(piezas)
    apoya = [min(s.zmin for s in p["solidos"]) <= tol_toque or any(se_tocan(s, losa, tol_toque) for s in p["solidos"])
             for p in piezas]
    vecinos = [[] for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if any(se_tocan(sa, sb, tol_toque) for sa in piezas[i]["solidos"] for sb in piezas[j]["solidos"]):
                vecinos[i].append(j)
                vecinos[j].append(i)
    vistos = {i for i in range(n) if apoya[i]}
    pila = list(vistos)
    while pila:
        i = pila.pop()
        for j in vecinos[i]:
            if j not in vistos:
                vistos.add(j)
                pila.append(j)
    sueltas = [p for i, p in enumerate(piezas) if i not in vistos]
    for p in sueltas:
        marcar(p, idioma.trad("sin apoyo"))
    if sueltas:
        avisos.append(idioma.trad_n("{n} pieza sin apoyo: {lista}.", "{n} piezas sin apoyo: {lista}.", len(sueltas),
                                    lista=", ".join(_rotulo(p) for p in sueltas[:6]) + (" …" if len(sueltas) > 6 else "")))
    # cada pieza contra la que tiene que ir (que toque alguna, no importa que llegue al piso por otro lado)
    suelta = {id(p) for p in sueltas}

    def toca(i, tipos):
        return any(piezas[j]["tipo"] in tipos for j in vecinos[i])

    DESC = ("marco descanso", "travesaño descanso", "chapa descanso")
    reglas = {"escuadra": (("larguero",), idioma.marca("no toca el larguero")),
              "peldano": (("escuadra",) if it["zanca"] == "perfil" else ("larguero",),
                          idioma.marca("no apoya en las escuadras") if it["zanca"] == "perfil" else idioma.marca("no toca el larguero")),
              "parante": (("pasamanos",), idioma.marca("no llega al pasamanos")),
              "parante descanso": (("pasamanos descanso",), idioma.marca("no llega al pasamanos")),
              "pata descanso": (("marco descanso",), idioma.marca("no toca el marco del descanso"))}
    flojas = []
    for i, p in enumerate(piezas):
        if id(p) in suelta or p["tipo"] not in reglas:
            continue
        tipos, txt = reglas[p["tipo"]]
        if not toca(i, tipos):
            marcar(p, idioma.trad_var(txt))
            flojas.append((p, txt))
    # Cada larguero debe tocar el apoyo previsto en su extremo y dejar despejada la pisada.
    cadenas = {}
    for i, p in enumerate(piezas):
        if p["tipo"] == "larguero":
            cadenas.setdefault((p["tramo"], round(p["solidos"][0].y0, 1)), []).append(i)
    marcos_descanso = [s for p in piezas if p["tipo"] == "marco descanso" for s in p["solidos"]]
    for (tramo, _), idx in cadenas.items():
        tr = k["tramos"][tramo]
        solidos = [s for i in idx for s in piezas[i]["solidos"]]
        abajo = (_toca_extremo(solidos, tr["xb"], marcos_descanso, tol_toque) if tramo
                 else min(s.zmin for s in solidos) <= tol_toque)
        apoyo_superior = marcos_descanso if tramo + 1 < len(k["tramos"]) else [losa]
        arriba = _toca_extremo(solidos, tr["x_fin"], apoyo_superior, tol_toque)
        if not abajo or not arriba:
            if not abajo and tramo:
                txt = idioma.marca("no toca el marco del descanso en el arranque")
            else:
                txt = idioma.marca("no llega arriba") if abajo else idioma.marca("no apoya abajo")
            for i in idx:
                marcar(piezas[i], idioma.trad_var(txt))
                flojas.append((piezas[i], txt))
        if k["descanso"]:
            if tramo:
                planos = [(1, 0, tr["xb"] - TOL_PISA), (0, -1, -tr["yb"] - TOL_PISA)]
            else:
                altura_descanso = k["tramos"][1]["yb"]
                planos = [(-1, 0, -tr["x_fin"] - TOL_PISA), (0, -1, -altura_descanso - TOL_PISA)]
            for i in idx:
                if any(len(P.recortar_poligono(s.pts, planos)) >= 3 for s in piezas[i]["solidos"]):
                    txt = idioma.marca("invade la superficie del descanso")
                    marcar(piezas[i], idioma.trad_var(txt))
                    flojas.append((piezas[i], txt))
    for p, txt in flojas[:6]:
        avisos.append(f"{_rotulo(p)}: {idioma.trad_var(txt)}.")
    if len(flojas) > 6:
        avisos.append(idioma.trad("… y {n} más.", n=len(flojas) - 6))
    # alturas de pisada
    c = k["c"]
    pisadas = [(0.0, None)] + [(max(s.zmax for s in p["solidos"]), p) for p in piezas
                               if p["tipo"] in ("peldano", "chapa descanso")] + [(it["altura"], None)]
    pisadas.sort(key=lambda q: q[0])
    malas = 0
    for (z0, p0), (z1, p1) in zip(pisadas, pisadas[1:]):
        if abs((z1 - z0) - c) > TOL_ALTURA:
            malas += 1
            for p in (p0, p1):
                if p is not None:
                    marcar(p, idioma.trad("altura de pisada"))
            if malas <= 4:
                avisos.append(idioma.trad("Entre {z0} y {z1} mm de altura hay {d} mm (contrahuella {c} mm).", 
                    z0=_num(z0, 1), z1=_num(z1, 1), d=_num(z1 - z0, 1), c=_num(c, 1)))
    for p in piezas:
        if p.get("errores"):
            p["error"] = " · ".join(dict.fromkeys(p["errores"]))
    return avisos


# ------------------------------------------------------------------ datos para la página
def datos(R, it, c=None):
    """Lo que dibuja vista3d/modulos/escaleras3d.js: piezas (prismas o cilindros, color por capa, rojo si tienen
    problema, info para el clic), losa, avisos del encastre."""
    import escaleras as E
    it = E.normalizar_item(it)
    piezas, losa = piezas_3d(R, it, c)
    avisos = revisar(piezas, losa, it, R.datos)
    out = []
    for p in piezas:
        d = {"id": p["id"], "capa": p["capa"], "color": COLOR.get(p["capa"], TEMA.ESCALERA_3D_OTRA), "info": p["info"],
             "solidos": [{"pts": [[round(x, 2), round(z, 2)] for x, z in s.pts], "y": [round(s.y0, 2), round(s.y1, 2)],
                          "af": s.af} for s in p["solidos"]]}
        if p["cil"]:
            a, b, dd = p["cil"]
            d["cil"] = {"a": [round(v, 2) for v in a], "b": [round(v, 2) for v in b], "d": dd}
        if p.get("error"):
            d["error"] = p["error"]
        out.append(d)
    return {"piezas": out,
            "losa": {"pts": [[x, z] for x, z in losa.pts], "y": [losa.y0, losa.y1], "af": losa.af},
            "avisos": avisos,
            "resumen": {"piezas": len(out), "problemas": sum(1 for d in out if d.get("error"))}}
