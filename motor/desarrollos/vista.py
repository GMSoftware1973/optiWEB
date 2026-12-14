"""Geometría del armado para el visor, a partir de los valores del desarrollo."""
import math

from ezdxf import path

from . import iconos as I
from .t_cil_cil import punto_3d, t_contacto
from .tronco_piramide import vertices

FORMAS = {"rectangulo", "disco", "brida"}


def _parches(esc, primero, segundo):
    objeto = esc.objeto()
    for a, b, c, d in zip(primero, primero[1:], segundo[1:], segundo):
        normal = I._cross(I._sub(b, a), I._sub(d, a))
        I._quad(objeto, a, b, c, d, normal)
    return objeto


def _codo(esc, gen, v, t):
    I.figura_codo_sectores(esc, Rc=v["rc"], r=v["d"] / 2, n_g=v["piezas"],
                            ang=math.radians(v["ang"]), recto=v["recto"], pared=t)


def _ingletes(esc, gen, v, t):
    desvio = gen.id == "desvio_paralelo"
    ang = math.radians(v["ang"] if desvio else gen.angulo(v))
    piso, inclinado = (1, 0, 0), (math.cos(ang), 0, math.sin(ang))
    cero = (0, 0, 0)
    n = I._norm(I._add(piso, inclinado))
    inicio = (-v["l1"], 0, 0)
    r = (v["d"] - t) / 2
    I._caño_inglete(esc, inicio, cero, r, None, (cero, n), I.NARANJA)
    if desvio:
        giro = I._mul(inclinado, gen.largo_inclinado(v))
        I._caño_inglete(esc, cero, giro, r, (cero, n), (giro, n), I._tono(I.NARANJA, .86), costura=True)
        I._caño_inglete(esc, giro, I._add(giro, (v["l3"], 0, 0)), r, (giro, n), None, I.NARANJA, costura=True)
    else:
        I._caño_inglete(esc, cero, I._mul(inclinado, v["l2"]), r, (cero, n), None,
                         I._tono(I.NARANJA, .86), costura=True)


def _codo_rect(esc, gen, v, t):
    ang = math.radians(v["ang"])
    director = (-math.sin(ang), math.cos(ang), 0)
    secciones = []
    for k in range(65):
        a = ang * k / 64
        secciones.append([(r * math.cos(a), r * math.sin(a), z)
                          for r, z in ((v["ri"], 0), (v["ri"] + v["a"], 0),
                                       (v["ri"] + v["a"], v["b"]), (v["ri"], v["b"]))])
    if v["recto1"]:
        secciones.insert(0, [I._add(p, (0, -v["recto1"], 0)) for p in secciones[0]])
    if v["recto2"]:
        secciones.append([I._add(p, I._mul(director, v["recto2"])) for p in secciones[-1]])
    for j in range(4):
        objeto = _parches(esc, [s[j] for s in secciones], [s[(j + 1) % 4] for s in secciones])
        for cara in objeto:
            cara["costura"] = [cara["pts"][0], cara["pts"][1]]


def _cono(esc, gen, v, t):
    mayor = I._circ((0, 0, 0), (1, 0, 0), (0, 1, 0), v["d1"] / 2, 96)
    menor = I._circ((v["exc"], 0, v["h"]), (1, 0, 0), (0, 1, 0), v["d2"] / 2, 96)
    _parches(esc, mayor + mayor[:1], menor + menor[:1])


def _piramide(esc, gen, v, t):
    sup, inf = vertices(v["A"], v["B"], v["a"], v["b"], v["x"], v["y"], v["h"])
    for cara in _parches(esc, sup + sup[:1], inf + inf[:1]):
        cara["arista"] = True


def _transicion(esc, gen, v, t):
    boca, redonda, _, pliegues = gen.superficie(v, t)
    caras = _parches(esc, boca, redonda)
    for i in pliegues:
        caras[i]["costura"] = [boca[i], redonda[i]]


def _tubo_redondo(esc, r, alfa, e, largo, arranque):
    angulos = [math.tau * k / 96 for k in range(96)]
    apoyo = [punto_3d(r, a, arranque(a), alfa, e) for a in angulos]
    boca = [punto_3d(r, a, largo, alfa, e) for a in angulos]
    _parches(esc, apoyo + apoyo[:1], boca + boca[:1])


def _t_cil_cil(esc, gen, v, t):
    alfa, e = math.radians(v["ang"]), v["exc"]
    r, R = gen.perfil(v, t)
    longitud = v["largo_ppal"] if v["ppal"] == "Sí" else 3 * v["dp"]
    I._cilindro_x(esc, -longitud / 2, longitud / 2, v["dp"] / 2, 96)
    _tubo_redondo(esc, r, alfa, e, v["largo"], lambda a: t_contacto(r, R, a, alfa, e))


def _t_cil_rect(esc, gen, v, t):
    alfa = math.radians(v["ang"])
    r = (v["dr"] - t) / 2
    cot = math.cos(alfa) / math.sin(alfa)
    _tubo_redondo(esc, r, alfa, 0, v["largo"], lambda a: r * math.cos(a) * cot)


def _t_rect_cil(esc, gen, v, t):
    principal = v["largo_ppal"] if v["ppal"] == "Sí" else 3 * v["dp"]
    I.figura_t_rect_cil(esc, R=v["dp"] / 2, a=v["a"], b=v["b"] - 2 * t, top=v["largo"], principal=principal)


def _helice(esc, gen, v, t):
    I.figura_helicoide(esc, vueltas=1, R=v["d1"] / 2, r=v["d2"] / 2, paso=v["paso"])


_FIGURAS = {
    "codo_sectores": _codo, "codo_rect": _codo_rect, "tronco_cono": _cono,
    "tronco_piramide": _piramide, "transicion_rect_red": _transicion,
    "curva_directa": _ingletes, "curva_directa_90": _ingletes, "desvio_paralelo": _ingletes,
    "t_cil_cil": _t_cil_cil, "t_cil_rect": _t_cil_rect, "t_rect_cil": _t_rect_cil, "helicoide": _helice,
}
FIGURAS = FORMAS | _FIGURAS.keys()


def _placa(pieza, t, origen=(0, 0)):
    doc = pieza.a_doc(solo_corte=True)
    x, y = origen
    contornos = [[(p.x - x, p.y - y) for p in path.make_path(e).flattening(distance=.05, segments=12)]
                 for e in doc.modelspace()]
    return {"placa": contornos, "espesor": t}


def geometria(gen, v, t, piezas):
    if gen.id in FORMAS:
        return _placa(piezas[0], t)
    escena = I.Escena()
    _FIGURAS[gen.id](escena, gen, v, t)
    caras = [{"puntos": f["pts"], "normal": f["n"], "normales": f.get("normales"),
              "color": "#%02x%02x%02x" % f["col"],
              "arista": f.get("arista"), "costura": f.get("costura")}
             for objeto in escena.objetos for f in objeto]
    datos = {"caras": caras}
    if gen.id == "t_cil_rect" and v["cara"] == "Sí":
        # La chapa de apoyo es la última pieza, ya con su agujero circular o elíptico.
        datos.update(_placa(piezas[-1], t, (v["cara_l"] / 2, v["cara_w"] / 2)))
    return datos
