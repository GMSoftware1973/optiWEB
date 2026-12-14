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

PEDIDO = {"ejemplo": "tapa_ciclon", "cantidad": 100, "ancho": 1000, "alto": 2000, "borde": 7, "sep": 5,
          "rot_paso": 5, "res": 4, "pasadas": 24, "tmax": 600}


def main():
    procesos = int(sys.argv[1]) if len(sys.argv) > 1 else max(1, (os.cpu_count() or 2) - 1)
    salida = {"cpu": os.cpu_count(), "procesos": procesos, "pedido": PEDIDO}

    piezas = puente._piezas(PEDIDO)
    formas, params = nst.preparar(piezas, 1000, 2000, 7, 5, 5, 4, False, "auto", 100)
    t0 = time.perf_counter()
    r, hechas, info = nst.optimizar_niveles(formas, params, PEDIDO["pasadas"], PEDIDO["tmax"], procesos=procesos)
    salida["escritorio"] = dict(puente.resumen(r, params, piezas, hechas), segundos=round(time.perf_counter() - t0, 2),
                                total=info["total"])
    salida["escritorio"].pop("dibujo", None)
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
    eleccion.pop("dibujo", None)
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
