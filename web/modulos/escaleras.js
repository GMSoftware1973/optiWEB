// Módulo «Escaleras»: escaleras.py + modelos_escaleras.py del escritorio (vista lateral y planta, chapas, 3D con revisión).
import { crearHerreria } from "./herreria.js?v=__VERSION__";
import { esc } from "./comun.js?v=__VERSION__";

const m = crearHerreria({
  id: "escaleras", py: "escaleras", nombre: "Escaleras", nuevo: "Escaleras", sufijo: "escaleras", galeria: true, chapas: true,
  cotas: false, dibujoLado: true,
  costos: [["soldadura_m", "Soldadura (por m)", ""], ["pintura_m2", "Pintura (por m²)", ""], ["chapa_kg", "Chapa (por kg)", ""]],
  async abrir3D(d) {
    const { abrirEscalera3D } = await import("../vista3d/modulos/escaleras3d.js");
    return abrirEscalera3D(d);
  },
  pestanaExtra: {
    titulo: "Chapas",
    pintar(div, chapas) {
      if (!chapas?.length) { div.innerHTML = `<p class="nota">Sin chapas: revisá los datos de la escalera.</p>`; return; }
      div.innerHTML = `<table class="h-chapas"><thead><tr><th>Chapa</th><th></th><th>Pieza</th><th>Medidas (mm)</th>
        <th>Esp.</th><th>Cant.</th><th>Detalle</th></tr></thead><tbody>${chapas.map((c) => `<tr><td class="cod">${esc(c.codigo)}</td>
        <td>${c.svg}</td><td>${esc(c.pieza)}</td><td><b>${esc(c.medidas)}</b></td><td>${esc(c.esp)}</td><td class="n">${c.cant}</td>
        <td>${esc(c.desc)}</td></tr>`).join("")}</tbody></table>
        <p class="nota">«Chapas al nesting…» baja el DXF de estas chapas para agregarlo en Chapa y nesting.</p>`;
    },
  },
});
export const montar = m.montar;
export const mostrar = m.mostrar;
