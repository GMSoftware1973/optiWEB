// Vista 3D de la escalera (29-nov, PC, pedido de Max: «usaría la vista en 3D para validar»). Propio de la PC (no viene
// de la PWA: NO_DISTRIBUIR/actualizar_vista3d.py no lo toca).
// Python (escaleras3d.datos) manda las piezas ya ubicadas: cada sólido = contorno lateral (x, z) extruido a lo ancho
// (y0 → y1) y llevado a la planta con su afín [a11, a12, b1, a21, a22, b2] (X = a11·x + a12·y + b1, Y = a21·x + a22·y
// + b2, Z = z); los perfiles redondos vienen como cilindro {a, b, d}. z hacia arriba (el visor lo gira).
// Clic en una pieza: su marca de la lista de corte (letra o código de chapa), perfil, largo y corte; las que tienen un
// problema de encastre (revisión de Python) van en rojo y se listan arriba a la izquierda.
// three.js de la PWA no trae Raycaster: el clic se resuelve a mano (rayo de la cámara contra los triángulos).
import { abrirVisor } from "./visor3d.js";
import { enMm, texturaAdoquin, TILE_ADOQUIN } from "./texturas3d.js";

function pisoSuperior(losa) {
  const xs = losa.pts.map(([x]) => x), zs = losa.pts.map(([, z]) => z);
  const inicio = Math.min(...xs), altura = Math.max(...zs), inferior = Math.min(...zs);
  // Prolongación visual del piso a partir de la losa del último tramo.
  const fin = Math.max(...xs, inicio + Math.max(1100, losa.y[1] - losa.y[0]));
  const pts = [[inicio, inferior], [fin, inferior], [fin, altura], [inicio, altura]];
  return { losa: { ...losa, pts }, profundidad: fin - inicio };
}

const ROJO = "#dc2626", BORDE = "#3d2203", BORDE_ROJO = "#7f1d1d", LOSA = "#cfc9bf";

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/** Geometría de un sólido: ExtrudeGeometry del contorno con los vértices llevados a la planta. */
function geoSolido(T, s) {
  const sh = new T.Shape(s.pts.map(([x, z]) => ({ x, y: z })));   // Shape solo lee .x / .y (no hay Vector2)
  const [y0, y1] = s.y, [a11, a12, b1, a21, a22, b2] = s.af;
  const geo = new T.ExtrudeGeometry(sh, { depth: Math.max(0.01, y1 - y0), bevelEnabled: false, curveSegments: 1 });
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), z = pos.getY(i), y = y0 + pos.getZ(i);
    pos.setXYZ(i, a11 * x + a12 * y + b1, a21 * x + a22 * y + b2, z);
  }
  pos.needsUpdate = true;
  geo.computeVertexNormals();
  geo.computeBoundingBox();
  return geo;
}

function geoCilindro(T, c) {
  const a = new T.Vector3(...c.a), b = new T.Vector3(...c.b);
  const dir = b.clone().sub(a), largo = dir.length();
  const geo = new T.CylinderGeometry(c.d / 2, c.d / 2, Math.max(1, largo), 24);
  geo.applyQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 1, 0), dir.normalize()));
  const m = a.add(b).multiplyScalar(0.5);
  geo.translate(m.x, m.y, m.z);
  geo.computeBoundingBox();
  return geo;
}

/** Rayo (o, d) contra un triángulo (Möller–Trumbore): distancia o Infinity. */
function rayoTri(o, d, a, b, c) {
  const e1x = b[0] - a[0], e1y = b[1] - a[1], e1z = b[2] - a[2];
  const e2x = c[0] - a[0], e2y = c[1] - a[1], e2z = c[2] - a[2];
  const px = d[1] * e2z - d[2] * e2y, py = d[2] * e2x - d[0] * e2z, pz = d[0] * e2y - d[1] * e2x;
  const det = e1x * px + e1y * py + e1z * pz;
  if (Math.abs(det) < 1e-12) return Infinity;
  const inv = 1 / det;
  const tx = o[0] - a[0], ty = o[1] - a[1], tz = o[2] - a[2];
  const u = (tx * px + ty * py + tz * pz) * inv;
  if (u < 0 || u > 1) return Infinity;
  const qx = ty * e1z - tz * e1y, qy = tz * e1x - tx * e1z, qz = tx * e1y - ty * e1x;
  const v = (d[0] * qx + d[1] * qy + d[2] * qz) * inv;
  if (v < 0 || u + v > 1) return Infinity;
  const t = (e2x * qx + e2y * qy + e2z * qz) * inv;
  return t > 1e-6 ? t : Infinity;
}

/**
 * Abre la vista. d = {piezas, losa, avisos, resumen, textos}.
 * Devuelve la API para las pruebas: elegir(id), elegida(), clicEn(x, y) (coordenadas de la página).
 */
export async function abrirEscalera3D(d) {
  const T0 = d.textos || {};
  const api = { elegida: () => sel, elegir: null, clicEn: null };
  let sel = null;
  const piso = d.losa ? pisoSuperior(d.losa) : null;
  window.escalera3d = api;
  await abrirVisor({
    piso: true, zArriba: true, margen: 220,
    clase: `of-herreria e3d${d.catalogo ? " e3d-catalogo" : ""}`,
    pisoTextura: (T) => ({ map: texturaAdoquin(T), tile: TILE_ADOQUIN, nombre: "adoquin", enMm }),
    armar: (T, grupo, basura) => {
      const capa = document.querySelector(".p-3d");
      const mallas = [];                                  // {malla, pieza, mat, color}
      for (const p of d.piezas) {
        const color = p.error ? ROJO : p.color;
        const mat = new T.MeshStandardMaterial({ color, roughness: 0.6, metalness: 0.15, side: T.DoubleSide });
        const lin = new T.LineBasicMaterial({ color: p.error ? BORDE_ROJO : BORDE });
        basura.push(mat, lin);
        const geos = p.cil ? [geoCilindro(T, p.cil)] : p.solidos.map((s) => geoSolido(T, s));
        for (const geo of geos) {
          const m = new T.Mesh(geo, mat);
          m.userData.pieza = p;
          grupo.add(m);
          const ed = new T.EdgesGeometry(geo, 30);
          grupo.add(new T.LineSegments(ed, lin));
          basura.push(geo, ed);
          mallas.push({ malla: m, pieza: p, mat, color });
        }
      }
      if (piso) {                                         // piso de llegada (no se elige)
        const geo = geoSolido(T, piso.losa), mat = new T.MeshStandardMaterial({ color: LOSA, roughness: 0.95, side: T.DoubleSide });
        const ed = new T.EdgesGeometry(geo), lin = new T.LineBasicMaterial({ color: "#8a867e" });
        grupo.add(new T.Mesh(geo, mat), new T.LineSegments(ed, lin));
        basura.push(geo, mat, ed, lin);
        capa.dataset.alturaPisoSuperior = String(geo.boundingBox.max.z);
        capa.dataset.profundidadLlegada = String(piso.profundidad);
      }
      // la cámara: el visor no la da; se la toma al dibujar
      let cam = null;
      if (mallas[0]) mallas[0].malla.onBeforeRender = (_r, _s, c) => { cam = c; };

      // panel: la pieza elegida + la revisión del encastre
      const info = document.createElement("div");
      info.className = "e3d-info";
      info.innerHTML = `<p class="e3d-pista">${esc(T0.pista || "Hacé clic en una pieza para ver su marca y su largo.")}</p>`;
      const rev = document.createElement("div");
      const malos = d.resumen?.problemas || 0;
      rev.className = `e3d-revision${malos ? " con-problemas" : ""}`;
      rev.innerHTML = malos || d.avisos?.length
        ? `<b>${esc(T0.revision || "Revisión del encastre")}</b><ul>${(d.avisos || []).map((a) => `<li>${esc(a)}</li>`).join("")}</ul>`
        : `<b>✓ ${esc(T0.sin_problemas || "Encastre sin problemas")}</b>`;
      capa.append(info, rev);
      capa.dataset.piezas = String(d.piezas.length);
      capa.dataset.problemas = String(malos);

      const mostrar = (p) => {
        sel = p;
        for (const m of mallas) {
          const elegida = p && m.pieza.id === p.id;
          m.mat.emissive?.set(elegida ? "#1d4ed8" : "#000000");
          m.mat.emissiveIntensity = elegida ? 0.55 : 0;
        }
        capa.dataset.elegida = p ? String(p.id) : "";
        if (!p) {
          info.innerHTML = `<p class="e3d-pista">${esc(T0.pista || "Hacé clic en una pieza para ver su marca y su largo.")}</p>`;
          return;
        }
        const i = p.info || {};
        const marca = i.marca ? `<span class="e3d-marca"${i.color ? ` style="background:${esc(i.color)}"` : ""}>${esc(i.marca)}</span>` : "";
        info.innerHTML = `<p class="e3d-titulo">${marca}<b>${esc(i.titulo)}</b></p>` +
          (i.detalle ? `<p class="e3d-detalle">${esc(i.detalle)}</p>` : "") +
          (p.error ? `<p class="e3d-error">⚠ ${esc(p.error)}</p>` : "");
      };
      api.elegir = (id) => mostrar(d.piezas.find((p) => p.id === id) || null);

      // clic: rayo de la cámara contra los triángulos de las piezas (en coordenadas del mundo)
      let tris = null;
      const triangulos = () => {
        grupo.updateMatrixWorld(true);
        tris = [];
        for (const { malla, pieza } of mallas) {
          const g = malla.geometry, pos = g.attributes.position, idx = g.index;
          const w = [];
          for (let i = 0; i < pos.count; i++) {
            const v = new T.Vector3(pos.getX(i), pos.getY(i), pos.getZ(i)).applyMatrix4(malla.matrixWorld);
            w.push([v.x, v.y, v.z]);
          }
          const n = idx ? idx.count : pos.count;
          for (let i = 0; i < n; i += 3) {
            const a = idx ? idx.getX(i) : i, b = idx ? idx.getX(i + 1) : i + 1, c = idx ? idx.getX(i + 2) : i + 2;
            tris.push([w[a], w[b], w[c], pieza]);
          }
        }
      };
      const elegirEn = (cx, cy) => {
        const cv = capa.querySelector("canvas");
        if (!cv || !cam) return null;
        const r = cv.getBoundingClientRect();
        const nx = ((cx - r.left) / r.width) * 2 - 1, ny = -((cy - r.top) / r.height) * 2 + 1;
        if (!tris) triangulos();
        const o = cam.position.clone(), lejos = new T.Vector3(nx, ny, 0.5).unproject(cam);
        const dv = lejos.sub(o).normalize();
        const O = [o.x, o.y, o.z], D = [dv.x, dv.y, dv.z];
        let mejor = Infinity, p = null;
        for (const [a, b, c, pieza] of tris) {
          const t = rayoTri(O, D, a, b, c);
          if (t < mejor) { mejor = t; p = pieza; }
        }
        mostrar(p);
        return p;
      };
      api.clicEn = elegirEn;
      let abajo = null;
      capa.addEventListener("pointerdown", (e) => { if (e.target.tagName === "CANVAS") abajo = [e.clientX, e.clientY]; });
      capa.addEventListener("pointerup", (e) => {
        if (!abajo || e.target.tagName !== "CANVAS") return;
        const mov = Math.hypot(e.clientX - abajo[0], e.clientY - abajo[1]);
        abajo = null;
        if (mov < 5) elegirEn(e.clientX, e.clientY);        // arrastrar = girar, no elegir
      });
      return { datos: { tipo: "escalera" } };
    },
  });
  return api;
}
