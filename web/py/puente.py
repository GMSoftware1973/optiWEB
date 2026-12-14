"""Lo que la página le pide al motor de nesting (corre dentro de un Web Worker con Pyodide).

Reparte el trabajo de nesting_motor.optimizar_niveles (etapa 1, la de todos los niveles hasta Normal) entre varios
workers, como hace el escritorio con ProcessPoolExecutor:
  1. el worker 0 arma el plan: formas (con pares 180°), parámetros y la lista de pasadas (orden × empuje);
  2. cada worker carga el mismo plan (pickle) y corre las pasadas que le tocan con nesting_motor._pasada, sin cambios;
  3. el worker 0 junta los resultados y elige con las mismas reglas (_candidato_valido, _clave_resultado) y prueba
     las filas / columnas, igual que optimizar_niveles.
"""
import json
import pickle
import time

import nesting_motor as nst
from desarrollos.base import PiezaGen

from ejemplos import TAPA_CICLON

_plan = None


def _b(datos):
    """bytes desde lo que manda la página (Uint8Array → JsProxy) o desde Python."""
    return datos.to_bytes() if hasattr(datos, "to_bytes") else bytes(datos)


def _piezas(pedido):
    if pedido.get("ejemplo") != "tapa_ciclon":
        raise ValueError("Por ahora solo el ejemplo tapa_ciclon")
    doc = PiezaGen("Tapa ciclón").lwbulge(TAPA_CICLON).a_doc()
    return [nst.Pieza(doc=doc, nombre="Tapa ciclón", cantidad=int(pedido.get("cantidad", 100)))]


def armar_plan(pedido_json):
    """Worker 0: devuelve el plan en pickle (bytes) y un resumen."""
    global _plan
    t0 = time.perf_counter()
    p = json.loads(pedido_json)
    piezas = _piezas(p)
    formas, params = nst.preparar(piezas, p["ancho"], p["alto"], p["borde"], p["sep"], p["rot_paso"], p["res"],
                                  False, "auto", 100)
    secs = nst.generar_secuencias(formas, p["pasadas"])
    formas_con_pares, secs_par = nst.secuencias_pares(formas, params, p["pasadas"], len(secs),
                                                      min(10.0, p["tmax"] * 0.15))
    secs += secs_par
    opciones = {e: dict(params, empuje=e) for e in nst._empujes(params)}
    trabajos = [(nombre, orden, e) for nombre, orden, *direccion in secs for e in (direccion or opciones)]
    _plan = {"piezas": piezas, "formas": formas, "formas_con_pares": formas_con_pares, "params": params,
             "opciones": opciones, "trabajos": trabajos}
    datos = pickle.dumps({k: v for k, v in _plan.items() if k != "piezas"}, protocol=pickle.HIGHEST_PROTOCOL)
    return datos, json.dumps({"trabajos": len(trabajos), "pares": len(secs_par),
                              "ms": round((time.perf_counter() - t0) * 1000), "bytes": len(datos)})


def cargar_plan(datos):
    global _plan
    _plan = pickle.loads(_b(datos))
    return len(_plan["trabajos"])


def correr(indice):
    """Una pasada (orden × empuje). Devuelve el resultado en pickle."""
    nombre, orden, empuje = _plan["trabajos"][indice]
    r = nst._pasada((_plan["formas_con_pares"], _plan["opciones"][empuje], orden, nombre, True))
    return pickle.dumps(r, protocol=pickle.HIGHEST_PROTOCOL)


def elegir(resultados):
    """Worker 0: elige el mejor como optimizar_niveles (etapa 1) y devuelve el resumen en JSON."""
    t0 = time.perf_counter()
    formas, params = _plan["formas"], _plan["params"]
    mejor = None
    for datos in resultados:
        r = pickle.loads(_b(datos))
        if nst._candidato_valido(r, formas, params) and (
                mejor is None or nst._clave_resultado(r, params) < nst._clave_resultado(mejor, params)):
            mejor = r
    for e in nst._empujes(params):
        d = dict(params, empuje=e)
        for c in (nst._filas_y_columnas(formas, d, None), nst._filas_alternadas(formas, d)):
            if c and (mejor is None or nst._clave_resultado(c, params) < nst._clave_resultado(mejor, params)):
                if nst._candidato_valido(c, formas, params):
                    mejor = c
    return json.dumps(resumen(mejor, params, _plan.get("piezas"), len(resultados), time.perf_counter() - t0))


def resumen(mejor, params, piezas=None, hechas=0, t_elegir=0.0):
    if mejor is None:
        return {"planchas": None}
    salida = {"planchas": len(mejor["planchas"]), "por_plancha": [len(p) for p in mejor["planchas"]],
              "no_entran": len(mejor["no_entran"]), "gano": mejor["etiqueta"], "hechas": hechas,
              "ms_elegir": round(t_elegir * 1000)}
    if piezas is not None:
        sol = nst.Solucion(piezas, params, mejor, hechas)
        salida["verificacion"] = [bool(sol.verificar(k)[1]) and sol.verificar(k)[0] >= params["sep"] - 1e-6
                                  for k in range(len(sol.planchas))]
        salida["aprovechamiento"] = [round(sol.aprovechamiento(k) * 100, 1) for k in range(len(sol.planchas))]
        salida["dibujo"] = dibujo(sol)
    return salida


def dibujo(sol):
    """Contornos de cada plancha para dibujar en la página (mm, sin agujeros)."""
    out = []
    for k in range(len(sol.planchas)):
        polis = []
        for c in sol.planchas[k]:
            for p in getattr(c[4], "geoms", [c[4]]):
                polis.append([[round(x, 1), round(y, 1)] for x, y in p.exterior.coords])
        out.append(polis)
    return {"ancho": sol.W, "alto": sol.H, "planchas": out}
