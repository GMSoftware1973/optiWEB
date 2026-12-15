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

async function bajar(pagina, accion, espera = 120000) {
  const [d] = await Promise.all([pagina.waitForEvent("download", { timeout: espera }), accion()]);
  const ruta = `${SALIDA}/${d.suggestedFilename()}`;
  await d.saveAs(ruta);
  return ruta;
}
const esPdf = (ruta) => readFileSync(ruta).subarray(0, 5).toString() === "%PDF-";
const barraDe = (m) => `.acciones-modulo[data-modulo="${m}"]`;


// Abre la sección del panel izquierdo (íconos de abajo) que tiene ese elemento.
async function irA(p, raiz, sel) {
  await p.$eval(`${raiz} ${sel}`, (e) => {
    const tab = e.closest(".h-sec")?.dataset.tab;
    if (tab) e.closest(".h-panel").querySelector(`.h-secciones [data-sec="${tab}"]`).click();
  });
}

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

  async portones(p) {
    const raiz = 'main[data-modulo="portones"]';
    await p.waitForSelector(`${raiz} .m-tarjeta`, { timeout: 120000 });
    await p.waitForSelector(`${raiz} .h-galeria:not([hidden]) .h-gal-modelo img`);
    const tiles = await p.$$eval(`${raiz} .h-secciones button:not([hidden])`, (bs) => bs.map((b) => b.title));
    const abiertas = (await p.$$(`${raiz} .h-sec:not([hidden])`)).length;
    ok("portones: secciones con íconos abajo, una abierta arriba", tiles.length >= 6 && abiertas >= 1 && await p.isHidden(`${raiz} input[data-t="corte"]`), tiles.join(" · "));
    ok("portones: abre con la galería de modelos", (await p.$$(`${raiz} .h-gal-modelo`)).length >= 10);
    await p.screenshot({ path: `${SALIDA}/m-portones-galeria.png` });
    await p.click(`${raiz} [data-modelo="barrotes_doble"]`);
    await p.waitForSelector(`${raiz} .h-galeria[hidden]`, { state: "attached" });
    await p.waitForTimeout(1500);
    const modelo = await p.textContent(`${raiz} .h-modelo`);
    ok("portones: modelo elegido", /travesaño doble/.test(modelo), modelo.trim());
    const polis = (await p.$$(`${raiz} .h-dibujo polygon`)).length;
    ok("portones: dibuja la elevación", polis > 20, `${polis} piezas`);
    await irA(p, raiz, '[data-fila="franja"]');
    ok("portones: campos del doble a la vista", await p.isVisible(`${raiz} [data-fila="franja"]`) && !(await p.isVisible(`${raiz} [data-fila="n_trav"]`)));
    // cambiar a reja de ventana: aparecen «sobresale» y la nota de la reja
    await irA(p, raiz, '[data-tarjeta="reja_ventana"]');
    await p.click(`${raiz} [data-tarjeta="reja_ventana"]`);
    await p.waitForTimeout(1500);
    await irA(p, raiz, '[data-fila="sob_lat"]');
    ok("portones: reja de ventana muestra lo que sobresale", await p.isVisible(`${raiz} [data-fila="sob_lat"]`));
    await irA(p, raiz, '[data-tarjeta="batiente_2"]');
    await p.click(`${raiz} [data-tarjeta="batiente_2"]`);
    await p.waitForTimeout(1200);
    await irA(p, raiz, 'input[data-k="ancho"]');
    await p.fill(`${raiz} input[data-k="ancho"]`, "3500");
    await p.waitForTimeout(1500);
    const piezas = await p.textContent(`${raiz} .m-tarjeta b`);
    ok("portones: cambia el ancho y recalcula", Number(piezas) > 0, piezas + " piezas");
    await p.check(`${raiz} [data-t="cotas"]`);
    await p.waitForTimeout(1500);
    ok("portones: cotas", (await p.$$(`${raiz} .h-dibujo text`)).length > 10);
    await p.screenshot({ path: `${SALIDA}/m-portones.png` });
    await p.click(`${raiz} [data-p="lista"]`);
    const filas = (await p.$$(`${raiz} .h-lista tbody tr`)).length;
    ok("portones: lista de corte", filas >= 3, `${filas} marcas`);
    await p.click(`${raiz} [data-p="barras"]`);
    ok("portones: barras por perfil", (await p.$$(`${raiz} [data-pp="barras"] h4`)).length >= 2);
    await p.click(`${raiz} [data-p="3d"]`);
    await p.waitForSelector(`${raiz} .h-3d canvas`, { timeout: 60000 });
    ok("portones: 3D en la pestaña", true);
    await p.waitForTimeout(1500);
    await p.screenshot({ path: `${SALIDA}/m-portones-3d.png` });
    await p.click(`${raiz} [data-p="dibujo"]`);
    await irA(p, raiz, '[data-a="duplicar"]');
    await p.click(`${raiz} [data-a="duplicar"]`);
    await p.waitForTimeout(1500);
    ok("portones: duplicar ítem", (await p.$$(`${raiz} .h-items li`)).length === 2);
    const pdf = await bajar(p, () => p.click(`${barraDe("portones")} button.accion`));
    ok("portones: PDF", esPdf(pdf), pdf);
    const dxf = await bajar(p, () => p.click(`${barraDe("portones")} button:text("DXF de las vistas")`));
    ok("portones: DXF", readFileSync(dxf).toString().includes("SECTION"), dxf);
    const nest = await bajar(p, () => p.click(`${barraDe("portones")} button:text("Guardar .nesting")`));
    await p.click(`${barraDe("portones")} button:text("Nuevo")`);
    await p.waitForTimeout(1000);
    await p.click(`${raiz} [data-a="cerrar-galeria"]`);
    await p.setInputFiles(`${barraDe("portones")} input[type=file]`, nest);
    await p.waitForTimeout(2500);
    const items = (await p.$$(`${raiz} .h-items li`)).length;
    const ancho = await p.inputValue(`${raiz} input[data-k="ancho"]`);
    ok("portones: guardar y abrir .nesting", items === 2 && ancho === "3500", `${items} ítems, ancho ${ancho}`);
  },
  async tolvas(p) {
    const raiz = 'main[data-modulo="tolvas"]';
    await p.waitForSelector(`${raiz} .m-tarjeta`, { timeout: 120000 });
    await p.waitForSelector(`${raiz} .h-galeria:not([hidden]) .h-gal-modelo img`);
    ok("tolvas: abre con la galería (2 modelos)", (await p.$$(`${raiz} .h-gal-modelo`)).length === 2);
    await p.click(`${raiz} [data-modelo="rect"]`);
    await p.waitForTimeout(1500);
    const figs = (await p.$$(`${raiz} .h-dibujo figure`)).length;
    ok("tolvas: vista frontal y planta", figs === 2, `${figs} vistas`);
    const cap = await p.textContent(`${raiz} .m-tarjeta b`);
    ok("tolvas: capacidad 1.000 l", /1\.000 l/.test(cap), cap);
    ok("tolvas: cotas de entrada", (await p.$$(`${raiz} .h-dibujo text`)).length > 6);
    await irA(p, raiz, '[data-fila="ang_esquinas"]');
    ok("tolvas: casilla de esquinas en la rectangular", await p.isVisible(`${raiz} [data-fila="ang_esquinas"]`));
    const antes = await p.textContent(raiz);
    await p.check(`${raiz} input[data-k="ang_esquinas"]`);
    await p.waitForTimeout(1500);
    const despues = await p.textContent(raiz);
    ok("tolvas: con esquinas ya no avisa los 35,3°", /35,3°/.test(antes) && !/Activá «Cumplir/.test(despues));
    await p.screenshot({ path: `${SALIDA}/m-tolvas.png` });
    await irA(p, raiz, '[data-a="galeria"]');
    await p.click(`${raiz} [data-a="galeria"]`);
    await p.click(`${raiz} [data-modelo="circ"]`);
    await p.waitForTimeout(1500);
    const oculto = (k) => p.$eval(`${raiz} [data-fila="${k}"]`, (e) => e.hidden);
    ok("tolvas: circular muestra boca Ø y no los lados", !(await oculto("boca_d")) && (await oculto("lado_a")));
    await p.click(`${raiz} [data-p="extra"]`);
    const ch = (await p.$$(`${raiz} .h-chapas tbody tr`)).length;
    ok("tolvas: pestaña Chapas", ch >= 2, `${ch} chapas`);
    await p.screenshot({ path: `${SALIDA}/m-tolvas-chapas.png` });
    await p.click(`${raiz} [data-p="3d"]`);
    await p.waitForSelector(`${raiz} .h-3d canvas`, { timeout: 60000 });
    await p.waitForTimeout(1500);
    ok("tolvas: 3D en la pestaña", true);
    await p.screenshot({ path: `${SALIDA}/m-tolvas-3d.png` });
    await p.click(`${raiz} [data-p="dibujo"]`);
    const pdf = await bajar(p, () => p.click(`${barraDe("tolvas")} button.accion`));
    ok("tolvas: PDF", esPdf(pdf), pdf);
    const dxf = await bajar(p, () => p.click(`${barraDe("tolvas")} button:text("Chapas al nesting")`));
    ok("tolvas: DXF de las chapas", readFileSync(dxf).toString().includes("SECTION"), dxf);
    const nest = await bajar(p, () => p.click(`${barraDe("tolvas")} button:text("Guardar .nesting")`));
    await p.click(`${barraDe("tolvas")} button:text("Nuevo")`);
    await p.waitForTimeout(1000);
    await p.click(`${raiz} [data-a="cerrar-galeria"]`);
    await p.setInputFiles(`${barraDe("tolvas")} input[type=file]`, nest);
    await p.waitForTimeout(2500);
    ok("tolvas: guardar y abrir .nesting", !(await p.$eval(`${raiz} [data-fila="boca_d"]`, (e) => e.hidden)));
  },
  async escaleras(p) {
    const raiz = 'main[data-modulo="escaleras"]';
    const oculto = (k) => p.$eval(`${raiz} [data-fila="${k}"]`, (e) => e.hidden);
    await p.waitForSelector(`${raiz} .m-tarjeta`, { timeout: 120000 });
    await p.waitForSelector(`${raiz} .h-galeria:not([hidden]) .h-gal-modelo img`);
    ok("escaleras: abre con la galería (4 tipos)", (await p.$$(`${raiz} .h-gal-modelo`)).length === 4);
    await p.click(`${raiz} [data-modelo="recta"]`);
    await p.waitForTimeout(1500);
    const figs = (await p.$$(`${raiz} .h-dibujo figure`)).length;
    ok("escaleras: vista lateral y planta", figs === 2, `${figs} vistas`);
    const polis = (await p.$$(`${raiz} .h-dibujo polygon`)).length;
    ok("escaleras: dibuja la recta", polis > 30, `${polis} piezas`);
    ok("escaleras: recta sin campos del descanso", (await oculto("ojo")) && !(await oculto("largo_max")));
    await irA(p, raiz, '[data-tarjeta="l"]');
    await p.click(`${raiz} [data-tarjeta="l"]`);
    await p.waitForTimeout(1500);
    ok("escaleras: en L aparece «Gira hacia»", !(await oculto("giro")) && (await oculto("largo_max")));
    await irA(p, raiz, 'select[data-k="zanca"]');
    await p.selectOption(`${raiz} select[data-k="zanca"]`, "chapa");
    await p.waitForTimeout(1500);
    const sinError = !/elegí el perfil del marco/.test(await p.textContent(raiz));
    ok("escaleras: larguero de chapa con descanso calcula solo", sinError && !(await oculto("esp_zanca")) && (await oculto("perfil_escuadra")));
    await p.screenshot({ path: `${SALIDA}/m-escaleras.png` });
    await p.click(`${raiz} [data-p="extra"]`);
    const ch = (await p.$$(`${raiz} .h-chapas tbody tr`)).length;
    ok("escaleras: pestaña Chapas", ch >= 3, `${ch} chapas`);
    await p.click(`${raiz} [data-p="lista"]`);
    ok("escaleras: lista de corte", (await p.$$(`${raiz} .h-lista tbody tr`)).length >= 2);
    await p.click(`${raiz} [data-p="3d"]`);
    await p.waitForSelector(`${raiz} .h-3d canvas`, { timeout: 60000 });
    await p.waitForTimeout(1500);
    ok("escaleras: 3D en la pestaña", true);
    await p.screenshot({ path: `${SALIDA}/m-escaleras-3d.png` });
    await p.click(`${raiz} [data-p="dibujo"]`);
    const pdf = await bajar(p, () => p.click(`${barraDe("escaleras")} button.accion`));
    ok("escaleras: PDF", esPdf(pdf), pdf);
    const dxf = await bajar(p, () => p.click(`${barraDe("escaleras")} button:text("DXF de las vistas")`));
    ok("escaleras: DXF de las vistas", readFileSync(dxf).toString().includes("SECTION"), dxf);
    const nch = await bajar(p, () => p.click(`${barraDe("escaleras")} button:text("Chapas al nesting")`));
    ok("escaleras: chapas al nesting", /\.(dxf|zip)$/.test(nch), nch);
    const nest = await bajar(p, () => p.click(`${barraDe("escaleras")} button:text("Guardar .nesting")`));
    await p.click(`${barraDe("escaleras")} button:text("Nuevo")`);
    await p.waitForTimeout(1000);
    await p.click(`${raiz} [data-a="cerrar-galeria"]`);
    await p.setInputFiles(`${barraDe("escaleras")} input[type=file]`, nest);
    await p.waitForTimeout(2500);
    ok("escaleras: guardar y abrir .nesting", !(await oculto("giro")) && !(await oculto("esp_zanca")));
  },
  async foto(p) {
    const raiz = 'main[data-modulo="foto"]';
    await p.waitForSelector(`${raiz} .f-abrir`, { timeout: 120000 });
    ok("foto: abre la pantalla", true);
    await p.click(`${raiz} summary:text("Hoja de calibración")`);
    const hojaPdf = await bajar(p, () => p.click(`${raiz} [data-a="hoja"]`), 180000);
    ok("foto: hoja de calibración en PDF", esPdf(hojaPdf), hojaPdf);
    const t0 = Date.now();
    await p.setInputFiles(`${raiz} .f-abrir input`, "pruebas/fotos/placa_a4.jpg");
    await p.waitForSelector(`${raiz} .f-svg polyline`, { timeout: 180000 });
    const t = (Date.now() - t0) / 1000;
    const pieza = await p.textContent(`${raiz} .m-tarjeta b`);
    ok("foto: detecta la placa de 150 × 100", /^150,\d+ × 100,\d+ mm$/.test(pieza.trim()), `${pieza.trim()} en ${t.toFixed(1)} s`);
    const aguj = await p.textContent(`${raiz} .m-tarjeta:nth-child(2) b`);
    ok("foto: 3 agujeros", aguj.trim() === "3", aguj);
    ok("foto: hoja A4 reconocida", /Hoja A4 \(reconocida\)/.test(await p.textContent(`${raiz} .f-camara`)));
    await p.screenshot({ path: `${SALIDA}/m-foto.png` });
    await p.fill(`${raiz} input[data-c="tol"]`, "0.8");
    await p.$eval(`${raiz} input[data-c="tol"]`, (e) => { e.value = "0.8"; e.dispatchEvent(new Event("input", { bubbles: true })); });
    await p.waitForTimeout(1500);
    ok("foto: recalcula al mover la tolerancia", /0,8 mm/.test(await p.textContent(`${raiz} [data-v="tol"]`)));
    await p.click(`${raiz} [data-vista="mascara"]`);
    await p.waitForSelector(`${raiz} .f-svg image`);
    ok("foto: vista de la máscara", (await p.getAttribute(`${raiz} .f-svg image`, "href")).startsWith("data:image/jpeg"));
    await p.click(`${raiz} [data-vista="dxf"]`);
    ok("foto: vista del contorno DXF", (await p.$$(`${raiz} .f-svg path`)).length === 1);
    await p.click(`${raiz} [data-vista="superpuesta"]`);
    const dxf = await bajar(p, () => p.click(`${barraDe("foto")} button.accion`));
    ok("foto: DXF", readFileSync(dxf).toString().includes("SECTION"), dxf);
    await p.fill(`${raiz} input[data-c="cantidad"]`, "4");
    await p.click(`${raiz} [data-a="agregar"]`);
    await p.waitForTimeout(1500);
    await p.evaluate(() => { location.hash = ""; });
    await p.waitForTimeout(800);
    const lista = await p.textContent("#lista-piezas").catch(() => "");
    ok("foto: la pieza pasa a Chapa y nesting", /placa_a4/.test(lista), lista.slice(0, 80));
    await p.evaluate(() => { location.hash = "foto"; });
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
  ok("sin errores en la consola", !errores.length, [...new Set(errores)].slice(0, 5).join(" | "));
} finally {
  await navegador.close();
  servidor.kill();
}
const bien = resultados.filter((r) => r.ok).length;
console.log(`${bien} de ${resultados.length} OK`);
process.exit(bien === resultados.length ? 0 : 1);
