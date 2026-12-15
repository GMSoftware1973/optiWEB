// Módulo «Guillotina (cizalla)»: rectángulos con cortes de lado a lado y plan de cortes (guillotina.py del escritorio).
import { $, $$, esc, num, numCampo, memoria, tarjetas, avisos, boton, botonArchivo, demorar, bajarPdf, nombreArchivo } from "./comun.js?v=__VERSION__";

const INICIAL = { largo: "2440", ancho: "1220", corte: "2", refilado: "0", max_corte: "0", rotar: true,
  material: "", precio_m2: "", kg_m2: "", reparto: false, trabajo: "",
  filas: [["600", "400", "5"], ["300", "800", "4"], ["200", "200", "10"]] };

let ctx, mem, est, raiz, ultimo = null, vista = 0;

const PLANTILLA = `
<aside class="m-panel">
  <h3>Plancha</h3>
  <div class="m-dos">
    <label class="campo">Largo (mm)<input data-c="largo" inputmode="decimal"></label>
    <label class="campo">Ancho (mm)<input data-c="ancho" inputmode="decimal"></label>
    <label class="campo">Material<input data-c="material" placeholder="opcional"></label>
    <label class="campo">Precio por m²<input data-c="precio_m2" inputmode="decimal" placeholder="opcional"></label>
  </div>
  <h3>Cizalla</h3>
  <div class="m-dos">
    <label class="campo">Ancho del corte (mm)<input data-c="corte" inputmode="decimal"></label>
    <label class="campo">Refilado (mm)<input data-c="refilado" inputmode="decimal"></label>
    <label class="campo">Largo máximo de corte (mm, 0 = sin límite)<input data-c="max_corte" inputmode="decimal"></label>
  </div>
  <label class="casilla"><input type="checkbox" data-c="rotar"> Se pueden girar las piezas</label>
  <label class="casilla"><input type="checkbox" data-c="reparto"> Repartir el sobrante en el precio de las piezas</label>
  <h3>Piezas</h3>
  <table class="m-filas"><thead><tr><th></th><th>Alto</th><th>Largo</th><th>Cant.</th><th></th></tr></thead><tbody></tbody></table>
  <div class="m-botones">
    <button class="secundario" data-a="agregar">＋ Agregar pieza</button>
    <button class="secundario" data-a="pegar">Pegar de Excel…</button>
  </div>
  <div class="pegar" hidden>
    <textarea rows="6" placeholder="Un renglón por pieza: alto, largo y cantidad (de Excel, separados por tabulación, ; o espacio)"></textarea>
    <div class="m-botones"><button class="principal" data-a="sumar">Sumar a la lista</button><button data-a="cancelar">Cancelar</button></div>
  </div>
  <label class="campo">Nombre del trabajo<input data-c="trabajo" maxlength="80" placeholder="Guillotina"></label>
</aside>
<section class="m-vista">
  <div class="m-tarjetas"></div>
  <nav class="chips planchas-g" role="tablist"></nav>
  <div class="m-hoja"><div class="dibujo-g"></div><h3>Orden de los cortes</h3><ul class="cortes-g"></ul></div>
  <ul class="m-avisos" hidden></ul>
</section>`;

export async function montar(c) {
  ctx = c;
  raiz = c.raiz;
  mem = memoria("guillotina", INICIAL);
  est = mem.datos;
  raiz.innerHTML = PLANTILLA;
  boton(c.barra, "Nuevo", { al: nuevo, titulo: "Lista vacía" });
  botonArchivo(c.barra, "Abrir…", ".nesting,.csv,.txt", abrir, "Proyecto de guillotina de optiMAX (.nesting) o lista CSV");
  boton(c.barra, "Guardar .nesting", { al: guardar, titulo: "Se abre también en optiMAX" });
  boton(c.barra, "▶ Calcular", { clase: "principal", al: () => calcular(true) });
  boton(c.barra, "PDF del plan", { clase: "accion", al: pdf, titulo: "Plan de cortes en PDF (como optiMAX)" });
  ponerCampos();
  eventos();
  calcular();
}

export function mostrar() { }

function ponerCampos() {
  for (const el of $$("[data-c]", raiz)) {
    const k = el.dataset.c;
    if (el.type === "checkbox") el.checked = !!est[k];
    else el.value = est[k] ?? "";
  }
  pintarFilas();
}

function pintarFilas(colores = []) {
  $(".m-filas tbody", raiz).innerHTML = est.filas.map(([a, l, c], i) => `<tr data-i="${i}">
    <td><i class="col" style="background:${colores[i] || "transparent"}"></i></td>
    <td><input data-f="0" value="${esc(a)}" inputmode="decimal"></td>
    <td><input data-f="1" value="${esc(l)}" inputmode="decimal"></td>
    <td><input data-f="2" value="${esc(c)}" inputmode="numeric"></td>
    <td><button data-q="${i}" title="Quitar" aria-label="Quitar">✕</button></td></tr>`).join("");
}

const recalcular = demorar(() => calcular(), 600);

function eventos() {
  raiz.addEventListener("input", (ev) => {
    const el = ev.target;
    if (el.dataset.c) est[el.dataset.c] = el.type === "checkbox" ? el.checked : el.value;
    else if (el.dataset.f) est.filas[Number(el.closest("tr").dataset.i)][Number(el.dataset.f)] = el.value;
    else return;
    mem.guardar();
    recalcular();
  });
  raiz.addEventListener("click", (ev) => {
    const q = ev.target.closest("[data-q]");
    if (q) { est.filas.splice(Number(q.dataset.q), 1); mem.guardar(); pintarFilas(); recalcular(); return; }
    const pl = ev.target.closest("[data-plancha]");
    if (pl) { vista = Number(pl.dataset.plancha); pintar(); return; }
    const a = ev.target.closest("[data-a]")?.dataset.a;
    if (a === "agregar") {
      est.filas.push(["", "", "1"]); mem.guardar(); pintarFilas();
      $(".m-filas tbody tr:last-child input", raiz).focus();
    } else if (a === "pegar") { $(".pegar", raiz).hidden = false; $(".pegar textarea", raiz).focus(); }
    else if (a === "cancelar") $(".pegar", raiz).hidden = true;
    else if (a === "sumar") sumarTexto($(".pegar textarea", raiz).value);
  });
}

async function sumarTexto(texto) {
  const r = await ctx.pedir("guillotina.leer_lista", texto);
  for (const [a, l, c] of r.filas) {
    const f = est.filas.find(([x, y]) => Math.abs(ctx.leerNumero(x) - a) < 1e-6 && Math.abs(ctx.leerNumero(y) - l) < 1e-6);
    if (f) f[2] = String((Number(f[2]) || 0) + c);
    else est.filas.push([numCampo(a, 2), numCampo(l, 2), String(c)]);
  }
  est.filas = est.filas.filter(([a]) => String(a).trim());
  $(".pegar textarea", raiz).value = "";
  $(".pegar", raiz).hidden = true;
  mem.guardar();
  pintarFilas();
  avisos($(".m-avisos", raiz), r.avisos.length ? r.avisos : [`Se sumaron ${r.filas.length} renglones.`]);
  calcular();
}

const pedido = () => ({ ...est, filas: est.filas.filter(([a]) => String(a).trim()) });

async function calcular(avisar = false) {
  let r;
  if (avisar) ctx.estado("Calculando los cortes…");
  try {
    r = await ctx.pedir("guillotina.calcular", JSON.stringify(pedido()));
  } catch (e) {
    ultimo = null;
    tarjetas($(".m-tarjetas", raiz), []);
    $(".dibujo-g", raiz).innerHTML = "";
    $(".cortes-g", raiz).innerHTML = "";
    $(".planchas-g", raiz).innerHTML = "";
    avisos($(".m-avisos", raiz), [e.message], true);
    if (avisar) ctx.estado(e.message, true);
    return;
  }
  ultimo = r;
  vista = Math.min(vista, r.n_planchas - 1);
  const cortes = r.planchas.reduce((s, p) => s + p.cortes.length, 0);
  const datos = [
    ["Planchas", String(r.n_planchas), `mínimo teórico ${r.cota}${r.n_planchas === r.cota ? " ✓" : ""}`],
    ["Aprovechamiento", `${num(r.aprovechamiento * 100, 1)} %`, `${r.piezas} piezas`],
    ["Retazo mayor", `${num(r.retazo[0], 0)} × ${num(r.retazo[1], 0)}`, "mm"],
    ["Cortes", String(cortes), r.max_corte ? `cizalla de ${num(r.max_corte, 0)} mm` : "sin límite de largo"],
  ];
  if (r.costos) datos.push(["Costo", num(r.costos.total, 2), `${r.n_planchas} × ${num(r.costos.precio_plancha, 2)}`]);
  tarjetas($(".m-tarjetas", raiz), datos);
  const colorDe = new Map(r.piezas_lista.map(([a, l], i) => [`${a}×${l}`, r.colores[i]]));
  pintarFilas(est.filas.map(([a, l]) => colorDe.get(`${ctx.leerNumero(a)}×${ctx.leerNumero(l)}`)));
  pintar();
  avisos($(".m-avisos", raiz), [...r.problemas, ...r.avisos], !!r.problemas.length);
  if (avisar) ctx.estado(`${r.n_planchas} ${r.n_planchas === 1 ? "plancha" : "planchas"} · ${cortes} cortes`);
}

function pintar() {
  const r = ultimo;
  if (!r) return;
  $(".planchas-g", raiz).innerHTML = r.planchas.map((p, i) =>
    `<button data-plancha="${i}" aria-selected="${i === vista}">Plancha ${i + 1}</button>`).join("");
  const pl = r.planchas[vista];
  const W = r.W, H = r.H, f = Math.max(W, H) / 900;   // tamaño de letra en mm de la plancha
  const y = (v) => H - v;                              // y hacia arriba, como el escritorio
  const piezas = pl.piezas.map((p) => {
    const [alto, largo] = r.dims[p.idx];
    const color = r.colores[r.tipo_de[p.idx]];
    const t = `${num(alto, 1)} × ${num(largo, 1)}`;
    const fs = Math.min(14 * f, p.w / (t.length * 0.62), p.h * 0.45);
    return `<rect x="${p.x}" y="${y(p.y + p.h)}" width="${p.w}" height="${p.h}" fill="${color}" stroke="#2c3a48" stroke-width="${f}"/>` +
      (fs > 3 * f ? `<text x="${p.x + p.w / 2}" y="${y(p.y + p.h / 2) + fs * 0.35}" text-anchor="middle" font-size="${fs}">${t}</text>` : "");
  }).join("");
  const libres = pl.libres.map((l) =>
    `<rect x="${l.x}" y="${y(l.y + l.h)}" width="${l.w}" height="${l.h}" fill="url(#sobra-g)" stroke="#9aa8b5" stroke-width="${f}"/>`).join("");
  const cortes = pl.cortes.map((c) => {
    const [x1, y1, x2, y2] = c.orient === "V" ? [c.linea, c.y, c.linea, c.y + c.h] : [c.x, c.linea, c.x + c.w, c.linea];
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
    return `<line x1="${x1}" y1="${y(y1)}" x2="${x2}" y2="${y(y2)}" stroke="#d6362b" stroke-width="${2 * f}" stroke-dasharray="${10 * f} ${6 * f}"/>` +
      `<circle cx="${mx}" cy="${y(my)}" r="${11 * f}" fill="#d6362b"/><text x="${mx}" y="${y(my) + 4.5 * f}" text-anchor="middle" font-size="${12 * f}" fill="#fff" font-weight="700">${c.n}</text>`;
  }).join("");
  $(".dibujo-g", raiz).innerHTML = `<svg viewBox="${-20 * f} ${-20 * f} ${W + 40 * f} ${H + 40 * f}" style="width:100%;max-height:52vh">
    <defs><pattern id="sobra-g" width="${16 * f}" height="${16 * f}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="${16 * f}" height="${16 * f}" fill="#eef1f4"/><line x1="0" y1="0" x2="0" y2="${16 * f}" stroke="#c3ccd6" stroke-width="${5 * f}"/></pattern></defs>
    <g font-family="system-ui, sans-serif"><rect width="${W}" height="${H}" fill="#fff" stroke="#163b6b" stroke-width="${2 * f}"/>
    ${libres}${piezas}${cortes}</g></svg>`;
  $(".cortes-g", raiz).innerHTML = [...(vista === 0 ? r.refilado_txt : []), ...pl.cortes.map((c) => c.texto)]
    .map((t) => `<li>${esc(t)}</li>`).join("");
}

async function pdf() {
  if (!ultimo) return calcular(true);
  try {
    await bajarPdf(ctx, "guillotina.pdf", { ...pedido(), trabajo: est.trabajo },
      `${nombreArchivo(est.trabajo, "Guillotina")} - guillotina.pdf`);
  } catch (e) { ctx.avisoError(e); }
}

function nuevo() {
  const { largo, ancho, corte, refilado, max_corte, rotar, material, precio_m2, kg_m2 } = est;
  mem.reiniciar({ ...INICIAL, largo, ancho, corte, refilado, max_corte, rotar, material, precio_m2, kg_m2, filas: [] });
  est = mem.datos;
  ponerCampos();
  calcular();
}

// Proyecto de guillotina del escritorio (GUILLOTINA_CLAVES): lista = «alto\tlargo\tcantidad» por renglón
async function guardar() {
  const lista = est.filas.filter(([a]) => String(a).trim()).map((f) => f.join("\t")).join("\n");
  try {
    const b = await ctx.pedir("guillotina.guardar", JSON.stringify({ ...est, rotar: est.rotar ? "1" : "0",
      reparto: est.reparto ? "1" : "0", lista }));
    ctx.descargar(b, `${nombreArchivo(est.trabajo, "Guillotina")}.nesting`);
    ctx.estado("✓ Proyecto de guillotina guardado (se abre también en optiMAX).");
  } catch (e) { ctx.avisoError(e); }
}

async function abrir(f) {
  try {
    if (!f.name.toLowerCase().endsWith(".nesting")) { est.filas = []; return sumarTexto(await f.text()); }
    const d = await ctx.pedir("guillotina.abrir", new Uint8Array(await f.arrayBuffer()));
    const r = await ctx.pedir("guillotina.leer_lista", d.lista || "");
    const si = (v, def) => (v === undefined || v === "" ? def : String(v) === "1" || v === true);
    mem.reiniciar({ ...INICIAL, ...Object.fromEntries(["largo", "ancho", "corte", "refilado", "max_corte", "material",
      "precio_m2", "kg_m2"].map((k) => [k, d[k] ?? INICIAL[k]])), rotar: si(d.rotar, true), reparto: si(d.reparto, false),
      trabajo: f.name.replace(/\.nesting$/i, ""), filas: r.filas.map(([a, l, c]) => [numCampo(a, 2), numCampo(l, 2), String(c)]) });
    est = mem.datos;
    ponerCampos();
    calcular();
    ctx.estado(`«${f.name}» abierto.`);
  } catch (e) { ctx.avisoError(e); }
}
