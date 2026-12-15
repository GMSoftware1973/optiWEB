import { abrirVisor } from "./visor3d.js";
import { enMm, texturaAdoquin, texturaLadrillo, TILE_ADOQUIN, TILE_LADRILLO } from "./texturas3d.js";

function poligono(T, puntos) {
  const forma = new T.Shape();
  forma.moveTo(...puntos[0]);
  for (const p of puntos.slice(1)) forma.lineTo(...p);
  forma.closePath();
  return forma;
}

function rectangulo(T, x, y, ancho, fondo) {
  return poligono(T, [[x, y], [x + ancho, y], [x + ancho, y + fondo], [x, y + fondo]]);
}

function orificio(T, forma, x, y, radio) {
  const hueco = new T.Shape();
  hueco.absarc(x, y, radio, 0, 2 * Math.PI, true);
  forma.holes.push(hueco);
}

function barra(T, pieza) {
  const { perfil: { forma, a, b = a, t }, desde, hasta } = pieza;
  const inicio = new T.Vector3(...desde);
  const eje = new T.Vector3(...hasta).sub(inicio);
  const fondo = b || a;
  let seccion;
  if (pieza.seccion) {
    const local = puntos => puntos.map(([x, y]) => [x - inicio.x, y - inicio.y]);
    seccion = poligono(T, local(pieza.seccion.borde));
    for (const hueco of pieza.seccion.huecos) seccion.holes.push(poligono(T, local(hueco)));
  } else if (forma === "tubo_red" || forma === "macizo_red") {
    seccion = new T.Shape();
    seccion.absarc(0, 0, a / 2, 0, 2 * Math.PI);
    if (forma === "tubo_red") orificio(T, seccion, 0, 0, a / 2 - t);
  } else if (forma === "angulo") {
    const puntos = [[0, 0], [a, 0], [a, t], [t, t], [t, fondo], [0, fondo]];
    seccion = poligono(T, puntos.map(([x, y]) => [x - a / 2, y - fondo / 2]));
  } else {
    seccion = rectangulo(T, -a / 2, -fondo / 2, a, fondo);
    if (forma === "tubo") seccion.holes.push(rectangulo(T, -a / 2 + t, -fondo / 2 + t, a - 2 * t, fondo - 2 * t));
  }
  const geo = new T.ExtrudeGeometry(seccion, { depth: eje.length(), bevelEnabled: false, curveSegments: 24 });
  const giro = new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 0, 1), eje.normalize());
  geo.applyQuaternion(giro);
  geo.translate(...inicio.toArray());
  return geo;
}

function bordeInterior(borde, esp, rectangular) {
  const n = borde.length;
  const cx = borde.reduce((s, p) => s + p[0], 0) / n;
  const cy = borde.reduce((s, p) => s + p[1], 0) / n;
  const rx = Math.max(...borde.map(p => Math.abs(p[0] - cx)));
  const ry = rectangular ? Math.max(...borde.map(p => Math.abs(p[1] - cy))) : rx;
  const escala = r => r > 0 ? Math.max(0, 1 - esp / r) : 0;
  const ex = escala(rx), ey = escala(ry);
  return borde.map(([x, y, z]) => [cx + (x - cx) * ex, cy + (y - cy) * ey, z]);
}

function chapa(T, { base, tope, espesor }, rectangular, bordeAbajo, bordeArriba) {
  const dentroBase = bordeInterior(base, espesor, rectangular);
  const dentroTope = bordeInterior(tope, espesor, rectangular);
  const xyz = [];
  const cara = (a, b, c, d) => xyz.push(...a, ...b, ...c, ...a, ...c, ...d);
  for (let i = 0; i < base.length; i++) {
    const j = (i + 1) % base.length;
    cara(base[i], base[j], tope[j], tope[i]);
    cara(dentroBase[j], dentroBase[i], dentroTope[i], dentroTope[j]);
    if (bordeAbajo) cara(base[j], base[i], dentroBase[i], dentroBase[j]);
    if (bordeArriba) cara(tope[i], tope[j], dentroTope[j], dentroTope[i]);
  }
  const geo = new T.BufferGeometry();
  geo.setAttribute("position", new T.Float32BufferAttribute(xyz, 3));
  geo.computeVertexNormals();
  return geo;
}

function rincon(T, basura, caja) {
  const g = new T.Group();
  const tex = texturaLadrillo(T);
  const mat = new T.MeshStandardMaterial({ map: tex, roughness: 0.94 });
  basura.push(tex, mat);
  g.userData.textura = "ladrillo";
  const x0 = caja.min.x - 450, x1 = caja.max.x + 330;
  const z0 = -caja.max.y - 330, z1 = -caja.min.y + 160;
  const alto = caja.max.z + 140, esp = 120;
  const pared = (ancho, fondo, x, z) => {
    const geo = new T.BoxGeometry(ancho, alto, fondo);
    geo.translate(x, alto / 2, z);
    enMm(T, geo, TILE_LADRILLO);
    basura.push(geo);
    g.add(new T.Mesh(geo, mat));
  };
  pared(x1 - x0 + esp, esp, (x0 + x1 + esp) / 2, z0 - esp / 2);
  pared(esp, z1 - z0, x1 + esp / 2, (z0 + z1) / 2);
  return g;
}

export function abrirTolva3D(d) {
  let caja;
  return abrirVisor({
    piso: true, zArriba: true, margen: 80,
    pisoTextura: T => ({ map: texturaAdoquin(T), tile: TILE_ADOQUIN, nombre: "adoquin", enMm }),
    entorno: d.paredes ? { opciones: ["Paredes"], armar: (T, basura) => ({ Paredes: rincon(T, basura, caja) }) } : null,
    armar(T, grupo, basura) {
      const metal = color => {
        const m = new T.MeshStandardMaterial({ color, metalness: 0.23, roughness: 0.46, side: T.DoubleSide });
        basura.push(m);
        return m;
      };
      const cuerpo = metal("#91a9b8"), fondo = metal("#829aa9"), estructura = metal("#445667");
      const contorno = new T.LineBasicMaterial({ color: "#506370" });
      basura.push(contorno);
      const agregar = (geo, mat) => {
        basura.push(geo);
        grupo.add(new T.Mesh(geo, mat));
      };
      const rectangular = d.modelo === "rect";
      const tieneCuerpo = d.contornos.some(s => s.tipo === "cuerpo");
      const tieneFondo = d.contornos.some(s => s.tipo === "fondo");
      const trazar = borde => {
        const segmentos = borde.flatMap((p, i) => [...p, ...borde[(i + 1) % borde.length]]);
        const geo = new T.BufferGeometry();
        geo.setAttribute("position", new T.Float32BufferAttribute(segmentos, 3));
        basura.push(geo);
        grupo.add(new T.LineSegments(geo, contorno));
      };
      for (const s of d.contornos) {
        const esCuerpo = s.tipo === "cuerpo";
        agregar(chapa(T, s, rectangular, !esCuerpo || !tieneFondo, esCuerpo || !tieneCuerpo), esCuerpo ? cuerpo : fondo);
        trazar(s.tope);
        if (!esCuerpo || !tieneFondo) trazar(s.base);
      }
      for (const pieza of d.barras) agregar(barra(T, pieza), estructura);
      if (d.placa) {
        const { centros, lado, espesor, agujeros } = d.placa;
        const forma = rectangulo(T, -lado / 2, -lado / 2, lado, lado);
        for (const [x, y, r] of agujeros) orificio(T, forma, x - lado / 2, y - lado / 2, r);
        const geo = new T.ExtrudeGeometry(forma, { depth: espesor, bevelEnabled: false, curveSegments: 18 });
        basura.push(geo);
        for (const [x, y] of centros) {
          const malla = new T.Mesh(geo, estructura);
          malla.position.set(x, y, 0);
          grupo.add(malla);
        }
      }
      caja = new T.Box3().setFromObject(grupo);
      return { datos: { tipo: "tolva", modelo: d.modelo, barras: d.barras.length, secciones: d.contornos.length,
        placas: d.placa?.centros.length || 0 } };
    },
  });
}
