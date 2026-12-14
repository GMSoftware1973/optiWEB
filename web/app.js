// optiWEB · Fase 0: el nesting de optiMAX en el navegador, repartido entre varios Web Workers con Pyodide.

const $ = (s) => document.querySelector(s);
const consulta = new URLSearchParams(location.search);
const registro = (t) => { $("#registro").textContent += t + "\n"; };

class Trabajador {
  constructor(n) {
    this.n = n;
    this.pendientes = new Map();
    this.sig = 0;
    const w = new URL("worker.js", location.href);
    if (consulta.get("pyodide")) w.searchParams.set("pyodide", consulta.get("pyodide"));
    this.w = new Worker(w, { type: "module" });
    this.w.onmessage = ({ data }) => {
      const p = this.pendientes.get(data.id);
      this.pendientes.delete(data.id);
      data.error ? p.no(new Error(data.error)) : p.si(data.resultado);
    };
  }
  pedir(op, ...args) {
    const id = this.sig++;
    return new Promise((si, no) => { this.pendientes.set(id, { si, no }); this.w.postMessage({ id, op, args }); });
  }
}

const nucleos = navigator.hardwareConcurrency || 2;
$("#nucleos").textContent = `(este equipo tiene ${nucleos} núcleos)`;
$("#workers").value = consulta.get("workers") || Math.max(1, nucleos - 1);

let trabajadores = [];
const medicion = { nucleos };
window.medicion = medicion;

async function cargar(n) {
  const t0 = performance.now();
  trabajadores.forEach((t) => t.w.terminate());
  trabajadores = Array.from({ length: n }, (_, i) => new Trabajador(i));
  const tiempos = await Promise.all(trabajadores.map((t) => t.pedir("iniciar")));
  medicion.carga = { workers: n, ms: Math.round(performance.now() - t0), por_worker: tiempos };
  registro(`Python listo en ${n} workers: ${(medicion.carga.ms / 1000).toFixed(1)} s ` +
    `(Pyodide ${tiempos[0].pyodide} ms, librerías ${tiempos[0].librerias} ms, motor ${tiempos[0].motor} ms)`);
}

async function calcular() {
  const n = Number($("#workers").value);
  $("#calcular").disabled = true;
  if (trabajadores.length !== n) await cargar(n);
  const pedido = { ejemplo: "tapa_ciclon", cantidad: Number($("#cantidad").value), ancho: 1000, alto: 2000,
                   borde: 7, sep: 5, rot_paso: 5, res: 4, pasadas: 24, tmax: 600 };
  const t0 = performance.now();
  const [w0, ...resto] = trabajadores;
  const plan = await w0.pedir("armar_plan", pedido);
  await Promise.all(resto.map((t) => t.pedir("cargar_plan", plan.datos)));
  const tPlan = performance.now() - t0;
  registro(`Plan: ${plan.info.trabajos} pasadas (${plan.info.pares} con pares 180°) en ${(tPlan / 1000).toFixed(1)} s`);
  const cola = [...Array(plan.info.trabajos).keys()];
  const resultados = [];
  const msPasadas = [];
  let hechas = 0;
  await Promise.all(trabajadores.map(async (t) => {
    while (cola.length) {
      const i = cola.shift();
      const r = await t.pedir("correr", i);
      resultados.push(r.datos);
      msPasadas.push(r.ms);
      $("#calcular").textContent = `Calculando… ${++hechas} de ${plan.info.trabajos}`;
    }
  }));
  const tPasadas = performance.now() - t0 - tPlan;
  const res = await w0.pedir("elegir", resultados);
  const total = performance.now() - t0;
  Object.assign(medicion, {
    pedido, plan: plan.info, segundos: +(total / 1000).toFixed(2), segundos_plan: +(tPlan / 1000).toFixed(2),
    segundos_pasadas: +(tPasadas / 1000).toFixed(2),
    pasada_media: +(msPasadas.reduce((a, b) => a + b, 0) / msPasadas.length / 1000).toFixed(3),
    resultado: { ...res, dibujo: undefined },
  });
  registro(`Resultado: ${res.planchas} planchas ${JSON.stringify(res.por_plancha)}, ` +
    `aprovechamiento ${res.aprovechamiento.join(" / ")} %, ganó «${res.gano}»`);
  registro(`Tiempo: ${medicion.segundos} s (pasada media ${medicion.pasada_media} s); ` +
    `verificación ${res.verificacion.every(Boolean) ? "OK" : "FALLA"}`);
  dibujar(res.dibujo);
  medicion.listo = true;
  $("#calcular").textContent = "Calcular de nuevo";
  $("#calcular").disabled = false;
}

function dibujar({ ancho, alto, planchas }) {
  const esc = 260 / ancho;
  $("#planchas").innerHTML = planchas.map((polis) => {
    const d = polis.map((p) => "M" + p.map(([x, y]) => `${(x * esc).toFixed(1)},${((alto - y) * esc).toFixed(1)}`)
      .join("L") + "Z").join("");
    return `<svg width="${ancho * esc}" height="${alto * esc}"><rect width="100%" height="100%" fill="none" ` +
      `stroke="#888"/><path d="${d}" fill="#2a72d6" fill-opacity=".35" stroke="#1e4f99" stroke-width=".6"/></svg>`;
  }).join("");
}

$("#calcular").onclick = calcular;
cargar(Number($("#workers").value))
  .then(() => { $("#calcular").disabled = false; $("#calcular").textContent = "Calcular"; medicion.cargado = true; })
  .catch((e) => { registro("Error al cargar: " + e.message); medicion.error = e.message; });
