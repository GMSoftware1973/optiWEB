import { abrirVisor } from "./visor3d.js";

export function abrirDesarrollo3D(d) {
  return abrirVisor({
    zArriba: true, margen: 0, fondo: d.fondo,
    armar(T, grupo, basura) {
      const materiales = new Map();
      const material = color => {
        if (!materiales.has(color)) {
          const mat = new T.MeshStandardMaterial({ color, side: T.DoubleSide, roughness: .55, metalness: .14 });
          materiales.set(color, mat);
          basura.push(mat);
        }
        return materiales.get(color);
      };
      const agregar = (geo, color) => {
        grupo.add(new T.Mesh(geo, material(color)));
        basura.push(geo);
      };
      const lotes = new Map();
      const aristas = [];
      for (const f of d.caras || []) {
        if (!lotes.has(f.color)) lotes.set(f.color, { posiciones: [], normales: [] });
        const { posiciones, normales } = lotes.get(f.color);
        const v = f.puntos.map(p => new T.Vector3(...p));
        for (const [a, b, c] of [[0, 1, 2], [0, 2, 3]]) {
          const n = v[b].clone().sub(v[a]).cross(v[c].clone().sub(v[a]));
          if (!n.lengthSq()) continue;
          const invertir = n.dot(new T.Vector3(...f.normal)) < 0;
          if (invertir) n.negate();
          n.normalize();
          for (const i of invertir ? [a, c, b] : [a, b, c]) {
            posiciones.push(...v[i].toArray());
            normales.push(...(f.normales?.[i] || n.toArray()));
          }
        }
        if (f.arista) {
          f.puntos.forEach((p, i) => aristas.push(...p, ...f.puntos[(i + 1) % 4]));
        } else if (f.costura) {
          aristas.push(...f.costura.flat());
        }
      }
      for (const [color, { posiciones, normales }] of lotes) {
        if (!posiciones.length) continue;
        const geo = new T.BufferGeometry();
        geo.setAttribute("position", new T.Float32BufferAttribute(posiciones, 3));
        geo.setAttribute("normal", new T.Float32BufferAttribute(normales, 3));
        agregar(geo, color);
      }
      if (d.placa?.length) {
        // Shape también sirve como trazado para los agujeros, con los mismos contornos del DXF.
        const forma = puntos => {
          const s = new T.Shape();
          s.moveTo(...puntos[0]);
          for (const p of puntos.slice(1)) s.lineTo(...p);
          s.closePath();
          return s;
        };
        const placa = forma(d.placa[0]);
        placa.holes = d.placa.slice(1).map(forma);
        const geo = new T.ExtrudeGeometry(placa, { depth: d.espesor, bevelEnabled: false });
        geo.translate(0, 0, -d.espesor);
        agregar(geo, "#718fa6");
      }
      if (aristas.length) {
        const geo = new T.BufferGeometry();
        geo.setAttribute("position", new T.Float32BufferAttribute(aristas, 3));
        const mat = new T.LineBasicMaterial({ color: "#283c52" });
        grupo.add(new T.LineSegments(geo, mat));
        basura.push(geo, mat);
      }
      return { datos: { tipo: "desarrollo", figura: d.figura } };
    },
  });
}
