"""Tolvas (tolvas.py + modelos_tolvas.py del escritorio): la ventana de ui_tolvas.py hecha datos."""
import idioma
import modelos_tolvas as M
import tolvas as T
import vista3d

import mod_comun as C
import mod_herreria as H

MOTOR = T
TIPO = "tolvas"
COSTOS = ("soldadura_m", "pintura_m2", "chapa_kg")
CLAVES_PERFIL = ("perfil_pata", "perfil_riostra")
SEG = {"unidad": [["l", "Litros"], ["kg", "Kilos"]],
       "modo": [["lado", "Lado / Ø fijo"], ["altura", "Altura fija"]],
       "riostra": [["no", "Sin"], ["anillo", "Anillo"], ["cruces", "Cruces"]],
       "placa_agujeros": [["0", "Sin"], ["2", "2"], ["4", "4"]]}


def para_archivo(it):
    return dict(it)


def de_archivo(it):
    return dict(it)


def item_nuevo(ps, base=None):
    """Como VentanaTolvas._item_nuevo: pata de unos 60 mm, riostra del ángulo más chico."""
    it = T.normalizar_item(base or {})
    lista = sorted(ps.values(), key=lambda p: (p.a, p.nombre))
    if not lista:
        return it
    tubos = [p for p in lista if p.forma == "tubo"] or lista
    angulos = [p for p in lista if p.forma == "angulo"] or tubos
    if it["perfil_pata"] not in ps:
        it["perfil_pata"] = min(tubos, key=lambda p: abs(p.a - 60)).nombre
    if it["perfil_riostra"] not in ps:
        it["perfil_riostra"] = angulos[0].nombre
    return it


def inicio():
    ps = H.perfiles()
    gal = {"tolva": [{"id": m["id"], "nombre": idioma.trad_var(m["nombre"]), "desc": idioma.trad_var(m["desc"]),
                      "imagen": f"modelos_tolva/{m['id']}.webp", "filas": []} for m in M.modelos_de("tolva")]}
    return C.js({"abierto": C.ABIERTO, "item": item_nuevo(ps), "galeria": gal,
                 "pestanas": [["tolva", idioma.trad("Tolvas")]]})


def aplicar_modelo(item_json, mid, para):
    import json
    it = json.loads(item_json)
    if mid in M.MODELOS:
        it["modelo"] = mid
    return C.js(T.normalizar_item(it))


def nota_item(it):
    return idioma.trad_var(T.TEXTO[it["modelo"]])


def _seg(k):
    return [[v, idioma.trad(t)] for v, t in SEG[k]]


def formulario(it, ps, filtro):
    """Grupos y campos con lo que se ve según el modelo (ui_tolvas._habilitar)."""
    Tr = idioma.trad
    rect, lado = it["modelo"] == "rect", it["modo"] == "lado"
    rio, placa = it["riostra"] != "no", it["placa_lado"] > 0
    grupos_ps = H.opciones_perfiles(ps, filtro)
    d = T.densidad(it)
    nota_dens = (Tr("Se usa {d} kg/m³ para los kilos y la carga.", d=H.num(d)) if d > 0
                 else Tr("Poné la densidad: sin ella no se pasan kilos a litros."))
    return [
        H.grupo(Tr("Pieza"), [H.campo("nombre", Tr("Nombre"), "texto"),
                              H.campo("cantidad", Tr("Cantidad"), "entero", minimo=1)]),
        H.grupo(Tr("Capacidad"), [
            H.campo("cap", Tr("Capacidad"), paso=100),
            H.campo("unidad", Tr("Unidad"), "opcion", opciones=_seg("unidad")),
            H.campo("material", Tr("Material"), "opcion",
                    opciones=[[n, idioma.trad_var(n)] for n, _ in T.DENSIDADES]),
            H.campo("dens", Tr("Densidad (kg/m³)"), visible=it["material"] == "Otro", paso=10)], nota=nota_dens),
        H.grupo(Tr("Medidas exteriores (mm)"), [
            H.campo("modo", Tr("Fijo"), "opcion", opciones=_seg("modo")),
            H.campo("lado_a", Tr("Lado A (ancho)") if lado else Tr("Lado A (proporción)"), visible=rect, paso=10),
            H.campo("lado_b", Tr("Lado B (fondo)") if lado else Tr("Lado B (proporción)"), visible=rect, paso=10),
            H.campo("diametro", Tr("Diámetro") if lado else Tr("Diámetro (se calcula)"), visible=not rect and lado,
                    paso=10),
            H.campo("altura_max", Tr("Altura máx. (0 = libre)"), paso=50),
            H.campo("ang_min", Tr("Ángulo mín. pared (°)"), paso=1),
            H.campo("ang_esquinas", Tr("Cumplir también en las esquinas"), "casilla", visible=rect)]),
        H.grupo(Tr("Boca de salida (mm)"), [
            H.campo("alt_boca", Tr("Altura boca al piso"), paso=10),
            H.campo("boca_a", Tr("Boca A"), visible=rect, paso=10),
            H.campo("boca_b", Tr("Boca B"), visible=rect, paso=10),
            H.campo("boca_d", Tr("Boca Ø (0 = cono)"), visible=not rect, paso=10),
            H.campo("corr_x", Tr("Corrimiento en A") if rect else Tr("Excentricidad boca"), paso=10),
            H.campo("corr_y", Tr("Corrimiento en B"), visible=rect, paso=10)], abierto=False),
        H.grupo(Tr("Chapa (mm)"), [
            H.campo("esp_cuerpo", Tr("Espesor del cuerpo"), paso=0.5),
            H.campo("esp_fondo", Tr("Espesor del fondo"), paso=0.5),
            H.campo("plancha_l", Tr("Plancha: largo"), paso=100),
            H.campo("plancha_a", Tr("Plancha: ancho"), paso=100),
            H.campo("margen", Tr("Margen de la plancha"), paso=5),
            H.campo("muesca", Tr("Muesca en V en pliegues"), paso=1)], abierto=False),
        H.grupo(Tr("Patas"), [
            H.campo("perfil_pata", Tr("Perfil"), "perfil", grupos=grupos_ps),
            H.campo("n_patas", Tr("Cantidad de patas"), "entero", visible=not rect, minimo=3, maximo=4),
            H.campo("solape", Tr("Solape con el cuerpo"), paso=10),
            H.campo("placa_lado", Tr("Placa: lado (0 = sin)"), paso=10),
            H.campo("placa_esp", Tr("Placa: espesor"), visible=placa, paso=1),
            H.campo("placa_agujeros", Tr("Placa: agujeros"), "opcion", visible=placa, opciones=_seg("placa_agujeros")),
            H.campo("placa_agujero_d", Tr("Agujeros: diámetro"), visible=placa and it["placa_agujeros"] > 0, paso=1)],
            abierto=False),
        H.grupo(Tr("Riostras"), [
            H.campo("riostra", Tr("Tipo"), "opcion", opciones=_seg("riostra")),
            H.campo("perfil_riostra", Tr("Perfil"), "perfil", visible=rio, grupos=grupos_ps),
            H.campo("alt_riostra", Tr("Altura de la riostra"), visible=rio, paso=10)], abierto=False),
        H.grupo(Tr("Perfiles"), [
            H.campo("_filtro", "", "opcion", valor=filtro,
                    opciones=[["Todos", Tr("Todos")], ["mm", "mm"], ["pulg", Tr("pulg")]])], abierto=False),
    ]


def vistas(R, it):
    return [(idioma.trad("Vista frontal"), R), (idioma.trad("Planta"), R.planta)]


def tarjetas(c):
    Tr = idioma.trad
    R = next((r for r in c["resultados"] if r is not None), None)
    out = []
    if R is not None:
        k = R.datos
        out += [[Tr("Capacidad"), f"{H.num(k['Vtot'] / 1e6)} l",
                 Tr("grano ≈ {kg} kg", kg=H.num(k["peso_grano"])) if k["peso_grano"] is not None else Tr("sin densidad")],
                [Tr("Alto total"), f"{H.num(k['alto_total'])} mm", f"{H.num(k['H0'])} + {H.num(k['hf'])} + {H.num(k['hc'])}"],
                [Tr("Peso vacío"), f"{H.num(k['peso_vacio'], 1)} kg",
                 Tr("lleno {kg} kg", kg=H.num(k["peso_lleno"])) if k["peso_lleno"] is not None else " "]]
    n_ch = sum(f["cant"] for f in c["chapas"])
    out.append([Tr("Chapa"), f"{H.num(c['kg_chapa'], 1)} kg",
                idioma.trad_n("{n} chapa · trabajo", "{n} chapas · trabajo", n_ch)])
    k = c["costos"]
    if k and k["sin_precio"] and not k["acero"]:
        out.append([Tr("Precio"), "—", Tr("cargá el precio de las barras")])
    elif k:
        out.append([Tr("Precio"), H.dinero(k["precio"]), Tr("costo {costo} · × {margen}", costo=H.dinero(k["costo"]),
                                                              margen=H.fl(k["margen"]))])
    return out


def resumen(c, problemas):
    """Renglones de la pestaña «Resumen» (ui_tolvas._resumen)."""
    Tr = idioma.trad
    num = H.num
    ln = []
    for it, R in zip(c["items"], c["resultados"]):
        rect = it["modelo"] == "rect"
        t = (f"• {it['nombre']}  ×{it['cantidad']}:  {idioma.trad_var(T.TEXTO[it['modelo']]).lower()}, {num(it['cap'])} "
             f"{'kg' if it['unidad'] == 'kg' else 'l'}"
             + (" " + Tr("de {material}", material=idioma.trad_var(it["material"]).lower()) if it["unidad"] == "kg" else ""))
        ln.append(t)
        if R is None:
            continue
        k = R.datos
        dim = f"{num(k['A'])} × {num(k['B'])} mm" if rect else f"Ø {num(k['A'])} mm"
        ln.append("   " + Tr("{dim} · alto total {alto} mm (boca {h0} + fondo {hf} + cuerpo {hc}) · {l} l", dim=dim,
                             alto=num(k["alto_total"]), h0=num(k["H0"]), hf=num(k["hf"]), hc=num(k["hc"]),
                             l=num(k["Vtot"] / 1e6, 1)))
        caras = " / ".join(H.fl(round(a, 1)) for a in k["ang_caras"])
        ln.append("   " + Tr("Paredes del fondo a {caras}°", caras=caras) + (
            " · " + Tr("aristas desde {a}°", a=H.fl(round(min(k["ang_aristas"]), 1))) if k["ang_aristas"] else "")
            + " " + Tr("(mínimo pedido {a}°)", a=H.fl(it["ang_min"])))
        if k.get("armado_cuerpo"):
            ln.append("   " + Tr("Cuerpo: {v}", v=k["armado_cuerpo"]))
        if k.get("armado_fondo"):
            ln.append("   " + Tr("Fondo: {v}", v=k["armado_fondo"]))
        ln.append("   " + Tr("Patas: {n} de {mm} mm", n=it["n_patas"], mm=num(k["largo_pata"]))
                  + (" · " + Tr("placa base {mm} mm", mm=num(it["placa_lado"])) if it["placa_lado"] > 0 else "")
                  + (" · " + Tr("riostras: {r}", r=idioma.trad_var(T.TEXTO[it["riostra"]]).lower())
                     if it["riostra"] != "no" else ""))
        if k["peso_lleno"] is not None:
            ln.append("   " + Tr("Peso: vacía {v} kg · llena {ll} kg · {p} kg por pata", v=num(k["peso_vacio"], 1),
                                 ll=num(k["peso_lleno"]), p=num(k["carga_pata"])))
        else:
            ln.append("   " + Tr("Peso vacía: {v} kg (sin densidad: no se calcula el grano)", v=num(k["peso_vacio"], 1)))
    n_ch = sum(f["cant"] for f in c["chapas"])
    ln += ["", Tr("Peso total: {kg} kg (chapa {ch} kg en {n} piezas)   ·   acero a comprar (barras enteras): {ac} kg",
                  kg=num(c["kg_neto"], 1), ch=num(c["kg_chapa"], 1), n=n_ch, ac=num(c["kg_compra"] - c["kg_chapa"], 1)),
           Tr("Soldadura estimada: {m} m   ·   superficie a pintar: {m2} m²", m=num(c["sold_m"], 1),
              m2=num(c["pint_m2"], 2))]
    k = c["costos"]
    if k is not None:
        d = H.dinero
        ln += ["", Tr("Acero: {acero}   ·   chapa: {chapa}   ·   soldadura: {sold}   ·   pintura: {pint}",
                      acero=d(k["acero"]), chapa=d(k["chapa"]), sold=d(k["soldadura"]), pint=d(k["pintura"])),
               Tr("Costo: {costo}   ·   margen × {margen}   ·   PRECIO: {precio}", costo=d(k["costo"]),
                  margen=H.fl(k["margen"]), precio=d(k["precio"]))]
        if k["sin_precio"]:
            ln.append(Tr("Sin precio de barra: {v1}.", v1=", ".join(k["sin_precio"])))
        if not k["chapa"] and c["kg_chapa"]:
            ln.append(Tr("Chapa sin precio: cargá el precio por kg en «Corte y costos del taller»."))
    ln += ["", "⚠ " + T.AVISO_ESTRUCTURA,
           Tr("✓ Control: piezas dibujadas = lista de corte, barras = piezas pedidas, volumen = capacidad.")
           if not problemas else Tr("⚠ Control: {v}", v="; ".join(problemas[:3]))]
    return ln


def svg_chapa(pg, w=150, h=60, m=3):
    """Miniatura de una chapa: contorno, agujeros y pliegues (ui_tolvas._dibujar_chapas)."""
    poli = T.poligono(pg)
    if poli is None:
        return ""
    x0, y0, x1, y1 = poli.bounds
    s = min((w - 2 * m) / max(x1 - x0, 1), (h - 2 * m) / max(y1 - y0, 1))
    X = lambda v: m + (v - x0) * s
    Y = lambda v: h - m - (v - y0) * s
    out = ['<polygon points="' + " ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in poli.exterior.coords)
           + '" fill="#dfe5ec" stroke="#3a4552" stroke-width=".8"/>']
    for capa, tipo, d in pg.ents:
        if capa == "PLEGADO" and tipo == "line":
            (a, b), (cc, dd) = d
            out.append(f'<line x1="{X(a):.1f}" y1="{Y(b):.1f}" x2="{X(cc):.1f}" y2="{Y(dd):.1f}" stroke="#2a72d6" '
                       'stroke-width=".8" stroke-dasharray="3 2"/>')
        elif capa == "CORTE" and tipo == "circle":
            ccx, ccy, r = d
            out.append(f'<circle cx="{X(ccx):.1f}" cy="{Y(ccy):.1f}" r="{max(r * s, .6):.1f}" fill="#fff" '
                       'stroke="#3a4552" stroke-width=".6"/>')
    return f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">{"".join(out)}</svg>'


def extra(c, idx):
    """Pestaña «Chapas»: las chapas a cortar del trabajo."""
    out = []
    for f in c["chapas"]:
        w, hh = f["medidas"]
        out.append({"codigo": f["codigo"], "pieza": f["pieza"].nombre[len(f["codigo"]) + 1:], "svg": svg_chapa(f["pieza"]),
                    "medidas": f"{H.fl(round(w, 1))} × {H.fl(round(hh, 1))}", "esp": H.fl(f["esp"]), "cant": f["cant"],
                    "desc": f["desc"]})
    return out


def datos_3d(R, it, ps, c):
    return vista3d.datos_tolva(R)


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
