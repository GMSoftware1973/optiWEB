// optiWEB · Chapa y nesting: el trabajo de chapa de optiMAX en el navegador.
// El motor (Python, Pyodide) corre en varios Web Workers; el 0 guarda el trabajo y los demás solo calculan pasadas.

const VERSION = "__VERSION__";
const $ = (s, raiz = document) => raiz.querySelector(s);
const $$ = (s, raiz = document) => [...raiz.querySelectorAll(s)];
const consulta = new URLSearchParams(location.search);
const coma = (n, dec = 1) => Number(n).toLocaleString("es-AR", { maximumFractionDigits: dec });
const segundos = (ms) => coma(ms / 1000, 1) + " s";

// Lo que el escritorio define en la ventana (NIVELES, ROT, EMP de OPTIMAX2027/nesting.py)
const NIVELES = [
  { nombre: "Rápido", desc: "8 órdenes · hasta 20 s", tmax: 20 },
  { nombre: "Normal", desc: "24 órdenes · hasta 1 min", tmax: 60 },
  { nombre: "Profundo", desc: "48 órdenes y afina los 3 mejores · hasta 3 min", tmax: 180, pro: true },
  { nombre: "Máximo", desc: "96 órdenes y afina los 6 mejores · hasta 10 min", tmax: 600, pro: true },
];
const ROT = ["Sin rotar", "0° / 180°", "Cada 90°", "Cada 45°", "Cada 15°", "Libre (5°)"];
const EMP = ["Automático", "Hacia abajo", "Hacia la izquierda"];
// Cada pasada tarda unas 2,5 veces más que en el escritorio (Fase 0): en la web el tope de tiempo es el doble
const FACTOR_TIEMPO_WEB = 2;
const COLORES = ["#4f8fe6", "#e0a537", "#45b380", "#c867c6", "#e06a55", "#5bbfd0", "#a3b13d", "#8f7be0",
  "#d98aa8", "#7aa1b8"];

const opciones = { W: 1000, H: 2000, borde: 10, sep: 3, sob_min: 100, rot: "Cada 90°", emp: "Automático",
  aguj: false, nivel: 1 };

// ---------------------------------------------------------------- workers
class Trabajador {
  constructor(n, alPaso) {
    this.n = n;
    this.pendientes = new Map();
    this.sig = 0;
    const w = new URL("worker.js", location.href);
    w.searchParams.set("v", VERSION);
    if (consulta.get("pyodide")) w.searchParams.set("pyodide", consulta.get("pyodide"));
    this.w = new Worker(w, { type: "module" });
    this.w.onmessage = ({ data }) => {
      if (data.tipo === "paso") return alPaso && alPaso(this.n, data.paso);
      const p = this.pendientes.get(data.id);
      this.pendientes.delete(data.id);
      if (data.error) {
        const e = new Error(data.error);
        e.detalle = data.detalle;
        p.no(e);
      } else p.si(data.resultado);
    };
    this.w.onerror = (e) => alPaso && alPaso(this.n, "error", e.message);
  }
  pedir(op, ...args) {
    const id = this.sig++;
    return new Promise((si, no) => { this.pendientes.set(id, { si, no }); this.w.postMessage({ id, op, args }); });
  }
}

// En equipos con hyperthreading, más workers que núcleos físicos no rinde: las pasadas se pisan la memoria
// (medido: i7 de 16 hilos con 15 workers, cada pasada tardó el doble que con 3). Por defecto, la mitad de los hilos.
const hilos = navigator.hardwareConcurrency || 2;
const nWorkers = Math.max(1, Math.min(16, Number(consulta.get("workers")) || Math.floor(hilos / 2) || 1));
let trabajadores = [];
let w0 = null;
const medicion = { hilos, workers: nWorkers, version: VERSION };
window.medicion = medicion;

// ---------------------------------------------------------------- estado de la página
let trabajo = { piezas: [], unidades: 0, deshacer: false, rehacer: false, resultado_vigente: false };
let resultado = null;            // última distribución (planchas, dibujo)
let planchaVista = -1;           // -1 = todas
let calculando = null;           // { detener: bool }
let ocupado = false;

function estado(texto, error = false) {
  const e = $("#estado");
  e.textContent = texto;
  e.classList.toggle("error", error);
}

function avisoError(e, prefijo = "") {
  console.error(e.detalle || e);
  estado(prefijo + e.message, true);
}

async function pedir(op, ...args) {
  return w0.pedir(op, ...args);
}

function ponerTrabajo(t) {
  trabajo = t;
  const listo = !!w0 && !ocupado;
  $("#btn-deshacer").disabled = !listo || !t.deshacer || !!calculando;
  $("#btn-rehacer").disabled = !listo || !t.rehacer || !!calculando;
  $("#btn-guardar").disabled = !listo || !t.piezas.length;
  $("#btn-calcular").disabled = !listo || !t.unidades;
  pintarPiezas();
  pintarDatos();
}

// ---------------------------------------------------------------- piezas
function miniatura(p, color, lado = 46) {
  const m = Math.max(p.ancho, p.alto) || 1;
  const pad = m * 0.06;
  return `<svg viewBox="${-pad} ${-pad} ${p.ancho + 2 * pad} ${p.alto + 2 * pad}" width="${lado}" height="${lado}">` +
    `<g transform="translate(0 ${p.alto}) scale(1 -1)"><path d="${p.dibujo}" fill="${color}" fill-opacity=".55" ` +
    `fill-rule="evenodd" stroke="${color}" stroke-width="${m / 90}"/></g></svg>`;
}

function colorPieza(id) {
  return COLORES[(id - 1) % COLORES.length];
}

function pintarPiezas() {
  const lista = $("#lista-piezas");
  const t = trabajo;
  $("#sin-piezas").hidden = t.piezas.length > 0;
  $("#resumen-piezas").textContent = t.piezas.length
    ? `${t.piezas.length} ${t.piezas.length === 1 ? "tipo" : "tipos"} · ${t.unidades} ${t.unidades === 1 ? "unidad" : "unidades"}`
    : "";
  lista.replaceChildren(...t.piezas.map((p) => {
    const li = document.createElement("li");
    li.dataset.id = p.id;
    li.innerHTML = `${miniatura(p, colorPieza(p.id))}<div class="info"><strong title="${escapar(p.nombre)}">` +
      `${escapar(p.nombre)}</strong><small>${coma(p.ancho)} × ${coma(p.alto)} mm${p.aviso ? " · ⚠" : ""}</small>` +
      `<div class="numero cantidad"><div class="control"><button data-accion="menos" aria-label="Menos">−</button>` +
      `<input type="text" inputmode="numeric" value="${p.cantidad}" aria-label="Cantidad">` +
      `<button data-accion="mas" aria-label="Más">+</button></div></div></div>` +
      `<div class="acciones-pieza"><button data-accion="duplicar" class="icono-chico" title="Duplicar">⧉</button>` +
      `<button data-accion="quitar" class="icono-chico" title="Quitar">✕</button></div>`;
    if (p.aviso) li.title = p.aviso;
    return li;
  }));
}

function escapar(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

async function operar(op, ...args) {
  if (ocupado || calculando) return null;
  try {
    const r = await pedir(op, ...args);
    return r;
  } catch (e) {
    avisoError(e);
    return null;
  }
}

$("#lista-piezas").addEventListener("click", async (ev) => {
  const b = ev.target.closest("button[data-accion]");
  if (!b) return;
  const li = b.closest("li");
  const id = Number(li.dataset.id);
  const p = trabajo.piezas.find((x) => x.id === id);
  let t = null;
  if (b.dataset.accion === "menos") t = await operar("cantidad", id, Math.max(0, p.cantidad - 1));
  else if (b.dataset.accion === "mas") t = await operar("cantidad", id, p.cantidad + 1);
  else if (b.dataset.accion === "quitar") t = await operar("quitar", id);
  else if (b.dataset.accion === "duplicar") t = await operar("duplicar", id);
  if (t) ponerTrabajo(t);
});

$("#lista-piezas").addEventListener("change", async (ev) => {
  const input = ev.target.closest("input");
  if (!input) return;
  const id = Number(input.closest("li").dataset.id);
  const n = Math.round(Number(String(input.value).replace(",", ".")));
  if (!Number.isFinite(n) || n < 0) { input.classList.add("invalido"); return; }
  const t = await operar("cantidad", id, n);
  if (t) ponerTrabajo(t);
});

async function agregarArchivos(archivos) {
  for (const f of archivos) {
    if (/\.nesting$/i.test(f.name)) { await abrirProyecto(f); continue; }
    if (!/\.dxf$/i.test(f.name)) { estado(`«${f.name}»: solo DXF o .nesting.`, true); continue; }
    if (ocupado || calculando) return;
    estado(`Leyendo «${f.name}»…`);
    try {
      const r = await pedir("agregar_dxf", f.name, new Uint8Array(await f.arrayBuffer()));
      ponerTrabajo(r.estado);
      estado(r.aviso || `«${f.name}» agregado.`);
    } catch (e) {
      avisoError(e, `«${f.name}»: `);
    }
  }
  abrirHoja("piezas");
}

$("#dxf").addEventListener("change", (ev) => { agregarArchivos([...ev.target.files]); ev.target.value = ""; });
$("#btn-ejemplo").addEventListener("click", async () => {
  const t = await operar("agregar_ejemplo", 100);
  if (t) { ponerTrabajo(t); estado("Ejemplo agregado: tapa de ciclón × 100. Tocá Calcular."); }
});
for (const ev of ["dragover", "drop"]) {
  document.addEventListener(ev, (e) => {
    if (!e.dataTransfer || ![...e.dataTransfer.types].includes("Files")) return;
    e.preventDefault();
    if (ev === "drop" && w0) agregarArchivos([...e.dataTransfer.files]);
  });
}

// ---------------------------------------------------------------- campos (plancha, cálculo)
function campoNumero(clave, rotulo) {
  const div = document.createElement("label");
  div.className = "numero";
  div.innerHTML = `${rotulo}<div class="control"><input type="text" inputmode="decimal" data-numero="${clave}">` +
    `<button type="button" data-paso="-1" aria-label="Menos">−</button><button type="button" data-paso="1" aria-label="Más">+</button></div>`;
  return div;
}

for (const grupo of $$("[data-campos]")) {
  for (const par of grupo.dataset.campos.split("|")) {
    const [clave, rotulo] = par.split("=");
    grupo.append(campoNumero(clave, rotulo));
  }
}

function leerNumero(texto) {
  const s = String(texto).trim().replace(/\s/g, "");
  const n = Number(s.includes(",") && s.includes(".") ? s.replace(/\./g, "").replace(",", ".") : s.replace(",", "."));
  return s === "" ? NaN : n;
}

function pintarOpciones() {
  for (const input of $$("[data-numero]")) input.value = coma(opciones[input.dataset.numero], 2);
  $("[data-campo=rot]").value = opciones.rot;
  $("[data-campo=emp]").value = opciones.emp;
  $("[data-campo=aguj]").checked = !!opciones.aguj;
  const clave = `${opciones.W}×${opciones.H}`;
  const preset = $$("#presets button").find((b) => b.dataset.preset === clave);
  for (const b of $$("#presets button")) b.setAttribute("aria-pressed", String(b === (preset || $("[data-preset=Otra]"))));
  for (const b of $$("#niveles button")) b.setAttribute("aria-checked", String(Number(b.dataset.nivel) === opciones.nivel));
}

$("#panel").addEventListener("change", (ev) => {
  const n = ev.target.dataset.numero;
  if (n) {
    const v = leerNumero(ev.target.value);
    const ok = Number.isFinite(v) && v >= 0 && (!["W", "H"].includes(n) || v > 0);
    ev.target.classList.toggle("invalido", !ok);
    if (ok) { opciones[n] = v; pintarOpciones(); pintarDatos(); }
    return;
  }
  const c = ev.target.dataset.campo;
  if (c) opciones[c] = ev.target.type === "checkbox" ? ev.target.checked : ev.target.value;
  pintarDatos();
});

$("#panel").addEventListener("click", (ev) => {
  const paso = ev.target.closest("[data-paso]");
  if (paso) {
    const input = $("input", paso.parentElement);
    const clave = input.dataset.numero;
    const salto = ["W", "H"].includes(clave) ? 10 : clave === "sob_min" ? 10 : 1;
    opciones[clave] = Math.max(0, (opciones[clave] || 0) + salto * Number(paso.dataset.paso));
    pintarOpciones(); pintarDatos();
  }
});

$("#presets").addEventListener("click", (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  if (b.dataset.preset !== "Otra") [opciones.W, opciones.H] = b.dataset.preset.split("×").map(Number);
  pintarOpciones(); pintarDatos();
  if (b.dataset.preset === "Otra") $("[data-numero=W]").focus();
});
$("#btn-girar").addEventListener("click", () => { [opciones.W, opciones.H] = [opciones.H, opciones.W]; pintarOpciones(); pintarDatos(); });

$("[data-campo=rot]").innerHTML = ROT.map((r) => `<option>${r}</option>`).join("");
$("[data-campo=emp]").innerHTML = EMP.map((r) => `<option>${r}</option>`).join("");
$("#niveles").innerHTML = NIVELES.map((n, i) => `<button type="button" role="radio" data-nivel="${i}" ${n.pro ? "disabled" : ""}>` +
  `<strong>${n.nombre}${n.pro ? ' <span class="sello-pro">PRO</span>' : ""}</strong><small>${n.desc}</small></button>`).join("");
$("#niveles").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-nivel]");
  if (b && !b.disabled) { opciones.nivel = Number(b.dataset.nivel); pintarOpciones(); }
});
$("#nota-workers").textContent = `Este equipo tiene ${hilos} hilos: se calcula en ${nWorkers} a la vez. ` +
  `En la web el tope de tiempo de cada nivel es el doble que en optiMAX de escritorio.`;

// ---------------------------------------------------------------- hojas del panel
function abrirHoja(clave) {
  for (const hoja of $$("#hojas details")) hoja.open = hoja.dataset.hoja === clave;
  for (const b of $$("#pestanas [data-pestana]")) b.setAttribute("aria-selected", String(b.dataset.pestana === clave));
  $("#hojas").scrollTop = 0;
}
for (const b of $$("#pestanas [data-pestana]")) b.addEventListener("click", () => abrirHoja(b.dataset.pestana));
for (const s of $$("#hojas summary")) s.addEventListener("click", (e) => e.preventDefault());
abrirHoja("piezas");

// ---------------------------------------------------------------- cálculo
async function calcular() {
  if (calculando) { calculando.detener = true; estado("Deteniendo: esperando las pasadas que están en curso…"); return; }
  if (!trabajo.unidades || ocupado) return;
  const c = calculando = { detener: false };
  const t0 = performance.now();
  $("#btn-calcular").textContent = "■ Detener";
  $("#btn-calcular").classList.add("detener");
  ponerTrabajo(trabajo);
  $("#progreso").hidden = false;
  barra(0);
  try {
    estado("Preparando el cálculo…");
    const plan = await w0.pedir("armar_plan", JSON.stringify(opciones));
    const [datosPlan, info] = plan;
    await Promise.all(trabajadores.slice(1).map((t) => t.pedir("cargar_plan", datosPlan)));
    const tPlan = performance.now() - t0;
    const tope = info.tmax * FACTOR_TIEMPO_WEB * 1000;
    const cola = [...Array(info.trabajos).keys()];
    const resultados = [];
    const msPasadas = [];
    let porTiempo = false;
    await Promise.all(trabajadores.map(async (t) => {
      while (cola.length && !c.detener) {
        if (resultados.length && performance.now() - t0 > tope) { porTiempo = true; break; }
        const i = cola.shift();
        const ms0 = performance.now();
        resultados.push(await t.pedir("correr", i));
        msPasadas.push(performance.now() - ms0);
        barra(resultados.length / info.trabajos);
        estado(`Calculando (${info.nivel})… ${resultados.length} de ${info.trabajos} pasadas · ` +
          segundos(performance.now() - t0));
      }
    }));
    if (!resultados.length) { estado("Cálculo detenido sin resultados."); return; }
    estado("Eligiendo la mejor distribución…");
    const r = await w0.pedir("elegir", resultados, c.detener);
    const total = performance.now() - t0;
    Object.assign(medicion, {
      calculo: { nivel: info.nivel, trabajos: info.trabajos, hechas: resultados.length, ms: Math.round(total),
        ms_plan: Math.round(tPlan), pasada_media: Math.round(msPasadas.reduce((a, b) => a + b, 0) / msPasadas.length),
        planchas: r.planchas.length, aprovechamiento: r.planchas.map((p) => p.aprovechamiento),
        verificadas: r.planchas.map((p) => p.verificada), gano: r.gano },
    });
    resultado = r;
    planchaVista = r.planchas.length > 1 ? -1 : 0;
    ponerTrabajo(await pedir("estado"));
    pintarResultado(true);
    const corte = c.detener ? " (detenido)" : porTiempo ? " (llegó al tope de tiempo)" : "";
    estado(r.planchas.length
      ? `Listo en ${segundos(total)}${corte}: ${r.planchas.length} ${r.planchas.length === 1 ? "plancha" : "planchas"}, ` +
        `${resultados.length} de ${info.trabajos} pasadas.`
      : "No entra ninguna pieza en la plancha.", !r.planchas.length);
    medicion.listo = true;
  } catch (e) {
    avisoError(e, "No se pudo calcular: ");
    medicion.error_calculo = e.message;
  } finally {
    calculando = null;
    $("#btn-calcular").textContent = "▶ Calcular";
    $("#btn-calcular").classList.remove("detener");
    $("#progreso").hidden = true;
    ponerTrabajo(trabajo);
    pintarExportar();
  }
}

function barra(fraccion) {
  $("#progreso > div").style.width = `${Math.round(fraccion * 100)}%`;
}

$("#btn-calcular").addEventListener("click", calcular);

// ---------------------------------------------------------------- vista de las planchas
const vista = { x: 0, y: 0, w: 1, h: 1, escena: null };   // viewBox en mm (y hacia abajo)

function pintarDatos() {
  const r = resultado;
  const avisos = [];
  if (r && r.planchas.length) {
    const piezas = r.colocadas;
    const pedidas = piezas + r.no_entran.length;
    $("#datos").textContent = `${r.planchas.length} ${r.planchas.length === 1 ? "plancha" : "planchas"} de ` +
      `${coma(r.ancho, 0)} × ${coma(r.alto, 0)} mm · ${piezas} de ${pedidas} piezas · aprovechamiento ` +
      `${coma(r.aprovechamiento)} % · ganó «${r.gano}»`;
    if (r.no_entran.length) {
      const cuenta = {};
      r.no_entran.forEach((n) => { cuenta[n] = (cuenta[n] || 0) + 1; });
      avisos.push(["bloqueo", "No entran: " + Object.entries(cuenta).map(([n, k]) => `${n} × ${k}`).join(", ")]);
    }
    r.planchas.forEach((p, k) => {
      if (!p.verificada) avisos.push(["bloqueo", `Plancha ${k + 1}: la verificación encontró piezas a menos de la ` +
        `separación o fuera del borde (separación mínima ${p.sep_min ?? "—"} mm).`]);
    });
    if (!trabajo.resultado_vigente) avisos.push(["", "Las piezas cambiaron después de calcular: volvé a calcular antes de exportar."]);
    const cambiaron = ["W", "H", "borde", "sep"].some((k) => r.opciones && r.opciones[k] !== opciones[k]);
    if (cambiaron) avisos.push(["", "Cambiaste la plancha o el corte: volvé a calcular."]);
  } else {
    $("#datos").textContent = trabajo.unidades
      ? `${trabajo.unidades} piezas para distribuir en planchas de ${coma(opciones.W, 0)} × ${coma(opciones.H, 0)} mm. Tocá Calcular.`
      : "";
  }
  const ul = $("#avisos ul");
  ul.replaceChildren(...avisos.map(([clase, t]) => Object.assign(document.createElement("li"), { className: clase, textContent: t })));
  $("#avisos").hidden = !avisos.length;
}

function pintarExportar() {
  const ok = !!resultado && resultado.planchas.length > 0 && trabajo.resultado_vigente && !calculando;
  $("#btn-exportar").disabled = !ok;
  for (const b of $$("[data-exportar]")) b.disabled = !ok || (b.dataset.exportar === "actual" && planchaVista < 0 && resultado.planchas.length > 1);
}

function pintarResultado(ajustar = false) {
  const r = resultado;
  const nav = $("#hojas-planchas");
  if (!r || !r.planchas.length) {
    nav.replaceChildren();
    $("#lienzo").innerHTML = `<p class="vacio">${trabajo.unidades ? "Tocá ▶ Calcular para distribuir las piezas."
      : "Agregá piezas a la izquierda y tocá ▶ Calcular."}</p>`;
    vista.escena = null;
    pintarReglas();
    pintarDatos();
    pintarExportar();
    return;
  }
  r.opciones = r.opciones || { ...opciones };
  const chips = [];
  if (r.planchas.length > 1) chips.push(`<button data-plancha="-1" aria-selected="${planchaVista < 0}">Todas</button>`);
  r.planchas.forEach((p, k) => chips.push(`<button data-plancha="${k}" aria-selected="${planchaVista === k}" ` +
    `class="${p.verificada ? "" : "falla"}">${k + 1} · ${coma(p.aprovechamiento)} %</button>`));
  nav.innerHTML = chips.join("");
  const cuales = planchaVista < 0 ? r.planchas.map((_, k) => k) : [planchaVista];
  const sepX = r.ancho * 0.08;
  const partes = cuales.map((k, j) => {
    const p = r.planchas[k];
    const ox = j * (r.ancho + sepX);
    const piezas = p.piezas.map(([idx, d]) => {
      const id = r.ids[idx];
      return `<path d="${d}" fill="${colorPieza(id)}" stroke="${colorPieza(id)}"><title>${escapar(r.nombres[idx])}</title></path>`;
    }).join("");
    let sob = "";
    if (p.sobrante) {
      const s = p.sobrante;
      sob = s.eje === "y"
        ? `<rect class="sobra" x="0" y="${s.corte}" width="${r.ancho}" height="${s.largo}"/><line class="linea-sobra" x1="0" y1="${s.corte}" x2="${r.ancho}" y2="${s.corte}"/>`
        : `<rect class="sobra" x="${s.corte}" y="0" width="${s.ancho}" height="${r.alto}"/><line class="linea-sobra" x1="${s.corte}" y1="0" x2="${s.corte}" y2="${r.alto}"/>`;
    }
    const b = r.borde;
    return `<g transform="translate(${ox} ${r.alto}) scale(1 -1)">` +
      `<rect class="placa" width="${r.ancho}" height="${r.alto}"/>${sob}` +
      `<rect class="util" x="${b}" y="${b}" width="${r.ancho - 2 * b}" height="${r.alto - 2 * b}"/>` +
      `<g class="piezas">${piezas}</g></g>` +
      `<text class="rotulo" x="${ox}" y="${-r.alto * 0.015}" font-size="${Math.max(r.ancho, r.alto) * 0.025}">` +
      `Plancha ${k + 1} · ${coma(p.aprovechamiento)} %${p.verificada ? "" : " · ⚠"}</text>`;
  });
  const anchoTotal = cuales.length * r.ancho + (cuales.length - 1) * sepX;
  vista.escena = { x: 0, y: -r.alto * 0.06, w: anchoTotal, h: r.alto * 1.06 };
  $("#lienzo").innerHTML = `<svg id="escena" preserveAspectRatio="xMidYMid meet">${partes.join("")}</svg>`;
  if (ajustar || !vista.w) ajustarVista(); else aplicarVista();
  pintarDatos();
  pintarExportar();
}

$("#hojas-planchas").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-plancha]");
  if (!b) return;
  planchaVista = Number(b.dataset.plancha);
  pintarResultado(true);
});

function medidasLienzo() {
  const l = $("#lienzo");
  return { w: l.clientWidth || 1, h: l.clientHeight || 1 };
}

function ajustarVista() {
  if (!vista.escena) return;
  const { w, h } = medidasLienzo();
  const e = vista.escena;
  const m = 0.04;
  const esc = Math.min(w / (e.w * (1 + 2 * m)), h / (e.h * (1 + 2 * m)));
  vista.w = w / esc;
  vista.h = h / esc;
  vista.x = e.x + e.w / 2 - vista.w / 2;
  vista.y = e.y + e.h / 2 - vista.h / 2;
  vista.ajuste = esc;
  aplicarVista();
}

function aplicarVista() {
  const svg = $("#escena");
  if (svg) svg.setAttribute("viewBox", `${vista.x} ${vista.y} ${vista.w} ${vista.h}`);
  const { w } = medidasLienzo();
  $("#zoom-valor").textContent = vista.ajuste ? `${Math.round((w / vista.w) / vista.ajuste * 100)} %` : "100 %";
  pintarReglas();
}

function zoom(factor, cx = 0.5, cy = 0.5) {
  if (!vista.escena) return;
  const px = vista.x + vista.w * cx;
  const py = vista.y + vista.h * cy;
  vista.w /= factor;
  vista.h /= factor;
  vista.x = px - vista.w * cx;
  vista.y = py - vista.h * cy;
  aplicarVista();
}

$("#zoom-mas").addEventListener("click", () => zoom(1.25));
$("#zoom-menos").addEventListener("click", () => zoom(0.8));
$("#zoom-ajustar").addEventListener("click", ajustarVista);
$("#lienzo").addEventListener("wheel", (ev) => {
  if (!vista.escena) return;
  ev.preventDefault();
  const r = $("#lienzo").getBoundingClientRect();
  zoom(ev.deltaY < 0 ? 1.15 : 1 / 1.15, (ev.clientX - r.left) / r.width, (ev.clientY - r.top) / r.height);
}, { passive: false });
let arrastre = null;
$("#lienzo").addEventListener("pointerdown", (ev) => {
  if (!vista.escena) return;
  arrastre = { x: ev.clientX, y: ev.clientY, vx: vista.x, vy: vista.y };
  $("#lienzo").setPointerCapture(ev.pointerId);
  $("#lienzo").classList.add("paneando");
});
$("#lienzo").addEventListener("pointermove", (ev) => {
  if (!arrastre) return;
  const { w } = medidasLienzo();
  const esc = vista.w / w;
  vista.x = arrastre.vx - (ev.clientX - arrastre.x) * esc;
  vista.y = arrastre.vy - (ev.clientY - arrastre.y) * esc;
  aplicarVista();
});
for (const ev of ["pointerup", "pointercancel"]) {
  $("#lienzo").addEventListener(ev, () => { arrastre = null; $("#lienzo").classList.remove("paneando"); });
}
new ResizeObserver(() => { if (vista.escena) ajustarVista(); else pintarReglas(); }).observe($("#lienzo"));

// Reglas en mm. En «Todas» la regla de arriba cuenta desde el borde izquierdo de la primera plancha.
function pintarReglas() {
  const alto = resultado && resultado.planchas.length ? resultado.alto : 0;
  for (const [id, horizontal] of [["#regla-x", true], ["#regla-y", false]]) {
    const cv = $(id);
    const dpr = window.devicePixelRatio || 1;
    const W = cv.clientWidth, H = cv.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    const g = cv.getContext("2d");
    g.scale(dpr, dpr);
    g.fillStyle = "#222b31"; g.fillRect(0, 0, W, H);
    if (!vista.escena) continue;
    const largo = horizontal ? W : H;
    const mmPorPx = (horizontal ? vista.w : vista.h) / largo;
    const paso = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000].find((p) => p / mmPorPx >= 70) || 5000;
    const desde = horizontal ? vista.x : vista.y;
    g.strokeStyle = "#5b6b75"; g.fillStyle = "#9fb0bb"; g.font = "10px system-ui"; g.lineWidth = 1;
    const valor = (mm) => horizontal ? mm : alto - mm;        // y de la plancha hacia arriba
    const inicio = Math.floor(desde / (paso / 5)) * (paso / 5);
    for (let mm = inicio; mm < desde + largo * mmPorPx; mm += paso / 5) {
      const px = Math.round((mm - desde) / mmPorPx) + .5;
      const mayor = Math.abs(Math.round(mm / paso) * paso - mm) < 1e-6;
      g.beginPath();
      if (horizontal) { g.moveTo(px, H); g.lineTo(px, mayor ? 6 : H - 5); }
      else { g.moveTo(W, px); g.lineTo(mayor ? 6 : W - 5, px); }
      g.stroke();
      if (mayor) {
        const t = String(Math.round(valor(mm)));
        if (horizontal) g.fillText(t, px + 3, 10);
        else { g.save(); g.translate(10, px - 3); g.rotate(-Math.PI / 2); g.fillText(t, 0, 0); g.restore(); }
      }
    }
  }
}

// ---------------------------------------------------------------- archivos: nuevo, abrir, guardar, exportar
function descargar(bytes, nombre, tipo = "application/octet-stream") {
  const url = URL.createObjectURL(new Blob([bytes], { type: tipo }));
  const a = Object.assign(document.createElement("a"), { href: url, download: nombre });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

function nombreTrabajo() {
  return ($("#nombre-archivo").value || "plancha").trim();
}

async function abrirProyecto(f) {
  if (ocupado || calculando) return;
  if (trabajo.piezas.length && !confirm("¿Abrir el proyecto? Se cierra el trabajo actual (lo que no guardaste se pierde).")) return;
  estado(`Abriendo «${f.name}»…`);
  try {
    const r = await pedir("abrir", f.name, new Uint8Array(await f.arrayBuffer()));
    Object.assign(opciones, r.estado.opciones || {});
    pintarOpciones();
    resultado = r.resultado;
    if (resultado) resultado.opciones = { ...opciones };
    planchaVista = resultado && resultado.planchas.length > 1 ? -1 : 0;
    $("#nombre-archivo").value = f.name.replace(/\.nesting$/i, "");
    ponerTrabajo(r.estado);
    pintarResultado(true);
    estado(`«${f.name}» abierto: ${r.estado.piezas.length} tipos de pieza` +
      (resultado ? `, con la distribución guardada (${resultado.planchas.length} planchas).` : "."));
  } catch (e) {
    avisoError(e, `«${f.name}»: `);
  }
}

$("#abrir").addEventListener("change", (ev) => { agregarArchivos([...ev.target.files]); ev.target.value = ""; });

$("#btn-nuevo").addEventListener("click", async () => {
  if (trabajo.piezas.length && !confirm("¿Empezar un trabajo nuevo? Lo que no guardaste se pierde.")) return;
  const t = await operar("nuevo");
  if (!t) return;
  resultado = null;
  ponerTrabajo(t);
  pintarResultado();
  estado("Trabajo nuevo.");
});

$("#btn-guardar").addEventListener("click", async () => {
  const b = await operar("guardar");
  if (!b) return;
  descargar(b, nombreTrabajo() + ".nesting", "application/zip");
  estado(`Guardado como «${nombreTrabajo()}.nesting» (se abre también en optiMAX de escritorio).`);
});

async function exportar(cuales) {
  $("#menu-exportar .desplegable").hidden = true;
  if (!resultado || calculando) return;
  const solo = cuales === "actual" ? Math.max(0, planchaVista) : -1;
  estado("Exportando y verificando los DXF…");
  try {
    const [nombre, bytes] = await pedir("exportar_dxf", nombreTrabajo(), $("#exp-contorno").checked,
      $("#exp-sobrante").checked, solo);
    descargar(bytes, nombre, nombre.endsWith(".zip") ? "application/zip" : "application/dxf");
    estado(`Exportado «${nombre}»: DXF R12 verificado pieza por pieza.`);
    medicion.exportado = nombre;
  } catch (e) {
    avisoError(e, "No se pudo exportar: ");
  }
}

for (const b of $$("[data-exportar]")) b.addEventListener("click", () => exportar(b.dataset.exportar));
$("#btn-exportar").addEventListener("click", (ev) => {
  ev.stopPropagation();
  const d = $("#menu-exportar .desplegable");
  d.hidden = !d.hidden;
  $("#btn-exportar").setAttribute("aria-expanded", String(!d.hidden));
});
document.addEventListener("click", (ev) => {
  if (!ev.target.closest("#menu-exportar")) $("#menu-exportar .desplegable").hidden = true;
});

$("#btn-deshacer").addEventListener("click", async () => { const t = await operar("deshacer"); if (t) ponerTrabajo(t); });
$("#btn-rehacer").addEventListener("click", async () => { const t = await operar("rehacer"); if (t) ponerTrabajo(t); });
document.addEventListener("keydown", (ev) => {
  if (moduloActual !== "chapa") return;
  const enCampo = ev.target.closest("input, select, textarea");
  if (ev.ctrlKey && ev.key === "Enter") { ev.preventDefault(); if (!$("#btn-calcular").disabled) calcular(); return; }
  if (enCampo || $("dialog[open]")) return;
  if (ev.ctrlKey && ev.key.toLowerCase() === "z" && !ev.shiftKey) { ev.preventDefault(); $("#btn-deshacer").click(); }
  else if (ev.ctrlKey && (ev.key.toLowerCase() === "y" || (ev.shiftKey && ev.key.toLowerCase() === "z"))) {
    ev.preventDefault(); $("#btn-rehacer").click();
  } else if (ev.ctrlKey && ev.key.toLowerCase() === "s") { ev.preventDefault(); $("#btn-guardar").click(); }
  else if (ev.key === "+") zoom(1.25);
  else if (ev.key === "-") zoom(0.8);
  else if (ev.key === "0") ajustarVista();
});

// ---------------------------------------------------------------- Crear pieza
let figuras = null;
let figura = null;
let previaPendiente = 0;
const valoresFigura = {};

async function abrirCrear() {
  if (!figuras) figuras = await pedir("generadores");
  const cats = {};
  for (const g of figuras) (cats[g.categoria] = cats[g.categoria] || []).push(g);
  $("#catalogo").innerHTML = Object.entries(cats).map(([c, gs]) => `<h4>${escapar(c)}</h4>` + gs.map((g) =>
    `<button type="button" data-figura="${g.id}" title="${escapar(g.descripcion)}">` +
    `<img src="miniaturas/${g.id}.png?v=__VERSION__" alt="" width="176" height="108" loading="lazy">` +
    `<span class="nombre-figura">${escapar(g.nombre)}${g.libre ? "" : ' <span class="sello-pro">PRO</span>'}</span></button>`
  ).join("")).join("");
  elegirFigura(figura ? figura.id : figuras[0].id);
  $("#dialogo-crear").showModal();
}

function elegirFigura(id) {
  figura = figuras.find((g) => g.id === id);
  for (const b of $$("#catalogo button")) b.setAttribute("aria-current", String(b.dataset.figura === id));
  $("#nombre-figura").textContent = figura.nombre;
  $("#nombre-figura").title = figura.descripcion;
  const valores = valoresFigura[id] = valoresFigura[id] || {};
  $("#campos-figura").innerHTML = figura.params.map((p) => {
    const v = valores[p.clave] ?? (typeof p.defecto === "number" ? coma(p.defecto, 4) : p.defecto);
    valores[p.clave] = v;
    const control = p.tipo === "opcion"
      ? `<select data-param="${p.clave}">${p.opciones.map((o) => `<option value="${escapar(o.valor)}" ${o.valor === v ? "selected" : ""}>${escapar(o.texto)}</option>`).join("")}</select>`
      : `<input type="text" data-param="${p.clave}" value="${escapar(v)}" inputmode="decimal">`;
    const unidad = p.unidad && !["", "mm"].includes(p.unidad) ? ` (${p.unidad})` : "";
    return `<div class="fila-param" data-fila="${p.clave}"><p class="grupo-param" hidden></p>` +
      `<label class="campo"><span class="rotulo-param">${escapar(p.etiqueta)}</span>${unidad}${control}</label></div>`;
  }).join("");
  // las formas básicas no usan el espesor para el dibujo, pero sí para verlas en 3D
  $("#campo-espesor").hidden = !figura.usa_espesor && !figura.con_3d;
  $("#btn-3d").hidden = !figura.con_3d;
  if (modo3d && !figura.con_3d) ponerModo3D(false);
  $("#campo-muesca").hidden = !figura.pliegues;
  $("#pro-crear").hidden = figura.libre;
  $("#btn-agregar-creada").disabled = !figura.libre;
  $("#btn-agregar-creada").title = figura.libre ? "" : "Esta figura es de la versión PRO (cuentas: próximamente).";
  previa();
}

$("#catalogo").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-figura]");
  if (b) elegirFigura(b.dataset.figura);
});
$("#form-crear").addEventListener("input", (ev) => {
  const c = ev.target.dataset.param;
  if (c) valoresFigura[figura.id][c] = ev.target.value;
  clearTimeout(previaPendiente);
  previaPendiente = setTimeout(previa, 250);
});
$("#form-crear").addEventListener("submit", (ev) => ev.preventDefault());

function crudo() {
  return JSON.stringify(valoresFigura[figura.id]);
}

const CAPAS_PREVIA = { CORTE: "corte", MARCAS: "marcas", PLEGADO: "plegado" };

async function previa() {
  if (!figura) return;
  const id = figura.id;
  let r;
  try {
    r = await pedir("vista_previa", id, crudo(), $("#crear-espesor").value, $("#crear-muesca").value);
  } catch (e) {
    r = { error: e.message };
  }
  if (!figura || figura.id !== id) return;
  let grupoAnterior = "";
  for (const [clave, c] of Object.entries(r.campos || {})) {
    const fila = $(`[data-fila="${clave}"]`);
    if (!fila) continue;
    fila.hidden = !c.visible;
    $(".rotulo-param", fila).textContent = c.etiqueta;
    const g = $(".grupo-param", fila);
    const nuevo = c.visible && c.grupo && c.grupo !== grupoAnterior;
    g.hidden = !nuevo;
    g.textContent = c.grupo;
    if (c.visible) grupoAnterior = c.grupo || "";
  }
  const notas = [];
  if (r.error) notas.push(["error", r.error]);
  if (r.bloqueo) notas.push(["error", r.bloqueo]);
  for (const n of r.notas || []) notas.push([n.includes("⚠") ? "aviso" : "", n]);
  $("#notas-crear").replaceChildren(...notas.map(([c, t]) => Object.assign(document.createElement("li"), { className: c, textContent: t })));
  $("#btn-agregar-creada").disabled = !figura.libre || !!r.error || !!r.bloqueo;
  $("#btn-3d").disabled = !modo3d && (!!r.error || !!r.bloqueo);
  if (modo3d) pintar3D().catch((e) => avisoError(e));
  if (!r.piezas) { $("#previa").innerHTML = ""; $("#previa-leyenda").textContent = ""; return; }
  // piezas una al lado de la otra
  let x = 0;
  const gap = Math.max(...r.piezas.map((p) => Math.max(p.caja[2] - p.caja[0], p.caja[3] - p.caja[1]))) * 0.12;
  const altoMax = Math.max(...r.piezas.map((p) => p.caja[3] - p.caja[1]));
  const capas = new Set();
  const grupos = r.piezas.map((p) => {
    const [x0, y0, x1, y1] = p.caja;
    const g = `<g transform="translate(${x - x0} ${altoMax + y0}) scale(1 -1)">` +
      Object.entries(p.trazos).map(([capa, d]) => { capas.add(capa); return `<path class="${CAPAS_PREVIA[capa] || "corte"}" d="${d}"/>`; }).join("") +
      `</g><text x="${x}" y="${altoMax + gap * 0.9}" font-size="${gap * 0.45}">${escapar(p.nombre)}${p.cantidad > 1 ? " × " + p.cantidad : ""}</text>`;
    x += (x1 - x0) + gap;
    return g;
  });
  const W = x - gap, H = altoMax + gap;
  const pad = Math.max(W, H) * 0.04;
  $("#previa").innerHTML = `<svg viewBox="${-pad} ${-pad} ${W + 2 * pad} ${H + 2 * pad}" preserveAspectRatio="xMidYMid meet">` +
    `<g style="--trazo:${Math.max(W, H) / 400}">${grupos.join("")}</g></svg>`;
  $("#previa-leyenda").innerHTML = [["CORTE", "Corte"], ["MARCAS", "Marcas (al plano PDF, no al DXF)"], ["PLEGADO", "Plegado"]]
    .filter(([c]) => capas.has(c)).map(([c, t]) => `<span><i class="${CAPAS_PREVIA[c]}"></i>${t}</span>`).join("") +
    (r.resumen ? `<span class="resumen">${escapar(r.resumen)}</span>` : "");
}

for (const id of ["#crear-espesor", "#crear-muesca"]) $(id).addEventListener("input", () => {
  clearTimeout(previaPendiente);
  previaPendiente = setTimeout(previa, 250);
});

$("#btn-agregar-creada").addEventListener("click", async () => {
  try {
    const t = await pedir("agregar_generada", figura.id, crudo(), $("#crear-espesor").value,
      $("#crear-muesca").value, Math.round(leerNumero($("#crear-cantidad").value)) || 1, $("#crear-nombre").value);
    ponerTrabajo(t);
    $("#dialogo-crear").close();
    abrirHoja("piezas");
    estado(`«${figura.nombre}» agregada al nesting.`);
  } catch (e) {
    $("#notas-crear").replaceChildren(Object.assign(document.createElement("li"), { className: "error", textContent: e.message }));
  }
});

// Vista 3D del armado, en el lugar del dibujo de Crear pieza (pedido de Max, 15-dic): el visor de optiMAX
// (vista3d/, copiado de OPTIMAX2027 por sincronizar_motor.py) arma su capa en <body>; se la pasa a #previa-3d.
// Se vuelve a armar al cambiar las medidas; «Ver el desarrollo» vuelve al dibujo plano.
let modo3d = false, pedido3d = 0, reemplazando = false;

function cerrar3D() {
  const capa = $("#previa-3d .p-3d");
  if (!capa) return;
  reemplazando = true;
  $(".p-c-cerrar", capa).click();
  reemplazando = false;
}

async function pintar3D() {
  const n = ++pedido3d;
  const caja = $("#previa-3d");
  let datos;
  try {
    datos = await pedir("vista_3d", figura.id, crudo(), $("#crear-espesor").value, $("#crear-muesca").value);
  } catch (e) {
    if (n !== pedido3d || !modo3d) return;
    cerrar3D();
    caja.querySelector(".error-txt")?.remove();
    caja.append(Object.assign(document.createElement("p"), { className: "error-txt", textContent: e.message }));
    return;
  }
  const { abrirDesarrollo3D } = await import("./vista3d/modulos/desarrollos3d.js?v=__VERSION__");
  if (n !== pedido3d || !modo3d) return;
  cerrar3D();
  caja.querySelector(".error-txt")?.remove();
  const listo = abrirDesarrollo3D(datos);          // la capa entra en <body> antes del primer await del visor
  const capa = document.querySelector("body > .p-3d");
  if (capa) {
    caja.append(capa);
    if (matchMedia("(pointer: fine)").matches) {
      $(".p-3d-ayuda", capa).textContent = "Arrastrá para girar · rueda para acercar · botón derecho para mover";
    }
  }
  await listo;
}

function ponerModo3D(si) {
  modo3d = si;
  $("#previa-3d").hidden = !si;
  $("#btn-3d").textContent = si ? "✏ Ver el desarrollo" : "🧊 Ver en 3D";
  $("#btn-3d").setAttribute("aria-pressed", String(si));
  if (si) {
    pintar3D().catch((e) => avisoError(e));
  } else {
    pedido3d++;
    cerrar3D();
    $("#previa-3d .error-txt")?.remove();
  }
}

// Esc dentro del visor lo cierra: vuelve el dibujo plano
new MutationObserver(() => {
  if (modo3d && !reemplazando && !$("#previa-3d .p-3d") && !$("#previa-3d .error-txt")) ponerModo3D(false);
}).observe($("#previa-3d"), { childList: true });
$("#btn-3d").addEventListener("click", () => ponerModo3D(!modo3d));
// Esc en el visor cierra solo el 3D, no la ventana de Crear pieza
$("#previa-3d").addEventListener("keydown", (e) => { if (e.key === "Escape") e.preventDefault(); });
$("#dialogo-crear").addEventListener("close", () => { if (modo3d) ponerModo3D(false); });

$("#btn-crear").addEventListener("click", () => { if (!calculando) abrirCrear().catch((e) => avisoError(e)); });
for (const b of $$("dialog [data-cerrar]")) b.addEventListener("click", () => b.closest("dialog").close());

// ---------------------------------------------------------------- rendimiento
function pintarRendimiento() {
  const filas = [["Hilos del equipo", hilos], ["Workers (cálculo en paralelo)", nWorkers]];
  const c = medicion.carga;
  if (c) {
    filas.push(["Carga total", segundos(c.ms)], ["Python (Pyodide)", segundos(c.por_worker[0].pyodide)],
      ["Librerías (numpy, scipy, shapely…)", segundos(c.por_worker[0].librerias)], ["ezdxf", segundos(c.por_worker[0].ezdxf)],
      ["Motor de optiMAX", segundos(c.por_worker[0].motor)]);
  }
  const k = medicion.calculo;
  if (k) {
    filas.push([`Último cálculo (${k.nivel})`, segundos(k.ms)], ["Pasadas hechas", `${k.hechas} de ${k.trabajos}`],
      ["Pasada media", segundos(k.pasada_media)], ["Plan", segundos(k.ms_plan)]);
  }
  $("#mediciones tbody").innerHTML = filas.map(([a, b]) => `<tr><td>${a}</td><td>${b}</td></tr>`).join("");
}
$("#btn-rendimiento").addEventListener("click", () => { pintarRendimiento(); $("#dialogo-rendimiento").showModal(); });

// ---------------------------------------------------------------- pantalla de carga
const PASOS = { pyodide: [0, 35, "Descargando Python"], librerias: [35, 78, "Cargando numpy, scipy y shapely"],
  ezdxf: [78, 84, "Cargando ezdxf"], motor: [84, 99, "Cargando el motor de optiMAX"] };
const carga = { pct: 0, paso: null, t0: 0, reloj: 0 };

function cargaPct(pct) {
  carga.pct = Math.max(carga.pct, Math.min(100, pct));
  $("#carga-barra").style.width = carga.pct + "%";
  $("#carga-pct").textContent = Math.floor(carga.pct) + " %";
  $(".carga-pista").setAttribute("aria-valuenow", Math.floor(carga.pct));
}

function cargaPaso(n, paso, mensaje) {
  if (paso === "error") return cargaFallida(mensaje || "error en el worker");
  if (n !== 0 || !PASOS[paso]) return;
  carga.paso = PASOS[paso];
  carga.t0 = performance.now();
  cargaPct(carga.paso[0]);
  $("#carga-paso").textContent = carga.paso[2] + "…";
  if (!carga.reloj) {
    carga.reloj = setInterval(() => {
      const [desde, hasta] = carga.paso;
      const t = (performance.now() - carga.t0) / 1000;
      cargaPct(desde + (hasta - desde) * (1 - Math.exp(-t / 3)));
    }, 150);
  }
}

function cargaFallida(mensaje) {
  clearInterval(carga.reloj);
  $("#carga").classList.add("fallo");
  $("#carga-paso").textContent = "No se pudo cargar el motor.";
  $("#carga-nota").textContent = mensaje;
  $("#carga-recargar").hidden = false;
  estado("No se pudo cargar el motor: " + mensaje, true);
  medicion.error = mensaje;
}
$("#carga-recargar").addEventListener("click", () => location.reload());

async function cargar() {
  const t0 = performance.now();
  trabajadores = Array.from({ length: nWorkers }, (_, i) => new Trabajador(i, cargaPaso));
  w0 = trabajadores[0];
  const primero = await w0.pedir("iniciar");
  $("#carga-paso").textContent = `Preparando ${nWorkers} ${nWorkers === 1 ? "núcleo" : "núcleos"} de cálculo…`;
  const tiempos = await Promise.all(trabajadores.map((t, i) => (i ? t.pedir("iniciar") : primero)));
  medicion.carga = { workers: nWorkers, ms: Math.round(performance.now() - t0), por_worker: tiempos };
  ponerTrabajo(await pedir("nuevo"));
  clearInterval(carga.reloj);
  cargaPct(100);
  $("#carga").classList.add("saliendo");
  setTimeout(() => { $("#carga").hidden = true; }, 250);
  for (const id of ["#btn-nuevo", "#abrir", "#dxf", "#btn-crear", "#btn-ejemplo"]) $(id).disabled = false;
  for (const id of ["#btn-abrir", "#btn-dxf"]) $(id).classList.remove("apagado");
  estado(`Listo en ${segundos(medicion.carga.ms)} · ${nWorkers} ${nWorkers === 1 ? "núcleo" : "núcleos"} de cálculo.`);
  pintarResultado();
  medicion.cargado = true;
}

// ---------------------------------------------------------------- módulos
// Los módulos del escritorio, cada uno en web/modulos/<id>.js con su motor Python (web/py/mod_<id>.py). Se arman la
// primera vez que se abren y quedan armados (escondidos) al cambiar de módulo. Dirección: #barras, #portones…
const MODULOS = [
  ["chapa", "Chapa y nesting"], ["barras", "Barras y tubos"], ["guillotina", "Guillotina (cizalla)"],
  ["portones", "Rejas y portones"], ["escaleras", "Escaleras"], ["tolvas", "Tolvas"], ["foto", "Foto a DXF"],
];
let moduloActual = "chapa";
const montados = {};

$("#lista-modulos").innerHTML = MODULOS.map(([id, nombre]) =>
  `<button role="menuitem" data-modulo="${id}">${escapar(nombre)}</button>`).join("");
$("#btn-modulos").addEventListener("click", (ev) => {
  ev.stopPropagation();
  const d = $("#lista-modulos");
  d.hidden = !d.hidden;
  $("#btn-modulos").setAttribute("aria-expanded", String(!d.hidden));
});
$("#lista-modulos").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-modulo]");
  if (!b) return;
  $("#lista-modulos").hidden = true;
  location.hash = b.dataset.modulo === "chapa" ? "" : b.dataset.modulo;
  if (b.dataset.modulo === "chapa") irA("chapa");
});
document.addEventListener("click", (ev) => { if (!ev.target.closest("#menu-modulos")) $("#lista-modulos").hidden = true; });
window.addEventListener("hashchange", () => irA(location.hash.slice(1) || "chapa"));

async function irA(id) {
  if (!MODULOS.some(([m]) => m === id)) id = "chapa";
  if (calculando && id !== "chapa") { estado("Esperá a que termine el cálculo de chapa (o detenelo)."); location.hash = ""; return; }
  moduloActual = id;
  const nombre = MODULOS.find(([m]) => m === id)[1];
  $("#nombre-modulo").textContent = nombre;
  for (const b of $$("#lista-modulos button")) b.setAttribute("aria-current", String(b.dataset.modulo === id));
  const chapa = id === "chapa";
  $("#main-chapa").hidden = !chapa;
  $("#acciones-chapa").hidden = !chapa;
  $("#acciones-modulo").hidden = chapa;
  for (const m of $$("#modulos > main")) m.hidden = m.dataset.modulo !== id;
  for (const n of $$("#acciones-modulo > div")) n.hidden = n.dataset.modulo !== id;
  document.title = `optiWEB · ${nombre}`;
  if (chapa) { pintarResultado(); return; }
  if (!montados[id]) {
    const raiz = Object.assign(document.createElement("main"), { className: "modulo" });
    raiz.dataset.modulo = id;
    const barra = Object.assign(document.createElement("div"), { className: "acciones-modulo" });
    barra.dataset.modulo = id;
    $("#modulos").append(raiz);
    $("#acciones-modulo").append(barra);
    raiz.innerHTML = `<p class="vacio-modulo">Cargando ${escapar(nombre)}…</p>`;
    montados[id] = (async () => {
      await motorListo;
      const mod = await import(`./modulos/${id}.js?v=${VERSION}`);
      raiz.innerHTML = "";
      await mod.montar({ raiz, barra, pedir, descargar, estado, avisoError, escapar, coma, leerNumero, ponerTrabajoChapa: ponerTrabajo });
      return mod;
    })();
    montados[id].catch((e) => {
      raiz.innerHTML = `<p class="vacio-modulo error-txt">No se pudo abrir ${escapar(nombre)}: ${escapar(e.message)}</p>`;
      delete montados[id];
      console.error(e);
    });
  }
  const mod = await montados[id];
  if (moduloActual === id) mod.mostrar?.();
  estado(nombre);
}

pintarOpciones();
pintarDatos();
const motorListo = cargar();
motorListo.catch((e) => cargaFallida(e.message));
if (location.hash.length > 1) irA(location.hash.slice(1));
