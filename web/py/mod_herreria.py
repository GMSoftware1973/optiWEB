"""Lo común de los módulos de herrería (rejas y portones, escaleras, tolvas): la ventana del escritorio
(ui_portones.VentanaPortones, que escaleras y tolvas heredan) hecha datos para la página.

Cada módulo (mod_portones, mod_escaleras, mod_tolvas) da:
  MOTOR (portones / escaleras / tolvas), TIPO (clave del .nesting), formulario(it, perfiles) → grupos de campos,
  tarjetas(c) → recuadros de arriba, resumen(c) → renglones, vistas(R, it) → [(título, Resultado)], datos_3d(R, it, c).
El motor es el del escritorio, sin cambios.
"""
import json

import barras
import idioma
import portones as P
import tema as TEMA

import mod_comun as C

MONO = TEMA.MONO_PORTONES
ORDEN = {"CHAPA": 0, "BARRA": 1, "TRAVESANO": 2, "MARCO": 3}
GRUPOS_PERFIL = idioma.marcas(("Tubo cuadrado", "Tubo rectangular", "Tubo redondo", "Ángulo", "Planchuela",
                               "Macizo cuadrado", "Macizo redondo"))
_GRUPO_FORMA = {"tubo_red": 2, "angulo": 3, "planchuela": 4, "macizo_cuad": 5, "macizo_red": 6}


def num(v, dec=0):
    return idioma.miles(v, dec)


def fl(v):
    return idioma.corto(v, 4)


def dinero(v):
    return idioma.miles(v, 2)


# ------------------------------------------------------------------ perfiles
def grupo_perfil(p):
    if p.forma == "tubo":
        return 0 if abs(p.a - p.b) < 1e-9 else 1
    return _GRUPO_FORMA.get(p.forma, len(GRUPOS_PERFIL))


def perfiles(extra=None):
    """{nombre: Perfil}: el catálogo de ejemplo del escritorio + los que trae el proyecto (extra: lista de materiales)."""
    out = P.perfiles_de(C.materiales_barras())
    for m in extra or []:
        p = P.perfil_de(m)
        if p is not None and p.nombre not in out:
            out[p.nombre] = p
    return out


def opciones_perfiles(ps, filtro="Todos"):
    """[[grupo, [nombres]]] ordenados como en el escritorio (por tipo, de menor a mayor)."""
    lista = sorted(ps.values(), key=lambda p: (grupo_perfil(p), p.a, p.b, p.t, p.largo, p.nombre))
    if filtro == "mm":
        lista = [p for p in lista if not p.pulgadas]
    elif filtro == "pulg":
        lista = [p for p in lista if p.pulgadas]
    out = []
    for p in lista:
        g = grupo_perfil(p)
        tit = idioma.trad_var(GRUPOS_PERFIL[g]) if g < len(GRUPOS_PERFIL) else idioma.trad("Otros")
        if not out or out[-1][0] != tit:
            out.append([tit, []])
        out[-1][1].append(p.nombre)
    return out


def item_nuevo(ps, base=None, normalizar=P.normalizar_item, claves=("perfil_marco", "perfil_relleno")):
    """Como VentanaPortones._item_nuevo: el tubo más grande para el marco y el perfil más chico para el relleno."""
    it = normalizar(base or {})
    lista = sorted(ps.values(), key=lambda p: p.a)
    tubos = [p for p in lista if p.forma == "tubo"] or lista
    if lista and claves[0] in it and it[claves[0]] not in ps:
        it[claves[0]] = tubos[-1].nombre
    if lista and len(claves) > 1 and claves[1] in it and it[claves[1]] not in ps:
        otros = [p for p in lista if p.nombre != it[claves[0]]] or lista
        it[claves[1]] = otros[0].nombre
    return it


# ------------------------------------------------------------------ campos del formulario
def campo(k, rotulo, tipo="num", visible=True, **extra):
    """tipo: num / entero / texto / opcion (opciones [[valor, texto]]) / tarjetas (opciones [[valor, texto, svg]]) /
    perfil (grupos, vacio = texto del valor "") / frente ([[a, texto], [b, texto]])."""
    d = {"k": k, "rotulo": rotulo, "tipo": tipo, "visible": bool(visible)}
    d.update(extra)
    return d


def grupo(titulo, campos, visible=True, nota="", abierto=True):
    return {"titulo": titulo, "campos": campos, "visible": bool(visible), "nota": nota, "abierto": abierto}


def svg_formas(R, w=100, h=64, m=4):
    """Miniatura (tarjetas de tipo y relleno) como <svg>, con los colores monocromáticos del escritorio."""
    if R is None:
        return ""
    xmin, ymin, xmax, ymax = P.limites(R)
    s = min((w - 2 * m) / max(xmax - xmin, 1), (h - 2 * m) / max(ymax - ymin, 1))
    ox = m + ((w - 2 * m) - (xmax - xmin) * s) / 2 - xmin * s
    oy = h - m - ((h - 2 * m) - (ymax - ymin) * s) / 2 + ymin * s
    out = []
    for capa, pts, _ in sorted(R.formas, key=lambda f: ORDEN.get(f[0], 0)):
        fi, o = MONO.get(capa, ("#c8ced6", "#5a6573"))
        d = " ".join(f"{ox + x * s:.1f},{oy - y * s:.1f}" for x, y in pts)
        out.append(f'<polygon points="{d}" fill="{fi}" stroke="{o}" stroke-width=".6"/>')
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">{"".join(out)}</svg>'


def frente(ps, nombre, clave_frente):
    """Botón «Frente: 40 | 20» de un perfil con dos caras distintas (None si no se puede girar)."""
    p = ps.get(nombre) if nombre else None
    if not P.se_puede_girar(p):
        return None
    return {"k": clave_frente, "opciones": [["a", idioma.corto(p.a, 2)], ["b", idioma.corto(p.b, 2)]]}


# ------------------------------------------------------------------ dibujo
def _cotas(R, s):
    """Líneas y textos de las cotas (como ui_portones.dibujar_cotas: con muchos barrotes, solo el primero y el último
    con la cantidad y el paso). s = px por mm aproximado de la pantalla."""
    alto = 11.0
    lineas, textos = [], []
    for c in R.cotas:
        ls, ts = P.trazos_cota(c, alto / s, R.u, girado=True)
        lineas += ls
        if c.tipo == "ordenada" and len(c.puntos) > 2:
            dif = [b - a for a, b in zip(c.puntos, c.puntos[1:])]
            ancho = max(len(t[2]) for t in ts) * 6.5 + 4
            if min(dif) * s < ancho / 2:
                pasos = {round(d, 1) for d in dif}
                res = idioma.trad("{n} marcas", n=len(c.puntos)) + (
                    " · " + idioma.trad("paso {mm}", mm=barras.med(dif[0], 1)) if len(pasos) == 1 else "")
                ts = sorted(ts, key=lambda t: t[1] if c.eje == "V" else t[0])
                ts = [ts[0], ts[-1]]
                if c.base is not None and R.u * s >= 2.2 * alto:
                    mx, d = (c.puntos[0] + c.puntos[-1]) / 2, c.lado * 1.3 * alto / s
                    ts.append((mx, ts[0][1] + d, res, "C", 0) if c.eje == "H" else (ts[0][0] + d, mx, res, "C", 90))
        textos += [list(t) for t in ts]
    return {"lineas": [list(x) for x in lineas], "textos": textos, "alto": alto / s}


def vista(titulo, R, marcas, cotas=False, px=640):
    """Lo que dibuja la página: formas (capa, puntos, índice de la fila o None), vano, hojas y cotas."""
    xmin, ymin, xmax, ymax = P.limites(R, cotas=cotas)
    s = px / max(xmax - xmin, ymax - ymin, 1)
    formas = []
    for capa, pts, k in sorted(R.formas, key=lambda f: ORDEN.get(f[0], 0)):
        f = marcas.get(k) if k is not None else None
        formas.append([capa, [[round(x, 2), round(y, 2)] for x, y in pts], f["_i"] if f else None])
    return {"titulo": titulo, "vano": list(R.vano), "limites": [xmin, ymin, xmax, ymax],
            "formas": formas, "cotas": _cotas(R, s) if cotas and R.cotas else None,
            "mono": {k: list(v) for k, v in MONO.items()}}


# ------------------------------------------------------------------ lista, barras, resumen
def filas_lista(c):
    out = []
    for i, f in enumerate(c["filas"]):
        f["_i"] = i
        out.append({"marca": f["marca"], "color": f["color"], "perfil": P.rotulo(f["perfil"]), "largo": f["largo"],
                    "corte": P.texto_corte(f["corte"]), "croquis": P.croquis(f["corte"]), "cant": f["cant"],
                    "usos": ", ".join(sorted(idioma.trad_var(u) for u in f["usos"]))})
    return out


def grupos_barras(c):
    out = []
    for g in c["grupos"]:
        p = g["perfil"]
        out.append({"perfil": p.nombre, "largo": p.largo, "n_barras": g["n_barras"], "kg": g["kg_compra"],
                    "aprovechamiento": g["aprovechamiento"],
                    "patrones": [{"piezas": [[x, m] for x, m in pt["piezas"]], "n": pt["n"], "sobrante": pt["sobrante"]}
                                 for pt in g["patrones"]],
                    "largas": [[f["marca"], f["largo"], f["cant"]] for f in g["largas"]]})
    return out


def calcular(mod, pedido_json):
    """Cálculo del trabajo entero + lo que la página muestra del ítem elegido (pedido: items, idx, corte, costos,
    margen, cotas, filtro, perfiles)."""
    p = json.loads(pedido_json)
    ps = perfiles(p.get("perfiles"))
    norm = mod.MOTOR.normalizar_item
    items = [norm(x) for x in p.get("items") or []] or [mod.item_nuevo(ps)]
    if hasattr(mod, "preparar"):
        items = [mod.preparar(x, ps) for x in items]
    idx = max(0, min(int(p.get("idx") or 0), len(items) - 1))
    corte = C.leer(p.get("corte"), idioma.trad("Ancho del corte de sierra"), 0.0, estricto=False, defecto=3)
    costos = {k: C.leer(p.get(k), k, 0.0, estricto=False, defecto=0) for k in mod.COSTOS}
    margen = C.leer(p.get("margen"), idioma.trad("Margen"), 0, defecto=1)
    c = mod.MOTOR.calcular(items, ps, corte, costos, margen)
    filas = filas_lista(c)
    R = c["resultados"][idx]
    it = c["items"][idx]
    try:
        problemas = mod.MOTOR.verificar(c)
    except Exception as e:                              # el control nunca frena la vista
        problemas = [str(e)]
    out = {"items": c["items"], "idx": idx, "corte": c["corte"], "formulario": mod.formulario(it, ps, p.get("filtro") or "Todos"),
           "filas": filas, "barras": grupos_barras(c), "tarjetas": mod.tarjetas(c), "resumen": mod.resumen(c, problemas),
           "errores": c["errores"], "avisos": c["avisos"], "problemas": problemas,
           "vistas": [vista(t, r, c["marcas"], bool(p.get("cotas"))) for t, r in mod.vistas(R, it)] if R else [],
           "extra": mod.extra(c, idx) if hasattr(mod, "extra") else None}
    if hasattr(mod, "nota_item"):
        out["nota"] = mod.nota_item(it)
    return C.js(out)


def _calc(mod, p):
    ps = perfiles(p.get("perfiles"))
    items = [mod.MOTOR.normalizar_item(x) for x in p.get("items") or []]
    if hasattr(mod, "preparar"):
        items = [mod.preparar(x, ps) for x in items]
    corte = C.leer(p.get("corte"), "corte", 0.0, estricto=False, defecto=3)
    costos = {k: C.leer(p.get(k), k, 0.0, estricto=False, defecto=0) for k in mod.COSTOS}
    margen = C.leer(p.get("margen"), "margen", 0, defecto=1)
    return mod.MOTOR.calcular(items, ps, corte, costos, margen), ps


def pdf(mod, pedido_json):
    p = json.loads(pedido_json)
    c, _ = _calc(mod, p)
    if c["errores"] and not c["filas"]:
        raise ValueError(c["errores"][0])
    return C.pdf_en_memoria(mod.MOTOR.guardar_pdf, c, p.get("trabajo") or "", "", pie="optiWEB")


def dxf(mod, pedido_json):
    p = json.loads(pedido_json)
    c, _ = _calc(mod, p)
    if c["errores"] and not c["filas"]:
        raise ValueError(c["errores"][0])
    return C.archivo_en_memoria(lambda r: mod.MOTOR.exportar_dxf(c, r), ".dxf")[1]


def chapas_dxf(mod, pedido_json):
    """«Chapas al nesting…»: DXF de las chapas (un zip si hay varios espesores)."""
    c, _ = _calc(mod, json.loads(pedido_json))
    if not c.get("chapas_gen") and not c.get("chapas"):
        raise ValueError(idioma.trad("Este trabajo no tiene chapas."))
    return C.archivo_en_memoria(lambda r: mod.MOTOR.exportar_chapas_dxf(c, r), ".dxf")[1]


def excel(mod, pedido_json):
    c, _ = _calc(mod, json.loads(pedido_json))
    return mod.MOTOR.texto_excel(c)


def datos_3d(mod, pedido_json):
    p = json.loads(pedido_json)
    c, ps = _calc(mod, p)
    idx = max(0, min(int(p.get("idx") or 0), len(c["items"]) - 1))
    R = c["resultados"][idx]
    if R is None:
        raise ValueError(c["errores"][0] if c["errores"] else idioma.trad("Revisá los datos del ítem."))
    return C.js(mod.datos_3d(R, c["items"][idx], ps, c))


def guardar(mod, datos_json):
    """.nesting como App.guardar_<tipo> del escritorio (PORTONES_CLAVES; los perfiles usados van adentro)."""
    d = json.loads(datos_json)
    ps = perfiles(d.get("perfiles"))
    items = [mod.MOTOR.normalizar_item(x) for x in d.get("items") or []]
    usados = {it.get(k) for it in items for k in mod.CLAVES_PERFIL}
    datos = {"corte": d.get("corte", "3"), "colorear": True, "cotas": bool(d.get("cotas")),
             "filtro": d.get("filtro") or "Todos",
             "costos": {k: C.leer(d.get(k), k, 0.0, estricto=False, defecto=0) for k in mod.COSTOS},
             "items": [mod.para_archivo(x) for x in items],
             "perfiles": [P.material_de(p) for n, p in sorted(ps.items()) if n in usados],
             "version": getattr(mod.MOTOR, "VERSION", 1)}
    return C.guardar_proyecto(mod.TIPO, datos)


def abrir(mod, contenido):
    d = C.abrir_proyecto(contenido, mod.TIPO)
    d["items"] = [mod.MOTOR.normalizar_item(mod.de_archivo(x)) for x in d.get("items") or []]
    return C.js(d)
