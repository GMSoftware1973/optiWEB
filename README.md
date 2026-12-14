# optiWEB · GMSoftware

optiMAX en el navegador. Los motores de cálculo de optiMAX (Python) corren en la PC del usuario con
[Pyodide](https://pyodide.org) (Python en WebAssembly); la interfaz se hace de nuevo en HTML / JS.
Plan completo: «optiMAX en la web: evaluación y plan» (Claude Doc del proyecto).

**Estado: Fase 0 (prueba del nesting).** Una página que reparte el nesting de optiMAX entre varios Web Workers y lo
compara con el escritorio. Todavía no hay interfaz de trabajo, cuentas ni licencia.

## Cómo está armado

```
motor/            Sacado SIN CAMBIOS del cálculo de OPTIMAX2027 (ver motor/ORIGEN.txt):
                  nesting_motor.py = nesting.py hasta «interfaz (CustomTkinter)» sin los import de la ventana;
                  idioma.py, tema.py, dxf_salida.py, corte.py y desarrollos/ tal cual
web/              index.html, app.js (reparte el trabajo entre workers), worker.js (Pyodide), estilos.css
web/py/           puente.py (lo que llama la página) y ejemplos.py (la tapa de ciclón de las pruebas)
herramientas/     sincronizar_motor.py (trae el motor de OPTIMAX2027), armar.py (arma dist/)
pruebas/          medir_escritorio.py (referencia) y prueba_navegador.mjs (Chromium con Playwright)
```

- Cada worker carga su propio Pyodide (como los procesos de cálculo del escritorio). El worker 0 arma el plan
  (formas, pares 180° y la lista de pasadas), los demás lo reciben en pickle, cada uno corre pasadas con
  `nesting_motor._pasada` sin cambios y el worker 0 elige con las mismas reglas que `optimizar_niveles`.
- Pyodide 314.0.8 (Python 3.14) trae numpy, scipy, shapely y fontTools; ezdxf (rueda pura) lo baja `armar.py` de PyPI.

## Armar y probar

```bash
python herramientas/sincronizar_motor.py RUTA/OPTIMAX2027   # solo lee OPTIMAX2027
python herramientas/armar.py                                # dist/ (Pyodide desde cdn.jsdelivr.net)
python -m http.server -d dist 8000                          # http://localhost:8000
```

Publicada en GitHub Pages: https://gmsoftware1973.github.io/optiWEB/ (`.github/workflows/pages.yml` arma `dist/` con
cada cambio en `main`; en **Settings → Pages** la fuente tiene que ser **GitHub Actions**). Pyodide viene de
cdn.jsdelivr.net. Lo publicado es público: cualquiera puede bajar el motor desde el navegador.

Prueba de la Fase 0 (necesita Node con Playwright y Chromium):

```bash
python herramientas/armar.py --pyodide-local                # Pyodide servido por el mismo sitio
node pruebas/prueba_navegador.mjs 3                         # 3 workers → pruebas/salida/navegador-3.json
python pruebas/medir_escritorio.py 3                        # referencia con 3 procesos → escritorio.json
```

## Resultado de la Fase 0 (14-dic-2026)

Tapa de ciclón real × 100 en 1000 × 2000, borde 7, separación 5, giro cada 5°, grilla 4 mm, nivel Normal
(24 órdenes + pares 180° = 26 pasadas), sin límite de tiempo. Misma máquina (nube, 4 núcleos), 3 procesos / 3 workers.

| | Escritorio (Python 3.13) | Navegador (Chromium, Pyodide) |
|---|---|---|
| Resultado | 3 planchas, 34 / 34 / 32, 67,6 / 67,6 / 63,6 %, ganó «pares 180° (1) · área» | **idéntico** |
| Verificación (separación y borde) | OK | OK |
| Tiempo total | 46,5 s | 116,9 s (**2,5 veces**) |
| Pasada media | 5,2 s | 12,5 s |
| Arranque | — | 8,0 s (los 3 workers en paralelo, archivos locales) |
| Descarga | — | 34 MB la primera vez (31 MB son Pyodide + librerías; después quedan en caché) |

Ojo: en optiMAX el nivel Normal corta a los 60 s. En el navegador, a 2,5 veces, en 60 s entra la mitad de las
pasadas: hay que acelerar el motor o darle más tiempo en la web. Sin medir todavía: una PC de taller real
(más núcleos), Firefox / Safari, celulares.
