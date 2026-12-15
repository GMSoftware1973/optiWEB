"""Imágenes del catálogo de Crear pieza (las mismas del escritorio: motor/desarrollos/iconos.py, con Pillow).

    python herramientas/miniaturas.py

Escribe web/miniaturas/<id>.png de cada figura que ofrece la web (puente.MODULOS_CREAR). Volver a correrlo después
de sincronizar el motor.
"""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "motor"), str(RAIZ / "web" / "py")]
os.environ.setdefault("OPTIMAX_IDIOMA", "es")

import puente  # noqa: E402
from desarrollos import iconos  # noqa: E402

FONDO_TARJETA = (236, 241, 247)        # --tarjeta de estilos.css


def main():
    destino = RAIZ / "web" / "miniaturas"
    destino.mkdir(exist_ok=True)
    for viejo in destino.glob("*.png"):
        viejo.unlink()
    hechas = []
    for gid in puente._generadores():
        img = iconos.imagen(gid, 176, 108, radio=8, fuera=FONDO_TARJETA)
        if img is None:
            print("sin imagen:", gid)
            continue
        img.save(destino / f"{gid}.png", optimize=True)
        hechas.append(gid)
    print(f"{len(hechas)} imágenes en {destino}")


if __name__ == "__main__":
    main()
