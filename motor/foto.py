"""Foto → pieza (optiMAX): foto de una pieza plana apoyada sobre la hoja de calibración → contornos limpios
(rectas, arcos y círculos reales, no una polilínea de píxeles), listos para el nesting.

Sin interfaz (la ventana es ui_foto.py). Pasos:
  1. Hoja de calibración (A4 / Carta / A3): 4 marcadores ArUco en las esquinas (ids 0-3, iguales en todos los
     papeles: el papel se reconoce por cuál geometría encaja mejor) y un recuadro de trabajo.
  2. Foto (Foto): marcadores → homografía (perspectiva) a la hoja; pose de la cámara (altura y punto bajo la
     cámara) para corregir el paralaje por espesor; zona de trabajo rectificada a PXMM px/mm.
  3. Detección (Foto.mascara): umbral automático (Otsu sobre la imagen con la iluminación corregida) ± ajuste del
     usuario, brillos del metal por textura, limpieza, la mancha más grande = la pieza; espesor: pieza = S ∩ S/k.
  4. Geometría (Foto.geometria): contornos → tramos (recta o arco, partir y fusionar con tolerancia; lo que son
     pocas rectas con esquina no se toma como arco). Se comprueba el ajuste final contra el borde medido y que
     los agujeros queden dentro de la pieza. Un ajuste de referencia del exterior fija el eje X antes de llevarla al origen.
  5. a_doc(): documento ezdxf (LINE / ARC / CIRCLE en la capa CORTE) para Pieza(doc=...).
Medido con fotos simuladas (cámara inclinada, luz despareja, desenfoque, JPEG, espesor 6-10 mm): ±0,07 mm en
medidas y diámetros. Con fotos reales depende de la luz, los brillos y que la hoja esté plana.
"""
from copy import copy
import math
import os

import numpy as np
import cv2
from scipy.spatial import cKDTree
from shapely.geometry import Polygon

import idioma

# ---------------------------------------------------------------- hoja de calibración
PAPELES = {"A4": (210.0, 297.0), idioma.marca("Carta"): (215.9, 279.4), "A3": (297.0, 420.0)}   # clave = dato (en español)
MARGEN = 10.0      # mm del borde del papel al marcador
LADO = 25.0        # mm lado del marcador (incluye su borde negro)
SEP = 3.0          # mm entre marcadores y zona de trabajo
PXMM = 10.0        # resolución de la imagen rectificada (px por mm)
DICT = cv2.aruco.DICT_4X4_50

# detección y ajuste
PARAMS = {"umbral": 0, "brillos": 5, "limpieza": 1, "espesor": 0.0, "tol": 0.3,
          "escuadrar": True, "redondear": True, "control_x": None, "control_y": None}
UMBRAL_RANGO = 60          # el deslizador mueve el umbral automático ± esto (niveles de gris)
UMBRAL_BASE = 15           # el automático = Otsu + esto (medido en 4 fotos reales: Otsu solo achica 0,1-0,3 mm)
UMBRAL_TOPE = 185          # el automático no pasa de acá (el papel queda en 200 tras corregir la luz)
MIN_AGUJERO = 2.0          # mm: agujeros de menos diámetro equivalente se ignoran (manchas)
COBERTURA_CIRCULO = math.radians(300)  # ángulo mínimo respaldado por el contorno medido
PASO_VALIDACION = 0.1      # mm entre muestras al comparar bordes cerrados
MIN_ARCO = 4.0             # mm: arcos más cortos entre dos rectas = esquina viva redondeada por el desenfoque
SUAVIZADO = 1.5            # puntos (sigma) del suavizado del contorno
TOL_ORIENTACION = 0.3      # mm del ajuste que fija el eje X, independiente de la tolerancia del DXF
LIM_ESCUADRA = 1.5         # °: rectas a menos de esto de 0/45/90° (respecto de la principal) se escuadran
ERROR_MAX = 1.0            # mm RMS de los marcadores: más = hoja equivocada, doblada o foto movida
ERROR_AVISO = 0.4
RES_MIN = 3.0              # px de la foto por mm de la hoja
CONTRASTE_MIN = 25.0       # niveles de gris entre lo oscuro y el papel (papel ≈ 200): menos = hoja vacía
CONTRASTE_AVISO = 40.0     # contraste bajo, pero todavía se puede revisar la detección
F_ARCO = 1.0               # un arco vale si hasta MAX_RECTAS rectas con esquina no ajustan igual de bien (× su desvío)
MAX_RECTAS = 3             # rectas que se prueban en lugar de un arco (esquina – tramo – esquina)
GIRO_ESQ = 12.0            # °: giro entre dos rectas seguidas que ya es una esquina y no una curva suave
D_ESQUINA = 0.5            # mm: una esquina viva redondeada por el desenfoque queda a menos de esto del contorno
IMAN_MM = 1.5              # radio del imán al borde (mm)
FOCAL_DEF = 26.0           # focal equivalente 35 mm de la cámara principal de un celular (si la foto no trae EXIF)


def _c(v, dec=1):
    """Número para mensajes: coma decimal, sin ceros de más."""
    return idioma.corto(v, dec)


class FotoError(Exception):
    """Problema con la foto que tiene que resolver el usuario (el mensaje se muestra tal cual)."""


def layout(papel):
    """(ancho, alto, marcadores {id: (x, y)}, zona (x0, y0, x1, y1), control x, control y) en mm, y hacia abajo."""
    W, H = PAPELES[papel]
    m, s = MARGEN, LADO
    marc = {0: (m, m), 1: (W - m - s, m), 2: (W - m - s, H - m - s), 3: (m, H - m - s)}
    zona = (m, m + s + SEP, W - m, H - m - s - SEP)
    return W, H, marc, zona, W - 2 * m, H - 2 * m


def esquinas_mm(x0, y0, s=LADO):
    return [(x0, y0), (x0 + s, y0), (x0 + s, y0 + s), (x0, y0 + s)]


def imagen_hoja(papel, dpi=600):
    from PIL import Image, ImageDraw, ImageFont
    W, H, marc, zona, cx, cy = layout(papel)
    ppm = dpi / 25.4
    img = Image.new("L", (round(W * ppm), round(H * ppm)), 255)
    d = ImageDraw.Draw(img)
    dic = cv2.aruco.getPredefinedDictionary(DICT)
    n = round(LADO * ppm)
    for i, (x, y) in marc.items():
        mk = cv2.aruco.generateImageMarker(dic, i, n)
        img.paste(Image.fromarray(mk), (round(x * ppm), round(y * ppm)))

    # recuadro de la zona de trabajo (línea gris cortada)
    x0, y0, x1, y1 = [v * ppm for v in zona]
    paso, raya = 4 * ppm, 2 * ppm
    for (a, b, horiz) in (((x0, y0), x1, True), ((x0, y1), x1, True),
                          ((x0, y0), y1, False), ((x1, y0), y1, False)):
        p = a[0] if horiz else a[1]
        while p < b:
            q = min(p + raya, b)
            if horiz:
                d.line([(p, a[1]), (q, a[1])], fill=170, width=2)
            else:
                d.line([(a[0], p), (a[0], q)], fill=170, width=2)
            p += paso

    def fuente(pt):
        size = round(pt / 72 * dpi)
        for f in ("arial.ttf", "DejaVuSans.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(f, size)
            except OSError:
                pass
        return ImageFont.load_default(size=size)

    xt = (MARGEN + LADO + 4) * ppm
    f1, f2 = fuente(10), fuente(6.5)
    d.text((xt, (MARGEN + 1) * ppm), idioma.trad("optiMAX · Foto a DXF · hoja {papel}", papel=idioma.trad_var(papel)), font=f1, fill=0)
    d.text((xt, (MARGEN + 7.5) * ppm), idioma.trad("Imprimir a TAMAÑO REAL (100 %), sin «Ajustar a página»."),
           font=f2, fill=0)
    d.text((xt, (MARGEN + 11.5) * ppm), idioma.trad("Pieza dentro del recuadro, sin tapar los 4 cuadros negros."),
           font=f2, fill=0)
    d.text((xt, (MARGEN + 15.5) * ppm), idioma.trad("Luz pareja, sin sombras. Foto de arriba, de lejos y con zoom."),
           font=f2, fill=0)
    yb = (H - MARGEN - LADO + 3) * ppm
    d.text((xt, yb), idioma.trad("CONTROL: medir con regla entre bordes exteriores de los cuadros negros:"),
           font=f2, fill=0)
    d.text((xt, yb + 4 * ppm), idioma.trad("horizontal = {cx} mm    vertical = {cy} mm", cx=_c(cx), cy=_c(cy)),
           font=f1, fill=0)
    d.text((xt, yb + 10.5 * ppm), idioma.trad("Si no da, cargá lo medido en «Control de la hoja» (optiMAX)."),
           font=f2, fill=0)
    return img


def guardar_hoja(papel, ruta, dpi=600):
    """PDF de la hoja de calibración, a tamaño real."""
    imagen_hoja(papel, dpi).save(ruta, "PDF", resolution=dpi)
    return ruta


# ---------------------------------------------------------------- geometría básica
def ajuste_recta(P):
    c = P.mean(axis=0)
    _, _, vt = np.linalg.svd(P - c, full_matrices=False)
    d, nrm = vt[0], vt[1]
    dev = np.abs((P - c) @ nrm)
    return c, d, float(dev.max())


def ajuste_circulo(P, iters=8):
    x, y = P[:, 0], P[:, 1]
    A = np.column_stack([x, y, np.ones_like(x)])
    b = x * x + y * y
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    cx, cy = sol[0] / 2, sol[1] / 2
    r = math.sqrt(max(sol[2] + cx * cx + cy * cy, 1e-12))
    for _ in range(iters):                                     # ajuste geométrico (Gauss-Newton)
        dx, dy = x - cx, y - cy
        rho = np.hypot(dx, dy) + 1e-12
        J = np.column_stack([-dx / rho, -dy / rho, -np.ones_like(rho)])
        res = rho - r
        delta, *_ = np.linalg.lstsq(J, -res, rcond=None)
        cx, cy, r = cx + delta[0], cy + delta[1], r + delta[2]
        if np.abs(delta).max() < 1e-6:
            break
    dev = np.abs(np.hypot(x - cx, y - cy) - r)
    return np.array([cx, cy]), float(r), float(dev.max())


def barrido(P, c):
    a = np.unwrap(np.arctan2(P[:, 1] - c[1], P[:, 0] - c[0]))
    return float(a[-1] - a[0])


def interseccion_rectas(c1, d1, c2, d2):
    M = np.array([d1, -d2]).T
    if abs(np.linalg.det(M)) < 1e-9:
        return None
    t = np.linalg.solve(M, c2 - c1)
    return c1 + t[0] * d1


def interseccion_recta_circulo(c, d, cc, r, q):
    f = c - cc
    b = 2 * f @ d
    cte = f @ f - r * r
    disc = b * b - 4 * cte
    pie = c + d * (-(f @ d))                                   # pie de la perpendicular
    if disc <= 0 or abs(np.linalg.norm(pie - cc) - r) < 0.02:
        return pie                                             # tangente (empalme)
    s = math.sqrt(disc)
    cands = [c + d * ((-b - s) / 2), c + d * ((-b + s) / 2)]
    return min(cands, key=lambda p: np.linalg.norm(p - q))


def interseccion_circulos(c1, r1, c2, r2, q):
    dv = c2 - c1
    D = np.linalg.norm(dv)
    if D < 1e-9 or D > r1 + r2 or D < abs(r1 - r2):
        return None
    a = (r1 * r1 - r2 * r2 + D * D) / (2 * D)
    h = math.sqrt(max(r1 * r1 - a * a, 0))
    m = c1 + a * dv / D
    nrm = np.array([-dv[1], dv[0]]) / D
    return min([m + h * nrm, m - h * nrm], key=lambda p: np.linalg.norm(p - q))


# ---------------------------------------------------------------- ajuste de contornos
class Tramo:
    def __init__(self, tipo, P):
        self.tipo, self.P = tipo, P
        self.ajustar()

    def ajustar(self):
        if self.tipo == "L":
            self.c, self.d, self.dev = ajuste_recta(self.P)
            if (self.P[-1] - self.P[0]) @ self.d < 0:
                self.d = -self.d
        else:
            self.cc, self.r, self.dev = ajuste_circulo(self.P)
            self.sw = barrido(self.P, self.cc)

    def largo(self):
        return float(np.linalg.norm(self.P[-1] - self.P[0]))


def _pocas_rectas(P, tol, maximo=None):
    """¿P son hasta `maximo` rectas (dentro de tol) con alguna esquina marcada entre ellas? Entonces no es un arco:
    con piezas de detalles chicos (dientes de 3-4 mm) un «flanco + esquina» o «esquina + punta + esquina» entra en
    un arco dentro de la tolerancia. Una curva suave partida en rectas gira poco en cada unión y sigue siendo arco."""
    maximo = MAX_RECTAS if maximo is None else maximo
    rectas, pila = [], [P]
    while pila:
        Q = pila.pop()
        if len(Q) < 4 or ajuste_recta(Q)[2] <= tol:
            rectas.append(Q)
        else:
            a, ab = Q[0], Q[-1] - Q[0]
            L = np.linalg.norm(ab)
            k = len(Q) // 2 if L < 1e-6 else int(np.argmax(np.abs((Q - a) @ (np.array([-ab[1], ab[0]]) / L))))
            k = min(max(k, 1), len(Q) - 2)
            pila += [Q[k:], Q[:k + 1]]                         # la segunda mitad sale después (se conserva el orden)
        if len(rectas) + len(pila) > maximo:
            return False
    ds = []
    for Q in rectas:
        d = ajuste_recta(Q)[1] if len(Q) > 2 else Q[-1] - Q[0]
        d = d / max(np.linalg.norm(d), 1e-12)
        ds.append(d if (Q[-1] - Q[0]) @ d >= 0 else -d)
    return any(math.degrees(math.acos(max(-1.0, min(1.0, float(u @ v))))) > GIRO_ESQ for u, v in zip(ds, ds[1:]))


def probar(P, tol, min_arco):
    """Devuelve el mejor tramo único que ajusta P dentro de tol, o None."""
    c, d, dev = ajuste_recta(P)
    if dev <= tol:
        return Tramo("L", P)
    if len(P) >= 8:
        cc, r, devc = ajuste_circulo(P)
        sw = abs(barrido(P, cc))
        if devc <= tol and r < 5000 and sw > math.radians(min_arco):
            if _pocas_rectas(P, F_ARCO * devc + 0.02):
                return None                                    # esquinas (diente, chaflán): no es un arco
            return Tramo("A", P)
    return None


def partir(P, tol, min_arco):
    """Parte P en tramos (recta o arco) dentro de tol: si no ajusta, se corta en el punto más lejano de la cuerda.
    Iterativo (sin recursión), conserva el orden."""
    out, pila = [], [P]
    while pila:
        Q = pila.pop()
        t = probar(Q, tol, min_arco)
        if t is not None or len(Q) < 6:
            out.append(t if t is not None else Tramo("L", Q))
            continue
        a, b = Q[0], Q[-1]
        ab = b - a
        L = np.linalg.norm(ab)
        if L < 1e-6:
            k = len(Q) // 2
        else:
            nrm = np.array([-ab[1], ab[0]]) / L
            k = int(np.argmax(np.abs((Q - a) @ nrm)))
        k = min(max(k, 2), len(Q) - 3)
        pila.append(Q[k:])                 # la segunda mitad sale después
        pila.append(Q[:k + 1])
    return out


def fusionar(tramos, tol, min_arco):
    cambio = True
    while cambio and len(tramos) > 1:
        cambio = False
        i = 0
        while i < len(tramos) and len(tramos) > 1:
            j = (i + 1) % len(tramos)
            P = np.vstack([tramos[i].P, tramos[j].P[1:]])
            t = probar(P, tol, min_arco)
            if t is not None:
                if j == 0:                                     # cierre circular
                    tramos = [t] + tramos[1:-1]
                else:
                    tramos[i:j + 1] = [t]
                cambio = True
            else:
                i += 1
    return tramos


def suavizar(P, sigma):
    if sigma <= 0:
        return P
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    Pp = np.vstack([P[-r:], P, P[:r]])
    out = np.column_stack([np.convolve(Pp[:, 0], k, "valid"), np.convolve(Pp[:, 1], k, "valid")])
    return out


def ajustar_contorno(P, tol, min_arco=5.0, tol_circulo=None):
    """P: puntos (N,2) de un contorno cerrado en mm. Ajusta un círculo o una serie de tramos."""
    cc, r, dev = ajuste_circulo(P)
    if r > 0 and dev <= (tol_circulo or tol):
        angulos = np.sort(np.arctan2(P[:, 1] - cc[1], P[:, 0] - cc[0]))
        hueco = np.diff(np.r_[angulos, angulos[0] + math.tau]).max()
        if math.tau - hueco >= COBERTURA_CIRCULO:
            return ("C", cc, r, dev)
    k = max(5, int(1.5 * PXMM))                               # arrancar en la esquina más marcada
    v1 = P - np.roll(P, k, axis=0)
    v2 = np.roll(P, -k, axis=0) - P
    ang = np.abs(np.arctan2(v1[:, 0] * v2[:, 1] - v1[:, 1] * v2[:, 0], (v1 * v2).sum(1)))
    s = int(np.argmax(ang))
    Pa = np.vstack([P[s:], P[:s + 1]])
    tramos = fusionar(partir(Pa, tol, min_arco), tol, min_arco)
    return ("T", tramos, max(t.dev for t in tramos))


def escuadrar(tramos, a0, lim_deg):
    for t in tramos:
        if t.tipo != "L":
            continue
        a = math.degrees(math.atan2(t.d[1], t.d[0]))
        rel = (a - a0) % 45.0
        corr = -rel if rel < 22.5 else 45.0 - rel
        if abs(corr) <= lim_deg:
            na = math.radians(a + corr)
            t.d = np.array([math.cos(na), math.sin(na)])


def redondear(v, paso, lim=0.2):
    if paso <= 0:
        return v
    w = round(v / paso) * paso
    return w if abs(w - v) <= lim else v


def quitar_arcos_chicos(tramos, min_mm, min_linea=1.5):
    """Un tramo muy corto entre dos rectas que forman esquina suele ser una esquina viva
    redondeada o achaflanada por el desenfoque: se elimina y las rectas se cortan entre sí. Solo si ese cruce cae
    a menos de D_ESQUINA del contorno medido: si queda lejos, el tramo es real (punta o fondo de un diente,
    chaflán, radio chico) y se deja."""
    cambio = True
    while cambio and len(tramos) > 3:
        cambio = False
        for i, t in enumerate(tramos):
            corto = (abs(t.sw) * t.r < min_mm) if t.tipo == "A" else (t.largo() < min_linea)
            if not corto:
                continue
            a, b = tramos[i - 1], tramos[(i + 1) % len(tramos)]
            if a.tipo == "L" and b.tipo == "L" and abs(a.d[0] * b.d[1] - a.d[1] * b.d[0]) > math.sin(math.radians(10)):
                v = interseccion_rectas(a.c, a.d, b.c, b.d)
                if v is None or np.min(np.linalg.norm(t.P - v, axis=1)) > D_ESQUINA:
                    continue                                   # tramo real, no una esquina redondeada
                a.P = np.vstack([a.P, t.P[1:]])               # los puntos pasan a la recta anterior
                del tramos[i]
                cambio = True
                break
    return tramos


def contorno_de_tramos(tramos, paso_red, limite_union=2.0):
    """Calcula vértices limpios entre tramos y devuelve un Contorno (vértices + bulge de cada tramo)."""
    n = len(tramos)
    for t in tramos:
        if t.tipo == "A":
            t.r = redondear(t.r, paso_red / 2)                # paso de diámetro -> paso de radio
    # arco entre dos rectas = empalme: centro recalculado para que sea tangente a ambas
    for i, t in enumerate(tramos):
        a, b = tramos[i - 1], tramos[(i + 1) % n]
        if t.tipo != "A" or a.tipo != "L" or b.tipo != "L" or n < 3:
            continue
        if abs(a.d[0] * b.d[1] - a.d[1] * b.d[0]) < math.sin(math.radians(10)):
            continue
        offs = []
        for ln in (a, b):
            nr = np.array([-ln.d[1], ln.d[0]])
            lado = 1.0 if (t.cc - ln.c) @ nr >= 0 else -1.0
            offs.append(ln.c + lado * t.r * nr)
        cn = interseccion_rectas(offs[0], a.d, offs[1], b.d)
        if cn is not None and np.linalg.norm(cn - t.cc) < 0.5 * t.r + 1.0:
            t.cc = cn
    V = []
    for i in range(n):
        a, b = tramos[i], tramos[(i + 1) % n]
        q = a.P[-1]
        v = None
        if a.tipo == "L" and b.tipo == "L":
            if abs(a.d[0] * b.d[1] - a.d[1] * b.d[0]) > math.sin(math.radians(3)):
                v = interseccion_rectas(a.c, a.d, b.c, b.d)
            else:
                v = a.c + a.d * ((q - a.c) @ a.d)
        elif a.tipo == "L" or b.tipo == "L":
            ln, ar = (a, b) if a.tipo == "L" else (b, a)
            v = interseccion_recta_circulo(ln.c, ln.d, ar.cc, ar.r, q)
        else:
            v = interseccion_circulos(a.cc, a.r, b.cc, b.r, q)
        # el vértice tiene que quedar cerca del contorno medido (una esquina viva lo aleja poco)
        cerca = np.vstack([a.P[-40:], b.P[:40]])
        if v is None or np.min(np.linalg.norm(cerca - v, axis=1)) > limite_union:
            v = q
        V.append(np.asarray(v, float))
    vs, bs = [], []
    for i, t in enumerate(tramos):
        ps, pe = V[i - 1], V[i]
        if np.linalg.norm(pe - ps) < 1e-3:
            continue
        b = 0.0
        if t.tipo == "A":
            _, _, _, a0, a1 = arco_por_extremos(ps, pe, t.r, t.sw)
            th = math.radians((a1 - a0) % 360.0) * (1 if t.sw > 0 else -1)
            b = math.tan(th / 4)
        vs.append(ps)
        bs.append(b)
    return Contorno(vs, bs)


def arco_por_extremos(ps, pe, r, sw):
    ch = pe - ps
    L = np.linalg.norm(ch)
    r = max(r, L / 2 + 1e-9)
    h = math.sqrt(max(r * r - (L / 2) ** 2, 0))
    u = ch / L
    izq = np.array([-u[1], u[0]])
    ccw = sw > 0
    mayor = abs(sw) > math.pi
    lado = 1 if (ccw != mayor) else -1                        # CCW menor -> centro a la izquierda
    c = (ps + pe) / 2 + lado * h * izq
    a_s = math.degrees(math.atan2(ps[1] - c[1], ps[0] - c[0]))
    a_e = math.degrees(math.atan2(pe[1] - c[1], pe[0] - c[0]))
    if ccw:
        return ("ARC", c, r, a_s, a_e)
    return ("ARC", c, r, a_e, a_s)


# ---------------------------------------------------------------- geometría editable
# Un contorno cerrado = vértices V[i] y, por cada tramo V[i] → V[i+1], un «bulge» B[i] como en DXF: 0 = recta;
# si no, tan(ángulo del arco / 4), positivo = antihorario (el arco sale hacia la DERECHA del sentido de avance).
# El exterior va antihorario y los agujeros horario, así que un bulge positivo siempre sale hacia afuera del material.
def arco_bulge(p, q, b):
    """(centro, radio) del arco de p a q con bulge b ≠ 0."""
    ch = q - p
    L = float(np.linalg.norm(ch))
    nl = np.array([-ch[1], ch[0]]) / L
    return (p + q) / 2 + nl * (L / 2) * (1 - b * b) / (2 * b), (L / 2) * (1 + b * b) / (2 * abs(b))


def medio_bulge(p, q, b):
    """Punto medio del arco (o de la recta si b = 0)."""
    ch = q - p
    L = float(np.linalg.norm(ch))
    if L < 1e-12:
        return p.copy()
    nl = np.array([-ch[1], ch[0]]) / L
    return (p + q) / 2 - nl * (b * L / 2)


def circulo_tres(a, b, c):
    """(centro, radio) del círculo por tres puntos, o (None, None) si están alineados."""
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-12:
        return None, None
    ux = ((a @ a) * (b[1] - c[1]) + (b @ b) * (c[1] - a[1]) + (c @ c) * (a[1] - b[1])) / d
    uy = ((a @ a) * (c[0] - b[0]) + (b @ b) * (a[0] - c[0]) + (c @ c) * (b[0] - a[0])) / d
    cc = np.array([ux, uy])
    return cc, float(np.linalg.norm(a - cc))


def bulge_por_tres(p, m, q):
    """Bulge del arco de p a q que pasa por m (0 si los tres están alineados)."""
    ch = q - p
    L = float(np.linalg.norm(ch))
    if L < 1e-9:
        return 0.0
    nl = np.array([-ch[1], ch[0]]) / L
    h = float((m - p) @ nl)                                    # > 0: m a la izquierda de la cuerda
    if abs(h) < 1e-4 * max(1.0, L):
        return 0.0
    cc, r = circulo_tres(p, m, q)
    if cc is None:
        return 0.0
    th = 2 * math.asin(min(1.0, L / (2 * r)))
    if (float((cc - p) @ nl) * h) > 0:                        # centro del mismo lado que m: arco mayor
        th = 2 * math.pi - th
    return (1.0 if h < 0 else -1.0) * math.tan(th / 4)


def _angulo(v):
    return math.degrees(math.atan2(v[1], v[0]))


class Contorno:
    tipo = "contorno"

    def __init__(self, V, B):
        self.V = [np.asarray(v, float).copy() for v in V]
        self.B = [float(b) for b in B]

    def copia(self):
        return Contorno(self.V, self.B)

    def tramo(self, i):
        n = len(self.V)
        return self.V[i % n], self.V[(i + 1) % n], self.B[i % n]

    def entidades(self):
        out = []
        for i in range(len(self.V)):
            p, q, b = self.tramo(i)
            if np.linalg.norm(q - p) < 1e-6:
                continue
            if abs(b) < 1e-9:
                out.append(("LINE", p.copy(), q.copy()))
            else:
                c, r = arco_bulge(p, q, b)
                ap, aq = _angulo(p - c), _angulo(q - c)
                out.append(("ARC", c, r, ap, aq) if b > 0 else ("ARC", c, r, aq, ap))
        return out

    def puntos_tramo(self, i, paso=0.3):
        """Puntos del tramo i, de V[i] a V[i+1] (en orden)."""
        p, q, b = self.tramo(i)
        if abs(b) < 1e-9:
            return np.array([p, q])
        c, r = arco_bulge(p, q, b)
        th = 4 * math.atan(b)
        n = max(4, int(abs(th) * r / paso))
        a = math.atan2(p[1] - c[1], p[0] - c[0]) + np.linspace(0, th, n + 1)
        return c + r * np.column_stack([np.cos(a), np.sin(a)])

    def area(self):
        P = np.vstack([self.puntos_tramo(i, 1.0)[:-1] for i in range(len(self.V))])
        return 0.5 * float(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]))


class Circulo:
    tipo = "circulo"

    def __init__(self, c, r, r_med=None):
        self.c = np.asarray(c, float).copy()
        self.r = float(r)
        self.r_med = float(r if r_med is None else r_med)

    def copia(self):
        return Circulo(self.c, self.r, self.r_med)

    def entidades(self):
        return [("CIRCLE", self.c.copy(), self.r, self.r_med)]


class Geometria:
    """Partes de la pieza (la 0 es el exterior; el resto, agujeros) en mm con y hacia arriba, en el marco de la hoja
    (antes de girar y llevar al origen). a0 = ángulo (°) del borde recto principal: al final se gira -a0.
    marco = (zx0, zy0, sx, sy) para pasar a píxeles de la zona rectificada. Las operaciones las usa el editor."""
    def __init__(self, partes, a0, marco):
        self.partes, self.a0, self.marco = partes, float(a0), tuple(marco)

    def copia(self):
        return Geometria([p.copia() for p in self.partes], self.a0, self.marco)

    def a_px(self, P):
        zx0, zy0, sx, sy = self.marco
        P = np.asarray(P, float).reshape(-1, 2)
        return np.column_stack([(P[:, 0] / sx - zx0) * PXMM, (-P[:, 1] / sy - zy0) * PXMM])

    def a_mm(self, P):
        zx0, zy0, sx, sy = self.marco
        P = np.asarray(P, float).reshape(-1, 2)
        return np.column_stack([(P[:, 0] / PXMM + zx0) * sx, -(P[:, 1] / PXMM + zy0) * sy])

    def entidades(self):
        return [e for p in self.partes for e in p.entidades()]

    # ---- operaciones de edición (k = parte, i = vértice / tramo)
    def mover_vertice(self, k, i, p):
        self.partes[k].V[i] = np.asarray(p, float).copy()

    def mover_medio(self, k, i, m):
        """Arrastrar el punto medio de un tramo: el tramo pasa por m (recta si queda alineado)."""
        p, q, _ = self.partes[k].tramo(i)
        self.partes[k].B[i] = bulge_por_tres(p, np.asarray(m, float), q)

    def desplazar_tramo(self, k, i, delta):
        """Mueve el tramo en paralelo (solo la componente perpendicular a su cuerda)."""
        C = self.partes[k]
        p, q, _ = C.tramo(i)
        ch = q - p
        L = np.linalg.norm(ch)
        if L < 1e-9:
            return
        nl = np.array([-ch[1], ch[0]]) / L
        d = nl * float(np.asarray(delta, float) @ nl)
        n = len(C.V)
        C.V[i % n] = C.V[i % n] + d
        C.V[(i + 1) % n] = C.V[(i + 1) % n] + d

    def insertar_vertice(self, k, i, p):
        """Parte el tramo i en el punto de él más cercano a p. Devuelve el índice del vértice nuevo."""
        C = self.partes[k]
        a, b_, bul = C.tramo(i)
        p = np.asarray(p, float)
        if abs(bul) < 1e-9:
            u = b_ - a
            t = min(0.95, max(0.05, float((p - a) @ u / max(u @ u, 1e-12))))
            C.V.insert(i + 1, a + t * u)
            C.B[i:i + 1] = [0.0, 0.0]
        else:
            c, r = arco_bulge(a, b_, bul)
            th = 4 * math.atan(bul)
            ang = lambda v: math.atan2(v[1] - c[1], v[0] - c[0])   # noqa: E731
            t1 = (ang(p) - ang(a)) % (2 * math.pi)
            if th < 0:
                t1 = t1 - 2 * math.pi
            t1 = min(max(t1 / th, 0.05), 0.95) * th               # fracción del barrido, sin extremos
            m = c + r * np.array([math.cos(ang(a) + t1), math.sin(ang(a) + t1)])
            C.V.insert(i + 1, m)
            C.B[i:i + 1] = [math.tan(t1 / 4), math.tan((th - t1) / 4)]
        return i + 1

    def borrar_vertice(self, k, i):
        """Saca el vértice i: los dos tramos que llegaban ahí quedan en una sola recta."""
        C = self.partes[k]
        n = len(C.V)
        if n <= 3:
            raise ValueError(idioma.trad("El contorno necesita al menos 3 vértices."))
        del C.V[i % n]
        del C.B[i % n]
        C.B[(i - 1) % (n - 1)] = 0.0

    def a_arco(self, k, i, flecha=None):
        """Curva el tramo hacia afuera del material (flecha por defecto: 10 % de la cuerda, hasta 5 mm);
        después se ajusta arrastrando el punto medio o con el radio exacto."""
        p, q, _ = self.partes[k].tramo(i)
        L = float(np.linalg.norm(q - p))
        if L < 1e-6:
            return
        s = min(5.0, 0.1 * L) if flecha is None else float(flecha)
        self.partes[k].B[i] = 2 * s / L

    def a_recta(self, k, i):
        self.partes[k].B[i] = 0.0

    def info_tramo(self, k, i):
        """(largo de la cuerda, ángulo en la pieza final (°), radio o None)."""
        p, q, b = self.partes[k].tramo(i)
        r = None if abs(b) < 1e-9 else arco_bulge(p, q, b)[1]
        return float(np.linalg.norm(q - p)), (_angulo(q - p) - self.a0 + 180) % 360 - 180, r

    def fijar_recta(self, k, i, largo, angulo):
        """La recta i arranca en V[i] y termina a `largo` mm con `angulo` (° en la pieza final)."""
        if largo <= 0:
            raise ValueError(idioma.trad("El largo tiene que ser mayor que 0."))
        C = self.partes[k]
        a = math.radians(angulo + self.a0)
        C.V[(i + 1) % len(C.V)] = C.V[i % len(C.V)] + largo * np.array([math.cos(a), math.sin(a)])

    def fijar_radio(self, k, i, r):
        C = self.partes[k]
        p, q, b = C.tramo(i)
        L = float(np.linalg.norm(q - p))
        if r < L / 2 - 1e-9:
            raise ValueError(idioma.trad("El radio no puede ser menor que la mitad de la cuerda ({v1} mm).", v1=_c(L / 2, 2)))
        th = 2 * math.asin(min(1.0, L / (2 * r)))
        if abs(b) > 1:
            th = 2 * math.pi - th
        C.B[i] = (1.0 if b >= 0 else -1.0) * math.tan(th / 4)

    def fijar_diametro(self, k, d):
        if d <= 0:
            raise ValueError(idioma.trad("El diámetro tiene que ser mayor que 0."))
        P = self.partes[k]
        P.r = P.r_med = d / 2

    def mover_circulo(self, k, c):
        self.partes[k].c = np.asarray(c, float).copy()

    def radio_circulo(self, k, r):
        P = self.partes[k]
        P.r = P.r_med = max(0.5, float(r))

    def borrar_parte(self, k):
        if k == 0:
            raise ValueError(idioma.trad("El contorno exterior no se puede borrar (se puede dibujar de nuevo a mano)."))
        del self.partes[k]

    def agregar_circulo(self, c, r):
        self.partes.append(Circulo(c, r))
        return len(self.partes) - 1

    def contorno_manual(self, pts):
        """Reemplaza el exterior por el polígono marcado a mano (rectas; después se pueden curvar)."""
        if len(pts) < 3:
            raise ValueError(idioma.trad("Hacen falta al menos 3 puntos."))
        C = Contorno(pts, [0.0] * len(pts))
        if C.area() < 0:
            C = Contorno(pts[::-1], [0.0] * len(pts))
        self.partes[0] = C


def medir(geo):
    """Resultado (entidades finales y medidas) de una Geometria: se gira -a0 y se lleva al origen."""
    R = Resultado()
    R.geo = geo
    exterior = geo.partes[0].entidades() if geo.partes else []
    if not exterior:
        raise FotoError(idioma.trad("La pieza no tiene contorno."))
    ents = exterior + [e for parte in geo.partes[1:] for e in parte.entidades()]
    R.trazos = [(e[0], geo.a_px(muestrear(e, 0.3))) for e in ents]
    R.giro = -geo.a0
    th = math.radians(-geo.a0)
    Rot = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
    ents = transformar(ents, Rot, np.zeros(2))
    borde = np.vstack([muestrear(e, 0.1) for e in ents[:len(exterior)]])
    ents = transformar(ents, np.eye(2), -borde.min(axis=0))
    R.ents = ents
    R.ancho, R.alto = (float(v) for v in np.ptp(borde, axis=0))
    R.lineas = sum(e[0] == "LINE" for e in ents)
    R.arcos = sum(e[0] == "ARC" for e in ents)
    R.circulos = sum(e[0] == "CIRCLE" for e in ents)
    ext_circ = isinstance(geo.partes[0], Circulo)
    circ = [e for e in ents if e[0] == "CIRCLE"]
    if ext_circ:
        circ = circ[1:]                                         # disco: el exterior no es un agujero
    R.agujeros = [(2 * e[2], 2 * e[3], float(e[1][0]), float(e[1][1])) for e in circ]
    R.radios = [float(e[2]) for e in ents if e[0] == "ARC"]
    return R


# ---------------------------------------------------------------- utilidades de entidades
def muestrear(e, paso=0.5):
    if e[0] == "LINE":
        return np.array([e[1], e[2]])
    if e[0] == "CIRCLE":
        a = np.linspace(0, 2 * math.pi, 180)
        return e[1] + e[2] * np.column_stack([np.cos(a), np.sin(a)])
    _, c, r, a0, a1 = e
    sw = (a1 - a0) % 360.0
    nseg = max(4, int(math.radians(sw) * r / paso))
    a = np.radians(a0 + np.linspace(0, sw, nseg + 1))
    return c + r * np.column_stack([np.cos(a), np.sin(a)])


def transformar(ents, R, T):
    """Rota (matriz 2x2 R) y traslada (T) entidades."""
    ang = math.degrees(math.atan2(R[1, 0], R[0, 0]))
    out = []
    for e in ents:
        if e[0] == "LINE":
            out.append(("LINE", R @ e[1] + T, R @ e[2] + T))
        elif e[0] == "CIRCLE":
            out.append(("CIRCLE", R @ e[1] + T, e[2]) + tuple(e[3:]))
        else:
            out.append(("ARC", R @ e[1] + T, e[2], e[3] + ang, e[4] + ang))
    return out


# ---------------------------------------------------------------- foto
def leer_imagen(ruta):
    """(imagen BGR ya girada según el EXIF, focal equivalente 35 mm del EXIF o None). Pillow abre rutas con
    acentos en Windows (cv2.imread no)."""
    from PIL import Image, ImageOps
    try:
        im = Image.open(ruta)
        im.load()
    except Exception as e:
        raise FotoError(idioma.trad("No se pudo abrir la foto:\n{e}", e=e))
    f35 = None
    try:
        ex = im.getexif()
        f35 = ex.get_ifd(0x8769).get(41989) or ex.get(41989)
        f35 = float(f35) if f35 else None
    except Exception:
        f35 = None
    im = ImageOps.exif_transpose(im).convert("RGB")
    return np.ascontiguousarray(np.asarray(im)[:, :, ::-1]), f35


def detectar_marcadores(gris):
    """{id: esquinas (4, 2)} de los marcadores ArUco de la hoja (ids 0-3)."""
    dic = cv2.aruco.getPredefinedDictionary(DICT)
    prm = cv2.aruco.DetectorParameters()
    prm.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    corners, ids, _ = cv2.aruco.ArucoDetector(dic, prm).detectMarkers(gris)
    out = {}
    if ids is not None:
        for c, i in zip(corners, ids.flatten()):
            i = int(i)
            if 0 <= i <= 3 and i not in out:
                out[i] = c.reshape(4, 2).astype(np.float64)
    return out


def _puntos(det, marc):
    ids = sorted(i for i in det if i in marc)
    ip = np.array([p for i in ids for p in det[i]], np.float64).reshape(-1, 2)
    op = np.array([p for i in ids for p in esquinas_mm(*marc[i])], np.float64).reshape(-1, 2)
    return ip, op, ids


def _rms(H, ip, op):
    pr = cv2.perspectiveTransform(ip.reshape(-1, 1, 2), H).reshape(-1, 2)
    return float(np.sqrt(np.mean(np.sum((pr - op) ** 2, axis=1))))


def mayor_componente(m):
    """Máscara y estadísticas de la región mayor, más el área de la segunda región."""
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n < 2:
        return None, None, 0
    areas = st[1:, cv2.CC_STAT_AREA]
    k = 1 + int(np.argmax(areas))
    segunda = int(np.partition(areas, -2)[-2]) if n > 2 else 0
    return (lab == k).astype(np.uint8), st[k], segunda


def _bordes_mascara(pieza):
    contornos, jerarquia = cv2.findContours(pieza, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if not contornos:
        raise FotoError(idioma.trad("No se pudo armar el contorno de la pieza."))
    padres = jerarquia[0, :, 3]
    exterior = max(np.flatnonzero(padres < 0), key=lambda i: cv2.contourArea(contornos[i]))
    return contornos[exterior], [contornos[i] for i in np.flatnonzero(padres == exterior)]


def _hueco_respaldado(contorno, alternativas):
    """Los detalles chicos deben verse como un hueco cerrado con leves variaciones de umbral."""
    x, y, w, h = cv2.boundingRect(contorno)
    limite = 0.5 * cv2.contourArea(contorno)
    base = np.zeros((h, w), np.uint8)
    cv2.drawContours(base, [contorno], -1, 1, cv2.FILLED, offset=(-x, -y))

    def coincide(candidatos):
        for candidato in candidatos:
            if cv2.contourArea(candidato) < limite:
                continue
            cx, cy, cw, ch = cv2.boundingRect(candidato)
            if cx >= x + w or cy >= y + h or cx + cw <= x or cy + ch <= y:
                continue
            otro = np.zeros_like(base)
            cv2.drawContours(otro, [candidato], -1, 1, cv2.FILLED, offset=(-x, -y))
            if np.count_nonzero(base & otro) >= 0.5 * np.count_nonzero(base):
                return True
        return False

    return all(coincide(candidatos) for candidatos in alternativas)


def _muestreo_cerrado(puntos):
    """Conserva los vértices y agrega puntos intermedios para medir también los tramos largos."""
    cerrados = np.vstack([puntos, puntos[0]])
    s = np.r_[0.0, np.linalg.norm(np.diff(cerrados, axis=0), axis=1).cumsum()]
    estaciones = np.union1d(s[:-1], np.arange(0, s[-1], PASO_VALIDACION))
    return np.column_stack([np.interp(estaciones, s, eje) for eje in cerrados.T])


def _reparar_tramos(parte, P, limite):
    """Recupera el borde medido solo en los tramos que se apartaron al reconstruir el contorno."""
    if len(parte.V) < 2:
        return None
    medido = _muestreo_cerrado(P)
    distancias, orden = cKDTree(medido).query(parte.V)
    n = len(medido)
    avances = (np.roll(orden, -1) - orden) % n
    if avances.sum() != n:
        return None  # las uniones del ajuste ya no recorren el borde en orden

    uniones = np.array(parte.V)
    movidas = distancias > limite
    uniones[movidas] = medido[orden[movidas]]
    vertices, bulges = [], []
    for i, (inicio, avance) in enumerate(zip(orden, avances)):
        j = (i + 1) % len(uniones)
        a, b = uniones[i], uniones[j]
        soporte = medido[np.arange(inicio, inicio + avance + 1) % n]
        if not (movidas[i] or movidas[j]):
            tramo = parte.puntos_tramo(i, PASO_VALIDACION)
            if len(tramo) == 2:
                tramo = np.linspace(a, b, 1 + max(1, math.ceil(np.linalg.norm(b - a) / PASO_VALIDACION)))
            if (cKDTree(soporte).query(tramo)[0].max() <= limite and
                    cKDTree(tramo).query(soporte)[0].max() <= limite):
                vertices.append(a)
                bulges.append(parte.B[i])
                continue

        # Se mantienen las uniones compartidas con los tramos vecinos.
        camino = np.vstack([a, soporte, b]).astype(np.float32)
        puntos = cv2.approxPolyDP(camino, 0.75 * limite, False).reshape(-1, 2)
        if len(puntos) < 2:
            continue
        vertices.extend([a, *puntos[1:-1]])
        bulges.extend([0.0] * (len(puntos) - 1))
    return Contorno(vertices, bulges)


def _candidatos_contorno(P, ajuste, a0, prm, limite_union):
    paso = 0.5 if prm.get("redondear", True) else 0.0
    tol = float(prm.get("tol", 0.3))
    if ajuste[0] == "C":
        _, centro, radio, _ = ajuste
        redondeado = redondear(2 * radio, paso) / 2
        yield Circulo(centro, redondeado, radio)
        if redondeado != radio:
            yield Circulo(centro, radio, radio)
    else:
        tramos = ajuste[1]
        limpios = quitar_arcos_chicos([copy(t) for t in tramos], MIN_ARCO)
        if prm.get("escuadrar", True):
            escuadrar(limpios, a0, LIM_ESCUADRA)
        inicial = contorno_de_tramos([copy(t) for t in limpios], paso)
        yield inicial
        yield contorno_de_tramos(limpios, 0.0, limite_union)
        reparado = _reparar_tramos(inicial, P, limite_union + PASO_VALIDACION / 2)
        if reparado is not None:
            yield reparado
        yield contorno_de_tramos([copy(t) for t in tramos], 0.0, limite_union)

    # Una aproximación más fiel conserva el borde si los empalmes o el redondeo deforman un detalle.
    vertices = cv2.approxPolyDP(P.astype(np.float32), 0.75 * tol, True).reshape(-1, 2)
    yield Contorno(vertices, np.zeros(len(vertices)))


def _validar_contorno(P, ajuste, a0, prm, exterior=None, agujeros=(), margen_foto=0.0):
    """Prueba los ajustes contra el borde medido en ambos sentidos y valida la topología final."""
    tol = float(prm.get("tol", 0.3))
    medido = _muestreo_cerrado(P)
    arbol = cKDTree(medido)
    for parte in _candidatos_contorno(P, ajuste, a0, prm, tol + margen_foto):
        es_circulo = parte.tipo == "circulo"
        if es_circulo:
            puntos = muestrear(parte.entidades()[0])[:-1]
        elif len(parte.V) >= 2:
            puntos = np.vstack([parte.puntos_tramo(i, PASO_VALIDACION)[:-1] for i in range(len(parte.V))])
        else:
            continue
        if len(puntos) < 3 or not np.isfinite(puntos).all():
            continue
        poligono = Polygon(puntos)
        if not poligono.is_valid or poligono.is_empty:
            continue
        if exterior is not None and (not exterior.contains_properly(poligono) or
                                     any(not previo.disjoint(poligono) for previo in agujeros)):
            continue
        final = _muestreo_cerrado(puntos)
        desvio = float(max(arbol.query(final)[0].max(), cKDTree(final).query(medido)[0].max()))
        limite = 2 * tol if exterior is not None and es_circulo else tol
        if desvio <= limite + margen_foto + PASO_VALIDACION / 2:
            return parte, poligono, desvio
    return None


class Resultado:
    """Lo que devuelve Foto.procesar: máscara, trazos para dibujar sobre la foto rectificada, entidades finales (mm,
    alineadas y en el origen) y medidas."""
    def __init__(self):
        self.mascara = None        # uint8 (alto, ancho) de la zona rectificada: 1 = pieza
        self.trazos = []           # [(tipo, puntos (N, 2) en px de la zona rectificada)]
        self.ents = []             # [("LINE", a, b) | ("ARC", c, r, a0, a1) | ("CIRCLE", c, r, r_medido)] en mm
        self.ancho = self.alto = 0.0
        self.giro = 0.0            # ° que se giró la pieza para alinear el borde recto más largo con X
        self.agujeros = []         # [(diámetro, diámetro medido, cx, cy)] desde abajo a la izquierda
        self.radios = []
        self.lineas = self.arcos = self.circulos = 0
        self.desvio = 0.0          # mm: el mayor desvío entre el contorno medido y lo ajustado
        self.avisos = []           # [("error" | "aviso" | "info", texto)]
        self.zonas_revision = []   # marcas de agujeros dudosos en px de la foto rectificada
        self.geo = None            # Geometria editable (marco de la hoja)


class Foto:
    """Una foto de la pieza sobre la hoja de calibración. Lo caro (marcadores, rectificar, iluminación, textura) se
    hace una vez al abrirla; procesar(prm) es rápido y se puede repetir al mover los controles."""
    def __init__(self, ruta, papel="auto", focal=None):
        self.ruta = ruta
        self.nombre = os.path.splitext(os.path.basename(ruta))[0]
        img, f_exif = leer_imagen(ruta)
        self.ih, self.iw = img.shape[:2]
        gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        self.avisos = []
        det = detectar_marcadores(gris)
        cands = []
        for pap in (PAPELES if papel == "auto" else [papel]):
            ip, op, ids = _puntos(det, layout(pap)[2])
            if len(ids) >= 2:
                Hh, _ = cv2.findHomography(ip, op, 0)
                if Hh is not None:
                    cands.append((_rms(Hh, ip, op), pap))
        if not cands:
            raise FotoError(idioma.trad("No se encontraron los cuadros negros de la hoja de calibración (se necesitan al menos 2; se vieron {n}).\nQue se vean los 4 enteros, con buena luz y sin reflejos.", n=len(det)))
        _, self.papel = min(cands)
        self.papel_auto = papel == "auto"
        W, H, marc, zona, cx, cy = layout(self.papel)
        self.zona, self.control_nominal = zona, (cx, cy)
        ip, op, self.vistos = _puntos(det, marc)
        Hmm, _ = cv2.findHomography(ip, op, cv2.RANSAC, 0.5)
        if Hmm is None:
            raise FotoError(idioma.trad("No se pudo calcular la perspectiva de la hoja."))
        self.error = _rms(Hmm, ip, op)
        if self.error > ERROR_MAX:
            raise FotoError(idioma.trad("Los cuadros negros no encajan con la hoja {papel} (error de {error} mm).\n¿La hoja está doblada u ondulada? Apoyala bien plana (pegala con cinta) y volvé a sacar la foto.", papel=idioma.trad_var(self.papel), error=_c(self.error)))
        if len(self.vistos) < 4:
            self.avisos.append(("aviso", idioma.trad("Se ven {n} de los 4 cuadros negros: baja la precisión.", n=len(self.vistos))))
        if self.error > ERROR_AVISO:
            self.avisos.append(("aviso", idioma.trad("La hoja parece ondulada o la foto movida: apoyala bien plana.")))
        # resolución de la foto sobre la hoja
        cp = cv2.perspectiveTransform(np.array([[[W / 2, H / 2]], [[W / 2 + 10, H / 2]]], np.float64),
                                      np.linalg.inv(Hmm)).reshape(-1, 2)
        self.res = float(np.linalg.norm(cp[1] - cp[0]) / 10)
        if self.res < RES_MIN:
            self.avisos.append(("aviso", idioma.trad("Poca resolución (¿foto comprimida por WhatsApp?): mandala como documento "
                                                     "o acercá la cámara.")))
        # pose de la cámara (para el paralaje por espesor)
        if focal:
            self.focal, self.focal_de = float(focal), idioma.marca("indicada")
        elif f_exif:
            self.focal, self.focal_de = f_exif, "EXIF"
        else:
            self.focal, self.focal_de = FOCAL_DEF, idioma.marca("supuesta")
        fpx = self.focal / 43.27 * math.hypot(self.iw, self.ih)
        K = np.array([[fpx, 0, self.iw / 2], [0, fpx, self.ih / 2], [0, 0, 1]])
        obj3 = np.column_stack([op, np.zeros(len(op))])
        try:
            _, rv, tv = cv2.solvePnP(obj3, ip, K, None, flags=cv2.SOLVEPNP_IPPE)
            Rm, _ = cv2.Rodrigues(rv)
            C = (-Rm.T @ tv).ravel()
            self.altura, self.nadir = abs(float(C[2])), C[:2].astype(float)
            self.inclinacion = math.degrees(math.acos(min(1.0, abs(Rm[2, 2]))))
        except cv2.error:
            self.altura, self.nadir, self.inclinacion = 0.0, np.array([W / 2, H / 2]), 0.0
        # zona de trabajo rectificada
        zx0, zy0, zx1, zy1 = zona
        A = np.array([[PXMM, 0, -zx0 * PXMM], [0, PXMM, -zy0 * PXMM], [0, 0, 1]])
        self.wz, self.hz = int(round((zx1 - zx0) * PXMM)), int(round((zy1 - zy0) * PXMM))
        self.rect = cv2.warpPerspective(img, A @ Hmm, (self.wz, self.hz), flags=cv2.INTER_LINEAR,
                                        borderValue=(255, 255, 255))
        self._preparar()

    # ---- preparación de la detección (una vez por foto)
    def _preparar(self):
        g = cv2.GaussianBlur(cv2.cvtColor(self.rect, cv2.COLOR_BGR2GRAY), (0, 0), 1.0).astype(np.float32)
        b = int(1.5 * PXMM)
        self._borde = b
        zona = np.zeros(g.shape, bool)
        zona[b:-b, b:-b] = True
        t, _ = cv2.threshold(g[zona].astype(np.uint8).reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        oscuro = (g < t) & zona
        # iluminación: superficie cuadrática ajustada al papel
        papel = zona & ~cv2.dilate(oscuro.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
        ys, xs = np.nonzero(papel[::6, ::6])
        ys, xs = ys * 6, xs * 6
        h, w = g.shape
        if len(xs) > 50:
            X, Y = xs / w, ys / h
            M = np.column_stack([np.ones_like(X), X, Y, X * X, Y * Y, X * Y])
            coef, *_ = np.linalg.lstsq(M, g[ys, xs], rcond=None)
            YY, XX = np.mgrid[0:h, 0:w].astype(np.float32)
            XX /= w
            YY /= h
            fondo = coef[0] + coef[1] * XX + coef[2] * YY + coef[3] * XX * XX + coef[4] * YY * YY + coef[5] * XX * YY
            g = np.clip(g / np.maximum(fondo, 1) * 200.0, 0, 255)
        g8 = g.astype(np.uint8)
        t2, _ = cv2.threshold(g8[zona].reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        self._g, self._zona = g8, zona
        self.umbral_auto = float(min(t2 + UMBRAL_BASE, max(t2, UMBRAL_TOPE)))
        gz = g8[zona]
        bajo, alto = gz[gz < t2], gz[gz >= t2]
        self.contraste = float(alto.mean() - bajo.mean()) if len(bajo) and len(alto) else 0.0
        # textura local (los brillos del metal tienen textura; el papel es liso)
        gf = g8.astype(np.float32)
        mu = cv2.boxFilter(gf, -1, (7, 7))
        self._sd = np.sqrt(np.maximum(cv2.boxFilter(gf * gf, -1, (7, 7)) - mu * mu, 0))
        lisa = zona & (g8 >= t2)
        self._ruido = float(np.median(self._sd[lisa])) if np.any(lisa) else 1.0
        self._tex = {}

    def _textura(self, s):
        """Zonas con textura (brillos) según la sensibilidad s (1-10), sin la franja que agrega cualquier borde."""
        if s not in self._tex:
            thr = max(8.0, 8.0 * self._ruido) * 2 ** ((5 - s) / 2.5)
            t = ((self._sd > thr) & self._zona).astype(np.uint8)
            self._tex[s] = cv2.erode(t, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
        return self._tex[s]

    # ---- imán al borde (editor)
    def _gradiente(self):
        if getattr(self, "_grad", None) is None:
            g = cv2.GaussianBlur(self._g.astype(np.float32), (0, 0), 1.0)
            gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
            mag = cv2.magnitude(gx, gy)
            ref = float(np.percentile(mag[self._zona], 99.5)) if np.any(self._zona) else 1.0
            self._grad = (gx, gy, mag, max(ref, 1e-6))
        return self._grad

    def _buscar_borde(self, x, y, radio):
        """(punto subpíxel, normal) del borde más marcado y cercano a (x, y), o None."""
        gx, gy, mag, ref = self._gradiente()
        r = int(math.ceil(radio))
        h, w = mag.shape
        x0, x1, y0, y1 = max(0, int(x) - r), min(w, int(x) + r + 2), max(0, int(y) - r), min(h, int(y) + r + 2)
        if x0 >= x1 or y0 >= y1:
            return None
        sub = mag[y0:y1, x0:x1]
        YY, XX = np.mgrid[y0:y1, x0:x1]
        d = np.hypot(XX - x, YY - y)
        sc = np.where(d <= radio, sub - 0.5 * ref * d / radio, -np.inf)
        j = np.unravel_index(int(np.argmax(sc)), sc.shape)
        if not np.isfinite(sc[j]) or sub[j] < 0.25 * ref:
            return None
        px, py = int(XX[j]), int(YY[j])
        nx, ny = float(gx[py, px]), float(gy[py, px])
        nn = math.hypot(nx, ny)
        if nn < 1e-6:
            return None
        nx, ny = nx / nn, ny / nn

        def m(t):
            return float(cv2.getRectSubPix(mag, (1, 1), (px + t * nx, py + t * ny))[0, 0])
        a, b, c = m(-1), m(0), m(1)
        den = a - 2 * b + c
        t = min(1.0, max(-1.0, 0.5 * (a - c) / den)) if den < -1e-9 else 0.0
        return np.array([px + t * nx, py + t * ny]), np.array([nx, ny])

    def imantar(self, p_px, espesor=0.0, radio=IMAN_MM * PXMM):
        """Punto (px de la zona rectificada) llevado al borde más marcado y cercano, con precisión de subpíxel
        (máximo del gradiente a lo largo de su dirección). Si no hay borde cerca, devuelve el mismo punto.
        Con espesor, el borde que se ve puede ser el de la cara de arriba (agrandada alrededor del punto bajo la
        cámara): se busca también donde caería esa cara y, si el borde es de arriba (el gradiente apunta lejos de
        ese punto), se lo lleva a la cara de abajo, igual que la corrección de la detección."""
        q = np.array([float(p_px[0]), float(p_px[1])])
        if espesor > 0 and self.altura > 3 * espesor:
            k = self.altura / (self.altura - espesor)
            n = np.array([(self.nadir[0] - self.zona[0]) * PXMM, (self.nadir[1] - self.zona[1]) * PXMM])
            busquedas = (q, n + (q - n) * k)
        else:
            k, n, busquedas = 1.0, None, (q,)
        mejor = None
        for z in busquedas:
            b = self._buscar_borde(z[0], z[1], radio)
            if b is None:
                continue
            e, nrm = b
            if n is not None and float((e - n) @ nrm) > 0:          # cara de arriba: oscuro → claro alejándose
                e = n + (e - n) / k
            if mejor is None or np.linalg.norm(e - q) < np.linalg.norm(mejor - q):
                mejor = e
        return q if mejor is None or np.linalg.norm(mejor - q) > 2 * radio else mejor

    # ---- detección
    def mascara(self, prm):
        """(máscara de la pieza, avisos). FotoError si no hay pieza."""
        avisos = []
        if self.contraste < CONTRASTE_MIN:
            raise FotoError(idioma.trad("No se encontró la pieza: la hoja se ve vacía o la pieza casi no se distingue del papel.\nSi es una pieza clara o brillante, pintala o apoyala de modo que no refleje."))
        if self.contraste < CONTRASTE_AVISO:
            avisos.append(("aviso", idioma.trad("Poco contraste entre la pieza y el papel. Revisá los bordes y agujeros en la máscara.")))
        t = self.umbral_auto + float(prm.get("umbral", 0))
        m = ((self._g < t) & self._zona).astype(np.uint8)
        s = int(round(float(prm.get("brillos", 5))))
        if s > 0:
            m |= self._textura(s)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        lim = int(prm.get("limpieza", 1))
        if lim > 0:
            k = 1 + 4 * lim
            m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        pieza, st, segunda = mayor_componente(m)
        area_min = (10 * PXMM) ** 2
        if pieza is None or st[cv2.CC_STAT_AREA] < area_min:
            raise FotoError(idioma.trad("No se encontró la pieza.\nProbá mover «Umbral», o que la pieza tenga más contraste con la hoja y esté dentro del recuadro."))
        if segunda >= max(area_min, st[cv2.CC_STAT_AREA] / 2):
            avisos.append(("aviso", idioma.trad("Se detectaron varias regiones grandes. Revisá si la máscara tomó la pieza completa.")))
        x, y, w, h = st[:4]
        b = self._borde
        if x <= b + 1 or y <= b + 1 or x + w >= self.wz - b - 1 or y + h >= self.hz - b - 1:
            avisos.append(("aviso", idioma.trad("La pieza toca el borde del recuadro: puede quedar cortada (o el umbral tomó "
                                                "sombras del borde).")))
        esp = float(prm.get("espesor", 0) or 0)
        if esp > 0 and self.altura > 3 * esp:
            k = self.altura / (self.altura - esp)
            zx0, zy0 = self.zona[:2]
            n = np.array([(self.nadir[0] - zx0) * PXMM, (self.nadir[1] - zy0) * PXMM])
            M = np.array([[k, 0, n[0] * (1 - k)], [0, k, n[1] * (1 - k)]])
            sk = cv2.warpAffine(pieza, M, (self.wz, self.hz), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
            p2, _, _ = mayor_componente(pieza & sk)
            if p2 is not None:
                pieza = p2
            lado = max(w, h) / PXMM
            avisos.append(("info", idioma.trad("Espesor {esp} mm: se corrigieron {corr} mm de paralaje en {lado} mm.",
                                               esp=_c(esp), corr=_c(esp * lado / self.altura), lado=_c(lado, 0))))
        elif esp > 0:
            avisos.append(("aviso", idioma.trad("No se pudo corregir el espesor (altura de la cámara desconocida).")))
        return pieza, avisos

    # ---- geometría
    def geometria(self, pieza, prm):
        tol = float(prm.get("tol", 0.3))
        ext, agujeros = _bordes_mascara(pieza)
        area_minima = (MIN_AGUJERO * PXMM) ** 2 * math.pi / 4
        cx_nom, cy_nom = self.control_nominal
        sx = (prm.get("control_x") or cx_nom) / cx_nom
        sy = (prm.get("control_y") or cy_nom) / cy_nom
        zx0, zy0 = self.zona[:2]

        def a_mm(c):                  # px rectificado -> mm (y hacia arriba, escala de control)
            p = c.reshape(-1, 2).astype(np.float64)
            return np.column_stack([(p[:, 0] / PXMM + zx0) * sx, -(p[:, 1] / PXMM + zy0) * sy])

        def borde_medido(contorno, es_exterior):
            P = suavizar(a_mm(contorno), SUAVIZADO)
            # exterior antihorario, agujeros horario: la normal derecha apunta fuera del material
            area = 0.5 * float(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]))
            if es_exterior != (area > 0):
                P = P[::-1]
            # el contorno de OpenCV pasa por el centro de los píxeles del borde: el borde real está medio píxel afuera
            tg = np.roll(P, -1, axis=0) - np.roll(P, 1, axis=0)
            tg /= np.maximum(np.linalg.norm(tg, axis=1, keepdims=True), 1e-9)
            return P + 0.5 / PXMM * np.column_stack([tg[:, 1], -tg[:, 0]])

        if len(ext) < 8:
            raise FotoError(idioma.trad("No se pudo armar el contorno de la pieza."))
        P_ext = borde_medido(ext, es_exterior=True)
        ajuste_ext = ajustar_contorno(P_ext, tol)
        # Los tramos pueden partirse o unirse al ajustar el DXF. El eje se toma siempre de la misma referencia exterior.
        referencia = ajuste_ext if tol == TOL_ORIENTACION else ajustar_contorno(P_ext, TOL_ORIENTACION)
        rectas = [t for t in referencia[1] if t.tipo == "L"] if referencia[0] == "T" else []
        a0 = math.degrees(math.atan2(*max(rectas, key=Tramo.largo).d[::-1])) if rectas else 0.0
        huecos, revision = [], []
        alternativas = None
        for c in agujeros:
            area = cv2.contourArea(c)
            if area < area_minima or len(c) < 8:
                continue
            if area < 2 * area_minima:
                if alternativas is None:
                    alternativas = self._agujeros_al_variar_umbral(prm)
                if not _hueco_respaldado(c, alternativas):
                    revision.append(c.reshape(-1, 2).mean(axis=0))
                    continue
            P = borde_medido(c, es_exterior=False)
            huecos.append((c, P, ajustar_contorno(P, tol, tol_circulo=2 * tol)))

        # Un píxel de la foto original puede cubrir varios píxeles rectificados.
        margen_foto = min(0.25, 1 / max(self.res, 1))
        validado = _validar_contorno(P_ext, ajuste_ext, a0, prm, margen_foto=margen_foto)
        if validado is None:
            raise FotoError(idioma.trad("El contorno final no coincide con el borde detectado. Revisá la máscara o aumentá la tolerancia."))
        parte, exterior, desvio = validado
        partes, interiores = [parte], []
        for c, P, ajuste in huecos:
            validado = _validar_contorno(P, ajuste, a0, prm, exterior, interiores, margen_foto)
            if validado is None:
                revision.append(c.reshape(-1, 2).mean(axis=0))
                continue
            parte, poligono, error = validado
            partes.append(parte)
            interiores.append(poligono)
            desvio = max(desvio, error)

        geo = Geometria(partes, a0, (zx0, zy0, sx, sy))
        R = medir(geo)
        R.mascara, R.desvio = pieza, desvio
        R.zonas_revision = revision
        if revision:
            R.avisos.append(("aviso", idioma.trad_n(
                "Se omitió un agujero dudoso. Revisá la marca en la foto o la máscara.",
                "Se omitieron {n} agujeros dudosos. Revisá las marcas en la foto o la máscara.", len(revision))))
        return R

    def _agujeros_al_variar_umbral(self, prm):
        umbral = float(prm.get("umbral", 0))
        alternativas = []
        for delta in (-5, 5):
            try:
                mascara, _ = self.mascara(dict(prm, umbral=umbral + delta))
                alternativas.append(_bordes_mascara(mascara)[1])
            except FotoError:
                alternativas.append([])
        return alternativas

    def procesar(self, prm=None):
        """Detección + geometría con los parámetros (los que falten, por defecto). FotoError si algo no se puede."""
        p = dict(PARAMS)
        p.update(prm or {})
        pieza, avisos = self.mascara(p)
        R = self.geometria(pieza, p)
        R.avisos = list(self.avisos) + avisos + R.avisos
        return R


def a_doc(ents):
    """Documento ezdxf en memoria (mm, capa CORTE) con las entidades de Resultado.ents, para Pieza(doc=...)."""
    import ezdxf
    doc = ezdxf.new("R2000", setup=False)
    doc.units = 4
    doc.layers.add("CORTE", color=7)
    msp = doc.modelspace()
    at = {"layer": "CORTE"}
    for e in ents:
        if e[0] == "LINE":
            msp.add_line(tuple(map(float, e[1])), tuple(map(float, e[2])), dxfattribs=at)
        elif e[0] == "CIRCLE":
            msp.add_circle(tuple(map(float, e[1])), float(e[2]), dxfattribs=at)
        else:
            msp.add_arc(tuple(map(float, e[1])), float(e[2]), float(e[3]) % 360.0, float(e[4]) % 360.0,
                        dxfattribs=at)
    return doc
