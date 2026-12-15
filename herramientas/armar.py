"""Arma el sitio estático en dist/.

    python herramientas/armar.py [--pyodide-local]

- Copia web/ (página, worker, estilos).
- Empaqueta motor/ (sacado de OPTIMAX2027 con sincronizar_motor.py) y web/py/ en dist/motor.zip.
- Baja de PyPI la rueda de ezdxf (no viene con Pyodide) y comprueba su SHA-256.
- --pyodide-local: además baja Pyodide y sus librerías a dist/pyodide/ (para servir todo desde el mismo sitio, o para
  las pruebas en un entorno donde el navegador no llega al CDN). La página lo usa con ?pyodide=local.
"""
from hashlib import sha256
from pathlib import Path
import hashlib
import json
import shutil
import sys
import urllib.request
import zipfile

RAIZ = Path(__file__).resolve().parents[1]
DIST = RAIZ / "dist"
CACHE = RAIZ / ".cache"
PYODIDE_VERSION = "314.0.8"
PYODIDE_URL = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/"
PYODIDE_BASE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]
PAQUETES = ["numpy", "scipy", "shapely", "pyparsing", "typing-extensions", "fonttools", "micropip"]   # igual que web/worker.js
RUEDAS = {"ezdxf-1.4.5-py3-none-any.whl":
          ("https://files.pythonhosted.org/packages/fb/d7/9f420747a1edf562cabff228f8d1f7a16530ad021ea6f84c775ca15dec9b/"
           "ezdxf-1.4.5-py3-none-any.whl",
           "70a79ec7d40990f60453e3c87ffe9f668907ee061cf6f4c0a3794d032ec2b40e"),
          # PDF de los módulos (barras, guillotina, portones, tolvas, escaleras, foto); se carga al pedir un PDF
          "fpdf2-2.9.0-py3-none-any.whl":
          ("https://files.pythonhosted.org/packages/2f/b0/f0e770163d0e635c81e8ba117686e31c6b172715e1185ff00ea2eb0b2f3d/"
           "fpdf2-2.9.0-py3-none-any.whl",
           "e57f9eb183a61bbfc1a16ccb3eb68654f9ef3de0d9a78e37015a0df2eb29ab89")}
EXTRAS = ["pillow", "opencv-python"]          # paquetes de Pyodide que web/worker.js carga solo cuando hacen falta


def _bajar(url, destino, huella=None):
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not destino.is_file():
        print("Bajando", url)
        with urllib.request.urlopen(url, timeout=300) as r:
            destino.write_bytes(r.read())
    if huella and sha256(destino.read_bytes()).hexdigest() != huella:
        destino.unlink()
        raise SystemExit(f"{destino.name} no coincide con la huella esperada.")
    return destino


def _zip_motor(destino):
    motor = RAIZ / "motor"
    if not (motor / "nesting_motor.py").is_file():
        raise SystemExit("Falta motor/: corré herramientas/sincronizar_motor.py RUTA/OPTIMAX2027 primero.")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for ruta in sorted(motor.rglob("*.py")):
            if "__pycache__" not in ruta.parts:
                z.write(ruta, ruta.relative_to(motor).as_posix())
        for ruta in sorted((RAIZ / "web" / "py").glob("*.py")):
            z.write(ruta, ruta.name)


def _pyodide_local(destino):
    cache = CACHE / f"pyodide-{PYODIDE_VERSION}"
    for nombre in PYODIDE_BASE:
        _bajar(PYODIDE_URL + nombre, cache / nombre)
    lock = json.loads((cache / "pyodide-lock.json").read_text(encoding="utf-8"))["packages"]
    pendientes, todos = list(PAQUETES) + EXTRAS, set()
    while pendientes:
        p = pendientes.pop()
        if p not in todos:
            todos.add(p)
            pendientes.extend(lock[p].get("depends", []))
    for p in sorted(todos):
        info = lock[p]
        _bajar(PYODIDE_URL + info["file_name"], cache / info["file_name"], info.get("sha256"))
    shutil.copytree(cache, destino)
    print(f"Pyodide local: {len(todos)} paquetes ({', '.join(sorted(todos))})")


def armar(local=False):
    if DIST.exists():
        shutil.rmtree(DIST)
    shutil.copytree(RAIZ / "web", DIST, ignore=shutil.ignore_patterns("py", "__pycache__"))
    _zip_motor(DIST / "motor.zip")
    (DIST / "ruedas").mkdir()
    for nombre, (url, huella) in RUEDAS.items():
        shutil.copy2(_bajar(url, CACHE / "ruedas" / nombre, huella), DIST / "ruedas" / nombre)
    if local:
        _pyodide_local(DIST / "pyodide")
        w = DIST / "worker.js"
        w.write_text(w.read_text(encoding="utf-8").replace("const LOCAL = false;", "const LOCAL = true;"), encoding="utf-8")
    # versión = huella de lo armado: el navegador no mezcla archivos viejos y nuevos de la caché
    huella = hashlib.sha256()
    for ruta in sorted(p for p in DIST.rglob("*") if p.is_file() and "pyodide" not in p.parts):
        huella.update(ruta.read_bytes())
    version = huella.hexdigest()[:10]
    for r in [DIST / n for n in ("index.html", "app.js", "worker.js")] + sorted((DIST / "modulos").glob("*.js")):
        r.write_text(r.read_text(encoding="utf-8").replace("__VERSION__", version), encoding="utf-8")
    total = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    print(f"Sitio armado en {DIST} ({total / 1e6:.1f} MB)")


if __name__ == "__main__":
    armar("--pyodide-local" in sys.argv)
