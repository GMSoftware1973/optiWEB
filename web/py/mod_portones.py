"""Rejas y portones (portones.py + modelos_portones.py del escritorio): ventana de ui_portones.py hecha datos."""
import idioma
import modelos_portones as M
import portones as P
import vista3d

import mod_comun as C
import mod_herreria as H

MOTOR = P
TIPO = "portones"
COSTOS = ("soldadura_m", "pintura_m2")
CLAVES_PERFIL = ("perfil_marco", "perfil_relleno", "perfil_trav")
OPCIONES = {"trav_modo": [["repartidos", idioma.trad("Repartidos")], ["doble", idioma.trad("Doble al centro")]],
            "chapa_trav": [["atras", idioma.trad("Atrás de la chapa")], ["a_tope", idioma.trad("A tope")]],
            "cruce": [["cruzadas", idioma.trad("Cruzadas")], ["plano", idioma.trad("Mismo plano")]],
            "trav_lado": [["adelante", idioma.trad("Adelante")], ["atras", idioma.trad("Atrás")]],
            "armado": [["a_tope", idioma.trad("A tope")], ["pasantes", idioma.trad("Pasantes")]]}
CORTOS = {"reja_ventana": "Reja de ventana", "batiente_1": "Batiente 1 hoja", "batiente_2": "Batiente 2 hojas",
          "corredizo": "Corredizo", "verticales": "Verticales", "horizontales": "Horizontales"}
_MINIS = {}


def para_archivo(it):
    return P.item_para_archivo(it)


def de_archivo(it):
    return P.item_de_archivo(it)


def item_nuevo(ps, base=None):
    return H.item_nuevo(ps, base)


def _minis():
    if not _MINIS:
        for k, _ in P.TIPOS:
            _MINIS["tipo", k] = H.svg_formas(P.miniatura(k, "verticales"), 100, 62)
        for k, _ in P.RELLENOS:
            _MINIS["relleno", k] = H.svg_formas(P.miniatura("reja_ventana", k, n_trav=0), 74, 52)
    return _MINIS


def _corto(k, texto):
    return idioma.trad(CORTOS[k]) if k in CORTOS else idioma.trad_var(texto)


def inicio():
    """Galería de modelos, perfiles y lo que no cambia entre cálculos."""
    ps = H.perfiles()
    gal = {para: [{"id": m["id"], "nombre": idioma.trad_var(m["nombre"]), "desc": idioma.trad_var(m["desc"]),
                   "imagen": f"modelos_porton/{para}-{m['id']}.webp",
                   "filas": [list(f) for f in M.filas_modelo(m)]} for m in M.modelos_de(para)]
           for para in ("porton", "reja")}
    return C.js({"abierto": C.ABIERTO, "item": item_nuevo(ps), "galeria": gal,
                 "pestanas": [["porton", idioma.trad("Portones")], ["reja", idioma.trad("Rejas de ventana")]]})


def aplicar_modelo(item_json, mid, para):
    import json
    return C.js(M.aplicar_modelo(json.loads(item_json), mid, para))


def nombre_modelo(it):
    if not it.get("modelo"):
        return ""
    return M.nombre_modelo(it["modelo"]) + (" · " + idioma.trad("modificado") if M.modificado(it) else "")


def formulario(it, ps, filtro):
    """Grupos y campos con lo que se ve según el tipo y el relleno (ui_portones._habilitar, mismas reglas que la PWA)."""
    T = idioma.trad
    r, t = it["relleno"], it["tipo"]
    doble, np_ = P.es_doble(it), P.panos(it)
    reja = t == "reja_ventana"
    mont = r == "horizontales"
    minis = _minis()
    grupos_ps = H.opciones_perfiles(ps, filtro)
    rot_trav = (T("Montantes") if mont else (T("Travesaños y parantes") if np_ > 1 and it["n_trav"] > 0
                                             else T("Parantes") if np_ > 1 else T("Travesaños")))
    ver_trav = it["n_trav"] > 0 or np_ > 1
    ver_rell = r != "chapa" or (doble and it["n_franja"] > 0)

    def perfil(k, rotulo, visible, fr, vacio=None):
        f = H.frente(ps, it[k] or (it["perfil_marco"] if k == "perfil_trav" else ""), fr)
        if k == "perfil_trav" and not it[k]:
            f = None                                    # «Igual que el marco»: sigue al marco
        if k == "perfil_relleno" and not ver_rell:
            f = None
        return H.campo(k, rotulo, "perfil", visible, grupos=grupos_ps, vacio=vacio, frente=f)

    nota = ""
    if reja:
        w, h = P.medida_reja(it)
        nota = T("Reja de {w} × {h} mm, ", w=idioma.miles(w, 1, recortar=True), h=idioma.miles(h, 1, recortar=True)) + (
            T("sobrepuesta (por delante de la pared).") if P.reja_sobrepuesta(it) else T("adentro del hueco."))
    return [
        H.grupo(T("Pieza"), [H.campo("nombre", T("Nombre"), "texto"),
                             H.campo("cantidad", T("Cantidad"), "entero", minimo=1)]),
        H.grupo(T("Tipo"), [H.campo("tipo", "", "tarjetas", opciones=[[k, _corto(k, v), minis["tipo", k]]
                                                                      for k, v in P.TIPOS])]),
        H.grupo(T("Medidas del hueco (mm)") if reja else T("Medidas del vano (mm)"), [
            H.campo("ancho", T("Ancho"), paso=10), H.campo("alto", T("Alto"), paso=10),
            H.campo("sob_lat", T("Sobresale a cada costado"), visible=reja, paso=5),
            H.campo("sob_arr", T("Sobresale arriba"), visible=reja, paso=5),
            H.campo("sob_abj", T("Sobresale abajo"), visible=reja, paso=5),
            H.campo("holg_hueco", T("Holgura en el hueco (cada lado)"), visible=reja and not P.reja_sobrepuesta(it))],
            nota=nota),
        H.grupo(T("Perfiles"), [
            H.campo("_filtro", "", "opcion", valor=filtro,
                    opciones=[["Todos", T("Todos")], ["mm", "mm"], ["pulg", T("pulg")]]),
            perfil("perfil_marco", T("Marco"), True, "frente_marco"),
            perfil("perfil_trav", rot_trav, ver_trav, "frente_trav", vacio=T("Igual que el marco")),
            perfil("perfil_relleno", T("Relleno"), ver_rell, "frente_relleno")]),
        H.grupo(T("Relleno"), [
            H.campo("relleno", "", "tarjetas", opciones=[[k, _corto(k, v), minis["relleno", k]] for k, v in P.RELLENOS]),
            H.campo("luz_max", T("Luz máxima (mm)"), visible=P.usa_luz(r), paso=5),
            H.campo("angulo", T("Ángulo (°)"), visible=P.usa_angulo(r), paso=5),
            H.campo("trav_modo", T("Travesaños"), "opcion", visible=P.usa_doble(it), opciones=OPCIONES["trav_modo"]),
            H.campo("n_trav", T("Montantes") if mont else T("Travesaños"), "entero", visible=not doble, minimo=0,
                    maximo=P.MAX_TRAV),
            H.campo("franja", T("Franja libre entre los travesaños (mm)"), visible=doble, paso=10),
            H.campo("n_franja", T("Barrotes en la franja"), "entero", visible=doble, minimo=0, maximo=P.MAX_FRANJA),
            H.campo("n_panos", T("Paños a lo ancho"), "entero", visible=P.usa_panos(it), minimo=1, maximo=P.MAX_PANOS),
            H.campo("armado", T("Armado"), "opcion", visible=P.usa_armado(r) and it["n_trav"] > 0 and not doble,
                    opciones=OPCIONES["armado"]),
            H.campo("chapa_trav", T("Travesaños"), "opcion",
                    visible=r == "chapa" and it["n_trav"] > 0 and not doble and np_ == 1, opciones=OPCIONES["chapa_trav"]),
            H.campo("cruce", T("Cruce"), "opcion", visible=P.usa_cruce(r), opciones=OPCIONES["cruce"]),
            H.campo("trav_lado", T("Montantes") if mont else T("Travesaños"), "opcion", visible=P.son_pasantes(it),
                    opciones=OPCIONES["trav_lado"]),
            H.campo("esp_chapa", T("Espesor chapa (mm)"), visible=r == "chapa", paso=0.5)]),
        H.grupo(T("Holguras del portón"), [
            H.campo("holg_lat", T("Holgura lateral (mm)"), visible=t in ("batiente_1", "batiente_2"), paso=5),
            H.campo("holg_centro", T("Holgura entre hojas (mm)"), visible=t == "batiente_2", paso=5),
            H.campo("luz_piso", T("Luz al piso (mm)"), visible=t in P.PORTONES, paso=5),
            H.campo("solape", T("Solape del corredizo (mm)"), visible=t == "corredizo", paso=5)],
            visible=t in P.PORTONES, abierto=False),
    ]


def nota_item(it):
    return nombre_modelo(it)


def vistas(R, it):
    return [(idioma.trad("Elevación"), R)]


def tarjetas(c):
    T = idioma.trad
    k = c["costos"]
    precio = ([T("Precio"), H.dinero(k["precio"]), T("costo {costo} · × {margen}", costo=H.dinero(k["costo"]),
                                                       margen=H.fl(k["margen"]))]
              if k and (k["acero"] or not k["sin_precio"]) else [T("Precio"), "—", T("cargá el precio de las barras")])
    return [[T("Piezas"), str(c["piezas"]), idioma.trad_n("{n} marca distinta", "{n} marcas distintas", len(c["filas"]))],
            [T("Barras"), str(c["n_barras"]), idioma.trad_n("{n} perfil", "{n} perfiles", len(c["grupos"])) + " · "
             + T("{mm} mm de corte", mm=H.num(c["corte"], 1))],
            [T("Peso"), f"{H.num(c['kg_neto'], 1)} kg", T("compra {kg} kg", kg=H.num(c["kg_compra"], 1))],
            [T("Soldadura"), f"{H.num(c['sold_m'], 1)} m", T("pintura {m2} m²", m2=H.num(c["pint_m2"], 2))], precio]


def resumen(c, problemas):
    """Los renglones de la pestaña «Resumen» (ui_portones._resumen, versión PRO)."""
    T = idioma.trad
    ln = []
    for it, R in zip(c["items"], c["resultados"]):
        w, h = P.medida_reja(it)
        arm = P.texto_armado(it)
        t = (f"• {it['nombre']}  ×{it['cantidad']}:  {idioma.trad_var(P.TEXTO[it['tipo']])}, {H.num(w)} × {H.num(h)} mm, "
             f"{idioma.trad_var(P.TEXTO[it['relleno']]).lower()}" + (f" ({arm})" if arm else ""))
        if R is not None and R.luces:
            t += "  ·  " + T("luz real {v} mm", v=" / ".join(H.fl(x) for x in sorted(set(round(v, 1) for v in R.luces))))
        ln.append(t)
    ln += ["", T("Peso de las piezas: {kg} kg   ·   acero a comprar (barras enteras): {compra} kg",
                 kg=H.num(c["kg_neto"], 1), compra=H.num(c["kg_compra"], 1))
           + ("   ·   " + T("chapa {kg} kg", kg=H.num(c["kg_chapa"], 1)) if c["kg_chapa"] else ""),
           T("Soldadura estimada: {m} m   ·   superficie a pintar: {m2} m²", m=H.num(c["sold_m"], 1),
             m2=H.num(c["pint_m2"], 2))]
    if c["herrajes"]:
        ln.append(T("Herrajes (no incluidos en el precio): {v1}", v1=", ".join(f"{n}: {H.fl(v)}" for n, v in c["herrajes"])))
    if c.get("chapas"):
        ln.append(T("Chapas a cortar: {v1}", v1=P.texto_chapas(c)))
    k = c["costos"]
    if k is not None:
        d = H.dinero
        ln += ["", T("Acero: {acero}   ·   chapa: {chapa}   ·   soldadura: {sold}   ·   pintura: {pint}",
                     acero=d(k["acero"]), chapa=d(k["chapa"]), sold=d(k["soldadura"]), pint=d(k["pintura"])),
               T("Costo: {costo}   ·   margen × {margen}   ·   PRECIO: {precio}", costo=d(k["costo"]),
                 margen=H.fl(k["margen"]), precio=d(k["precio"]))]
        if k["sin_precio"]:
            ln.append(T("Sin precio de barra: {v1}.", v1=", ".join(k["sin_precio"])))
    ln += ["", T("✓ Control: piezas dibujadas = lista de corte y barras = piezas pedidas.") if not problemas
           else T("⚠ Control: {v}", v="; ".join(problemas[:3]))]
    return ln


def datos_3d(R, it, ps, c):
    return vista3d.datos_3d(R, ps, it, False)


# ------------------------------------------------------------------ operaciones de la página
def calcular(pedido_json):
    return H.calcular(__import__(__name__), pedido_json)


def pdf(pedido_json):
    return H.pdf(__import__(__name__), pedido_json)


def dxf(pedido_json):
    return H.dxf(__import__(__name__), pedido_json)


def excel(pedido_json):
    return H.excel(__import__(__name__), pedido_json)


def vista_3d(pedido_json):
    return H.datos_3d(__import__(__name__), pedido_json)


def guardar(datos_json):
    return H.guardar(__import__(__name__), datos_json)


def abrir(contenido):
    return H.abrir(__import__(__name__), contenido)
