// Lo común de Rejas y portones, Escaleras y Tolvas (en el escritorio, VentanaPortones y las que la heredan):
// ítems del trabajo, formulario armado con lo que manda el motor (qué campos se ven según lo elegido), dibujo con
// marcas, lista de corte, barras por perfil, resumen, galería de modelos, vista 3D, PDF, DXF y .nesting.
import { $, $$, esc, num, numCampo, memoria, tarjetas, avisos, boton, botonArchivo, demorar, bajarPdf, nombreArchivo } from "./comun.js?v=__VERSION__";

/**
 * cfg: { id, py (módulo de Python), nombre, nuevo (nombre del trabajo), galeria (true / false), abrir3D(datos) → promesa,
 *        costos: [[clave, rótulo, valor inicial]], chapas (botón «Chapas al nesting…»), pestanaExtra: {titulo, pintar(raiz, extra)} }
 */
export function crearHerreria(cfg) {
  let ctx, mem, est, raiz, ini, ultimo = null, pestana = "dibujo", sel = null, pedido = 0, en3d = false, pedido3d = 0;
  const INICIAL = { items: [], idx: 0, corte: "3", margen: "1", cotas: !!cfg.cotas, filtro: "Todos", trabajo: "", perfiles: [],
    ...Object.fromEntries(cfg.costos.map(([k, , v]) => [k, v])) };
  const py = (f) => `${cfg.py}.${f}`;

  const PLANTILLA = `
<aside class="m-panel h-panel">
  <h2 class="h-tit"></h2>
  <div class="h-hojas">
    <section class="h-sec" data-tab="items">
      <ul class="h-items"></ul>
      <div class="m-botones">
        <button class="secundario" data-a="agregar">＋ Agregar</button>
        <button class="secundario" data-a="duplicar">Duplicar</button>
        ${cfg.galeria ? `<button class="secundario" data-a="galeria">Modelos…</button>` : ""}
      </div>
      <p class="h-modelo" hidden></p>
      <label class="campo">Nombre del trabajo<input data-t="trabajo" maxlength="80" placeholder="${esc(cfg.nuevo)}"></label>
    </section>
    <div class="h-form"></div>
    <section class="h-sec" data-tab="taller">
      <label class="campo">Ancho del corte de sierra (mm)<input data-t="corte" inputmode="decimal"></label>
      ${cfg.costos.map(([k, r]) => `<label class="campo">${esc(r)}<input data-t="${k}" inputmode="decimal" placeholder="0"></label>`).join("")}
      <label class="campo">Margen (× costo)<input data-t="margen" inputmode="decimal"></label>
      <p class="nota">El precio del acero sale del precio por barra de cada perfil (por ahora, los perfiles de ejemplo de optiMAX sin precio).</p>
    </section>
  </div>
  <nav class="pestanas h-secciones" role="tablist" aria-label="Secciones"></nav>
</aside>
<section class="m-vista">
  <div class="m-tarjetas"></div>
  <nav class="m-pestanas" role="tablist">
    <button data-p="dibujo" aria-selected="true">Dibujo</button>
    <button data-p="lista">Lista de corte</button>
    <button data-p="barras">Barras</button>
    ${cfg.pestanaExtra ? `<button data-p="extra">${esc(cfg.pestanaExtra.titulo)}</button>` : ""}
    <button data-p="resumen">Resumen</button>
    <button data-p="3d">🧊 Ver en 3D</button>
  </nav>
  <div class="m-hoja h-hoja">
    <div data-pp="dibujo"><label class="casilla h-cotas"><input type="checkbox" data-t="cotas"> Cotas de armado</label><div class="h-dibujo"></div></div>
    <div data-pp="lista" hidden></div>
    <div data-pp="barras" hidden></div>
    <div data-pp="extra" hidden></div>
    <pre data-pp="resumen" class="h-resumen" hidden></pre>
    <div data-pp="3d" class="h-3d" hidden><div class="previa-3d"></div></div>
    <div class="h-galeria" hidden></div>
  </div>
  <ul class="m-avisos" hidden></ul>
</section>`;

  async function montar(c) {
    ctx = c;
    raiz = c.raiz;
    mem = memoria(cfg.id, INICIAL);
    est = mem.datos;
    raiz.innerHTML = PLANTILLA;
    raiz.classList.add("herreria");
    if (cfg.dibujoLado) $(".h-dibujo", raiz).classList.add("lado");
    ini = await ctx.pedir(py("inicio"));
    boton(c.barra, "Nuevo", { al: nuevo, titulo: "Trabajo nuevo" });
    botonArchivo(c.barra, "Abrir…", ".nesting", abrir, `Proyecto de ${cfg.nombre.toLowerCase()} de optiMAX (.nesting)`);
    boton(c.barra, "Guardar .nesting", { al: guardar, titulo: "Se abre también en optiMAX" });
    boton(c.barra, "PDF", { clase: "accion", al: pdf, titulo: "Lista de corte, barras y planos en PDF (como optiMAX)" });
    boton(c.barra, "DXF de las vistas", { al: dxf, titulo: "DXF R12 de la elevación, con una capa por marca" });
    if (cfg.chapas) boton(c.barra, "Chapas al nesting…", { al: chapas, titulo: "DXF de las chapas para cortar en Chapa y nesting" });
    boton(c.barra, "Copiar para Excel", { al: excel, titulo: "La lista de corte, tabulada" });
    for (const el of $$("[data-t]", raiz)) {
      if (el.type === "checkbox") el.checked = !!est[el.dataset.t]; else el.value = est[el.dataset.t] ?? "";
    }
    eventos();
    if (!est.items.length) {
      est.items = [structuredClone(ini.item)];
      est.idx = 0;
      mem.guardar();
      if (cfg.galeria) mostrarGaleria();
    }
    await calcular();
  }

  // ---------------------------------------------------------------- eventos
  const recalcular = demorar(() => calcular(), 350);
  const item = () => est.items[est.idx];

  function eventos() {
    raiz.addEventListener("input", (ev) => {
      const el = ev.target;
      if (el.dataset.t) {
        est[el.dataset.t] = el.type === "checkbox" ? el.checked : el.value;
        mem.guardar();
        return el.dataset.t === "trabajo" ? null : recalcular();
      }
      const k = el.dataset.k;
      if (!k) return;
      const tipo = el.dataset.tipo;
      if (tipo === "texto") item()[k] = el.value;
      else if (tipo === "casilla") item()[k] = el.checked;
      else if (tipo === "num" || tipo === "entero") {
        let v;
        try { v = ctx.leerNumero(el.value); } catch { v = NaN; }
        el.classList.toggle("malo", !Number.isFinite(v));
        if (!Number.isFinite(v)) return;
        item()[k] = tipo === "entero" ? Math.round(v) : v;
      } else return;
      mem.guardar();
      if (k === "nombre" || k === "cantidad") pintarItems();
      recalcular();
    });
    raiz.addEventListener("change", (ev) => {
      const el = ev.target;
      if (el.tagName !== "SELECT" || !el.dataset.k) return;
      if (el.dataset.k === "_filtro") est.filtro = el.value; else item()[el.dataset.k] = el.value;
      mem.guardar();
      calcular();
    });
    raiz.addEventListener("click", (ev) => {
      const t = ev.target;
      const sum = t.closest("[data-paso]");
      if (sum) return pasoCampo(sum.dataset.k, Number(sum.dataset.paso), sum.dataset.tipo);
      const tar = t.closest("[data-tarjeta]");
      if (tar) { item()[tar.dataset.k] = tar.dataset.tarjeta; mem.guardar(); return calcular(); }
      const fr = t.closest("[data-frente]");
      if (fr) { item()[fr.dataset.k] = fr.dataset.frente; mem.guardar(); return calcular(); }
      const it = t.closest("[data-item]");
      if (it) {
        const i = Number(it.dataset.item);
        const acc = t.closest("[data-ia]")?.dataset.ia;
        if (acc === "quitar") return quitar(i);
        if (acc === "menos" || acc === "mas") {
          est.items[i].cantidad = Math.max(1, (Number(est.items[i].cantidad) || 1) + (acc === "mas" ? 1 : -1));
          mem.guardar(); pintarItems(); return recalcular();
        }
        if (i !== est.idx) { est.idx = i; mem.guardar(); calcular(); }
        return;
      }
      const sec = t.closest("[data-sec]");
      if (sec) { elegirSeccion(sec.dataset.sec); return; }
      const p = t.closest("[data-p]");
      if (p) return elegirPestana(p.dataset.p);
      const m = t.closest("[data-marca]");
      if (m) { sel = sel === m.dataset.marca ? null : m.dataset.marca; return pintarVista(); }
      const g = t.closest("[data-modelo]");
      if (g) return usarModelo(g.dataset.modelo, g.dataset.para);
      const gp = t.closest("[data-gpara]");
      if (gp) return mostrarGaleria(gp.dataset.gpara);
      const a = t.closest("[data-a]")?.dataset.a;
      if (a === "agregar") agregar(false);
      else if (a === "duplicar") agregar(true);
      else if (a === "galeria") mostrarGaleria();
      else if (a === "cerrar-galeria") ocultarGaleria();
    });
  }

  function pasoCampo(k, paso, tipo) {
    const c = buscarCampo(k);
    let v = (Number(item()[k]) || 0) + paso;
    if (c?.minimo !== undefined) v = Math.max(c.minimo, v);
    if (c?.maximo !== undefined) v = Math.min(c.maximo, v);
    item()[k] = tipo === "entero" ? Math.round(v) : Math.round(v * 1000) / 1000;
    mem.guardar();
    const el = $(`input[data-k="${k}"]`, raiz);
    if (el) el.value = numCampo(item()[k]);
    if (k === "cantidad") pintarItems();
    recalcular();
  }

  const buscarCampo = (k) => ultimo?.formulario.flatMap((g) => g.campos).find((c) => c.k === k);

  function agregar(copia) {
    const base = copia ? structuredClone(item()) : structuredClone(ini.item);
    if (copia) base.nombre = `${base.nombre} (copia)`;
    else if (item()) for (const k of Object.keys(base)) if (k.startsWith("perfil")) base[k] = item()[k];
    est.items.splice(est.idx + 1, 0, base);
    est.idx += 1;
    mem.guardar();
    calcular();
    if (!copia && cfg.galeria) mostrarGaleria();
  }

  function quitar(i) {
    if (est.items.length === 1) return ctx.estado("El trabajo tiene que tener al menos un ítem.", true);
    est.items.splice(i, 1);
    est.idx = Math.min(est.idx, est.items.length - 1);
    mem.guardar();
    calcular();
  }

  // ---------------------------------------------------------------- cálculo
  const datosPedido = () => ({ ...est, items: est.items, idx: est.idx });

  async function calcular() {
    const n = ++pedido;
    let r;
    try {
      r = await ctx.pedir(py("calcular"), JSON.stringify(datosPedido()));
    } catch (e) {
      if (n !== pedido) return;
      avisos($(".m-avisos", raiz), [e.message], true);
      return;
    }
    if (n !== pedido) return;
    ultimo = r;
    // los ítems vuelven normalizados (el doble son dos travesaños, nombres vacíos…): se guardan así
    est.items = r.items;
    est.idx = r.idx;
    mem.guardar();
    if (sel && !r.filas.some((f) => f.marca === sel)) sel = null;
    pintarItems();
    pintarFormulario(r.formulario);
    const mod = $(".h-modelo", raiz);
    mod.hidden = !r.nota;
    if (r.nota) mod.innerHTML = `Modelo: <b>${esc(r.nota)}</b> <button class="enlace" data-a="galeria">Cambiar</button>`;
    tarjetas($(".m-tarjetas", raiz), r.tarjetas);
    avisos($(".m-avisos", raiz), [...r.errores, ...r.avisos, ...r.problemas], !!(r.errores.length || r.problemas.length));
    pintarVista();
    pintarLista();
    pintarBarras();
    if (cfg.pestanaExtra) cfg.pestanaExtra.pintar($('[data-pp="extra"]', raiz), r.extra);
    $('[data-pp="resumen"]', raiz).textContent = r.resumen.join("\n");
    if (en3d) pintar3D();
  }

  function pintarItems() {
    $(".h-items", raiz).innerHTML = est.items.map((it, i) => `<li data-item="${i}" aria-selected="${i === est.idx}">
      <span class="h-nombre">${esc(it.nombre)}</span>
      <span class="h-cant"><button data-ia="menos" title="Uno menos">−</button><b>×${it.cantidad}</b><button data-ia="mas" title="Uno más">+</button></span>
      <button data-ia="quitar" title="Quitar el ítem" aria-label="Quitar">✕</button></li>`).join("");
  }

  // ---------------------------------------------------------------- formulario
  let firmaForm = "";

  // Panel izquierdo como signWEB: los datos de una sección arriba y abajo los íconos de las secciones.
  // «Ítems» lleva la lista y el primer grupo del motor (nombre y cantidad del ítem); «Taller», el corte y los costos.
  let seccion = "items", secciones = [];
  const ICONOS = {
    items: '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1.2"/><circle cx="4.5" cy="12" r="1.2"/><circle cx="4.5" cy="18" r="1.2"/>',
    tipo: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.2"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.2"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.2"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.2"/>',
    medidas: '<rect x="2.5" y="8" width="19" height="8" rx="1"/><path d="M6 8v3M9.5 8v4.5M13 8v3M16.5 8v4.5"/>',
    perfiles: '<rect x="4" y="4" width="16" height="16" rx="1.5"/><rect x="7.5" y="7.5" width="9" height="9" rx=".8"/>',
    relleno: '<rect x="3" y="3" width="18" height="18" rx="1"/><path d="M8 3v18M12 3v18M16 3v18"/>',
    holguras: '<path d="M9 4v16M15 4v16M2.5 12H7M5 9.5 7.5 12 5 14.5M21.5 12H17M19 9.5 16.5 12l2.5 2.5"/>',
    capacidad: '<path d="M3 4h18l-6 9v7H9v-7z"/><path d="M5.7 8h12.6"/>',
    boca: '<path d="M4 4h16l-5 8H9z"/><path d="M12 14v6.5M9.5 18 12 20.5l2.5-2.5"/>',
    chapa: '<path d="M3.5 8 12 3.5 20.5 8 12 12.5z"/><path d="M3.5 8v3.5L12 16l8.5-4.5V8"/>',
    patas: '<path d="M3 7h18M6 7v13M18 7v13M6 14h12"/>',
    riostras: '<path d="M5 4v16M19 4v16M5 6l14 12M19 6 5 18"/>',
    larguero: '<path d="M3 19 18 4M6.5 21 21 6.5"/>',
    peldano: '<path d="M3 20v-5h6v-5h6V5h6"/>',
    plancha: '<rect x="2.5" y="5" width="19" height="14" rx="1"/><rect x="5" y="8" width="5.5" height="4"/><circle cx="15.5" cy="13" r="2.5"/>',
    descanso: '<path d="M3 9.5h18v3.5H3z"/><path d="M5.5 13v7M18.5 13v7"/>',
    baranda: '<path d="M3 6h18M5 6v14M9.7 6v14M14.3 6v14M19 6v14"/>',
    taller: '<circle cx="6" cy="6.5" r="2.5"/><circle cx="6" cy="17.5" r="2.5"/><path d="M8.2 7.8 20 17M8.2 16.2 20 7"/>',
    otro: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 9h8M8 13h8M8 17h5"/>',
  };
  const sinTilde = (t) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const corto = (titulo) => titulo.split(/[\s(]/)[0];
  const icono = (clave) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONOS[clave] || ICONOS.otro}</svg>`;

  function pintarSecciones(grupos) {
    secciones = [["items", "Ítems del trabajo", "Ítems", "items"],
      ...grupos.slice(1).map((g, i) => {
        const k = sinTilde(corto(g.titulo));
        return [`g${i + 1}`, g.titulo, corto(g.titulo), k];
      }),
      ["taller", "Corte y costos del taller", "Taller", "taller"]];
    $(".h-secciones", raiz).innerHTML = secciones.map(([tab, , rot, ic]) =>
      `<button role="tab" data-sec="${tab}" title="${esc(rot)}">${icono(ic)}<span>${esc(rot)}</span></button>`).join("");
  }

  function elegirSeccion(tab) {
    const visibles = $$(".h-secciones [data-sec]", raiz).filter((b) => !b.hidden).map((b) => b.dataset.sec);
    if (!visibles.includes(tab)) tab = "items";
    seccion = tab;
    for (const b of $$(".h-secciones [data-sec]", raiz)) b.setAttribute("aria-selected", String(b.dataset.sec === tab));
    for (const s of $$(".h-sec", raiz)) s.hidden = s.dataset.tab !== tab || s.dataset.oculto === "1";
    const sec = secciones.find((x) => x[0] === tab);
    $(".h-tit", raiz).textContent = tab.startsWith("g") ? (sec?.[1] || "") : (sec?.[1] || "Ítems del trabajo");
    $(".h-hojas", raiz).scrollTop = 0;
  }

  function pintarFormulario(grupos) {
    const cont = $(".h-form", raiz);
    // se arma de nuevo solo si cambian los campos (no al escribir): así no se pierde el foco
    const firma = JSON.stringify(grupos.map((g) => [g.titulo, g.campos.map((c) => [c.k, c.tipo, c.opciones?.length, c.grupos?.length,
      c.grupos?.map((x) => x[1].length).join(), !!c.frente])])) + est.idx;
    if (firma !== firmaForm) {
      cont.innerHTML = grupos.map((g, gi) => `<section class="h-sec h-grupo" data-g="${gi}" data-tab="${gi ? `g${gi}` : "items"}">
        ${gi ? "" : "<h3></h3>"}<div class="h-campos">${g.campos.map(htmlCampo).join("")}</div><p class="nota h-nota"></p></section>`).join("");
      pintarSecciones(grupos);
      firmaForm = firma;
    }
    grupos.forEach((g, gi) => {
      const d = $(`section[data-g="${gi}"]`, cont);
      d.dataset.oculto = g.visible ? "0" : "1";
      if (!gi) $("h3", d).textContent = g.titulo === "Pieza" ? "Ítem elegido" : g.titulo;
      else {
        const b = $(`.h-secciones [data-sec="g${gi}"]`, raiz);
        b.hidden = !g.visible;
        secciones[gi][1] = g.titulo;
      }
      $(".h-nota", d).textContent = g.nota || "";
      $(".h-nota", d).hidden = !g.nota;
      for (const c of g.campos) actualizarCampo(d, c);
    });
    elegirSeccion(seccion);
  }

  function htmlCampo(c) {
    const k = c.k;
    if (c.tipo === "tarjetas") {
      return `<div class="h-fila h-tarjetas" data-fila="${k}">${c.opciones.map(([v, t, svg]) =>
        `<button type="button" class="h-tarjeta" data-k="${k}" data-tarjeta="${esc(v)}" title="${esc(t)}">${svg || ""}<span>${esc(t)}</span></button>`).join("")}</div>`;
    }
    const rot = `<span class="h-rot"></span>`;
    if (c.tipo === "opcion") {
      return `<label class="h-fila" data-fila="${k}">${rot}<select data-k="${k}">${c.opciones.map(([v, t]) =>
        `<option value="${esc(v)}">${esc(t)}</option>`).join("")}</select></label>`;
    }
    if (c.tipo === "perfil") {
      const grupos = c.grupos.map(([g, ns]) => `<optgroup label="${esc(g)}">${ns.map((n) => `<option>${esc(n)}</option>`).join("")}</optgroup>`).join("");
      return `<label class="h-fila" data-fila="${k}">${rot}<select data-k="${k}">${c.vacio ? `<option value="">${esc(c.vacio)}</option>` : ""}${grupos}</select></label>
        <div class="h-fila h-frente" data-fila="${k}-frente"><span class="h-rot">Frente</span><span class="segmentos"></span></div>`;
    }
    if (c.tipo === "casilla") return `<label class="h-fila casilla" data-fila="${k}"><input type="checkbox" data-k="${k}" data-tipo="casilla">${rot}</label>`;
    if (c.tipo === "texto") return `<label class="h-fila" data-fila="${k}">${rot}<input data-k="${k}" data-tipo="texto" maxlength="60"></label>`;
    const paso = c.paso ?? 1;
    return `<label class="h-fila" data-fila="${k}">${rot}<span class="h-num">
      <button type="button" data-k="${k}" data-paso="${-paso}" data-tipo="${c.tipo}" tabindex="-1">−</button>
      <input data-k="${k}" data-tipo="${c.tipo}" inputmode="decimal">
      <button type="button" data-k="${k}" data-paso="${paso}" data-tipo="${c.tipo}" tabindex="-1">+</button></span></label>`;
  }

  function actualizarCampo(d, c) {
    const fila = $(`[data-fila="${c.k}"]`, d);
    if (!fila) return;
    fila.hidden = !c.visible;
    const rot = $(".h-rot", fila);
    if (rot) { rot.textContent = c.rotulo; rot.hidden = !c.rotulo; }
    const v = c.k === "_filtro" ? est.filtro : item()[c.k];
    if (c.tipo === "tarjetas") {
      for (const b of $$("[data-tarjeta]", fila)) b.setAttribute("aria-pressed", String(b.dataset.tarjeta === v));
      return;
    }
    const el = $(`[data-k="${c.k}"]:not(button)`, fila);
    if (el && document.activeElement !== el) {
      if (c.tipo === "num" || c.tipo === "entero") { el.value = numCampo(v); el.classList.remove("malo"); }
      else if (c.tipo === "casilla") el.checked = !!v;
      else if (el.tagName === "SELECT" && c.tipo === "perfil" && v && ![...el.options].some((o) => o.value === v)) {
        el.prepend(new Option(v, v)); el.value = v;
      } else el.value = v ?? "";
    }
    if (c.tipo === "perfil") {
      const f = $(`[data-fila="${c.k}-frente"]`, d);
      f.hidden = !c.visible || !c.frente;
      if (c.frente) {
        $(".segmentos", f).innerHTML = c.frente.opciones.map(([x, t]) =>
          `<button type="button" data-k="${c.frente.k}" data-frente="${x}" aria-pressed="${(item()[c.frente.k] || "a") === x}">${esc(t)}</button>`).join("");
      }
    }
  }

  // ---------------------------------------------------------------- vistas
  function elegirPestana(p) {
    pestana = p;
    for (const b of $$(".m-pestanas [data-p]", raiz)) b.setAttribute("aria-selected", String(b.dataset.p === p));
    for (const d of $$("[data-pp]", raiz)) d.hidden = d.dataset.pp !== p;
    if (p === "3d") { en3d = true; pintar3D(); } else if (en3d) { en3d = false; cerrar3D(); }
  }

  function pintarVista() {
    const r = ultimo;
    const cont = $(".h-dibujo", raiz);
    if (!r?.vistas.length) { cont.innerHTML = `<p class="nota">Sin dibujo: revisá los datos del ítem.</p>`; return; }
    cont.innerHTML = r.vistas.map((v) => svgVista(v, r.filas)).join("");
    for (const f of $$("tr[data-marca]", raiz)) f.classList.toggle("elegida", f.dataset.marca === sel);
  }

  function svgVista(v, filas) {
    const [x0, y0, x1, y1] = v.limites;
    const m = Math.max(x1 - x0, y1 - y0) * 0.03;
    const W = x1 - x0 + 2 * m, H = y1 - y0 + 2 * m;
    const Y = (y) => y1 + m - (y - y0) - m + m;   // y hacia arriba
    const pts = (p) => p.map(([x, y]) => `${(x - x0 + m).toFixed(1)},${(y1 - y + m).toFixed(1)}`).join(" ");
    const lw = Math.max(W, H) / 900;
    const formas = v.formas.map(([capa, p, i]) => {
      const f = i === null ? null : filas[i];
      if (!f) { const [fi, o] = v.mono[capa] || ["#c8ced6", "#5a6573"]; return `<polygon points="${pts(p)}" fill="${fi}" stroke="${o}" stroke-width="${lw}"/>`; }
      const atenuar = sel && f.marca !== sel;
      return `<polygon data-marca="${f.marca}" points="${pts(p)}" fill="${f.color}" fill-opacity="${atenuar ? 0.22 : 1}"
        stroke="#1d2833" stroke-opacity="${atenuar ? 0.3 : 0.7}" stroke-width="${f.marca === sel ? 3 * lw : lw}"><title>${f.marca} · ${esc(f.perfil)} · ${num(f.largo, 1)} mm</title></polygon>`;
    }).join("");
    // sello con la marca en la pieza más grande de cada marca
    const mejor = {};
    for (const [, p, i] of v.formas) {
      if (i === null) continue;
      const xs = p.map((q) => q[0]), ys = p.map((q) => q[1]);
      const a = (Math.max(...xs) - Math.min(...xs)) * (Math.max(...ys) - Math.min(...ys));
      if (!mejor[i] || a > mejor[i][0]) {
        const vert = Math.max(...ys) - Math.min(...ys) > Math.max(...xs) - Math.min(...xs);
        const c = vert ? [(Math.min(...xs) + Math.max(...xs)) / 2, Math.max(...ys) - 0.3 * (Math.max(...ys) - Math.min(...ys))]
          : [Math.min(...xs) + 0.3 * (Math.max(...xs) - Math.min(...xs)), (Math.min(...ys) + Math.max(...ys)) / 2];
        mejor[i] = [a, c];
      }
    }
    const r = 9 * lw;
    const sellos = Object.entries(mejor).filter(([i]) => !sel || filas[i].marca === sel).map(([i, [, [cx, cy]]]) => {
      const X = cx - x0 + m, Yc = y1 - cy + m;
      return `<g data-marca="${filas[i].marca}"><circle cx="${X}" cy="${Yc}" r="${r * (filas[i].marca.length > 1 ? 1.3 : 1)}" fill="#fff" stroke="#1d2833" stroke-width="${lw}"/>
        <text x="${X}" y="${Yc + r * 0.42}" font-size="${r * 1.15}" text-anchor="middle" font-weight="700">${filas[i].marca}</text></g>`;
    }).join("");
    let cotas = "";
    if (v.cotas) {
      const h = v.cotas.alto;
      cotas = `<g stroke="#b3261e" stroke-width="${lw * 0.8}">${v.cotas.lineas.map(([a, b, c, d]) =>
        `<line x1="${a - x0 + m}" y1="${y1 - b + m}" x2="${c - x0 + m}" y2="${y1 - d + m}"/>`).join("")}</g>` +
        `<g fill="#b3261e" font-size="${h}">${v.cotas.textos.map(([x, y, t, al, ang]) => {
          const X = x - x0 + m, Yt = y1 - y + m;
          const anc = { C: "middle", L: "start", R: "end" }[al];
          return `<text x="${X}" y="${Yt}" text-anchor="${anc}" dominant-baseline="middle"${ang ? ` transform="rotate(${-ang} ${X} ${Yt})"` : ""}>${esc(t)}</text>`;
        }).join("")}</g>`;
    }
    const [vw, vh] = v.vano;
    const vano = `<rect x="${-x0 + m}" y="${y1 - vh + m}" width="${vw}" height="${vh}" fill="none" stroke="#9aa8b5" stroke-dasharray="${8 * lw} ${5 * lw}" stroke-width="${lw}"/>`;
    void Y;
    return `<figure class="h-fig">${v.titulo ? `<figcaption>${esc(v.titulo)}</figcaption>` : ""}
      <svg viewBox="0 0 ${W} ${H}" font-family="system-ui, sans-serif">${vano}${formas}${sellos}${cotas}</svg></figure>`;
  }

  function croquis(p) {
    const xs = p.map((q) => q[0]), ys = p.map((q) => q[1]);
    const w = Math.max(...xs), h = Math.max(...ys);
    return `<svg viewBox="-.02 -.02 ${w + 0.04} ${h + 0.04}" width="90" height="${Math.round(90 * (h + 0.04) / (w + 0.04))}">
      <polygon points="${p.map(([x, y]) => `${x},${h - y}`).join(" ")}" fill="#dfe6ee" stroke="#2c3a48" stroke-width=".012"/></svg>`;
  }

  function pintarLista() {
    const r = ultimo;
    $('[data-pp="lista"]', raiz).innerHTML = r.filas.length ? `<table class="m-tabla h-lista"><thead><tr><th>Marca</th><th>Perfil</th>
      <th class="num">Largo (mm)</th><th>Corte</th><th>Croquis</th><th class="num">Cant.</th><th>Uso</th></tr></thead><tbody>
      ${r.filas.map((f) => `<tr data-marca="${f.marca}" class="${f.marca === sel ? "elegida" : ""}"><td><span class="h-marca" style="background:${f.color}">${f.marca}</span></td>
        <td>${esc(f.perfil)}</td><td class="num">${num(f.largo, 1)}</td><td>${esc(f.corte)}</td><td>${croquis(f.croquis)}</td>
        <td class="num">${f.cant}</td><td>${esc(f.usos)}</td></tr>`).join("")}</tbody></table>`
      : `<p class="nota">No hay piezas para cortar.</p>`;
  }

  function pintarBarras() {
    const r = ultimo;
    const color = Object.fromEntries(r.filas.map((f) => [f.marca, f.color]));
    $('[data-pp="barras"]', raiz).innerHTML = r.barras.map((g) => {
      const W = 1000, alto = 30, paso = 50, k = W / g.largo;
      const filas = g.patrones.map((p, j) => {
        const y = j * paso + 16;
        let x = 0;
        const partes = p.piezas.map(([l, mrc], i) => {
          const w = l * k;
          const s = `<rect x="${x}" y="${y}" width="${w}" height="${alto}" fill="${color[mrc]}" stroke="#2c3a48"/>` +
            (w > 46 ? `<text x="${x + w / 2}" y="${y + alto / 2 + 5}" text-anchor="middle" font-size="13">${mrc} · ${num(l, 1)}</text>` : "");
          x += w + (i < p.piezas.length - 1 ? r.corte * k : 0);
          return s;
        }).join("");
        const sob = W - x;
        return `<text x="0" y="${y - 4}" font-size="13" font-weight="700" fill="#163b6b">${p.n} × barra de ${num(g.largo, 0)} mm · sobrante ${num(p.sobrante, 0)} mm</text>${partes}` +
          (sob > 0.5 ? `<rect x="${x}" y="${y}" width="${sob}" height="${alto}" fill="url(#sobra-h)" stroke="#9aa8b5"/>` : "");
      }).join("");
      const largas = g.largas.map(([mrc, l, c]) => `<li>Marca ${mrc}: ${c} × ${num(l, 1)} mm, más larga que la barra (con empalme)</li>`).join("");
      return `<h4>${esc(g.perfil)} — ${g.n_barras} ${g.n_barras === 1 ? "barra" : "barras"} de ${num(g.largo, 0)} mm · ${num(g.aprovechamiento * 100, 1)} % aprovechado · ${num(g.kg, 1)} kg</h4>
        ${g.patrones.length ? `<svg viewBox="-2 0 ${W + 4} ${g.patrones.length * paso + 4}" style="width:100%;max-width:1000px" font-family="system-ui, sans-serif">
        <defs><pattern id="sobra-h" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" fill="#eef1f4"/>
        <line x1="0" y1="0" x2="0" y2="8" stroke="#c3ccd6" stroke-width="3"/></pattern></defs>${filas}</svg>` : ""}${largas ? `<ul>${largas}</ul>` : ""}`;
    }).join("") || `<p class="nota">No hay barras para cortar.</p>`;
  }

  // ---------------------------------------------------------------- 3D (en la pestaña, como en Crear pieza)
  function cerrar3D() {
    pedido3d++;
    const capa = $(".h-3d .p-3d", raiz);
    if (capa) $(".p-c-cerrar", capa).click();
  }

  async function pintar3D() {
    const n = ++pedido3d;
    const caja = $(".h-3d .previa-3d", raiz);
    let d;
    try {
      d = await ctx.pedir(py("vista_3d"), JSON.stringify(datosPedido()));
    } catch (e) {
      if (n !== pedido3d) return;
      $(".p-3d", caja)?.querySelector(".p-c-cerrar")?.click();
      caja.innerHTML = `<p class="error-txt">${esc(e.message)}</p>`;
      return;
    }
    if (n !== pedido3d || !en3d) return;
    $(".p-3d", caja)?.querySelector(".p-c-cerrar")?.click();
    caja.innerHTML = "";
    const listo = cfg.abrir3D(d);
    const mover = () => {
      const capa = document.querySelector("body > .p-3d");
      if (!capa) return false;
      caja.append(capa);
      if (matchMedia("(pointer: fine)").matches) {
        const a = $(".p-3d-ayuda", capa);
        if (a) a.textContent = "Arrastrá para girar · rueda para acercar · botón derecho para mover";
      }
      return true;
    };
    if (!mover()) {
      const obs = new MutationObserver(() => { if (mover()) obs.disconnect(); });
      obs.observe(document.body, { childList: true });
      listo.finally(() => obs.disconnect());
    }
    try { await listo; } catch (e) { ctx.avisoError(e); }
  }

  // ---------------------------------------------------------------- galería de modelos
  function mostrarGaleria(para) {
    if (!cfg.galeria) return;
    const pestanas = ini.pestanas;
    para = para || (pestanas.length > 1 && item()?.tipo === "reja_ventana" ? pestanas[1][0] : pestanas[0][0]);
    const g = $(".h-galeria", raiz);
    g.hidden = false;
    g.innerHTML = `<div class="h-gal-cab"><b>Elegí un modelo</b>
      ${pestanas.length > 1 ? `<nav class="chips">${pestanas.map(([k, t]) => `<button data-gpara="${k}" aria-selected="${k === para}">${esc(t)}</button>`).join("")}</nav>` : ""}
      <button class="enlace" data-a="cerrar-galeria">Diseño libre / cerrar ✕</button></div>
      <div class="h-gal-lista">${ini.galeria[para].map((m) => `<button class="h-gal-modelo" data-modelo="${m.id}" data-para="${para}"
        aria-pressed="${item()?.[ini.campo_modelo || "modelo"] === m.id}" title="${esc(m.desc)}"><img src="${m.imagen}" alt="" loading="lazy"><b>${esc(m.nombre)}</b>
        <small>${esc(m.desc)}</small></button>`).join("")}</div>`;
  }

  function ocultarGaleria() { $(".h-galeria", raiz).hidden = true; }

  async function usarModelo(mid, para) {
    try {
      est.items[est.idx] = await ctx.pedir(py("aplicar_modelo"), JSON.stringify(item()), mid, para);
      mem.guardar();
      ocultarGaleria();
      elegirPestana("dibujo");
      await calcular();
    } catch (e) { ctx.avisoError(e); }
  }

  // ---------------------------------------------------------------- archivos
  const nombre = () => nombreArchivo(est.trabajo || (est.items.length === 1 ? item()?.nombre : ""), cfg.nuevo);

  async function pdf() {
    try { await bajarPdf(ctx, py("pdf"), datosPedido(), `${nombre()} - ${cfg.sufijo || cfg.id}.pdf`); } catch (e) { ctx.avisoError(e); }
  }

  async function dxf() {
    try {
      const b = await ctx.pedir(py("dxf"), JSON.stringify(datosPedido()));
      ctx.descargar(b, `${nombre()}.dxf`);
      ctx.estado("✓ DXF R12 de las vistas (una capa por marca).");
    } catch (e) { ctx.avisoError(e); }
  }

  async function chapas() {
    try {
      const b = await ctx.pedir(py("chapas_dxf"), JSON.stringify(datosPedido()));
      const zip = b[0] === 0x50 && b[1] === 0x4b;
      ctx.descargar(b, `${nombre()} - chapas.${zip ? "zip" : "dxf"}`);
      ctx.estado(zip ? "✓ Un DXF por espesor (en un .zip): agregalos en Chapa y nesting." : "✓ DXF de las chapas: agregalo en Chapa y nesting.");
    } catch (e) { ctx.avisoError(e); }
  }

  async function excel() {
    try {
      const t = await ctx.pedir(py("excel"), JSON.stringify(datosPedido()));
      await navigator.clipboard.writeText(t);
      ctx.estado("✓ Lista de corte copiada: pegala en Excel.");
    } catch (e) { ctx.avisoError(e); }
  }

  async function guardar() {
    try {
      const b = await ctx.pedir(py("guardar"), JSON.stringify(datosPedido()));
      ctx.descargar(b, `${nombre()}.nesting`);
      ctx.estado(`✓ Proyecto de ${cfg.nombre.toLowerCase()} guardado (se abre también en optiMAX).`);
    } catch (e) { ctx.avisoError(e); }
  }

  async function abrir(f) {
    try {
      const d = await ctx.pedir(py("abrir"), new Uint8Array(await f.arrayBuffer()));
      const costos = d.costos || {};
      mem.reiniciar({ ...INICIAL, items: d.items.length ? d.items : [structuredClone(ini.item)], idx: 0,
        corte: String(d.corte ?? "3").replace(".", ","), cotas: !!d.cotas, filtro: d.filtro || "Todos", perfiles: d.perfiles || [],
        trabajo: f.name.replace(/\.nesting$/i, ""),
        ...Object.fromEntries(cfg.costos.map(([k, , v]) => [k, costos[k] !== undefined ? numCampo(costos[k]) : v])) });
      est = mem.datos;
      for (const el of $$("[data-t]", raiz)) { if (el.type === "checkbox") el.checked = !!est[el.dataset.t]; else el.value = est[el.dataset.t] ?? ""; }
      ocultarGaleria();
      firmaForm = "";
      await calcular();
      ctx.estado(`«${f.name}» abierto: ${est.items.length} ${est.items.length === 1 ? "ítem" : "ítems"}.`);
    } catch (e) { ctx.avisoError(e); }
  }

  function nuevo() {
    const { corte, margen, filtro } = est;
    const resto = Object.fromEntries(cfg.costos.map(([k]) => [k, est[k]]));
    mem.reiniciar({ ...INICIAL, corte, margen, filtro, ...resto, items: [structuredClone(ini.item)] });
    est = mem.datos;
    for (const el of $$("[data-t]", raiz)) { if (el.type === "checkbox") el.checked = !!est[el.dataset.t]; else el.value = est[el.dataset.t] ?? ""; }
    firmaForm = "";
    calcular();
    if (cfg.galeria) mostrarGaleria();
  }

  function mostrar() { if (en3d) pintar3D(); }

  return { montar, mostrar };
}
