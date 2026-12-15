"""Foto a DXF (foto.py del escritorio): pieza fotografiada sobre la hoja de calibración → rectas, arcos y círculos.
La ventana de ui_foto.py hecha datos: abrir la foto (lo caro: marcadores, perspectiva, iluminación), procesar con los
controles (rápido, en vivo), medidas y avisos, DXF R12, hoja de calibración en PDF y «Agregar a Chapa y nesting».
Necesita el extra «foto» (pillow + opencv) cargado en el worker."""
import base64
import json
import os
import sys
import tempfile

import idioma

import mod_comun as C

_F = None          # foto abierta (foto.Foto)
_R = None          # último resultado (foto.Resultado)
_NOMBRE = "pieza"


def _pil_real():
    """puente._sin_pillow pone un PIL vacío si se usó el 3D de Crear pieza antes de cargar Pillow: se saca."""
    pil = sys.modules.get("PIL")
    if pil is not None and getattr(pil, "__file__", None) is None:
        for k in [k for k in sys.modules if k == "PIL" or k.startswith("PIL.")]:
            del sys.modules[k]


def _foto():
    _pil_real()
    import foto
    return foto


def _b(datos):
    return bytes(datos.to_py()) if hasattr(datos, "to_py") else bytes(datos)


def _jpg(img, calidad=85, lado_max=1600):
    import cv2
    h, w = img.shape[:2]
    s = min(1.0, lado_max / max(h, w))
    if s < 1:
        img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, calidad])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode(), s


def papeles():
    foto = _foto()
    return C.js([[p, idioma.trad_var(p)] for p in foto.PAPELES])


def abrir(nombre, datos, papel="auto"):
    """Abre la foto (en un archivo temporal: Pillow lee el EXIF). Devuelve la hoja, la cámara y la imagen
    rectificada para dibujar el contorno encima."""
    global _F, _R, _NOMBRE
    foto = _foto()
    ext = os.path.splitext(nombre)[1].lower() or ".jpg"
    ruta = os.path.join(tempfile.mkdtemp(), "foto" + ext)
    with open(ruta, "wb") as f:
        f.write(_b(datos))
    _F, _R = None, None
    F = foto.Foto(ruta, papel=papel or "auto")
    _F, _NOMBRE = F, os.path.splitext(os.path.basename(nombre))[0] or "pieza"
    img, s = _jpg(F.rect)
    T = idioma.trad
    hoja = (T("Hoja {papel} (reconocida)", papel=idioma.trad_var(F.papel)) if F.papel_auto
            else T("Hoja {papel}", papel=idioma.trad_var(F.papel)))
    return C.js({"nombre": _NOMBRE, "imagen": img, "escala": s, "ancho_px": F.wz, "alto_px": F.hz,
                 "pxmm": foto.PXMM, "control": list(F.control_nominal),
                 "hoja": T("{hoja} · {n} de 4 cuadros\nError de la hoja: {error} mm\nResolución: {res} px por mm\n"
                           "Cámara a {altura} mm, inclinada {inclinacion}°\nFocal {focal} mm ({focal_de})", hoja=hoja,
                           n=len(F.vistos), error=idioma.corto(F.error, 2), res=idioma.corto(F.res, 1),
                           altura=idioma.miles(F.altura, 0), inclinacion=idioma.miles(F.inclinacion, 0),
                           focal=idioma.miles(F.focal, 0), focal_de=idioma.trad_var(F.focal_de))})


def _parametros(p, foto):
    T = idioma.trad
    prm = {"umbral": int(round(float(p.get("umbral") or 0))), "brillos": int(round(float(p.get("brillos", 5)))),
           "limpieza": int(round(float(p.get("limpieza", 1)))), "tol": round(float(p.get("tol", 0.3)), 2),
           "escuadrar": bool(p.get("escuadrar", True)), "redondear": bool(p.get("redondear", True)),
           "espesor": C.leer(p.get("espesor"), T("Espesor"), 0.0, estricto=False, defecto=0)}
    cx, cy = _F.control_nominal
    prm["control_x"] = C.leer(p.get("control_x"), T("Control horizontal"), 0.5 * cx, estricto=False, defecto=cx)
    prm["control_y"] = C.leer(p.get("control_y"), T("Control vertical"), 0.5 * cy, estricto=False, defecto=cy)
    if prm["control_x"] > 1.5 * cx or prm["control_y"] > 1.5 * cy:
        raise ValueError(T("Control de la hoja: medida fuera de rango."))
    return prm


def _svg_ents(ents, foto):
    """Contorno final (mm, desde el origen) como trazos de un path SVG en y hacia arriba."""
    import numpy as np
    d = []
    for e in ents:
        pts = np.asarray(foto.muestrear(e, 0.5))
        d.append("M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in pts))
    return "".join(d)


def procesar(pedido_json):
    """Detección y geometría con los controles: medidas, avisos, trazos sobre la foto y el contorno final."""
    global _R
    if _F is None:
        raise ValueError(idioma.trad("Abrí una foto primero."))
    foto = _foto()
    T = idioma.trad
    prm = _parametros(json.loads(pedido_json), foto)
    try:
        R = _F.procesar(prm)
    except foto.FotoError as e:
        _R = None
        return C.js({"error": str(e)})
    _R = R
    n = lambda v, dec=2: idioma.corto(v, dec)
    lin = [" · ".join((idioma.trad_n("{n} recta", "{n} rectas", R.lineas),
                       idioma.trad_n("{n} arco", "{n} arcos", R.arcos),
                       idioma.trad_n("{n} círculo", "{n} círculos", R.circulos))),
           T("Desvío máximo del contorno final: {desvio} mm", desvio=n(R.desvio))]
    if abs(R.giro) > 0.05:
        lin.append(T("Girada {giro}° para alinear el borde recto más largo", giro=n(R.giro, 1)))
    agujeros = [{"d": n(d), "medido": n(dm) if abs(d - dm) > 1e-6 else "", "cx": n(cx, 1), "cy": n(cy, 1)}
                for d, dm, cx, cy in R.agujeros]
    s = 1.0
    trazos = [[t, [[round(float(x) * s, 1), round(float(y) * s, 1)] for x, y in _ralear(pts)]] for t, pts in R.trazos]
    return C.js({"ancho": n(R.ancho), "alto": n(R.alto), "ancho_mm": R.ancho, "alto_mm": R.alto, "detalle": lin,
                 "agujeros": agujeros, "radios": [n(r) for r in R.radios],
                 "avisos": [[nivel, texto] for nivel, texto in R.avisos], "trazos": trazos,
                 "contorno": _svg_ents(R.ents, foto), "umbral_auto": round(_F.umbral_auto)})


def _ralear(pts):
    """Uno de cada dos puntos, siempre con el último (una recta tiene 2)."""
    pts = list(pts)
    return pts[::2] + ([pts[-1]] if len(pts) % 2 == 0 else [])


def mascara():
    """La máscara de la última detección (para la vista «Máscara»)."""
    if _R is None or _R.mascara is None:
        raise ValueError(idioma.trad("Sin detección."))
    import numpy as np
    img, _ = _jpg((np.asarray(_R.mascara) > 0).astype("uint8") * 255, 80)
    return img


def dxf():
    """DXF R12 de la pieza (como «Exportar DXF» del escritorio)."""
    if _R is None:
        raise ValueError(idioma.trad("No hay pieza detectada."))
    foto = _foto()
    import dxf_salida
    return C.archivo_en_memoria(lambda r: dxf_salida.guardar(foto.a_doc(_R.ents), r), ".dxf")[1]


def agregar_a_chapa(nombre, cantidad):
    """«Agregar al nesting»: la pieza pasa a la lista de Chapa y nesting (App.agregar_desde_foto)."""
    if _R is None:
        raise ValueError(idioma.trad("No hay pieza detectada."))
    foto = _foto()
    import nesting_motor as nst
    import puente
    cant = int(cantidad)
    if cant < 1 or cant > 100000:
        raise ValueError(idioma.trad("Cantidad entre 1 y 100000."))
    pz = nst.Pieza(doc=foto.a_doc(_R.ents), nombre=(nombre or "").strip() or _NOMBRE, cantidad=cant)
    puente._sumar([pz])
    return puente.estado()


def hoja_pdf(papel):
    """PDF de la hoja de calibración a tamaño real (600 ppp)."""
    foto = _foto()
    return C.archivo_en_memoria(lambda r: foto.guardar_hoja(papel, r), ".pdf")[1]
