"""
Generadores de piezas para optiMAX.

Para agregar un generador nuevo: crear un archivo en esta carpeta con una lista GENERADORES
y sumar su nombre a MODULOS.
"""
import importlib

MODULOS = ["formas_basicas", "t_cil_cil", "t_rect_cil", "t_cil_rect", "codo_sectores",
           "codo_rect", "curva_directa", "tronco_cono", "tronco_piramide", "transicion", "helicoide", "letras", "logo",
           "plantillas", "senales", "paneles"]


def cargar():
    """Devuelve la lista de generadores disponibles, en orden."""
    out = []
    for m in MODULOS:
        mod = importlib.import_module(f"{__name__}.{m}")
        out.extend(getattr(mod, "GENERADORES", []))
    return out
