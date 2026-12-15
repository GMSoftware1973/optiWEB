// Módulo «Barras, tubos y angulares»: cómo cortar las barras para aprovecharlas mejor (barras.py del escritorio).
import { $, $$, esc, num, numCampo, memoria, tarjetas, avisos, boton, botonArchivo, demorar, bajarPdf, nombreArchivo } from "./comun.js?v=__VERSION__";

const INICIAL = { material: "", largo: "6000", corte: "3", precio: "", kg_m: "", reparto: false, trabajo: "",
  filas: [["1200", "2"], ["800", "3"], ["450", "1"]] };

let ctx, mem, est, materiales = [], ultimo = null, raiz;

const PLANTILLA = `
<aside class="m-panel">
  <h3>Material</h3>
  <label class="campo">Perfil (catálogo de optiMAX)
    <select data-c="material"><option value="">— A mano —</option></select></label>
  <div class="m-dos">
    <label class="campo">Largo de la barra (mm)<input data-c="largo" inputmode="decimal"></label>
    <label class="campo">Ancho del corte (mm)<input data-c="corte" inputmode="decimal"></label>
    <label class="campo">Precio por barra<input data-c="precio" inputmode="decimal" placeholder="opcional"></label>
    <label class="campo">Peso (kg/m)<input data-c="kg_m" inputmode="decimal" placeholder="opcional"></label>
  </div>
  <label class="casilla"><input type="checkbox" data-c="reparto"> Repartir el sobrante en el precio de las piezas</label>
  <h3>Piezas</h3>
  <table class="m-filas"><thead><tr><th></th><th>Largo (mm)</th><th>Cantidad</th><th></th></tr></thead><tbody></tbody></table>
  <div class="m-botones">
    <button class="secundario" data-a="agregar">＋ Agregar pieza</button>
    <button class="secundario" data-a="pegar">Pegar de Excel…</button>
  </div>
  <div class="pegar" hidden>
    <textarea rows="6" placeholder="Un renglón por pieza: largo y cantidad (de Excel, separados por tabulación, ; o espacio)"></textarea>
    <div class="m-botones"><button class="principal" data-a="sumar">Sumar a la lista</button><button data-a="cancelar">Cancelar</button></div>
  </div>
  <label class="campo">Nombre del trabajo<input data-c="trabajo" maxlength="80" placeholder="Barras"></label>
</aside>
<section class="m-vista">
  <div class="m-tarjetas"></div>
  <div class="m-hoja"><div class="dibujo-barras"></div><h3 class="t-lista" hidden>Lista de corte</h3><div class="lista-corte"></div></div>
  <ul class="m-avisos" hidden></ul>
</section>`;

export async function montar(c) {
  ctx = c;
  raiz = c.raiz;
  mem = memoria("barras", INICIAL);
  est = mem.datos;
  const ini = await ctx.pedir("barras.inicio");
  materiales = ini.materiales;
  raiz.innerHTML = PLANTILLA;
  $("[data-c=material]", raiz).innerHTML += materiales.map((m, i) =>
    `<option value="${i}">${esc(m.nombre)}</option>`).join("");
  boton(c.barra, "Nuevo", { al: nuevo, titulo: "Lista vacía" });
  botonArchivo(c.barra, "Abrir…", ".nesting,.csv,.txt", abrir, "Proyecto de barras de optiMAX (.nesting) o lista CSV");
  boton(c.barra, "Guardar .nesting", { al: guardar, titulo: "Se abre también en optiMAX" });
  boton(c.barra, "▶ Calcular", { clase: "principal", al: () => calcular(true) });
  boton(c.barra, "PDF de la lista", { clase: "accion", al: pdf, titulo: "Lista de corte en PDF (como optiMAX)" });
  ponerCampos();
  eventos();
  calcular();
}

export function mostrar() { }

function ponerCampos() {
  for (const el of $$("[data-c]", raiz)) {
    const k = el.dataset.c;
    if (el.type === "checkbox") el.checked = !!est[k];
    else if (k === "material") el.value = String(materiales.findIndex((m) => m.nombre === est.material)).replace("-1", "");
    else el.value = est[k] ?? "";
  }
  pintarFilas();
}

function pintarFilas(colores = []) {
  $("tbody", raiz).innerHTML = est.filas.map(([l, c], i) => `<tr data-i="${i}">
    <td><i class="col" style="background:${colores[i] || "transparent"}"></i></td>
    <td><input data-f="0" value="${esc(l)}" inputmode="decimal"></td>
    <td><input data-f="1" value="${esc(c)}" inputmode="numeric"></td>
    <td><button data-q="${i}" title="Quitar" aria-label="Quitar">✕</button></td></tr>`).join("");
}

const recalcular = demorar(() => calcular(), 400);

function eventos() {
  raiz.addEventListener("input", (ev) => {
    const el = ev.target;
    if (el.dataset.c) {
      const k = el.dataset.c;
      if (k === "material") {
        const m = materiales[Number(el.value)];
        est.material = m ? m.nombre : "";
        if (m) {
          est.largo = numCampo(m.largo, 1); est.kg_m = m.kg_m ? numCampo(m.kg_m, 3) : "";
          if (m.precio) est.precio = numCampo(m.precio, 2);
          ponerCampos();
        }
      } else est[k] = el.type === "checkbox" ? el.checked : el.value;
    } else if (el.dataset.f) {
      const i = Number(el.closest("tr").dataset.i);
      est.filas[i][Number(el.dataset.f)] = el.value;
    } else return;
    mem.guardar();
    recalcular();
  });
  raiz.addEventListener("click", (ev) => {
    const q = ev.target.closest("[data-q]");
    if (q) { est.filas.splice(Number(q.dataset.q), 1); mem.guardar(); pintarFilas(); recalcular(); return; }
    const a = ev.target.closest("[data-a]")?.dataset.a;
    if (a === "agregar") {
      est.filas.push(["", "1"]); mem.guardar(); pintarFilas();
      $("tbody tr:last-child input", raiz).focus();
    } else if (a === "pegar") { $(".pegar", raiz).hidden = false; $(".pegar textarea", raiz).focus(); }
    else if (a === "cancelar") $(".pegar", raiz).hidden = true;
    else if (a === "sumar") sumarTexto($(".pegar textarea", raiz).value);
  });
}

async function sumarTexto(texto) {
  const r = await ctx.pedir("barras.leer_lista", texto);
  for (const [l, c] of r.filas) {
    const f = est.filas.find(([x]) => Math.abs(ctx.leerNumero(x) - l) < 1e-6);
    if (f) f[1] = String((Number(f[1]) || 0) + c);
    else est.filas.push([numCampo(l, 2), String(c)]);
  }
  est.filas = est.filas.filter(([l]) => String(l).trim());
  $(".pegar textarea", raiz).value = "";
  $(".pegar", raiz).hidden = true;
  mem.guardar();
  pintarFilas();
  avisos($(".m-avisos", raiz), r.avisos.length ? r.avisos : [`Se sumaron ${r.filas.length} renglones.`]);
  calcular();
}

function pedido() {
  return { ...est, filas: est.filas.filter(([l]) => String(l).trim()) };
}

async function calcular(avisar = false) {
  let r;
  try {
    r = await ctx.pedir("barras.calcular", JSON.stringify(pedido()));
  } catch (e) {
    ultimo = null;
    tarjetas($(".m-tarjetas", raiz), []);
    $(".dibujo-barras", raiz).innerHTML = "";
    $(".lista-corte", raiz).innerHTML = "";
    $(".t-lista", raiz).hidden = true;
    avisos($(".m-avisos", raiz), [e.message], true);
    if (avisar) ctx.estado(e.message, true);
    return;
  }
  ultimo = r;
  const datos = [
    ["Barras", String(r.n_barras), `mínimo teórico ${r.cota}${r.n_barras === r.cota ? " ✓" : ""}`],
    ["Aprovechamiento", `${num(r.aprovechamiento * 100, 1)} %`, `${r.piezas} piezas`],
    ["Sobrante", `${num(r.mm_sobrante / 1000, 2)} m`, `retazo mayor ${num(r.retazo, 0)} mm`],
    ["Cortes", r.corte > 0 ? num(r.mm_corte / r.corte, 0) : "—", `${num(r.mm_corte / 1000, 2)} m de corte`],
  ];
  if (r.costos) datos.push(["Costo", num(r.costos.total, 2), `${r.n_barras} × ${est.precio}`]);
  if (r.kg) datos.push(["Peso", `${num(r.kg, 1)} kg`, "de las piezas"]);
  tarjetas($(".m-tarjetas", raiz), datos);
  // color de cada fila de la lista = el de su largo en el dibujo
  const colorDe = new Map(r.pedidas.map(([l], i) => [Math.round(l * 1e4), r.colores[i]]));
  pintarFilas(est.filas.map(([l]) => { try { return colorDe.get(Math.round(ctx.leerNumero(l) * 1e4)); } catch { return ""; } }));
  dibujar(r, colorDe);
  lista(r, colorDe);
  avisos($(".m-avisos", raiz), r.problemas, !!r.problemas.length);
  if (avisar) ctx.estado(`${r.n_barras} barras · ${num(r.aprovechamiento * 100, 1)} % aprovechado`);
}

function dibujar(r, colorDe) {
  const W = 1000, alto = 34, paso = 58, izq = 0;
  const k = W / r.barra;
  const filas = r.patrones.map((p, j) => {
    const y = j * paso + 16;
    let x = izq;
    const partes = p.piezas.map((l, i) => {
      const w = l * k;
      const g = `<rect x="${x}" y="${y}" width="${w}" height="${alto}" fill="${colorDe.get(Math.round(l * 1e4))}" stroke="#2c3a48" stroke-width="1"/>` +
        (w > 34 ? `<text x="${x + w / 2}" y="${y + alto / 2 + 5}" text-anchor="middle" font-size="14">${num(l, 1)}</text>` : "");
      x += w + (i < p.piezas.length - 1 ? r.corte * k : 0);
      return g;
    }).join("");
    const sob = W - (x - izq);
    const resto = sob > 0.5 ? `<rect x="${x}" y="${y}" width="${sob}" height="${alto}" fill="url(#sobra)" stroke="#9aa8b5"/>` +
      (sob > 50 ? `<text x="${x + sob / 2}" y="${y + alto / 2 + 5}" text-anchor="middle" font-size="12" fill="#55606c">${num(p.sobrante, 0)}</text>` : "") : "";
    return `<text x="0" y="${y - 4}" font-size="13" font-weight="700" fill="#163b6b">${p.n} × barra de ${num(r.barra, 0)} mm` +
      ` · sobrante ${num(p.sobrante, 0)} mm</text>${partes}${resto}`;
  }).join("");
  const H = r.patrones.length * paso + 4;
  $(".dibujo-barras", raiz).innerHTML = `<svg viewBox="-2 0 ${W + 4} ${H}" style="width:100%;max-width:1100px">
    <defs><pattern id="sobra" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="8" height="8" fill="#eef1f4"/><line x1="0" y1="0" x2="0" y2="8" stroke="#c3ccd6" stroke-width="3"/></pattern></defs>
    <g font-family="system-ui, sans-serif">${filas}</g></svg>`;
}

function lista(r, colorDe) {
  const c = r.costos;
  $(".t-lista", raiz).hidden = false;
  $(".lista-corte", raiz).innerHTML = `<table class="m-tabla"><thead><tr><th></th><th class="num">Largo (mm)</th>
    <th class="num">Cantidad</th>${c ? '<th class="num">Precio c/u</th><th class="num">Subtotal</th>' : ""}</tr></thead><tbody>` +
    r.pedidas.map(([l, n], i) => `<tr><td><i class="col" style="display:inline-block;width:14px;height:14px;border-radius:3px;background:${colorDe.get(Math.round(l * 1e4))}"></i></td>
      <td class="num">${num(l, 1)}</td><td class="num">${n}</td>
      ${c ? `<td class="num">${num(c.filas[i].unit, 2)}</td><td class="num">${num(c.filas[i].subtotal, 2)}</td>` : ""}</tr>`).join("") +
    `</tbody></table>`;
}

async function pdf() {
  if (!ultimo) return calcular(true);
  try {
    await bajarPdf(ctx, "barras.pdf", { ...pedido(), trabajo: est.trabajo },
      `${nombreArchivo(est.trabajo, "Barras")} - barras.pdf`);
  } catch (e) { ctx.avisoError(e); }
}

function nuevo() {
  const { largo, corte, material, precio, kg_m } = est;
  mem.reiniciar({ ...INICIAL, largo, corte, material, precio, kg_m, filas: [] });
  est = mem.datos;
  ponerCampos();
  calcular();
}

// Proyecto de barras del escritorio: {largo, corte, material, perfil, precio, kg_m, reparto, lista (texto)}
async function guardar() {
  const lista = est.filas.filter(([l]) => String(l).trim()).map(([l, c]) => `${l}\t${c}`).join("\n");
  try {
    const b = await ctx.pedir("barras.guardar", JSON.stringify({ ...est, perfil: est.material, reparto: est.reparto ? "1" : "0", lista }));
    ctx.descargar(b, `${nombreArchivo(est.trabajo, "Barras")}.nesting`);
    ctx.estado("✓ Proyecto de barras guardado (se abre también en optiMAX).");
  } catch (e) { ctx.avisoError(e); }
}

async function abrir(f) {
  try {
    if (!f.name.toLowerCase().endsWith(".nesting")) {
      est.filas = [];
      return sumarTexto(await f.text());
    }
    const d = await ctx.pedir("barras.abrir", new Uint8Array(await f.arrayBuffer()));
    const r = await ctx.pedir("barras.leer_lista", d.lista || "");
    mem.reiniciar({ ...INICIAL, largo: d.largo || INICIAL.largo, corte: d.corte ?? INICIAL.corte, material: d.material || "",
      precio: d.precio || "", kg_m: d.kg_m || "", reparto: d.reparto === true || d.reparto === "1", trabajo: f.name.replace(/\.nesting$/i, ""),
      filas: r.filas.map(([l, c]) => [numCampo(l, 2), String(c)]) });
    est = mem.datos;
    ponerCampos();
    calcular();
    ctx.estado(`«${f.name}» abierto.`);
  } catch (e) { ctx.avisoError(e); }
}
