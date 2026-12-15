"""Barras, tubos y angulares (barras.py del escritorio): optimizar el corte de las barras."""
import json

import barras
import idioma
import mod_comun as C


def inicio():
    return C.js({"materiales": C.materiales_barras(), "abierto": C.ABIERTO})


def leer_lista(texto):
    """Texto pegado de Excel / CSV («largo cantidad» por renglón) → filas [[largo, cantidad]] y avisos."""
    piezas, avisos = barras.leer_texto(texto or "")
    return C.js({"filas": [[l, c] for l, c in piezas], "avisos": list(avisos)})


def _pedido(p):
    barra = C.leer(p.get("largo"), idioma.trad("Largo de la barra"), 0)
    corte = C.leer(p.get("corte"), idioma.trad("Ancho del corte"), 0.0, estricto=False, defecto=0)
    filas = []
    for largo, cant in p.get("filas") or []:
        l = C.leer(largo, idioma.trad("Largo"), 0)
        c = int(C.leer(cant, idioma.trad("Cantidad"), 0))
        filas.append((l, c))
    if not filas:
        raise ValueError(idioma.trad("No hay piezas en la lista."))
    precio = C.leer(p.get("precio"), idioma.trad("Precio por barra"), 0, estricto=False, defecto=0)
    kg_m = C.leer(p.get("kg_m"), "kg/m", 0, estricto=False, defecto=0)
    return barra, corte, filas, precio, kg_m


def calcular(pedido_json):
    p = json.loads(pedido_json)
    barra, corte, filas, precio, kg_m = _pedido(p)
    res = barras.optimizar(filas, barra, corte)
    costos = barras.costear(res, precio, kg_m, bool(p.get("reparto"))) if precio else None
    col = barras.colores(res)
    res["colores"] = ["#%02x%02x%02x" % col[l] for l, _ in res["pedidas"]]      # en el orden de pedidas
    res["problemas"] = barras.verificar(res, filas)
    res["costos"] = costos
    res["kg"] = sum(l * c for l, c in res["pedidas"]) / 1000 * kg_m if kg_m else 0
    return C.js(res)


def pdf(pedido_json):
    p = json.loads(pedido_json)
    barra, corte, filas, precio, kg_m = _pedido(p)
    res = barras.optimizar(filas, barra, corte)
    costos = barras.costear(res, precio, kg_m, bool(p.get("reparto"))) if precio else None
    return C.pdf_en_memoria(barras.guardar_pdf, res, p.get("trabajo") or "", p.get("material") or "", "",
                            precio or None, p.get("moneda") or "", pie="optiWEB", costos=costos)


def guardar(datos_json):
    d = json.loads(datos_json)
    return C.guardar_proyecto("barras", {k: d.get(k, "") for k in ("largo", "corte", "material", "perfil", "precio",
                                                                      "kg_m", "reparto", "lista")})


def abrir(contenido):
    return C.js(C.abrir_proyecto(contenido, "barras"))
