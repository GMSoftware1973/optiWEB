// Recorrido de Chapa y nesting en Chromium (Playwright): carga, ejemplo, DXF con varias piezas, Crear pieza,
// cálculo, exportar DXF, guardar .nesting, abrirlo de nuevo, deshacer. Deja pruebas/salida/navegador-<workers>.json
// y capturas.
//   python herramientas/armar.py --pyodide-local
//   node pruebas/prueba_navegador.mjs [workers] [puerto]
import { spawn, execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const workers = process.argv[2] || "3";
const puerto = process.argv[3] || "8123";
const SALIDA = "pruebas/salida";
mkdirSync(SALIDA, { recursive: true });
// DXF de prueba con 3 rectángulos iguales y un círculo (se separa en 2 piezas)
execFileSync("python3", ["-c", `
import ezdxf
d = ezdxf.new(); m = d.modelspace()
for i in range(3): m.add_lwpolyline([(i*200,0),(i*200+150,0),(i*200+150,80),(i*200,80)], close=True)
m.add_circle((700, 300), 60)
d.units = 4
d.saveas("${SALIDA}/varias.dxf")`]);

const resultados = [];
function ok(nombre, cond, extra = "") {
  resultados.push({ nombre, ok: !!cond, extra });
  console.log(`${cond ? "OK  " : "FALLA"} ${nombre}${extra ? " · " + extra : ""}`);
}

const servidor = spawn("python3", ["-m", "http.server", puerto, "-d", "dist"], { stdio: "ignore" });
await new Promise((r) => setTimeout(r, 1000));
const navegador = await chromium.launch({ executablePath: process.env.OPTIWEB_CHROMIUM || undefined });
const errores = [];
try {
  const contexto = await navegador.newContext({ viewport: { width: 1366, height: 768 }, acceptDownloads: true });
  const pagina = await contexto.newPage();
  pagina.on("console", (m) => m.type() === "error" && errores.push(m.text()));
  pagina.on("pageerror", (e) => errores.push(e.message));
  await pagina.goto(`http://localhost:${puerto}/?pyodide=local&workers=${workers}`);
  await pagina.screenshot({ path: `${SALIDA}/0-carga.png` });
  await pagina.waitForFunction(() => window.medicion && (window.medicion.cargado || window.medicion.error),
    null, { timeout: 300000 });
  const error = await pagina.evaluate(() => window.medicion.error);
  if (error) throw new Error("La página no cargó Python: " + error);
  ok("carga", true, JSON.stringify(await pagina.evaluate(() => window.medicion.carga.ms)) + " ms");
  await pagina.waitForSelector("#carga", { state: "hidden" });
  await pagina.screenshot({ path: `${SALIDA}/1-vacio.png` });

  // DXF con varias piezas
  await pagina.setInputFiles("#dxf", `${SALIDA}/varias.dxf`);
  await pagina.waitForFunction(() => document.querySelectorAll("#lista-piezas li").length === 2);
  const est = await pagina.textContent("#estado");
  ok("DXF con varias piezas se separa en 2", true, est);

  // Crear pieza: rectángulo con agujeros × 4
  await pagina.click("#btn-crear");
  await pagina.waitForSelector("#dialogo-crear[open] #previa svg");
  await pagina.fill('[data-param="d_ag"]', "12");
  await pagina.fill("#crear-cantidad", "4");
  await pagina.waitForTimeout(800);
  await pagina.screenshot({ path: `${SALIDA}/2-crear.png` });
  await pagina.click('#catalogo [data-figura="transicion_rect_red"]');
  await pagina.waitForTimeout(1500);
  ok("figura PRO: agregar apagado", await pagina.isDisabled("#btn-agregar-creada"));
  const imagenes = await pagina.evaluate(() => [...document.querySelectorAll("#catalogo img")].map((i) => i.naturalWidth));
  ok("imágenes del catálogo (15)", imagenes.length === 15 && imagenes.every((w) => w > 0), JSON.stringify(imagenes));
  // vista 3D de la transición, dentro de Crear pieza (en el lugar del dibujo)
  await pagina.click("#btn-3d");
  await pagina.waitForSelector("#previa-3d .p-3d canvas, #previa-3d .error-txt", { timeout: 30000 });
  await pagina.waitForTimeout(1500);
  await pagina.screenshot({ path: `${SALIDA}/2b-3d.png` });
  const en3d = await pagina.evaluate(() => ({ canvas: !!document.querySelector("#previa-3d .p-3d canvas"),
    dialogo: document.querySelector("#dialogo-crear").open, fuera: !!document.querySelector("body > .p-3d"),
    figura: document.querySelector("#previa-3d .p-3d")?.dataset.figura }));
  ok("vista 3D dentro de Crear pieza", en3d.canvas && en3d.dialogo && !en3d.fuera && en3d.figura === "transicion_rect_red", JSON.stringify(en3d));
  await pagina.fill('[data-param="h"]', "900").catch(() => {});
  await pagina.waitForTimeout(2500);
  ok("el 3D sigue al cambiar una medida", await pagina.evaluate(() => document.querySelectorAll("#previa-3d .p-3d").length === 1
    && !!document.querySelector("#previa-3d canvas")));
  await pagina.click("#btn-3d");
  ok("«Ver el desarrollo» vuelve al dibujo", await pagina.evaluate(() => document.querySelector("#previa-3d").hidden
    && !document.querySelector(".p-3d") && !!document.querySelector("#previa svg")));
  await pagina.click('#catalogo [data-figura="rectangulo"]');
  await pagina.waitForTimeout(800);
  await pagina.click("#btn-agregar-creada");
  await pagina.waitForFunction(() => document.querySelectorAll("#lista-piezas li").length === 3);
  ok("Crear pieza agrega el rectángulo", true);

  // ejemplo y cálculo
  // el enlace del ejemplo solo se ve con la lista vacía: se toca igual por código
  await pagina.evaluate(() => document.querySelector("#btn-ejemplo").click());
  await pagina.waitForFunction(() => document.querySelectorAll("#lista-piezas li").length === 4);
  await pagina.click('[data-pestana="calculo"]');
  await pagina.click('[data-nivel="1"]');
  await pagina.click("#btn-calcular");
  await pagina.waitForTimeout(3000);
  await pagina.screenshot({ path: `${SALIDA}/3-calculando.png` });
  await pagina.waitForFunction(() => window.medicion.listo || window.medicion.error_calculo, null,
    { timeout: 1500000, polling: 2000 });
  const calculo = await pagina.evaluate(() => window.medicion.calculo);
  ok("cálculo", calculo && calculo.verificadas.every(Boolean), JSON.stringify(calculo));
  await pagina.screenshot({ path: `${SALIDA}/4-resultado.png` });
  if (calculo.planchas > 1) {
    await pagina.click('#hojas-planchas [data-plancha="0"]');
    await pagina.screenshot({ path: `${SALIDA}/5-plancha1.png` });
  }

  // exportar
  const [dxf] = await Promise.all([pagina.waitForEvent("download"), pagina.click("#btn-exportar").then(() =>
    pagina.click('#menu-exportar [data-exportar="todas"]'))]);
  const rutaDxf = `${SALIDA}/${dxf.suggestedFilename()}`;
  await dxf.saveAs(rutaDxf);
  ok("exportar DXF", /\.(zip|dxf)$/.test(rutaDxf), rutaDxf);

  // guardar y abrir
  const [nesting] = await Promise.all([pagina.waitForEvent("download"), pagina.click("#btn-guardar")]);
  const rutaNesting = `${SALIDA}/${nesting.suggestedFilename()}`;
  await nesting.saveAs(rutaNesting);
  ok("guardar .nesting", readFileSync(rutaNesting).length > 1000, rutaNesting);
  await pagina.click("#btn-deshacer");
  await pagina.waitForFunction(() => document.querySelectorAll("#lista-piezas li").length === 3);
  ok("deshacer saca el último agregado", true);
  pagina.once("dialog", (d) => d.accept());
  await pagina.setInputFiles("#abrir", rutaNesting);
  await pagina.waitForFunction(() => document.querySelectorAll("#lista-piezas li").length === 4
    && document.querySelectorAll("#hojas-planchas button").length > 0, null, { timeout: 60000 });
  ok("abrir .nesting con la distribución", true, await pagina.textContent("#estado"));
  await pagina.screenshot({ path: `${SALIDA}/6-abierto.png` });
  ok("sin errores en la consola", !errores.length, errores.join(" | "));
  const medicion = await pagina.evaluate(() => window.medicion);
  writeFileSync(`${SALIDA}/navegador-${workers}.json`, JSON.stringify({ medicion, resultados }, null, 2));
} catch (e) {
  ok("recorrido completo", false, e.message);
} finally {
  await navegador.close();
  servidor.kill();
}
const fallas = resultados.filter((r) => !r.ok).length;
console.log(`${resultados.length - fallas} de ${resultados.length} OK`);
process.exit(fallas ? 1 : 0);
