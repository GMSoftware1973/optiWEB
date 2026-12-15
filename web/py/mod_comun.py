"""Lo que comparten los módulos de optiWEB (barras, guillotina, portones, escaleras, tolvas, foto).

Los motores son los del escritorio (motor/, copiados de OPTIMAX2027): acá solo se arma lo que la ventana de optiMAX
hace alrededor (catálogos, proyecto .nesting de cada tipo, PDF en memoria). Mientras no haya cuentas los módulos
nuevos van sin límites (decisión de Max, 15-dic): ABIERTO = True.
"""
import json
import os
import tempfile

import idioma
import nesting_motor as nst

ABIERTO = True                     # sin límites de la DEMO hasta que estén las cuentas


def _num(x, dec=3):
    return idioma.corto(float(x), dec)


def leer(texto, nombre, minimo=None, estricto=True, defecto=None):
    """Número escrito por el usuario (coma o punto) con el mismo mensaje que la ventana del escritorio."""
    t = str(texto if texto is not None else "").strip()
    if not t and defecto is not None:
        return float(defecto)
    try:
        v = idioma.leer_num(t)
    except Exception:
        raise ValueError(idioma.trad("{nombre}: escribí un número.", nombre=nombre)) from None
    if minimo is not None and (v <= minimo if estricto else v < minimo):
        raise ValueError(idioma.trad("{nombre}: tiene que ser mayor que {minimo}.", nombre=nombre, minimo=_num(minimo))
                         if estricto else idioma.trad("{nombre}: tiene que ser al menos {minimo}.", nombre=nombre,
                                                      minimo=_num(minimo)))
    return v


def materiales_barras():
    """Catálogo de perfiles de ejemplo del escritorio (Ajustes → Barras y perfiles)."""
    return [nst.normalizar_material_barra(m) for m in nst._materiales_barras_defecto()]


def guardar_proyecto(tipo, datos):
    """.nesting de un módulo (igual que App.guardar_<tipo>): sin piezas de chapa, opciones = {tipo, tipo: datos}."""
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "p" + nst.EXT_PROYECTO)
        nst.guardar_proyecto(ruta, [], {"tipo": tipo, tipo: datos}, None)
        with open(ruta, "rb") as f:
            return f.read()


def bytes_de(datos):
    """bytes desde lo que manda la página (Uint8Array → JsProxy) o desde Python."""
    return datos.to_bytes() if hasattr(datos, "to_bytes") else bytes(datos)


def abrir_proyecto(contenido, tipo):
    """Datos del módulo `tipo` de un .nesting. Error claro si el archivo es de otro tipo."""
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "p" + nst.EXT_PROYECTO)
        with open(ruta, "wb") as f:
            f.write(bytes_de(contenido))
        _, op, _ = nst.cargar_proyecto(ruta)
    if op.get("tipo") != tipo:
        raise ValueError(f"Ese proyecto es de «{op.get('tipo') or 'chapa'}»: abrilo desde ese módulo.")
    return op.get(tipo) or {}


def pdf_en_memoria(funcion, *args, **kw):
    """Corre un guardar_pdf(ruta, …) del escritorio y devuelve los bytes."""
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "salida.pdf")
        funcion(ruta, *args, **kw)
        with open(ruta, "rb") as f:
            return f.read()


def archivo_en_memoria(funcion, extension, *args, **kw):
    """Igual, para un DXF u otro archivo (ruta como primer argumento). Si la función escribe varios archivos
    (un DXF por espesor), devuelve un zip."""
    import zipfile, io
    with tempfile.TemporaryDirectory() as d:
        ruta = os.path.join(d, "salida" + extension)
        r = funcion(ruta, *args, **kw)
        hechos = sorted(n for n in os.listdir(d))
        if len(hechos) == 1:
            with open(os.path.join(d, hechos[0]), "rb") as f:
                return hechos[0], f.read(), r
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for n in hechos:
                z.write(os.path.join(d, n), n)
        return "zip", buf.getvalue(), r


def js(x):
    return json.dumps(x, ensure_ascii=False)
