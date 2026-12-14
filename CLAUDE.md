# optiWEB — contexto para Claude

optiMAX en el navegador (GMSoftware, Max Sánchez). Plan y estimación: Claude Doc «optiMAX en la web: evaluación y
plan» del proyecto. Todo en español (código, comentarios, interfaz), coma decimal en pantalla.

- **Solo lectura**: OPTIMAX2027, optimax-full, signforge, signWEB, optimax-pwa. Todo lo nuevo va acá.
- **motor/ no se edita a mano**: sale de OPTIMAX2027 con `herramientas/sincronizar_motor.py`. Si el motor necesita un
  ajuste para la web, va en `web/py/` (como `compat_web.py` de signWEB), nunca en motor/.
- **La activación de licencias de optiMAX no se toca.** La web tendrá su propio esquema (cuentas), a decidir con Max.
- Primero el plan, después el código: proponer y esperar el «hacelo». Cambios en rama aparte; Max revisa.
- Referencia de cómo se hizo con carteles: signWEB (Pyodide en un Worker, armar.py, ruedas con huella, Pages, Firebase).

## Fases (ver el plan)
0 prueba del nesting ✔ (14-dic; resultados en README) · 1 separar el motor · 2 esqueleto web · 3 módulos ·
4 cuentas, licencia y pagos · 5 PWA y publicación.
