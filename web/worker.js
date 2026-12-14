// Web Worker: carga Pyodide y el motor de nesting de optiMAX, y corre lo que le pide la página.
// Hay varios workers a la vez (uno por núcleo, menos uno), como los procesos de cálculo del escritorio.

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
    const zip = await (await fetch(base + "motor.zip")).arrayBuffer();
    pyodide.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/optiweb" });
    pyodide.runPython(
      "import os, sys; os.environ['OPTIMAX_IDIOMA'] = 'es'; sys.path.insert(0, '/home/pyodide/optiweb')");
    puente = pyodide.pyimport("puente");
  });
  return tiempos;
}

function aJs(proxy) {
  const v = proxy.toJs();
  proxy.destroy();
  return v;
}

const OPERACIONES = {
  iniciar: () => inicio,
  armar_plan(pedido) {
    const [datos, info] = aJs(puente.armar_plan(JSON.stringify(pedido)));
    return { datos, info: JSON.parse(info) };
  },
  cargar_plan: (datos) => puente.cargar_plan(datos),
  correr(indice) {
    const t0 = performance.now();
    const datos = puente.correr(indice).toJs();
    return { datos, ms: performance.now() - t0 };
  },
  elegir: (lista) => JSON.parse(puente.elegir(lista)),
};

const inicio = iniciar();

onmessage = async ({ data }) => {
  const { id, op, args } = data;
  try {
    await inicio;
    const resultado = await OPERACIONES[op](...(args || []));
    postMessage({ id, resultado });
  } catch (error) {
    postMessage({ id, error: String(error.message || error).trim().split("\n").slice(-3).join("\n") });
  }
};
