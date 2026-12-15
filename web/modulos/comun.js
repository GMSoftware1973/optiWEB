// Ayudas de pantalla que comparten los módulos (barras, guillotina, portones, escaleras, tolvas, foto).

export const $ = (s, raiz = document) => raiz.querySelector(s);
export const $$ = (s, raiz = document) => [...raiz.querySelectorAll(s)];
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const num = (n, dec = 1) => Number(n).toLocaleString("es-AR", { maximumFractionDigits: dec });
export const mm = (n) => num(n, 1);

/** Memoria del módulo en el navegador (localStorage). */
export function memoria(clave, inicial) {
  let v;
  try { v = { ...structuredClone(inicial), ...(JSON.parse(localStorage.getItem("optiweb-" + clave)) || {}) }; } catch { v = structuredClone(inicial); }
  return {
    datos: v,
    guardar() { try { localStorage.setItem("optiweb-" + clave, JSON.stringify(v)); } catch { /* sin lugar */ } },
    reiniciar(otro) { for (const k of Object.keys(v)) delete v[k]; Object.assign(v, structuredClone(otro)); this.guardar(); },
  };
}

/** Tarjetas de datos arriba de la vista: [[rótulo, valor, detalle]]. */
export function tarjetas(cont, datos) {
  cont.innerHTML = datos.map(([r, v, d]) =>
    `<div class="m-tarjeta"><small>${esc(r)}</small><b>${esc(v)}</b><span>${esc(d || "")}</span></div>`).join("");
}

/** Lista de avisos (o errores) debajo de la vista. */
export function avisos(ul, lista, error = false) {
  ul.hidden = !lista.length;
  ul.classList.toggle("error", error);
  ul.innerHTML = lista.map((t) => `<li>${esc(t)}</li>`).join("");
}

/** Botón de la barra de arriba. */
export function boton(barra, texto, { clase = "", titulo = "", al } = {}) {
  const b = Object.assign(document.createElement("button"), { textContent: texto, className: clase, title: titulo });
  if (al) b.addEventListener("click", al);
  barra.append(b);
  return b;
}

/** Botón «Abrir…» con su <input type=file> (devuelve el label). */
export function botonArchivo(barra, texto, aceptar, al, titulo = "") {
  const l = Object.assign(document.createElement("label"), { className: "boton archivo", title: titulo });
  l.textContent = texto;
  const i = Object.assign(document.createElement("input"), { type: "file", accept: aceptar });
  i.addEventListener("change", async () => {
    const f = i.files[0];
    i.value = "";
    if (f) await al(f);
  });
  l.append(i);
  barra.append(l);
  return l;
}

/** Espera a que el usuario deje de escribir. */
export function demorar(fn, ms = 350) {
  let t = 0;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

/** Pide un PDF al motor (carga fpdf2 la primera vez) y lo baja. */
export async function bajarPdf(ctx, op, pedido, nombre) {
  ctx.estado("Armando el PDF…");
  await ctx.pedir("extra", "pdf");
  const bytes = await ctx.pedir(op, JSON.stringify(pedido));
  ctx.descargar(bytes, nombre, "application/pdf");
  ctx.estado(`✓ ${nombre}`);
}

/** Nombre de archivo sin caracteres raros. */
export const nombreArchivo = (s, def = "trabajo") => (String(s || "").trim() || def).replace(/[\\/:*?"<>|]+/g, "-");

/** Número para escribir en un campo (coma decimal, sin separador de miles). */
export const numCampo = (n, dec = 3) => Number(n).toLocaleString("es-AR", { maximumFractionDigits: dec, useGrouping: false });
