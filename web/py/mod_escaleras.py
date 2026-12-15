"""Escaleras (escaleras.py + modelos_escaleras.py del escritorio): la ventana de ui_escaleras.py hecha datos.
El módulo del escritorio no está traducido (Escaleras quedó oculto): los textos van en español."""
import escaleras as E
import idioma
import modelos_escaleras as M
import portones as P
import vista3d

import mod_comun as C
import mod_herreria as H

MOTOR = E
TIPO = "escaleras"
COSTOS = ("soldadura_m", "pintura_m2", "chapa_kg")
PERFILES = (("Larguero", "perfil_zanca"), ("Escuadras", "perfil_escuadra"), ("Marco del descanso", "perfil_descanso"),
            ("Pasamanos", "perfil_pasamanos"), ("Parantes", "perfil_parante"))
CLAVES_PERFIL = tuple(k for _, k in PERFILES)
SEG = {"zanca": [["perfil", "Tubo / perfil"], ["chapa", "Chapa dentada"]],
       "baranda": [["no", "Sin"], ["un_lado", "Un lado"], ["ambos", "Ambos"]],
       "lado": [["der", "Derecha"], ["izq", "Izquierda"]],
       "giro": [["izq", "Izquierda"], ["der", "Derecha"]]}
CORTO = {"recta": "Recta", "recta_descanso": "Recta con descanso", "l": "En L", "u": "En U (media vuelta)"}
TITULO_LATERAL = {"recta": "Vista lateral", "recta_descanso": "Vista lateral",
                  "l": "Vista lateral (desarrollada: el 2.º tramo gira 90°)",
                  "u": "Vista lateral (desarrollada: el 2.º tramo vuelve en sentido contrario)"}
_MINIS = {}


def para_archivo(it):
    return dict(it)


def de_archivo(it):
    return dict(it)


def item_nuevo(ps, base=None):
    """Como VentanaEscaleras._item_nuevo."""
    it = E.normalizar_item(base or {})
    lista = sorted(ps.values(), key=lambda p: (p.a, p.nombre))
    if not lista:
        return it
    tubos = [p for p in lista if p.forma == "tubo"] or lista
    angulos = [p for p in lista if p.forma == "angulo"] or lista
    elegir = {"perfil_zanca": tubos[-1], "perfil_escuadra": angulos[0],
              "perfil_pasamanos": min(tubos, key=lambda p: abs(p.a - 40)), "perfil_parante": tubos[0]}
    for k, p in elegir.items():
        if it[k] not in ps:
            it[k] = p.nombre
    return it


def preparar(it, ps):
    """Larguero de chapa con descanso: el marco no puede ser «igual que el larguero»; se propone el tubo más grande
    (en el escritorio quedaba «—» y había que elegirlo)."""
    if it["zanca"] == "chapa" and it["tipo"] in E.CON_DESCANSO and it["perfil_descanso"] not in ps:
        tubos = sorted((p for p in ps.values() if p.forma == "tubo"), key=lambda p: (p.a, p.nombre))
        if tubos:
            it["perfil_descanso"] = tubos[-1].nombre
    return it


def _minis():
    if not _MINIS:
        for k, _ in E.TIPOS:
            R = E.miniatura(k)
            _MINIS[k] = H.svg_formas(R.planta, 100, 62) if R is not None else ""   # la planta: se ve el giro
    return _MINIS


def inicio():
    ps = H.perfiles()
    gal = {"escalera": [{"id": m["id"], "nombre": idioma.trad_var(m["nombre"]), "desc": idioma.trad_var(m["desc"]),
                         "imagen": f"modelos_escalera/{m['id']}.webp", "filas": [list(f) for f in M.filas_modelo(m)]}
                        for m in M.modelos_de("escalera")]}
    return C.js({"abierto": C.ABIERTO, "item": item_nuevo(ps), "galeria": gal,
                 "pestanas": [["escalera", "Escaleras"]], "campo_modelo": "tipo"})


def aplicar_modelo(item_json, mid, para):
    import json
    it = json.loads(item_json)
    if mid in M.MODELOS:
        it["tipo"] = mid
    return C.js(E.normalizar_item(it))


def nota_item(it):
    return idioma.trad_var(E.TEXTO[it["tipo"]])


def _frente(ps, k, it):
    p = ps.get(it[k])
    if p is None or p.forma != "tubo":
        return None
    return H.frente(ps, it[k], E.FRENTES[k])


def formulario(it, ps, filtro):
    """Grupos y campos con lo que se ve según el tipo, el larguero y la baranda (ui_escaleras._habilitar)."""
    tipo, perfil, bar = it["tipo"], it["zanca"] == "perfil", it["baranda"] != "no"
    desc, recta = tipo in E.CON_DESCANSO, tipo in E.RECTAS
    gps = H.opciones_perfiles(ps, filtro)
    minis = _minis()

    def pf(rot, k, visible=True, vacio=None):
        return H.campo(k, rot, "perfil", visible, grupos=gps, vacio=vacio, frente=_frente(ps, k, it) if visible else None)

    return [
        H.grupo("Pieza", [H.campo("nombre", "Nombre", "texto"), H.campo("cantidad", "Cantidad", "entero", minimo=1)]),
        H.grupo("Tipo", [H.campo("tipo", "", "tarjetas", opciones=[[k, CORTO[k], minis[k]] for k, _ in E.TIPOS])]),
        H.grupo("Medidas (mm)", [
            H.campo("altura", "Altura de piso a piso", paso=10),
            H.campo("ancho", "Ancho", paso=10),
            H.campo("ch_max", "Contrahuella máxima", paso=5),
            H.campo("huella", "Huella", paso=5),
            H.campo("largo_max", "Largo disponible (0 = libre)", visible=recta, paso=50),
            H.campo("n1", "Escalones tramo 1 (0 = mitad)", "entero", visible=desc, minimo=0),
            H.campo("largo_desc", "Largo descanso (0 = ancho)", visible=tipo == "recta_descanso", paso=50),
            H.campo("ojo", "Separación entre tramos (U)", visible=tipo == "u", paso=10),
            H.campo("giro", "Gira hacia", "opcion", visible=tipo in ("l", "u"), opciones=SEG["giro"])]),
        H.grupo("Larguero", [
            H.campo("zanca", "Tipo", "opcion", opciones=SEG["zanca"]),
            pf("Larguero", "perfil_zanca", perfil),
            pf("Escuadras", "perfil_escuadra", perfil),
            H.campo("esp_zanca", "Espesor de la chapa", visible=not perfil, paso=0.5),
            H.campo("banda", "Banda bajo los dientes", visible=not perfil, paso=10)]),
        H.grupo("Peldaño (chapa plegada)", [
            H.campo("esp_peldano", "Espesor", paso=0.5),
            H.campo("pest_del", "Pestaña delantera (0 = sin)", paso=5),
            H.campo("pest_tras", "Pestaña trasera (0 = sin)", paso=5),
            H.campo("muesca", "Muesca en V en pliegues", paso=1),
            H.campo("holgura", "Holgura a cada larguero", paso=1)], abierto=False),
        H.grupo("Plancha (para las chapas)", [
            H.campo("plancha_l", "Plancha: largo", paso=100),
            H.campo("plancha_a", "Plancha: ancho", paso=100),
            H.campo("margen", "Margen de la plancha", paso=5)], abierto=False),
        H.grupo("Descanso", [
            pf("Marco del descanso", "perfil_descanso", desc, vacio="Igual que el larguero" if perfil else None),
            H.campo("patas", "Patas", "entero", minimo=0)], visible=desc, abierto=False),
        H.grupo("Baranda", [
            H.campo("baranda", "Baranda", "opcion", opciones=SEG["baranda"]),
            H.campo("lado", "Lado (subiendo)", "opcion", visible=bar and recta, opciones=SEG["lado"]),
            pf("Pasamanos", "perfil_pasamanos", bar),
            pf("Parantes", "perfil_parante", bar),
            H.campo("alto_baranda", "Alto sobre la nariz", visible=bar, paso=10),
            H.campo("sep_parantes", "Separación máx. de parantes", visible=bar, paso=50)], abierto=False),
        H.grupo("Perfiles", [
            H.campo("_filtro", "", "opcion", valor=filtro,
                    opciones=[["Todos", "Todos"], ["mm", "mm"], ["pulg", "pulg"]])], abierto=False),
    ]


def vistas(R, it):
    return [(TITULO_LATERAL[it["tipo"]], R), ("Planta", R.planta)]


def tarjetas(c):
    k = c["costos"]
    n_ch = sum(f["cant"] for f in c["chapas"])
    precio = (["Precio", H.dinero(k["precio"]), f"costo {H.dinero(k['costo'])} · × {H.fl(k['margen'])}"]
              if k and (k["acero"] or not k["sin_precio"]) else ["Precio", "—", "cargá el precio de las barras"])
    return [["Piezas", str(c["piezas"]), f"{len(c['filas'])} marcas · {n_ch} chapa{'s' if n_ch != 1 else ''}"],
            ["Barras", str(c["n_barras"]), idioma.trad_n("{n} perfil", "{n} perfiles", len(c["grupos"])) + " · "
             + f"{H.num(c['corte'], 1)} mm de corte"],
            ["Peso", f"{H.num(c['kg_neto'], 1)} kg", f"chapa {H.num(c['kg_chapa'], 1)} kg"],
            ["Soldadura", f"{H.num(c['sold_m'], 1)} m", f"pintura {H.num(c['pint_m2'], 2)} m²"], precio]


def resumen(c, problemas):
    """Renglones de la pestaña «Resumen» (ui_escaleras._resumen)."""
    num, fl, d = H.num, H.fl, H.dinero
    ln = []
    for it, R in zip(c["items"], c["resultados"]):
        ln.append(f"• {it['nombre']}  ×{it['cantidad']}:  {E.TEXTO[it['tipo']]}, altura {num(it['altura'])} × ancho "
                  f"{num(it['ancho'])} mm, larguero {E.TEXTO[it['zanca']].lower()}")
        if R is not None:
            k = R.datos
            lp = k["largo_plan"]
            ln.append(f"   {k['n']} contrahuellas de {fl(round(k['c'], 1))} mm · {k['peldanos']} peldaños de huella "
                      f"{fl(k['h'])} · 2c + h = {num(k['blondel'])} mm · {fl(round(k['theta'], 1))}° · ocupa "
                      f"{num(lp[0])} × {num(lp[1])} mm en planta")
    ln += ["", f"Peso: {num(c['kg_neto'], 1)} kg (chapa {num(c['kg_chapa'], 1)} kg)   ·   acero a comprar "
               f"(barras enteras): {num(c['kg_compra'] - c['kg_chapa'], 1)} kg",
           f"Soldadura estimada: {num(c['sold_m'], 1)} m   ·   superficie a pintar: {num(c['pint_m2'], 2)} m²"]
    k = c["costos"]
    if k is not None:
        ln += ["", f"Acero: {d(k['acero'])}   ·   chapa: {d(k['chapa'])}   ·   soldadura: {d(k['soldadura'])}   ·   "
                   f"pintura: {d(k['pintura'])}",
               f"Costo: {d(k['costo'])}   ·   margen × {fl(k['margen'])}   ·   PRECIO: {d(k['precio'])}"]
        if k["sin_precio"]:
            ln.append("Sin precio de barra: " + ", ".join(k["sin_precio"]) + ".")
        if not k["chapa"] and c["kg_chapa"]:
            ln.append("Chapa sin precio: cargá el precio por kg en «Corte y costos del taller».")
    ln += ["", "Las chapas (peldaños, largueros dentados, descanso) van al nesting con «Chapas al nesting…».",
           "✓ Control: piezas dibujadas = lista de corte, barras = piezas pedidas, contrahuellas = altura."
           if not problemas else "⚠ Control: " + "; ".join(problemas[:3])]
    return ln


def svg_chapa(pg, w=150, h=60, m=3):
    """Miniatura de una chapa: contornos de corte y pliegues punteados (ui_escaleras._dibujar_chapas)."""
    cont = [d[0] for capa, tipo, d in pg.ents if capa == "CORTE" and tipo == "poly"]
    if not cont:
        return ""
    xs = [p[0] for c in cont for p in c]
    ys = [p[1] for c in cont for p in c]
    x0, y0 = min(xs), min(ys)
    s = min((w - 2 * m) / max(max(xs) - x0, 1), (h - 2 * m) / max(max(ys) - y0, 1))
    X = lambda v: m + (v - x0) * s
    Y = lambda v: h - m - (v - y0) * s
    out = ['<polygon points="' + " ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in c)
           + '" fill="#dfe5ec" stroke="#3a4552" stroke-width=".8"/>' for c in cont]
    for capa, tipo, d in pg.ents:
        if capa == "PLEGADO":
            (a, b), (cc, dd) = d
            out.append(f'<line x1="{X(a):.1f}" y1="{Y(b):.1f}" x2="{X(cc):.1f}" y2="{Y(dd):.1f}" stroke="#2a72d6" '
                       'stroke-width=".8" stroke-dasharray="3 2"/>')
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">{"".join(out)}</svg>'


def extra(c, idx):
    """Pestaña «Chapas»: peldaños, largueros dentados y descanso del trabajo."""
    out = []
    for f in c["chapas"]:
        w, hh = f["medidas"]
        out.append({"codigo": f["codigo"], "pieza": f["pieza"].nombre[len(f["codigo"]) + 1:], "svg": svg_chapa(f["pieza"]),
                    "medidas": f"{H.fl(round(w, 1))} × {H.fl(round(hh, 1))}", "esp": H.fl(f["esp"]), "cant": f["cant"],
                    "desc": f["desc"]})
    return out


def datos_3d(R, it, ps, c):
    return vista3d.datos_escalera(R, it, c)


# ------------------------------------------------------------------ operaciones de la página
def calcular(pedido_json):
    return H.calcular(__import__(__name__), pedido_json)


def pdf(pedido_json):
    return H.pdf(__import__(__name__), pedido_json)


def dxf(pedido_json):
    return H.dxf(__import__(__name__), pedido_json)


def chapas_dxf(pedido_json):
    return H.chapas_dxf(__import__(__name__), pedido_json)


def excel(pedido_json):
    return H.excel(__import__(__name__), pedido_json)


def vista_3d(pedido_json):
    return H.datos_3d(__import__(__name__), pedido_json)


def guardar(datos_json):
    return H.guardar(__import__(__name__), datos_json)


def abrir(contenido):
    return H.abrir(__import__(__name__), contenido)
