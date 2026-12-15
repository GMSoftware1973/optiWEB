"""Vista 3D de rejas y portones en la PC (28-nov, igual que la PWA).

La vista es la misma de la PWA (vista3d/: modulos/portones3d.js, visor3d.js, texturas3d.js, three.js y app.css,
copiados con NO_DISTRIBUIR/actualizar_vista3d.py) y se abre en una ventana propia del programa con WebView2 (el motor
de Edge que trae Windows), a través de pywebview. pywebview necesita el hilo principal, así que la ventana corre en otro
proceso del mismo programa: `optiMAX.exe --vista3d datos.json` (o `python nesting.py --vista3d datos.json`).

    datos_3d(R, perfiles, it) → dict con lo que necesita la página (sin three.js ni pywebview)
    abrir(datos)               → lanza el proceso de la ventana; None si no se pudo (sin pywebview, por ejemplo)
    dueno_de(win)              → HWND de la ventana de optiMAX que abre el 3D (va en datos["dueno"]; solo Windows)
    principal(ruta)            → el proceso de la ventana (lo llama nesting.py con --vista3d)

Sin WebView2 (un Windows muy viejo) pywebview no abre la ventana: el proceso sale con error y el programa avisa.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading

import idioma

CARPETA = "vista3d"


def carpeta():
    """vista3d/ junto al programa o, compilado, dentro del paquete de PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, CARPETA)


def clave_js(k):
    """Clave de pieza como la de la PWA: «nombre[\\x02g]\\x01largo\\x01corte» (la vista solo lee el nombre)."""
    if k is None:
        return None
    nombre, largo, corte = k
    return f"{nombre}\x01{largo}\x01{json.dumps([list(corte[0]), list(corte[1]), corte[2]], separators=(',', ':'))}"


def opciones_3d(it, demo=False):
    import portones as P        # aquí y no arriba: el proceso de la ventana no lo necesita (abre más rápido)
    """Opciones de la vista para un ítem (las mismas de opciones3D de la PWA)."""
    it = P.normalizar_item(it)
    pasantes = P.son_pasantes(it)
    return {"espChapa": it["esp_chapa"], "piso": it["tipo"] in P.PORTONES, "pasantes": pasantes,
            "travAtras": pasantes and it["trav_lado"] == "atras", "relleno": it["relleno"], "cruce": it["cruce"],
            "chapaTrav": "a_tope" if P.chapa_a_tope(it) else "atras", "tipo": it["tipo"],
            "sobrepuesta": P.reja_sobrepuesta(it), "demo": bool(demo)}


def textos():
    """Textos de la vista en el idioma del programa (la página de la PWA está en español)."""
    return {"titulo": idioma.trad("Vista 3D"), "frente": idioma.trad("Frente"), "girar": idioma.trad("Girar"),
            "cerrar": idioma.trad("Cerrar"), "cargando": idioma.trad("Cargando la vista 3D…"),
            "ayuda": idioma.trad("Arrastrá para girar · rueda para acercar · botón derecho para mover"),
            "entorno": {"Nada": idioma.trad("Nada"), "Columnas": idioma.trad("Columnas"), "Paredes": idioma.trad("Paredes"),
                        "Pared": idioma.trad("Pared")}}


def datos_3d(R, perfiles, it, demo=False):
    import portones as P
    """Lo que necesita la página: la elevación (formas con la clave de la PWA), los perfiles usados (forma y medidas;
    la vista calcula la profundidad), las opciones del ítem y los textos."""
    usados = {k[0].split(P.GIRADO)[0] for _, _, k in R.formas if k is not None}
    return {"R": {"vano": list(R.vano), "hojas": [list(h) for h in R.hojas],
                  "formas": [[cap, [list(p) for p in pts], clave_js(k)] for cap, pts, k in R.formas]},
            "perfiles": {n: {"nombre": p.nombre, "forma": p.forma, "a": p.a, "b": p.b, "t": p.t}
                         for n, p in perfiles.items() if n in usados},
            "opciones": opciones_3d(it, demo), "textos": textos()}


def datos_escalera(R, it, c=None):
    """Escaleras (29-nov): las piezas en 3D, la losa y la revisión del encastre (escaleras3d.datos) + los textos."""
    import escaleras3d
    d = escaleras3d.datos(R, it, c)
    T = textos()
    T.update({"pista": idioma.trad("Hacé clic en una pieza para ver su marca y su largo."),
              "revision": idioma.trad("Revisión del encastre"),
              "sin_problemas": idioma.trad("Encastre sin problemas")})
    d.update({"tipo": "escalera", "textos": T})
    return d


def datos_tolva(R, galeria=False):
    """La misma tolva del cálculo, con paredes solo para la galería."""
    import tolvas

    return {"tipo": "tolva", "modelo": R.datos["it"]["modelo"], "paredes": galeria, "textos": textos(),
            "contornos": tolvas.contornos_3d(R.datos), "placa": R.placa_3d,
            "barras": [{"perfil": {"forma": p.forma, "a": p.a, "b": p.b, "t": p.t}, "desde": a, "hasta": b,
                        "seccion": seccion} for p, a, b, seccion in R.barras_3d]}


def dueno_de(win):
    """La ventana de optiMAX que abre el 3D: en Windows su HWND (el marco de Tk), para que el 3D quede encima de ella,
    centrado y minimizándose con ella. None si no se puede saber (en Linux, las pruebas)."""
    if os.name != "nt":
        return None
    try:
        win.update_idletasks()
        return int(win.wm_frame(), 16) or None
    except Exception:
        return None


def _ventana_propia():
    """Windows: la ventana visible de este proceso (la del 3D), buscada con la API de Windows (sin tocar el formulario
    de .NET desde otro hilo)."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    pid, halladas = os.getpid(), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def una(h, _):
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(h) and not u.GetWindow(h, 4):     # 4 = GW_OWNER: sin dueño todavía
            halladas.append(h)
        return True

    u.EnumWindows(una, 0)
    return halladas[0] if halladas else None


def pegar_al_dueno(dueno):
    """Windows: optiMAX pasa a ser el dueño de la ventana 3D (queda siempre encima de optiMAX, no de otros programas, y
    se minimiza con él) y la centra sobre la ventana que la abrió. Si algo falla, la ventana queda como estaba."""
    if os.name != "nt" or not dueno:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        propia = _ventana_propia()
        if not propia:
            return False
        u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        u.SetWindowLongPtrW(propia, -8, dueno)                 # -8 = GWLP_HWNDPARENT: el dueño de la ventana
        rd, rp = wintypes.RECT(), wintypes.RECT()
        u.GetWindowRect(wintypes.HWND(dueno), ctypes.byref(rd))
        u.GetWindowRect(propia, ctypes.byref(rp))
        w, h = rp.right - rp.left, rp.bottom - rp.top
        x = rd.left + (rd.right - rd.left - w) // 2
        y = max(rd.top + (rd.bottom - rd.top - h) // 2, 0)
        u.SetWindowPos(propia, None, x, y, 0, 0, 0x0001 | 0x0004)    # SWP_NOSIZE | SWP_NOZORDER
        u.SetForegroundWindow(propia)
        return True
    except Exception:
        return False


def soltar_dueno(dueno):
    """Windows, al cerrarse el 3D (antes de que desaparezca la ventana): destraba la ventana de optiMAX y le pasa el
    foco. Si quedara deshabilitada en ese momento, Windows le daría el foco a otro programa (29-nov, lo vio Max)."""
    if os.name != "nt" or not dueno:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        h = wintypes.HWND(dueno)
        u.EnableWindow(h, True)
        u.SetForegroundWindow(h)
        return True
    except Exception:
        return False


def carpeta_datos():
    """Carpeta fija de WebView2 (%LOCALAPPDATA%\\NestingCNC\\vista3d): la reusa en cada apertura, así arranca más rápido
    y al cerrar no hay que borrarla (29-nov; antes era una carpeta nueva por vez, en modo privado)."""
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    ruta = os.path.join(base, "NestingCNC", "vista3d")
    try:
        os.makedirs(ruta, exist_ok=True)
    except OSError:
        return None
    return ruta


def marca_listo(ruta):
    """Archivo que deja la ventana 3D cuando ya se ve el portón (el aviso «Abriendo la vista 3D…» espera por él)."""
    return ruta + ".listo"


def disponible():
    """¿Está pywebview? (en el programa compilado va adentro; en el entorno de desarrollo puede faltar)."""
    try:
        import webview  # noqa: F401
        return True
    except Exception:
        return False


def comando(ruta):
    """Cómo se lanza el proceso de la ventana: el .exe compilado o este Python con nesting.py."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--vista3d", ruta]
    return [python_sin_consola(), os.path.join(os.path.dirname(os.path.abspath(__file__)), "nesting.py"), "--vista3d", ruta]


def python_sin_consola(exe=None):
    """Corriendo desde el código en Windows: pythonw.exe (el de al lado de python.exe), para que el 3D no abra una
    consola negra (28-nov, la vio Max con el python.exe del Python Install Manager). Si no está, el mismo Python."""
    exe = exe or sys.executable
    carpeta, nombre = os.path.split(exe)
    if os.name == "nt" and nombre.lower() == "python.exe":
        w = os.path.join(carpeta, "pythonw.exe")
        if os.path.exists(w):
            return w
    return exe


def abrir(datos):
    """Escribe los datos en un archivo temporal y lanza la ventana en otro proceso. Devuelve el Popen o None."""
    if not disponible():
        return None
    fd, ruta = tempfile.mkstemp(prefix="optimax_3d_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False)
    try:
        proc = subprocess.Popen(comando(ruta), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return None
    proc.marca_listo = marca_listo(ruta)
    return proc


class _Api:
    """Lo que la página le pide a Python (window.pywebview.api).

    Todo lo que no es una función va con «_» adelante: pywebview recorre los atributos públicos de este objeto para
    armar window.pywebview.api, y si encuentra la ventana se mete en ella y en el formulario de Windows (.NET) desde
    otro hilo, lo que puede trabar la ventana (28-nov: la 2.ª vista 3D quedó «No responde»)."""

    def __init__(self, datos, marca=None):
        self._datos = datos
        self._ventana = None
        self._marca = marca

    def datos(self):
        return self._datos

    def listo(self):
        """La página ya dibujó el portón: deja la marca para que optiMAX saque el aviso «Abriendo la vista 3D…»."""
        if self._marca:
            try:
                with open(self._marca, "w", encoding="utf-8") as fh:
                    fh.write("1")
            except OSError:
                pass

    def cerrar(self):
        # se cierra desde otro hilo: así esta llamada de la página termina antes de que se destruya la ventana
        v = self._ventana
        if v is not None:
            threading.Thread(target=v.destroy, daemon=True).start()


def principal(ruta):
    """Proceso de la ventana 3D: lee los datos, abre WebView2 con la página y espera a que la cierren."""
    import webview
    with open(ruta, encoding="utf-8") as fh:
        datos = json.load(fh)
    try:
        os.remove(ruta)
    except OSError:
        pass
    api = _Api(datos, marca_listo(ruta))
    api._ventana = webview.create_window(datos.get("textos", {}).get("titulo") or "Vista 3D",
                                        url=os.path.join(carpeta(), "index.html"), js_api=api,
                                        width=1200, height=800, min_size=(640, 480))
    dueno = datos.get("dueno")
    if dueno:
        api._ventana.events.shown += lambda *_: pegar_al_dueno(dueno)
        api._ventana.events.closing += lambda *_: soltar_dueno(dueno) and None    # None: no cancela el cierre
    # http_server: los módulos de JavaScript (import) no se cargan desde file://
    # gui edgechromium: en Windows, WebView2 (sin caer al motor viejo de Internet Explorer, que no corre la página)
    # carpeta de datos fija (no privada): WebView2 arranca más rápido y no se borra nada al cerrar
    guardar = carpeta_datos()
    webview.start(http_server=True, private_mode=guardar is None, storage_path=guardar,
                  gui="edgechromium" if sys.platform == "win32" else None)
    # cerrada la ventana, el proceso termina sí o sí (un hilo de pywebview que quede esperando no lo deja colgado)
    os._exit(0)
