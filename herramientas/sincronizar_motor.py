"""Trae el motor de optiMAX (OPTIMAX2027) a motor/, sin interfaz.

    python herramientas/sincronizar_motor.py RUTA/OPTIMAX2027

- motor/nesting_motor.py = nesting.py desde el principio hasta la línea «interfaz (CustomTkinter)», SIN CAMBIAR
  ninguna línea del cálculo. Solo se sacan los import de módulos de la ventana de escritorio (pantalla, ayuda, pagos,
  licencia de pago, aviso de versión, arrastrar archivos) y el arranque de la vista 3D, que el motor no usa. portones /
  escaleras / tolvas / plano / presupuesto se importan recién cuando se usan (ninguno entra en el nesting).
- Copia tal cual: idioma.py, tema.py, dxf_salida.py, corte.py, desarrollos/ (solo .py).
- Escribe motor/ORIGEN.txt con el commit de OPTIMAX2027 y la huella de nesting.py.

Nunca toca OPTIMAX2027: solo lee.
"""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys

RAIZ = Path(__file__).resolve().parents[1]
MOTOR = RAIZ / "motor"
MARCA_INTERFAZ = "# ------------------------------------------------------------------ interfaz (CustomTkinter)"
SIN_IMPORT = {"import arrastrar", "import pantalla", "import actualizacion", "import ayuda", "import pagos",
              "import pagos_polar"}
DIFERIDOS = {"import portones": "portones", "import escaleras": "escaleras", "import tolvas": "tolvas",
             "import plano": "plano"}
COPIAS = ["idioma.py", "tema.py", "dxf_salida.py", "corte.py", "plano.py", "presupuesto.py",
          # módulos (15-dic): los motores sin interfaz del escritorio
          "barras.py", "guillotina.py", "portones.py", "modelos_portones.py", "escaleras.py", "escaleras3d.py",
          "tolvas.py", "modelos_tolvas.py", "modelos_escaleras.py", "foto.py", "vista3d.py"]
CABECERA_DIFERIDOS = '''
# --- optiWEB: módulos que el nesting no usa; se importan recién la primera vez que alguien los pide ---
import importlib as _importlib


class _Diferido:
    def __init__(self, nombre):
        self._nombre = nombre
        self.__name__ = nombre      # _validar_opciones_proyecto lo lee sin importar el módulo

    def __getattr__(self, atributo):
        return getattr(_importlib.import_module(self._nombre), atributo)


'''


def extraer(texto):
    lineas = texto.splitlines(keepends=True)
    fin = next(i for i, l in enumerate(lineas) if l.startswith(MARCA_INTERFAZ))
    salida, diferidos, quitadas = [], [], []
    i = 0
    while i < fin:
        l = lineas[i]
        # arranque de la vista 3D (proceso aparte en Windows): no existe en la web
        if l.startswith('if __name__ == "__main__" and "--vista3d" in sys.argv:'):
            j = i + 1
            while j < fin and (lineas[j].startswith("    ") or not lineas[j].strip()):
                j += 1
            quitadas.extend(lineas[i:j])
            i = j
            continue
        s = l.rstrip("\n")
        if s in SIN_IMPORT:
            quitadas.append(l)
        elif s in DIFERIDOS:
            diferidos.append(DIFERIDOS[s])
            quitadas.append(l)
        else:
            salida.append(l)
        i += 1
    # los módulos diferidos van después del último import de arriba
    k = max(n for n, l in enumerate(salida[:120]) if l.startswith(("import ", "from ")))
    bloque = CABECERA_DIFERIDOS + "".join(f'{m} = _Diferido("{m}")\n' for m in diferidos) + "\n"
    salida.insert(k + 1, bloque)
    return "".join(salida), quitadas


VISTA3D = ("modulos/visor3d.js", "modulos/desarrollos3d.js", "modulos/portones3d.js", "modulos/texturas3d.js",
           "modulos/escaleras3d.js", "modulos/tolvas3d.js", "vendor/three.min.js", "vendor/three-LICENSE.txt")


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    origen = Path(sys.argv[1]).resolve()
    texto = (origen / "nesting.py").read_text(encoding="utf-8")
    motor, quitadas = extraer(texto)
    if MOTOR.exists():
        shutil.rmtree(MOTOR)
    MOTOR.mkdir()
    (MOTOR / "nesting_motor.py").write_text(motor, encoding="utf-8")
    for nombre in COPIAS:
        shutil.copy2(origen / nombre, MOTOR / nombre)
    (MOTOR / "desarrollos").mkdir()
    for ruta in sorted((origen / "desarrollos").glob("*.py")):
        shutil.copy2(ruta, MOTOR / "desarrollos" / ruta.name)
    try:
        commit = subprocess.run(["git", "-C", str(origen), "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=True).stdout.strip()
    except Exception:
        commit = "desconocido"
    (MOTOR / "ORIGEN.txt").write_text(
        f"OPTIMAX2027 {commit}\nnesting.py sha256 {sha256(texto.encode()).hexdigest()}\n"
        f"nesting_motor.py = nesting.py hasta «interfaz (CustomTkinter)», sin {len(quitadas)} líneas:\n"
        + "".join("  " + l for l in quitadas), encoding="utf-8")
    # Vista 3D de los desarrollos: los módulos de OPTIMAX2027/vista3d tal cual (web/vista3d/ no se edita a mano)
    vista = MOTOR.parent / "web" / "vista3d"
    if vista.exists():
        shutil.rmtree(vista)
    (vista / "modulos").mkdir(parents=True)
    (vista / "vendor").mkdir()
    for nombre in VISTA3D:
        shutil.copy2(origen / "vista3d" / nombre, vista / nombre)
    # imágenes de la galería de modelos de rejas y portones
    for carpeta in ("modelos_porton", "modelos_tolva", "modelos_escalera"):      # imágenes de las galerías
        modelos = MOTOR.parent / "web" / carpeta
        if modelos.exists():
            shutil.rmtree(modelos)
        shutil.copytree(origen / carpeta, modelos)
    (vista / "ORIGEN.txt").write_text(f"OPTIMAX2027 {commit} vista3d/ (copia sin cambios)\n", encoding="utf-8")
    print(f"motor/ listo desde {commit[:7]} ({len(quitadas)} líneas de la ventana sacadas)")


if __name__ == "__main__":
    main()
