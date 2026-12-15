// Web Worker: carga Pyodide y el motor de optiMAX, y corre lo que le pide la página (web/py/puente.py).
// Hay varios workers a la vez (uno por núcleo, menos uno), como los procesos de cálculo del escritorio.
// El worker 0 además guarda el trabajo abierto (piezas, deshacer, resultado).

const params = new URL(self.location.href).searchParams;
const PYODIDE_VERSION = "314.0.8";
// Pyodide servido por el mismo sitio (dist/pyodide): con ?pyodide=local, o siempre si se armó con
// armar.py --pyodide-local (que cambia LOCAL a true en dist/worker.js)
const LOCAL = false;
const PYODIDE_URL = LOCAL || params.get("pyodide") === "local"
  ? new URL("./pyodide/", self.location.href).href
  : `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const PAQUETES = ["numpy", "scipy", "shapely", "pyparsing", "typing-extensions", "fonttools", "micropip"];
const RUEDAS = ["ezdxf-1.4.5-py3-none-any.whl"];

let pyodide = null;
let puente = null;
const tiempos = {};

async function medir(paso, tarea) {
  postMessage({ tipo: "paso", paso });
  const t0 = performance.now();
  const salida = await tarea();
  tiempos[paso] = Math.round(performance.now() - t0);
  return salida;
}

async function iniciar() {
  const base = new URL("./", self.location.href).href;
  pyodide = await medir("pyodide", async () => {
    const { loadPyodide } = await import(PYODIDE_URL + "pyodide.mjs");
    return loadPyodide({ indexURL: PYODIDE_URL });
  });
  await medir("librerias", () => pyodide.loadPackage(PAQUETES));
  await medir("ezdxf", async () => {
    const micropip = pyodide.pyimport("micropip");
    await micropip.install(RUEDAS.map((r) => base + "ruedas/" + r), { deps: false });
  });
  await medir("motor", async () => {
    const zip = await (await fetch(base + "motor.zip?v=" + (params.get("v") || ""))).arrayBuffer();
    pyodide.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/optiweb" });
    pyodide.runPython(
      "import os, sys; os.environ['OPTIMAX_IDIOMA'] = 'es'; sys.path.insert(0, '/home/pyodide/optiweb')");
    puente = pyodide.pyimport("puente");
  });
  return tiempos;
}

// Lo que devuelve Python → JS: texto JSON (objeto), bytes (Uint8Array) o tuplas de esas cosas
function aJs(valor) {
  if (valor && typeof valor.toJs === "function") {
    const v = valor.toJs();
    valor.destroy();
    return Array.isArray(v) ? v.map(aJs) : v;
  }
  if (typeof valor === "string" && (valor[0] === "{" || valor[0] === "[")) return JSON.parse(valor);
  return valor;
}

const inicio = iniciar();

onmessage = async ({ data }) => {
  const { id, op, args } = data;
  try {
    const listos = await inicio;
    if (op === "iniciar") return postMessage({ id, resultado: listos });
    const t0 = performance.now();
    const funcion = puente[op];
    if (!funcion) throw new Error(`Operación desconocida: ${op}`);
    const resultado = aJs(funcion(...(args || [])));
    postMessage({ id, resultado, ms: performance.now() - t0 });
  } catch (error) {
    // de un error de Python, la última línea («ValueError: …») sin el nombre de la excepción
    const lineas = String(error.message || error).trim().split("\n");
    const ultima = lineas[lineas.length - 1].replace(/^[A-Za-z_.]*(Error|Exception|Invalida): /, "");
    postMessage({ id, error: ultima, detalle: lineas.slice(-6).join("\n") });
  }
};
