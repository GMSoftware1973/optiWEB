"""Medición de referencia en Python de escritorio (misma CPU que la prueba del navegador).

    python pruebas/medir_escritorio.py [procesos]

1) nesting_motor.optimizar_niveles tal cual (ProcessPoolExecutor), nivel Normal sin límite de tiempo.
2) El mismo cálculo por el camino de la web (web/py/puente.py: plan → pasadas → elegir), en un solo proceso, para
   comprobar que da lo mismo y medir cuánto tarda cada pasada.
Deja pruebas/salida/escritorio.json.
"""
import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "motor"), str(RAIZ / "web" / "py")]
os.environ.setdefault("OPTIMAX_IDIOMA", "es")

import nesting_motor as nst  # noqa: E402
import puente  # noqa: E402

# Tapa de ciclón × 100 (el ejemplo de la página), nivel Normal, como en la Fase 0
PEDIDO = {"W": 1000, "H": 2000, "borde": 7, "sep": 5, "sob_min": 100, "rot": "Libre (5°)", "emp": "Automático",
          "aguj": False, "nivel": 1}


def main():
    procesos = int(sys.argv[1]) if len(sys.argv) > 1 else max(1, (os.cpu_count() or 2) - 1)
    salida = {"cpu": os.cpu_count(), "procesos": procesos, "pedido": PEDIDO}

    puente.nuevo()
    puente.agregar_ejemplo(100)
    piezas = puente._sesion["piezas"]
    formas, params = nst.preparar(piezas, 1000, 2000, 7, 5, 5, 4, False, "auto", 100)
    t0 = time.perf_counter()
    r, hechas, info = nst.optimizar_niveles(formas, params, 24, 600, procesos=procesos)
    sol = nst.Solucion(piezas, params, r, hechas)
    salida["escritorio"] = {"planchas": len(sol.planchas), "por_plancha": [len(p) for p in sol.planchas],
                            "aprovechamiento": [round(sol.aprovechamiento(k) * 100, 1) for k in range(len(sol.planchas))],
                            "gano": sol.etiqueta, "segundos": round(time.perf_counter() - t0, 2), "total": info["total"]}
    print("escritorio:", salida["escritorio"])

    t0 = time.perf_counter()
    _, plan = puente.armar_plan(json.dumps(PEDIDO))
    plan = json.loads(plan)
    t_plan = time.perf_counter() - t0
    tiempos, resultados = [], []
    for i in range(plan["trabajos"]):
        t = time.perf_counter()
        resultados.append(puente.correr(i))
        tiempos.append(time.perf_counter() - t)
    eleccion = json.loads(puente.elegir(resultados))
    eleccion = {"planchas": len(eleccion["planchas"]), "por_plancha": [len(p["piezas"]) for p in eleccion["planchas"]],
                "aprovechamiento": [p["aprovechamiento"] for p in eleccion["planchas"]], "gano": eleccion["gano"],
                "verificadas": [p["verificada"] for p in eleccion["planchas"]]}
    salida["camino_web_1_proceso"] = dict(eleccion, plan=plan, segundos_plan=round(t_plan, 2),
                                          segundos_pasadas=round(sum(tiempos), 2),
                                          pasada_media=round(sum(tiempos) / len(tiempos), 3),
                                          segundos=round(time.perf_counter() - t0, 2))
    print("camino web en 1 proceso:", salida["camino_web_1_proceso"])
    (RAIZ / "pruebas" / "salida").mkdir(parents=True, exist_ok=True)
    (RAIZ / "pruebas" / "salida" / "escritorio.json").write_text(json.dumps(salida, indent=2, ensure_ascii=False),
                                                                 encoding="utf-8")


if __name__ == "__main__":
    main()
