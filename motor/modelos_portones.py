"""Modelos de reja y portón (28-nov, igual que la PWA: portones/modelos.js). Sin interfaz.

Diseños de arranque para elegir en una galería al entrar a «Rejas y portones». Un modelo carga solo el diseño (relleno,
travesaños, franja, paños, armado); medidas, perfiles, tipo y cantidad quedan como estaban. Todo se puede cambiar
después: el modelo elegido queda en el ítem («modelo») y, si se cambia alguna de esas opciones, la barra dice
«modificado». «Diseño libre» no cambia nada (se arma como siempre). Los portones de un modelo sirven para batiente de
1 o 2 hojas y corredizo: el tipo se elige después.

Las imágenes (modelos_porton/<para>-<id>.webp, 720 × 540) son las mismas de la PWA: capturas del 3D de la app
(tools/capturas_modelos.py del repo optimax-pwa). Si cambia la lista de modelos o el 3D, rehacerlas allá y copiarlas.
"""
import os
import sys

import idioma
import portones as P

# opciones del diseño que fija un modelo (las demás del ítem no se tocan)
CAMPOS_DISENO = ("relleno", "n_trav", "trav_modo", "franja", "n_franja", "n_panos", "armado", "trav_lado",
                 "chapa_trav", "cruce")
LIBRE = "libre"
TIPO_PORTON = "batiente_2"          # tipo con el que se dibujan los portones de la galería (y al que se pasa)

# para: "porton" (batiente 1 y 2 hojas, corredizo) y / o "reja" (reja de ventana). cambios: sobre ITEM_DEF.
MODELOS = (
    {"id": "barrotes_1", "nombre": idioma.marca("Barrotes · 1 travesaño"),
     "desc": idioma.marca("Barrotes verticales con un travesaño al medio."),
     "para": ("porton", "reja"), "cambios": {"relleno": "verticales", "n_trav": 1}},
    {"id": "barrotes_2", "nombre": idioma.marca("Barrotes · 2 travesaños"),
     "desc": idioma.marca("Dos travesaños repartidos en el alto."),
     "para": ("porton", "reja"), "cambios": {"relleno": "verticales", "n_trav": 2}},
    {"id": "barrotes_doble", "nombre": idioma.marca("Barrotes · travesaño doble"),
     "desc": idioma.marca("Dos travesaños al centro, con la franja libre."),
     "para": ("porton",), "cambios": {"relleno": "verticales", "trav_modo": "doble", "franja": 200.0, "n_franja": 0}},
    {"id": "doble_franja", "nombre": idioma.marca("Doble con barrotes en la franja"),
     "desc": idioma.marca("La franja del centro con barrotes más separados."),
     "para": ("porton",), "cambios": {"relleno": "verticales", "trav_modo": "doble", "franja": 200.0, "n_franja": 6}},
    {"id": "diagonales_1", "nombre": idioma.marca("Diagonales · 1 travesaño"),
     "desc": idioma.marca("Diagonales pasantes con el travesaño atrás."),
     "para": ("porton", "reja"), "cambios": {"relleno": "diagonales", "n_trav": 1, "armado": "pasantes",
                                             "trav_lado": "atras"}},
    {"id": "diagonales_doble", "nombre": idioma.marca("Diagonales · travesaño doble"),
     "desc": idioma.marca("Diagonales por tramo, con la franja libre al centro."),
     "para": ("porton",), "cambios": {"relleno": "diagonales", "trav_modo": "doble", "franja": 200.0, "n_franja": 0}},
    {"id": "chapa", "nombre": idioma.marca("Chapa ciega"), "desc": idioma.marca("Una sola chapa, con el travesaño atrás."),
     "para": ("porton", "reja"), "cambios": {"relleno": "chapa", "n_trav": 1, "chapa_trav": "atras"}},
    {"id": "chapa_panos", "nombre": idioma.marca("Chapa en 3 paños"),
     "desc": idioma.marca("Paños de chapa con parantes y travesaño."),
     "para": ("porton",), "cambios": {"relleno": "chapa", "n_trav": 1, "n_panos": 3}},
    {"id": "horizontales", "nombre": idioma.marca("Barras horizontales"),
     "desc": idioma.marca("Barras acostadas de lado a lado."),
     "para": ("porton", "reja"), "cambios": {"relleno": "horizontales", "n_trav": 0}},
    {"id": "cuadricula", "nombre": idioma.marca("Cuadrícula"), "desc": idioma.marca("Barras verticales y horizontales cruzadas."),
     "para": ("porton", "reja"), "cambios": {"relleno": "cuadricula", "n_trav": 0}},
    {"id": "rombos", "nombre": idioma.marca("Rombos"), "desc": idioma.marca("Diagonales en los dos sentidos."),
     "para": ("porton", "reja"), "cambios": {"relleno": "rombos", "n_trav": 0}},
    {"id": "diagonales", "nombre": idioma.marca("Diagonales"), "desc": idioma.marca("Todas inclinadas al mismo lado, sin travesaño."),
     "para": ("porton", "reja"), "cambios": {"relleno": "diagonales", "n_trav": 0}},
)
_POR_ID = {m["id"]: m for m in MODELOS}


def modelo(mid):
    return _POR_ID.get(mid)


def modelos_de(para):
    """Modelos de una pestaña: "porton" o "reja"."""
    return [m for m in MODELOS if para in m["para"]]


def carpeta_imagenes():
    """Carpeta de las imágenes (junto al programa o, compilado, dentro del paquete de PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "modelos_porton")


def imagen_modelo(mid, para):
    """Ruta de la imagen del modelo en la pestaña (portones en batiente 2 hojas; la reja en su pared)."""
    return os.path.join(carpeta_imagenes(), f"{para}-{mid}.webp")


def para_de(tipo):
    """Pestaña que corresponde al tipo del ítem."""
    return "porton" if tipo in P.PORTONES else "reja"


def aplicar_modelo(it, mid, para=None):
    """El ítem con el diseño del modelo. Conserva medidas, perfiles y cantidad. El tipo: si el modelo es de la otra
    pestaña, pasa al de esa pestaña (portón: batiente 2 hojas; reja: reja de ventana) con sus medidas de muestra si las
    medidas eran las de muestra del tipo anterior. mid = LIBRE: el diseño como está (solo el tipo de la pestaña)."""
    it = P.normalizar_item(it)
    para = para or para_de(it["tipo"])
    m = None if mid == LIBRE else modelo(mid)
    if mid != LIBRE and m is None:
        return dict(it)
    out = dict(it)
    if m:
        for k in CAMPOS_DISENO:
            out[k] = P.ITEM_DEF[k]
        out.update(m["cambios"])
    tipo = (it["tipo"] if it["tipo"] in P.PORTONES else TIPO_PORTON) if para == "porton" else "reja_ventana"
    if tipo != it["tipo"]:
        antes, nuevas = P.MEDIDAS_MUESTRA.get(it["tipo"]), P.MEDIDAS_MUESTRA.get(tipo)
        if antes and nuevas and float(it["ancho"]) == antes[0] and float(it["alto"]) == antes[1]:
            out["ancho"], out["alto"] = nuevas
        out["tipo"] = tipo
        if not it["nombre"] or it["nombre"] in (P.TEXTO[it["tipo"]], idioma.trad_var(P.TEXTO[it["tipo"]])):
            out["nombre"] = idioma.trad_var(P.TEXTO[tipo])
    out = P.normalizar_item(out)
    out["modelo"] = mid
    return out


def modificado(it):
    """¿Se cambió alguna opción del diseño respecto del modelo elegido? (Diseño libre: nunca.)"""
    m = modelo(it.get("modelo"))
    if m is None:
        return False
    ref = dict(it)
    ref.update({k: P.ITEM_DEF[k] for k in CAMPOS_DISENO})
    ref.update(m["cambios"])
    ref = P.normalizar_item(ref)
    return any(ref[k] != it[k] for k in CAMPOS_DISENO)


def nombre_modelo(mid):
    """Texto de la barra: «Doble con barrotes en la franja» / «Diseño libre» (traducido)."""
    if mid == LIBRE:
        return idioma.trad("Diseño libre")
    m = modelo(mid)
    return idioma.trad_var(m["nombre"]) if m else ""


def filas_modelo(m):
    """[(rótulo, valor)] de lo que trae el modelo (detalle de la galería)."""
    c = dict(P.ITEM_DEF, **m["cambios"])
    out = [(idioma.trad("Relleno"), idioma.trad_var(P.TEXTO[c["relleno"]]))]
    horiz = c["relleno"] == "horizontales"
    if c["trav_modo"] == "doble":
        out += [(idioma.trad("Travesaños"), idioma.trad("Doble al centro")),
                (idioma.trad("Franja libre"), f"{idioma.corto(c['franja'], 1)} mm"),
                (idioma.trad("Barrotes en la franja"), str(c["n_franja"]) if c["n_franja"] else idioma.trad("Ninguno"))]
    else:
        out.append((idioma.trad("Montantes") if horiz else idioma.trad("Travesaños"),
                    str(c["n_trav"]) if c["n_trav"] else idioma.trad("Sin travesaños")))
    if c["n_panos"] > 1:
        out.append((idioma.trad("Paños a lo ancho"), str(c["n_panos"])))
    if c["armado"] == "pasantes" and c["n_trav"] > 0:
        out.append((idioma.trad("Armado"), idioma.trad("Pasantes, travesaño atrás") if c["trav_lado"] == "atras"
                    else idioma.trad("Pasantes")))
    if c["relleno"] == "chapa" and c["n_panos"] == 1 and c["n_trav"] > 0:
        out.append((idioma.trad("Travesaño"), idioma.trad("Atrás de la chapa")))
    return out
