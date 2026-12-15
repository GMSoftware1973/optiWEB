// Módulo «Foto a DXF»: foto de una pieza sobre la hoja de calibración → rectas, arcos y círculos (foto.py del escritorio).
import { $, $$, esc, memoria, tarjetas, boton, botonArchivo, demorar, nombreArchivo } from "./comun.js?v=__VERSION__";

const INICIAL = { papel: "A4", umbral: 0, brillos: 5, limpieza: 1, tol: 0.3, escuadrar: true, redondear: true,
  espesor: "", control_x: "", control_y: "", nombre: "", cantidad: "1", vista: "superpuesta" };
const VISTAS = [["superpuesta", "Foto + contorno"], ["foto", "Foto"], ["mascara", "Máscara"], ["dxf", "Contorno DXF"]];

let ctx, mem, est, raiz, abierta = null, ultimo = null, mascaraImg = null, extraListo = null, pedido = 0;

const PLANTILLA = `
<aside class="m-panel f-panel">
  <h3>Foto de la pieza</h3>
  <p class="nota">La pieza apoyada sobre la hoja de calibración, foto desde arriba con los 4 cuadros negros a la vista.
    Pasá la foto sin comprimir (por WhatsApp, como documento).</p>
  <label class="boton principal archivo f-abrir">Abrir foto…<input type="file" accept="image/*"></label>
  <details class="h-grupo"><summary>Hoja de calibración</summary><div class="h-campos">
    <label class="h-fila"><span class="h-rot">Papel</span><select data-c="papel"></select></label>
    <button class="secundario" data-a="hoja">Bajar la hoja en PDF</button>
    <p class="nota">Imprimila a tamaño real (100 %). El papel de la foto se reconoce solo.</p></div></details>
  <details class="h-grupo" open><summary>Detección</summary><div class="h-campos">
    <label class="f-desl">Umbral <b data-v="umbral"></b><input type="range" data-c="umbral" min="-60" max="60" step="1">
      <small><span>← menos pieza</span><span>más pieza →</span></small></label>
    <button class="enlace" data-a="umbral-auto">Volver al automático</button>
    <label class="f-desl">Brillos del metal <b data-v="brillos"></b><input type="range" data-c="brillos" min="0" max="10" step="1">
      <small><span>ignorar</span><span>tomar más reflejos</span></small></label>
    <label class="f-desl">Limpieza del borde <b data-v="limpieza"></b><input type="range" data-c="limpieza" min="0" max="5" step="1">
      <small><span>fiel</span><span>rellena muescas</span></small></label></div></details>
  <details class="h-grupo" open><summary>Pieza</summary><div class="h-campos">
    <label class="h-fila"><span class="h-rot">Espesor (mm)</span><input data-c="espesor" inputmode="decimal" placeholder="0"></label>
    <p class="nota">Corrige el canto que se ve en perspectiva.</p>
    <label class="f-desl">Tolerancia del contorno <b data-v="tol"></b><input type="range" data-c="tol" min="0.1" max="1" step="0.05">
      <small><span>más tramos</span><span>más simple</span></small></label>
    <label class="casilla"><input type="checkbox" data-c="escuadrar"> Rectas casi a 0°, 45° o 90°: exactas</label>
    <label class="casilla"><input type="checkbox" data-c="redondear"> Redondear diámetros y radios a 0,5 mm</label></div></details>
  <details class="h-grupo"><summary>Control de la hoja (mm)</summary><div class="h-campos">
    <p class="nota">Medí con regla entre los bordes exteriores de los cuadros negros. Si no da lo que dice la hoja, cargá lo medido.</p>
    <label class="h-fila"><span class="h-rot">Horizontal</span><input data-c="control_x" inputmode="decimal"></label>
    <label class="h-fila"><span class="h-rot">Vertical</span><input data-c="control_y" inputmode="decimal"></label></div></details>
  <h3>Al nesting</h3>
  <label class="campo">Nombre<input data-c="nombre" maxlength="60"></label>
  <label class="campo">Cantidad<input data-c="cantidad" inputmode="numeric"></label>
  <button class="principal f-agregar" data-a="agregar" disabled>＋ Agregar a Chapa y nesting</button>
</aside>
<section class="m-vista">
  <div class="m-tarjetas"></div>
  <nav class="chips f-vistas" role="tablist">${VISTAS.map(([k, t]) => `<button data-vista="${k}">${t}</button>`).join("")}</nav>
  <div class="m-hoja f-hoja"><div class="f-dibujo"><p class="vacio-modulo">Abrí una foto de la pieza sobre la hoja de calibración.<br>
    ¿No tenés la hoja? Bajala en «Hoja de calibración» y imprimila al 100 %.</p></div></div>
  <div class="f-datos"><div class="f-medidas"></div><div class="f-camara"></div></div>
  <ul class="m-avisos" hidden></ul>
</section>`;

export async function montar(c) {
  ctx = c;
  raiz = c.raiz;
  mem = memoria("foto", INICIAL);
  est = mem.datos;
  raiz.innerHTML = PLANTILLA;
  raiz.classList.add("foto");
  botonArchivo(c.barra, "Abrir foto…", "image/*", abrir, "Foto de la pieza sobre la hoja de calibración");
  boton(c.barra, "Hoja de calibración (PDF)", { al: hoja, titulo: "Imprimila a tamaño real (100 %)" });
  boton(c.barra, "DXF", { clase: "accion", al: dxf, titulo: "DXF R12 de la pieza (AutoCAD 2004, FastCAM)" });
  const inp = $(".f-abrir input", raiz);
  inp.addEventListener("change", async () => { const f = inp.files[0]; inp.value = ""; if (f) await abrir(f); });
  extraListo = ctx.pedir("extra", "foto");
  $('[data-c="papel"]', raiz).innerHTML = [["A4", "A4"], ["Carta", "Carta"], ["A3", "A3"]].map(([v, t]) =>
    `<option value="${esc(v)}">${esc(t)}</option>`).join("");
  ponerCampos();
  eventos();
  pintarVista();
}

export function mostrar() { }

function ponerCampos() {
  for (const el of $$("[data-c]", raiz)) {
    const k = el.dataset.c;
    if (el.type === "checkbox") el.checked = !!est[k];
    else el.value = est[k] ?? "";
  }
  valores();
  for (const b of $$("[data-vista]", raiz)) b.setAttribute("aria-selected", String(b.dataset.vista === est.vista));
}

function valores() {
  const u = Number(est.umbral);
  $('[data-v="umbral"]', raiz).textContent = u === 0 ? "automático" : (u > 0 ? "+" : "−") + Math.abs(u);
  $('[data-v="brillos"]', raiz).textContent = Number(est.brillos) === 0 ? "no detectar" : String(est.brillos);
  $('[data-v="limpieza"]', raiz).textContent = Number(est.limpieza) === 0 ? "nada" : `${ctx.coma(0.4 * est.limpieza)} mm`;
  $('[data-v="tol"]', raiz).textContent = `${ctx.coma(Number(est.tol), 2)} mm`;
}

const procesarLuego = demorar(() => procesar(), 250);

function eventos() {
  raiz.addEventListener("input", (ev) => {
    const el = ev.target;
    const k = el.dataset.c;
    if (!k) return;
    est[k] = el.type === "checkbox" ? el.checked : el.value;
    mem.guardar();
    valores();
    if (!["papel", "nombre", "cantidad"].includes(k)) procesarLuego();
  });
  raiz.addEventListener("click", (ev) => {
    const t = ev.target;
    const v = t.closest("[data-vista]");
    if (v) {
      est.vista = v.dataset.vista;
      mem.guardar();
      for (const b of $$("[data-vista]", raiz)) b.setAttribute("aria-selected", String(b === v));
      return pintarVista();
    }
    const a = t.closest("[data-a]")?.dataset.a;
    if (a === "hoja") hoja();
    else if (a === "umbral-auto") { est.umbral = 0; mem.guardar(); ponerCampos(); procesar(); }
    else if (a === "agregar") agregar();
  });
}

async function abrir(f) {
  ctx.estado(`Abriendo «${f.name}»… (la primera vez carga OpenCV, unos segundos)`);
  $(".f-dibujo", raiz).innerHTML = `<p class="vacio-modulo">Buscando la hoja en la foto…</p>`;
  try {
    await extraListo;
    abierta = await ctx.pedir("foto.abrir", f.name, new Uint8Array(await f.arrayBuffer()), "auto");
  } catch (e) {
    abierta = null; ultimo = null;
    $(".f-dibujo", raiz).innerHTML = `<p class="vacio-modulo error-txt">${esc(limpio(e))}</p>`;
    $(".f-camara", raiz).innerHTML = "";
    tarjetas($(".m-tarjetas", raiz), []);
    $(".f-agregar", raiz).disabled = true;
    ctx.estado("No se pudo usar la foto.", true);
    return;
  }
  est.nombre = abierta.nombre;
  if (!est.control_x) est.control_x = ctx.coma(abierta.control[0]);
  if (!est.control_y) est.control_y = ctx.coma(abierta.control[1]);
  mem.guardar();
  ponerCampos();
  $(".f-camara", raiz).innerHTML = `<h3>Hoja y cámara</h3><p>${esc(abierta.hoja).replace(/\n/g, "<br>")}</p>`;
  await procesar();
  ctx.estado(ultimo ? `✓ «${abierta.nombre}»: ${ultimo.ancho} × ${ultimo.alto} mm.` : "No se detectó la pieza: probá con el umbral.", !ultimo);
}

function limpio(e) { return String(e?.message || e).replace(/^.*(FotoError|ValueError): /s, ""); }

async function procesar() {
  if (!abierta) return;
  const n = ++pedido;
  try {
    const r = await ctx.pedir("foto.procesar", JSON.stringify(est));
    if (n !== pedido) return;
    ultimo = r.error ? null : r;
    mascaraImg = null;
    if (r.error) {
      tarjetas($(".m-tarjetas", raiz), [["Pieza", "—", "no se pudo detectar"]]);
      lista([["error", r.error]]);
      $(".f-medidas", raiz).innerHTML = "";
    } else {
      tarjetas($(".m-tarjetas", raiz), [
        ["Pieza", `${r.ancho} × ${r.alto} mm`, r.detalle[0]],
        ["Agujeros", String(r.agujeros.length), r.agujeros.map((a) => `Ø ${a.d}`).join(" · ")],
        ["Radios", String(r.radios.length), r.radios.map((x) => `R ${x}`).join(" · ")]]);
      lista(r.avisos);
      $(".f-medidas", raiz).innerHTML = `<h3>Medidas</h3><p>${r.detalle.slice(1).map(esc).join("<br>")}</p>` +
        (r.agujeros.length ? `<p><b>Agujeros</b> (centro desde abajo a la izquierda):<br>${r.agujeros.map((a) =>
          `Ø ${a.d}${a.medido ? ` (medido ${a.medido})` : ""} · centro ${a.cx}; ${a.cy}`).join("<br>")}</p>` : "");
    }
    $(".f-agregar", raiz).disabled = !ultimo;
    pintarVista();
  } catch (e) {
    if (n === pedido) { ctx.avisoError(e); lista([["error", limpio(e)]]); }
  }
}

function lista(avs) {
  const ul = $(".m-avisos", raiz);
  ul.hidden = !avs.length;
  ul.classList.toggle("error", avs.some(([nv]) => nv === "error"));
  ul.innerHTML = avs.map(([nv, t]) => `<li class="${esc(nv)}">${esc(t)}</li>`).join("");
}

async function pintarVista() {
  const cont = $(".f-dibujo", raiz);
  if (!abierta) return;
  const W = abierta.ancho_px, H = abierta.alto_px;
  const v = est.vista;
  if (v === "dxf") {
    if (!ultimo) { cont.innerHTML = `<p class="vacio-modulo">Sin contorno.</p>`; return; }
    const w = ultimo.ancho_mm, h = ultimo.alto_mm, m = Math.max(w, h) * 0.06;
    cont.innerHTML = `<svg class="f-svg" viewBox="${-m} ${-m} ${w + 2 * m} ${h + 2 * m}"><g transform="translate(0 ${h}) scale(1 -1)">
      <path d="${ultimo.contorno}" fill="none" stroke="#163b6b" stroke-width="${Math.max(w, h) / 400}" vector-effect="non-scaling-stroke"/></g></svg>`;
    return;
  }
  let fondo = abierta.imagen;
  if (v === "mascara") {
    if (!ultimo) { cont.innerHTML = `<p class="vacio-modulo">Sin detección.</p>`; return; }
    try { mascaraImg = mascaraImg || await ctx.pedir("foto.mascara"); } catch (e) { ctx.avisoError(e); return; }
    fondo = mascaraImg;
  }
  const trazos = v === "superpuesta" && ultimo ? ultimo.trazos.map(([t, p]) =>
    `<polyline points="${p.map(([x, y]) => `${x},${y}`).join(" ")}" fill="none" stroke="${t === "CIRCLE" ? "#e8590c" : t === "ARC" ? "#2f9e44" : "#1c7ed6"}"
      stroke-width="3" vector-effect="non-scaling-stroke" ${t === "CIRCLE" ? 'stroke-linejoin="round"' : ""}/>`).join("") : "";
  cont.innerHTML = `<svg class="f-svg" viewBox="0 0 ${W} ${H}"><image href="${fondo}" x="0" y="0" width="${W}" height="${H}" preserveAspectRatio="none"/>${trazos}</svg>`;
}

async function hoja() {
  try {
    ctx.estado("Armando la hoja de calibración…");
    await extraListo;
    const b = await ctx.pedir("foto.hoja_pdf", est.papel || "A4");
    ctx.descargar(b, `hoja_calibracion_${est.papel || "A4"}.pdf`, "application/pdf");
    ctx.estado("✓ Hoja de calibración: imprimila a tamaño real (100 %).");
  } catch (e) { ctx.avisoError(e); }
}

async function dxf() {
  if (!ultimo) { ctx.estado("Abrí una foto y esperá que se detecte la pieza.", true); return; }
  try {
    const b = await ctx.pedir("foto.dxf");
    ctx.descargar(b, `${nombreArchivo(est.nombre, "pieza")}.dxf`);
    ctx.estado("✓ DXF R12 de la pieza.");
  } catch (e) { ctx.avisoError(e); }
}

async function agregar() {
  if (!ultimo) return;
  let n;
  try { n = Math.round(ctx.leerNumero(est.cantidad)); } catch { n = NaN; }
  if (!(n >= 1)) { ctx.estado("Cantidad: escribí un número entero de 1 en adelante.", true); return; }
  try {
    const t = await ctx.pedir("foto.agregar_a_chapa", est.nombre || "pieza", n);
    ctx.ponerTrabajoChapa?.(t);
    ctx.estado(`✓ «${est.nombre || "pieza"}» × ${n} agregada a Chapa y nesting.`);
  } catch (e) { ctx.avisoError(e); }
}
