// Recorrido de los módulos (barras, guillotina, portones, escaleras, tolvas, foto) en Chromium (Playwright).
//   python herramientas/armar.py --pyodide-local
//   node pruebas/prueba_modulos.mjs [módulos separados por coma] [puerto]
import { spawn } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const pedidos = (process.argv[2] || "barras,guillotina,portones,escaleras,tolvas,foto").split(",");
const puerto = process.argv[3] || "8125";
const SALIDA = "pruebas/salida";
mkdirSync(SALIDA, { recursive: true });
const resultados = [];
function ok(nombre, cond, extra = "") {
  resultados.push({ nombre, ok: !!cond });
  console.log(`${cond ? "OK  " : "FALLA"} ${nombre}${extra ? " · " + extra : ""}`);
}

async function bajar(pagina, accion) {
  const [d] = await Promise.all([pagina.waitForEvent("download", { timeout: 120000 }), accion()]);
  const ruta = `${SALIDA}/${d.suggestedFilename()}`;
  await d.saveAs(ruta);
  return ruta;
}
const esPdf = (ruta) => readFileSync(ruta).subarray(0, 5).toString() === "%PDF-";
const barraDe = (m) => `.acciones-modulo[data-modulo="${m}"]`;

export const PRUEBAS = {
  async barras(p) {
    const raiz = 'main[data-modulo="barras"]';
    await p.waitForSelector(`${raiz} .m-tarjeta`, { timeout: 120000 });
    ok("barras: calcula al abrir", (await p.textContent(`${raiz} .m-tarjeta b`)) !== "");
    await p.click(`${raiz} [data-a=agregar]`);
    await p.fill(`${raiz} tbody tr:last-child [data-f="0"]`, "2500");
    await p.fill(`${raiz} tbody tr:last-child [data-f="1"]`, "4");
    await p.waitForTimeout(1500);
    const n = await p.textContent(`${raiz} .m-tarjeta b`);
    ok("barras: pieza nueva recalcula", Number(n) >= 3, n + " barras");
    await p.screenshot({ path: `${SALIDA}/m-barras.png` });
    const pdf = await bajar(p, () => p.click(`${barraDe("barras")} button.accion`));
    ok("barras: PDF", esPdf(pdf), pdf);
    const nest = await bajar(p, () => p.click(`${barraDe("barras")} button:text("Guardar .nesting")`));
    ok("barras: guardar .nesting", readFileSync(nest).length > 100, nest);
    await p.click(`${barraDe("barras")} button:text("Nuevo")`);
    await p.setInputFiles(`${barraDe("barras")} input[type=file]`, nest);
    await p.waitForTimeout(1500);
    const filas = (await p.$$(`${raiz} .m-filas tbody tr`)).length;
    ok("barras: abrir .nesting", filas === 4, `${filas} filas · ${await p.textContent("#estado")}`);
  },

  async guillotina(p) {
    const raiz = 'main[data-modulo="guillotina"]';
    await p.waitForSelector(`${raiz} .m-tarjeta`, { timeout: 120000 });
    ok("guillotina: calcula al abrir", (await p.textContent(`${raiz} .m-tarjeta b`)) === "1");
    const cortes = (await p.$$(`${raiz} .cortes-g li`)).length;
    const rects = (await p.$$(`${raiz} .dibujo-g rect`)).length;
    ok("guillotina: dibuja la plancha y los cortes", cortes > 3 && rects > 10, `${rects} rectángulos · ${cortes} cortes`);
    await p.fill(`${raiz} tbody tr:first-child [data-f="2"]`, "20");
    await p.waitForTimeout(6000);
    const n = await p.textContent(`${raiz} .m-tarjeta b`);
    ok("guillotina: más piezas, más planchas", Number(n) >= 2, n + " planchas");
    await p.click(`${raiz} .planchas-g button:nth-child(2)`);
    ok("guillotina: elegir otra plancha", await p.getAttribute(`${raiz} .planchas-g button:nth-child(2)`, "aria-selected") === "true");
    await p.screenshot({ path: `${SALIDA}/m-guillotina.png` });
    const pdf = await bajar(p, () => p.click(`${barraDe("guillotina")} button.accion`));
    ok("guillotina: PDF", esPdf(pdf), pdf);
    const nest = await bajar(p, () => p.click(`${barraDe("guillotina")} button:text("Guardar .nesting")`));
    await p.click(`${barraDe("guillotina")} button:text("Nuevo")`);
    await p.setInputFiles(`${barraDe("guillotina")} input[type=file]`, nest);
    await p.waitForTimeout(6000);
    const filas = (await p.$$(`${raiz} .m-filas tbody tr`)).length;
    const cant = await p.inputValue(`${raiz} tbody tr:first-child [data-f="2"]`);
    ok("guillotina: guardar y abrir .nesting", filas === 3 && cant === "20", `${filas} filas, 1.ª con ${cant}`);
  },
};

const servidor = spawn("python3", ["-m", "http.server", puerto, "-d", "dist"], { stdio: "ignore" });
await new Promise((r) => setTimeout(r, 1000));
const navegador = await chromium.launch({ executablePath: process.env.OPTIWEB_CHROMIUM || undefined });
const errores = [];
try {
  const contexto = await navegador.newContext({ viewport: { width: 1366, height: 768 }, acceptDownloads: true });
  const p = await contexto.newPage();
  p.on("console", (m) => m.type() === "error" && errores.push(m.text()));
  p.on("pageerror", (e) => errores.push(e.message));
  await p.goto(`http://localhost:${puerto}/?pyodide=local&workers=1`);
  await p.waitForFunction(() => window.medicion?.cargado, null, { timeout: 300000 });
  for (const m of pedidos) {
    if (!PRUEBAS[m]) continue;
    await p.evaluate((m) => { location.hash = m; }, m);
    try { await PRUEBAS[m](p); } catch (e) {
      ok(`${m}: recorrido`, false, e.message.split("\n")[0]);
      await p.screenshot({ path: `${SALIDA}/m-${m}-falla.png` });
    }
  }
  ok("sin errores en la consola", !errores.length, errores.join(" | "));
} finally {
  await navegador.close();
  servidor.kill();
}
const bien = resultados.filter((r) => r.ok).length;
console.log(`${bien} de ${resultados.length} OK`);
process.exit(bien === resultados.length ? 0 : 1);
