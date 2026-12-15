// Capturas en un celular (iPhone 13, 390 px): la página no tiene que ser más ancha que la pantalla.
import { createRequire } from "node:module"; const { chromium, devices } = createRequire(import.meta.url)("playwright");
import { spawn } from "node:child_process";
const srv = spawn("python3", ["-m", "http.server", "8133", "-d", "/home/user/optiweb/dist"], { stdio: "ignore" });
await new Promise((r) => setTimeout(r, 800));
const b = await chromium.launch();
const ctx = await b.newContext({ ...devices["iPhone 13"] });
const p = await ctx.newPage();
p.on("pageerror", (e) => console.log("error:", e.message));
await p.goto("http://localhost:8133/#chapa");
await p.waitForSelector("#btn-ejemplo:not([disabled])", { timeout: 90000 });
await p.click("#btn-ejemplo"); await p.waitForTimeout(3000);
await p.click("#btn-calcular", { force: true }); await p.waitForTimeout(70000);
await p.screenshot({ path: "pruebas/salida/movil-chapa-calc.png", fullPage: true });
await p.click("#btn-crear"); await p.waitForTimeout(5000);
await p.screenshot({ path: "pruebas/salida/movil-crear.png" });
await p.keyboard.press("Escape"); await p.waitForTimeout(500);
for (const m of ["guillotina", "escaleras", "tolvas"]) {
  await p.goto(`http://localhost:8133/#${m}`); await p.waitForTimeout(12000);
  const g = await p.$(`main[data-modulo="${m}"] .h-gal-modelo`);
  if (g) { await p.screenshot({ path: `pruebas/salida/movil-${m}-galeria.png` }); await g.click({ force: true }); await p.waitForTimeout(2500); }
  console.log(m, await p.evaluate(() => [document.documentElement.scrollWidth, innerWidth]));
  await p.screenshot({ path: `pruebas/salida/movil-${m}.png`, fullPage: true });
}
await b.close(); srv.kill(); process.exit(0);
