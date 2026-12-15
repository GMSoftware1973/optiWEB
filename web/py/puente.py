"""Lo que la página le pide al motor de optiMAX (corre dentro de un Web Worker con Pyodide).

Hay un trabajo de chapa abierto por vez y vive en el worker 0 (piezas, deshacer, resultado). Los demás workers solo
corren pasadas: el cálculo se reparte como en nesting_motor.optimizar_niveles (etapa 1), que en el escritorio usa
ProcessPoolExecutor:
  1. el worker 0 arma el plan: formas (con pares 180°), parámetros y la lista de pasadas (orden × empuje);
  2. cada worker carga el mismo plan (pickle) y corre las pasadas que le tocan con nesting_motor._pasada, sin cambios;
  3. el worker 0 junta los resultados, elige con las mismas reglas (_candidato_valido, _clave_resultado), prueba las
     filas / columnas y arma la Solucion (verificación, aprovechamiento, sobrante, exportar).
Todo lo que va y viene de la página es JSON (texto) o bytes.
"""
import importlib
import io
import json
import math
import os
import pickle
import tempfile
import time
import uuid
import zipfile

import idioma
import nesting_motor as nst
from desarrollos.base import PiezaGen
from ezdxf import path as ezpath

from ejemplos import TAPA_CICLON

# Lo que el escritorio define en la ventana (OPTIMAX2027/nesting.py, después de «interfaz (CustomTkinter)»)
ROT = {"Sin rotar": 0, "0° / 180°": 180, "Cada 90°": 90, "Cada 45°": 45, "Cada 15°": 15, "Libre (5°)": 5}
EMP = {"Automático": "auto", "Hacia abajo": "abajo", "Hacia la izquierda": "izquierda"}
PRESETS = {"1000×2000": (1000, 2000), "1220×2440": (1220, 2440), "1500×3000": (1500, 3000)}
OTRA = "Otra"

# Crear pieza en la web: formas básicas y desarrollos de chapa (carteles = signWEB; calados después)
MODULOS_CREAR = ["formas_basicas", "t_cil_cil", "t_rect_cil", "t_cil_rect", "codo_sectores", "codo_rect",
                 "curva_directa", "tronco_cono", "tronco_piramide", "transicion", "helicoide"]

# Sin cuentas todavía: la web se comporta como la DEMO del escritorio
PRO = False

_plan = None
_sesion = {"piezas": [], "sol": None, "opciones": None, "hist": [], "pos": -1, "sig_id": 1}
_gens = None


def _b(datos):
    """bytes desde lo que manda la página (Uint8Array → JsProxy) o desde Python."""
    return datos.to_bytes() if hasattr(datos, "to_bytes") else bytes(datos)


def _num(x):
    """Número para los campos del proyecto (como los escribe el escritorio: coma decimal)."""
    return idioma.corto(float(x), 3)


# ------------------------------------------------------------------ dibujo
def _anillo(coords, nd=1):
    pts = list(coords)[:-1]
    if not pts:
        return ""
    return "M" + "L".join(f"{round(x, nd)} {round(y, nd)}" for x, y in pts) + "Z"


def _path(geom, tol=0.0, nd=1):
    """Path SVG (coordenadas en mm, y hacia arriba) de un polígono con agujeros. evenodd."""
    if tol:
        geom = geom.simplify(tol, preserve_topology=True)
    partes = []
    for p in nst._poligonos(geom):
        partes.append(_anillo(p.exterior.coords, nd))
        partes += [_anillo(i.coords, nd) for i in p.interiors]
    return "".join(partes)


def _ficha(pz):
    tol = max(pz.ancho, pz.alto) / 300
    return {"id": pz._web_id, "nombre": pz.nombre, "cantidad": pz.cantidad, "ancho": round(pz.ancho, 1),
            "alto": round(pz.alto, 1), "area": round(pz.area / 1e6, 4), "dibujo": _path(pz.geom, tol),
            "origen": (pz.origen or {}).get("gen"), "aviso": pz.aviso_unidades or "", "unidades": pz.unidades}


# ------------------------------------------------------------------ trabajo: piezas y deshacer
def _registrar():
    h = _sesion
    h["hist"] = h["hist"][:h["pos"] + 1] + [tuple((pz, pz.cantidad) for pz in h["piezas"])]
    h["hist"] = h["hist"][-80:]
    h["pos"] = len(h["hist"]) - 1


def _poner_id(pz):
    pz._web_id = _sesion["sig_id"]
    _sesion["sig_id"] += 1
    return pz


def _sumar(piezas):
    for pz in piezas:
        _sesion["piezas"].append(_poner_id(pz))
    _registrar()


def _pieza(id_):
    for pz in _sesion["piezas"]:
        if pz._web_id == id_:
            return pz
    raise ValueError("La pieza ya no está en la lista.")


def estado():
    """Lista de piezas + resultado vigente (JSON)."""
    s = _sesion
    sol = s["sol"]
    vigente = sol is not None and sol.pedido == nst._firma_pedido(s["piezas"])
    return json.dumps({"piezas": [_ficha(pz) for pz in s["piezas"]],
                       "unidades": sum(pz.cantidad for pz in s["piezas"]),
                       "deshacer": s["pos"] > 0, "rehacer": s["pos"] < len(s["hist"]) - 1,
                       "resultado_vigente": vigente, "opciones": s["opciones"]})


def nuevo():
    _sesion.update(piezas=[], sol=None, opciones=None, hist=[], pos=-1)
    _registrar()
    return estado()


def agregar_dxf(nombre, datos):
    """DXF del usuario. Si trae varias piezas, se separan como en el escritorio (piezas iguales juntas; el marco
    de plancha se ignora solo). Devuelve el estado con un aviso."""
    carpeta = tempfile.mkdtemp()
    ruta = os.path.join(carpeta, os.path.basename(nombre) or "pieza.dxf")
    with open(ruta, "wb") as f:
        f.write(_b(datos))
    base = nst.Pieza(ruta)
    aviso = ""
    try:
        info = nst.detectar_piezas(base)
    except Exception:
        info = None
    activas = [c for c in (info or {}).get("cands", []) if c.activa and c.cantidad > 0]
    if info and (len(activas) > 1 or info.get("marco")):
        piezas = nst.piezas_desde_candidatas(base, info["cands"])
        unidades = sum(p.cantidad for p in piezas)
        aviso = f"«{base.nombre}»: {len(piezas)} piezas distintas, {unidades} en total"
        if info.get("marco"):
            aviso += " (se ignoró el marco de la plancha)"
        if info.get("ignoradas"):
            aviso += f"; {info['ignoradas']} entidades de cotas o textos sin usar"
    else:
        piezas = [base]
    if base.aviso_unidades:
        aviso = (aviso + ". " if aviso else f"«{base.nombre}»: ") + base.aviso_unidades
    _sumar(piezas)
    return json.dumps({"estado": json.loads(estado()), "aviso": aviso})


def agregar_ejemplo(cantidad=100):
    doc = PiezaGen("Tapa ciclón").lwbulge(TAPA_CICLON).a_doc()
    _sumar([nst.Pieza(doc=doc, nombre="Tapa ciclón", cantidad=int(cantidad))])
    return estado()


def cantidad(id_, n):
    n = int(n)
    if n < 0 or n > 100000:
        raise ValueError("Cantidad entre 0 y 100000.")
    pz = _pieza(int(id_))
    if pz.cantidad != n:
        pz.cantidad = n
        _registrar()
    return estado()


def quitar(id_):
    pz = _pieza(int(id_))
    _sesion["piezas"].remove(pz)
    _registrar()
    return estado()


def duplicar(id_):
    import copy
    pz = _pieza(int(id_))
    q = copy.copy(pz)
    q.nombre = pz.nombre + " (copia)"
    if pz.origen:
        q.origen = dict(pz.origen, grupo=uuid.uuid4().hex[:12])
    _sesion["piezas"].insert(_sesion["piezas"].index(pz) + 1, _poner_id(q))
    _registrar()
    return estado()


def _ir(pos):
    s = _sesion
    s["pos"] = pos
    foto = s["hist"][pos]
    s["piezas"] = [pz for pz, _ in foto]
    for pz, n in foto:
        pz.cantidad = n
    return estado()


def deshacer():
    return _ir(max(0, _sesion["pos"] - 1))


def rehacer():
    return _ir(min(len(_sesion["hist"]) - 1, _sesion["pos"] + 1))


# ------------------------------------------------------------------ Crear pieza
def _generadores():
    global _gens
    if _gens is None:
        _gens = {}
        for m in MODULOS_CREAR:
            for g in getattr(importlib.import_module(f"desarrollos.{m}"), "GENERADORES", []):
                _gens[g.id] = g
    return _gens


def _libre(g):
    return PRO or g.categoria == "Formas básicas" or g.id in nst.DEMO_GENERADORES


def _texto(x, crudo=None):
    if callable(x):
        try:
            x = x(crudo or {})
        except Exception:
            return ""
    return idioma.trad_var(x) if x else ""


# figuras con armado en 3D (desarrollos/vista.FIGURAS; se copia para no importar vista.py al abrir Crear pieza)
_CON_3D = {"rectangulo", "disco", "brida", "t_cil_cil", "t_rect_cil", "t_cil_rect", "codo_sectores", "codo_rect",
           "curva_directa_90", "curva_directa", "desvio_paralelo", "tronco_cono", "tronco_piramide",
           "transicion_rect_red", "helicoide"}


def generadores():
    out = []
    for g in _generadores().values():
        out.append({"id": g.id, "nombre": _texto(g.nombre), "categoria": _texto(g.categoria),
                    "descripcion": _texto(g.descripcion), "usa_espesor": bool(g.usa_espesor),
                    "pliegues": bool(g.tiene_pliegues), "libre": _libre(g), "con_3d": g.id in _CON_3D,
                    "params": [{"clave": p.clave, "etiqueta": _texto(p.etiqueta), "defecto": p.defecto,
                                "unidad": p.unidad or "", "tipo": p.tipo, "junto": bool(p.junto),
                                "opciones": [{"valor": o, "texto": _texto(o)} for o in p.opciones]}
                               for p in g.params]})
    return json.dumps(out)


def _campos(g, crudo):
    """Visibilidad, rótulo y grupo de cada campo según los demás valores."""
    out = {}
    for p in g.params:
        visible = True
        if p.visible is not None:
            try:
                visible = bool(p.visible(crudo))
            except Exception:
                visible = True
        out[p.clave] = {"visible": visible, "etiqueta": _texto(p.etiqueta_si or p.etiqueta, crudo),
                        "grupo": _texto(p.grupo, crudo)}
    return out


def _generar(id_, crudo, espesor, muesca):
    g = _generadores()[id_]
    v = g.leer(crudo)
    t = idioma.leer_num(espesor) if g.usa_espesor else 0.0
    if g.usa_espesor and t <= 0:
        raise ValueError("El espesor debe ser mayor que 0.")
    piezas = g.generar(v, t)
    m = idioma.leer_num(muesca) if (g.tiene_pliegues and str(muesca).strip()) else 0.0
    if m:
        if not 0 < m <= 30:
            raise ValueError("Muesca en V: entre 0 y 30 mm.")
        piezas = [p.con_muescas(m, m) for p in piezas]
    return g, v, t, m, piezas


def _trazos(pg):
    """Entidades de una pieza generada como polilíneas por capa (para la vista previa)."""
    doc = pg.a_doc()
    capas = {}
    for e in doc.modelspace():
        try:
            pts = list(ezpath.make_path(e).flattening(0.1))
        except Exception:
            continue
        if len(pts) > 1:
            capas.setdefault(e.dxf.layer, []).append(
                "M" + "L".join(f"{round(p.x, 2)} {round(p.y, 2)}" for p in pts))
    return {c: "".join(v) for c, v in capas.items()}


def _sin_pillow():
    """desarrollos/vista.py usa la geometría de iconos.py, que importa Pillow para las imágenes del catálogo. En el
    navegador las imágenes van ya hechas (web/miniaturas/), así que alcanza con un PIL vacío para poder importarlo."""
    import sys
    import types
    try:
        import PIL  # noqa: F401
        return
    except ImportError:
        pass
    pil = types.ModuleType("PIL")
    pil.Image = types.ModuleType("PIL.Image")
    pil.ImageDraw = types.ModuleType("PIL.ImageDraw")
    sys.modules.update({"PIL": pil, "PIL.Image": pil.Image, "PIL.ImageDraw": pil.ImageDraw})


def vista_3d(id_, crudo_json, espesor, muesca):
    """Armado en 3D de la figura (el visor de OPTIMAX2027: vista3d/modulos/desarrollos3d.js)."""
    _sin_pillow()
    from desarrollos.vista import FIGURAS, FORMAS, geometria
    if id_ not in FIGURAS:
        raise ValueError("Esta figura todavía no tiene vista 3D.")
    g, v, t, m, piezas = _generar(id_, json.loads(crudo_json), espesor, muesca)
    if g.id in FORMAS:
        t = idioma.leer_num(espesor)
        if t <= 0:
            raise ValueError("El espesor debe ser mayor que 0.")
    datos = geometria(g, v, t, piezas)
    datos.update(tipo="desarrollo", figura=g.id, fondo="#eef1f4", titulo=_texto(g.nombre))
    return json.dumps(datos)


def vista_previa(id_, crudo_json, espesor, muesca):
    g = _generadores()[id_]
    crudo = json.loads(crudo_json)
    salida = {"campos": _campos(g, crudo), "libre": _libre(g)}
    try:
        g, v, t, m, piezas = _generar(id_, crudo, espesor, muesca)
    except Exception as e:
        salida["error"] = str(e)
        return json.dumps(salida)
    salida["piezas"] = []
    for pg in piezas:
        x0, y0, x1, y1 = pg.limites() if hasattr(pg, "limites") else (0, 0, 0, 0)
        salida["piezas"].append({"nombre": pg.nombre, "cantidad": pg.cantidad, "trazos": _trazos(pg),
                                 "caja": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]})
    salida["notas"] = [str(n) for n in (getattr(g, "notas", None) or [])]
    salida["bloqueo"] = getattr(g, "bloqueo", None)
    salida["resumen"] = g.resumen(v)
    return json.dumps(salida)


def agregar_generada(id_, crudo_json, espesor, muesca, conjuntos, nombre=""):
    g = _generadores()[id_]
    if not _libre(g):
        raise ValueError(f"«{_texto(g.nombre)}» es de la versión PRO.")
    g, v, t, m, piezas = _generar(id_, json.loads(crudo_json), espesor, muesca)
    if getattr(g, "bloqueo", None):
        raise ValueError(g.bloqueo)
    conjuntos = int(conjuntos)
    if conjuntos < 1:
        raise ValueError("La cantidad de conjuntos debe ser 1 o más.")
    nombre = (nombre or "").strip()
    origen = {"gen": g.id, "params": v, "espesor": t, "nombre": nombre, "muesca": m, "conjuntos": conjuntos,
              "grupo": uuid.uuid4().hex[:12]}
    nuevas = []
    for i, pg in enumerate(piezas):
        nom = pg.nombre if not nombre else (nombre if len(piezas) == 1 else f"{nombre} - {pg.nombre}")
        nuevas.append(nst.Pieza(doc=pg.a_doc(), nombre=nom, cantidad=pg.cantidad * conjuntos,
                                origen=dict(origen, pieza=pg.nombre)))
    _sumar(nuevas)
    return estado()


# ------------------------------------------------------------------ cálculo
def _opciones_proyecto(o, nivel):
    _, res, pasadas, tmax, _, refinar, res_fina = nst.NIVELES[nivel]
    preset = next((k for k, (a, b) in PRESETS.items() if (a, b) == (o["W"], o["H"])), OTRA)
    return {"campos": {"W": _num(o["W"]), "H": _num(o["H"]), "borde": _num(o["borde"]), "sep": _num(o["sep"]),
                       "sob_min": _num(o["sob_min"]), "res": _num(res), "pasadas": _num(pasadas),
                       "tmax": _num(tmax), "refinar": _num(refinar), "res_fina": _num(res_fina)},
            "rot": o["rot"], "emp": o["emp"], "aguj": bool(o["aguj"]), "preset": preset, "material": "",
            "tipo": "chapa"}


def armar_plan(pedido_json):
    """Worker 0: devuelve el plan en pickle (bytes) y un resumen en JSON."""
    global _plan
    t0 = time.perf_counter()
    o = json.loads(pedido_json)
    for k in ("W", "H", "borde", "sep", "sob_min"):
        o[k] = idioma.leer_num(o[k])
    if o["W"] <= 0 or o["H"] <= 0:
        raise ValueError("Las medidas de la plancha tienen que ser mayores que 0.")
    if o["rot"] not in ROT or o["emp"] not in EMP:
        raise ValueError("Rotación o empuje desconocidos.")
    nivel = max(0, min(int(o.get("nivel", 1)), len(nst.NIVELES) - 1))
    if not PRO:
        nivel = min(nivel, nst.DEMO_NIVEL_MAX)
    nombre_nivel, res, pasadas, tmax, _, _, _ = nst.NIVELES[nivel]
    piezas = list(_sesion["piezas"])
    formas, params = nst.preparar(piezas, o["W"], o["H"], o["borde"], o["sep"], ROT[o["rot"]], res,
                                  bool(o["aguj"]), EMP[o["emp"]], o["sob_min"])
    secs = nst.generar_secuencias(formas, pasadas)
    formas_con_pares, secs_par = nst.secuencias_pares(formas, params, pasadas, len(secs), min(10.0, tmax * 0.15))
    secs += secs_par
    opciones = {e: dict(params, empuje=e) for e in nst._empujes(params)}
    trabajos = [(nombre, orden, e) for nombre, orden, *direccion in secs for e in (direccion or opciones)]
    _plan = {"formas": formas, "formas_con_pares": formas_con_pares, "params": params, "opciones": opciones,
             "trabajos": trabajos}
    _plan_local = {"piezas": piezas, "pedido": nst._firma_pedido(piezas), "proyecto": _opciones_proyecto(o, nivel),
                   "web": o}
    datos = pickle.dumps(_plan, protocol=pickle.HIGHEST_PROTOCOL)
    _plan.update(_plan_local)
    return datos, json.dumps({"trabajos": len(trabajos), "pares": len(secs_par), "tmax": tmax,
                              "nivel": nombre_nivel, "ms": round((time.perf_counter() - t0) * 1000),
                              "bytes": len(datos)})


def cargar_plan(datos):
    global _plan
    _plan = pickle.loads(_b(datos))
    return len(_plan["trabajos"])


def correr(indice):
    """Una pasada (orden × empuje). Devuelve el resultado en pickle."""
    nombre, orden, empuje = _plan["trabajos"][indice]
    r = nst._pasada((_plan["formas_con_pares"], _plan["opciones"][empuje], orden, nombre, True))
    return pickle.dumps(r, protocol=pickle.HIGHEST_PROTOCOL)


def elegir(resultados, cancelado=False):
    """Worker 0: elige el mejor como optimizar_niveles (etapa 1), arma la Solucion y devuelve el resumen."""
    formas, params = _plan["formas"], _plan["params"]
    mejor = None
    for datos in resultados:
        r = pickle.loads(_b(datos))
        if nst._candidato_valido(r, formas, params) and (
                mejor is None or nst._clave_resultado(r, params) < nst._clave_resultado(mejor, params)):
            mejor = r
    if not cancelado:
        for e in nst._empujes(params):
            d = dict(params, empuje=e)
            for c in (nst._filas_y_columnas(formas, d, None), nst._filas_alternadas(formas, d)):
                if c and (mejor is None or nst._clave_resultado(c, params) < nst._clave_resultado(mejor, params)):
                    if nst._candidato_valido(c, formas, params):
                        mejor = c
    if mejor is None:
        return json.dumps({"planchas": []})
    piezas = _plan["piezas"]
    if _plan["pedido"] != nst._firma_pedido(piezas):
        raise ValueError("Las piezas cambiaron durante el cálculo. Volvé a calcular.")
    sol = nst.Solucion(piezas, params, mejor, len(resultados))
    sol.ajustes = nst._firma_ajustes(_plan["proyecto"])
    _sesion["sol"], _sesion["opciones"] = sol, _plan["web"]
    _sesion["proyecto"] = _plan["proyecto"]
    return json.dumps(resultado())


def resultado():
    sol = _sesion["sol"]
    if sol is None:
        return {"planchas": []}
    planchas = []
    for k, pl in enumerate(sol.planchas):
        sep_min, dentro = sol.verificar(k)
        s = sol.sobrante(k)
        piezas = []
        for idx, ang, dx, dy, g in pl:
            piezas.append([idx, _path(g, 0.05)])
        planchas.append({"aprovechamiento": round(sol.aprovechamiento(k) * 100, 1), "piezas": piezas,
                         "verificada": bool(dentro) and (sep_min == math.inf or sep_min >= sol.sep - 1e-6),
                         "sep_min": None if sep_min == math.inf else round(sep_min, 2),
                         "sobrante": None if not s else {"eje": s[0], "corte": round(s[1], 1),
                                                         "ancho": round(s[2], 1), "largo": round(s[3], 1)}})
    total = sum(len(p) for p in sol.planchas)
    return {"ancho": sol.W, "alto": sol.H, "borde": sol.borde, "planchas": planchas, "gano": sol.etiqueta,
            "pasadas": sol.pasadas, "no_entran": sol.no_entran, "colocadas": total,
            "nombres": [pz.nombre for pz in sol.piezas], "ids": [pz._web_id for pz in sol.piezas],
            "aprovechamiento": round(sol.aprovechamiento_total() * 100, 1)}


# ------------------------------------------------------------------ exportar y proyectos
def exportar_dxf(prefijo, contorno=True, sobrante=True, solo=-1):
    """Un DXF R12 por plancha, verificado (Solucion.exportar). solo: índice de una plancha (-1 = todas).
    Devuelve (nombre, bytes): el DXF si sale uno solo o un zip con todos."""
    sol = _sesion["sol"]
    if sol is None:
        raise ValueError("Primero calculá la distribución.")
    prefijo = "".join(c for c in (prefijo or "plancha") if c not in '\\/:*?"<>|').strip() or "plancha"
    carpeta = tempfile.mkdtemp()
    n = len(sol.planchas)
    nombres = [f"{prefijo}.dxf"] if n == 1 else nst.nombres_planchas(prefijo, n)
    solo = None if int(solo) < 0 else [int(solo)]
    rutas = sol.exportar(carpeta, nombres=nombres, contorno=bool(contorno), sobrante=bool(sobrante), solo=solo)
    if len(rutas) == 1:
        with open(rutas[0], "rb") as f:
            return os.path.basename(rutas[0]), f.read()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for r in rutas:
            z.write(r, os.path.basename(r))
    return f"{prefijo}.zip", buf.getvalue()


def guardar():
    """El trabajo como .nesting (el mismo formato del escritorio), con la distribución si está vigente."""
    s = _sesion
    if not s["piezas"]:
        raise ValueError("No hay piezas para guardar.")
    ruta = os.path.join(tempfile.mkdtemp(), "trabajo.nesting")
    nst.guardar_proyecto(ruta, s["piezas"], s.get("proyecto") or {"tipo": "chapa"}, s["sol"])
    with open(ruta, "rb") as f:
        return f.read()


def abrir(nombre, datos):
    ruta = os.path.join(tempfile.mkdtemp(), os.path.basename(nombre) or "trabajo.nesting")
    with open(ruta, "wb") as f:
        f.write(_b(datos))
    piezas, opciones, res = nst.cargar_proyecto(ruta)
    tipo = opciones.get("tipo") or "chapa"
    if tipo != "chapa":
        raise ValueError(f"Es un proyecto de «{tipo}»: ese módulo todavía no está en optiWEB.")
    _sesion.update(piezas=[], sol=None, hist=[], pos=-1, proyecto=opciones)
    for pz in piezas:
        _sesion["piezas"].append(_poner_id(pz))
    _registrar()
    campos = opciones.get("campos") or {}
    web = {}
    for k in ("W", "H", "borde", "sep", "sob_min"):
        if k in campos:
            try:
                web[k] = idioma.leer_num(campos[k])
            except ValueError:
                pass
    if opciones.get("rot") in ROT:
        web["rot"] = opciones["rot"]
    if opciones.get("emp") in EMP:
        web["emp"] = opciones["emp"]
    web["aguj"] = bool(opciones.get("aguj"))
    try:
        pasadas = int(idioma.leer_num(campos.get("pasadas", 24)))
        web["nivel"] = next((i for i, n in enumerate(nst.NIVELES) if n[2] == pasadas), 1)
    except ValueError:
        pass
    _sesion["opciones"] = web
    if res:
        sol = nst.Solucion([_sesion["piezas"][i] for i in res["piezas"]], res["params"],
                           {"etiqueta": res.get("etiqueta", ""), "no_entran": res.get("no_entran", []),
                            "planchas": res["planchas"], "empuje": res["params"].get("empuje")},
                           res.get("pasadas", 0))
        sol.ajustes = res.get("ajustes")
        _sesion["sol"] = sol
    return json.dumps({"estado": json.loads(estado()), "resultado": resultado() if res else None})
