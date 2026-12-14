// Fase 0: abre la página en Chromium (Playwright), calcula la tapa de ciclón ×100 y guarda la medición.
//   python herramientas/armar.py --pyodide-local
//   node pruebas/prueba_navegador.mjs [workers] [puerto]
// Sirve dist/ con un servidor propio (python -m http.server) y deja pruebas/salida/navegador-<workers>.json.
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const workers = process.argv[2] || "3";
const puerto = process.argv[3] || "8123";
const servidor = spawn("python3", ["-m", "http.server", puerto, "-d", "dist"], { stdio: "ignore" });
await new Promise((r) => setTimeout(r, 1000));
const navegador = await chromium.launch({ executablePath: process.env.OPTIWEB_CHROMIUM || undefined });
try {
  const pagina = await navegador.newPage();
  pagina.on("console", (m) => m.type() === "error" && console.log("consola:", m.text()));
  pagina.on("pageerror", (e) => console.log("error:", e.message));
  await pagina.goto(`http://localhost:${puerto}/?pyodide=local&workers=${workers}`);
  await pagina.waitForFunction(() => window.medicion && (window.medicion.cargado || window.medicion.error),
    null, { timeout: 300000 });
  const error = await pagina.evaluate(() => window.medicion.error);
  if (error) throw new Error("La página no cargó Python: " + error);
  await pagina.click("#calcular");
  await pagina.waitForFunction(() => window.medicion.listo, null, { timeout: 1500000, polling: 2000 });
  const medicion = await pagina.evaluate(() => window.medicion);
  console.log(JSON.stringify(medicion, null, 1));
  mkdirSync("pruebas/salida", { recursive: true });
  writeFileSync(`pruebas/salida/navegador-${workers}.json`, JSON.stringify(medicion, null, 2));
  await pagina.screenshot({ path: `pruebas/salida/navegador-${workers}.png`, fullPage: true });
} finally {
  await navegador.close();
  servidor.kill();
}
