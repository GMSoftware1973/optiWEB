"""Guillotina (cizalla): rectángulos con cortes de lado a lado (guillotina.py del escritorio)."""
import json

import guillotina as G
import idioma
import mod_comun as C


def inicio():
    return C.js({"abierto": C.ABIERTO})


def leer_lista(texto):
    """Texto pegado («alto largo cantidad» por renglón) → filas [[alto, largo, cantidad]] y avisos."""
    piezas, avisos = G.leer_texto(texto or "")
    return C.js({"filas": [list(p) for p in piezas], "avisos": list(avisos)})


def _pedido(p):
    W = C.leer(p.get("largo"), idioma.trad("Largo de la plancha"), 0)
    H = C.leer(p.get("ancho"), idioma.trad("Ancho de la plancha"), 0)
    corte = C.leer(p.get("corte"), idioma.trad("Ancho del corte"), 0.0, estricto=False, defecto=0)
    ref = C.leer(p.get("refilado"), idioma.trad("Refilado"), 0.0, estricto=False, defecto=0)
    mx = C.leer(p.get("max_corte"), idioma.trad("Largo máximo de corte"), 0.0, estricto=False, defecto=0)
    filas = []
    for alto, largo, cant in p.get("filas") or []:
        filas.append((C.leer(alto, idioma.trad("Alto"), 0), C.leer(largo, idioma.trad("Largo"), 0),
                      int(C.leer(cant, idioma.trad("Cantidad"), 0))))
    if not filas:
        raise ValueError(idioma.trad("No hay piezas en la lista."))
    precio_m2 = C.leer(p.get("precio_m2"), idioma.trad("Precio por m²"), 0, estricto=False, defecto=0)
    kg_m2 = C.leer(p.get("kg_m2"), "kg/m²", 0, estricto=False, defecto=0)
    return W, H, corte, ref, mx, filas, precio_m2, kg_m2


def _resolver(p):
    W, H, corte, ref, mx, filas, precio_m2, kg_m2 = _pedido(p)
    res = G.optimizar(filas, W, H, corte, ref, mx, bool(p.get("rotar", True)))
    costos = None
    if precio_m2:
        precio_pl = res["W"] * res["H"] / 1e6 * precio_m2
        costos = G.costear(res, precio_pl, kg_m2, bool(p.get("reparto")))
        costos["precio_plancha"] = precio_pl
    return res, filas, costos


def calcular(pedido_json):
    p = json.loads(pedido_json)
    res, filas, costos = _resolver(p)
    col = G.colores(res)
    res["colores"] = ["#%02x%02x%02x" % col[(a, l)] for a, l, _ in res["piezas_lista"]]
    res["tipo_de"] = [res["piezas_lista"].index(next(f for f in res["piezas_lista"] if (f[0], f[1]) == d))
                      for d in res["dims"]]
    for pl in res["planchas"]:
        for c in pl["cortes"]:
            c["texto"] = G.texto_corte(c)
    res["refilado_txt"] = G.lineas_refilado(res)
    res["problemas"] = G.verificar(res, filas)
    res["costos"] = costos
    return C.js(res)


def pdf(pedido_json):
    p = json.loads(pedido_json)
    res, filas, costos = _resolver(p)
    return C.pdf_en_memoria(G.guardar_pdf, res, p.get("trabajo") or "", p.get("material") or "", "",
                            costos["precio_plancha"] if costos else None, p.get("moneda") or "", pie="optiWEB",
                            costos=costos)


def guardar(datos_json):
    d = json.loads(datos_json)
    return C.guardar_proyecto("guillotina", {k: d.get(k, "") for k in ("largo", "ancho", "corte", "refilado",
                                                                          "max_corte", "rotar", "material", "precio_m2",
                                                                          "kg_m2", "reparto", "lista")})


def abrir(contenido):
    return C.js(C.abrir_proyecto(contenido, "guillotina"))
