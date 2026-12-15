// Módulo «Rejas y portones»: portones.py + modelos_portones.py del escritorio, con la galería y el 3D de optiMAX.
import { crearHerreria } from "./herreria.js?v=__VERSION__";

const m = crearHerreria({
  id: "portones", py: "portones", nombre: "Rejas y portones", nuevo: "Portones", sufijo: "portones", galeria: true,
  costos: [["soldadura_m", "Soldadura (por m)", ""], ["pintura_m2", "Pintura (por m²)", ""]],
  async abrir3D(d) {
    const { abrir3D } = await import("../vista3d/modulos/portones3d.js");
    return abrir3D(d.R, d.perfiles, d.opciones);
  },
});
export const montar = m.montar;
export const mostrar = m.mostrar;
