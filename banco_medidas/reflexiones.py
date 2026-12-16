"""Primeras reflexiones: picos de la ETC y a qué superficie corresponde cada uno.

Cada pico de la curva energía-tiempo (ETC) que llega Δt después del directo
es una reflexión que ha recorrido c·Δt metros de más. Con las posiciones de la
fuente y del micrófono y la geometría de la sala (paredes, suelo, techo y
objetos como una mesa), el método de las imágenes (Allen y Berkley, 1979) da
el retardo previsto para cada superficie. Al comparar unos retardos con otros
se sabe qué superficie produce cada pico.

Coordenadas en metros, con el origen en una esquina del suelo (como en el
plan): x = largo, y = ancho, z = alto.

Limitaciones (para la memoria):
- Con la ETC de OmniMic suavizada a 1 ms, dos reflexiones a menos de unos
  1 ms (≈ 34 cm de diferencia de camino) se ven como un solo pico.
- El nivel previsto solo tiene en cuenta la divergencia esférica (sin
  absorción ni directividad). Sirve para ordenar, no para comparar en dB.
- Un objeto pequeño apenas refleja por debajo de f ≈ c / tamaño.

Además, ``analizar_etc`` da EDT, T20, T30, C50, C80 y D50 de banda ancha a
partir de la ETC. Son valores orientativos: la ETC está suavizada y no tiene
signo, así que no se puede filtrar por octavas como exige ISO 3382.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations

import numpy as np
from scipy import signal

from .iso3382 import ajustar, curva_decaimiento, lundeby
from .omnimic import ETC

EJES = "xyz"


def velocidad_sonido(temp_c: float = 20.0) -> float:
    return 331.3 + 0.606 * temp_c


# ---------------------------------------------------------------- ETC
def etc_desde_rir(h, fs: int, suavizado: float = 0.001, banda=None) -> ETC:
    """ETC como la de OmniMic a partir de h(t): envolvente de Hilbert al
    cuadrado, media móvil de ``suavizado`` s, en dB respecto al máximo y con
    t = 0 en el máximo. ``banda`` = (f_baja, f_alta) filtra antes (Butterworth
    de fase cero)."""
    h = np.asarray(h, dtype=float)
    if banda is not None:
        lo, hi = banda
        sos = signal.butter(4, [lo, min(hi, 0.999 * fs / 2)], btype="bandpass", fs=fs, output="sos")
        h = signal.sosfiltfilt(sos, h)
    e = np.abs(signal.hilbert(h)) ** 2
    n = max(int(round(suavizado * fs)), 1)
    if n > 1:
        e = np.convolve(e, np.ones(n) / n, mode="same")
    i0 = int(np.argmax(e))
    db = 10 * np.log10(np.maximum(e[i0:] / e[i0], 1e-30))
    fb, fa = banda if banda is not None else (None, None)
    return ETC(np.arange(len(db)) / fs, db, suavizado, fb, fa)


def indice_directo(etc: ETC, busqueda: float = 0.005) -> int:
    """El máximo de los primeros ``busqueda`` segundos."""
    k = int(np.searchsorted(etc.t, etc.t[0] + busqueda))
    return int(np.argmax(etc.db[:max(k, 1)]))


def analizar_etc(etc: ETC) -> dict:
    """EDT, T20, T30, C50, C80 y D50 de banda ancha (orientativos) a partir de
    la ETC, con Lundeby y la integración de Schroeder de ``iso3382``. Usa los
    mismos mínimos de rango dinámico (35 dB para T20, 45 dB para T30)."""
    fs = etc.fs
    i0 = indice_directo(etc)
    e = 10 ** (np.asarray(etc.db[i0:], dtype=float) / 10)
    e = e / e.max()
    fs_i = int(round(fs))
    lb = lundeby(e, fs_i)
    edc = curva_decaimiento(e, lb.t1, lb.C)
    n10 = max(int(0.01 * fs), 1)
    pico = 10 * np.log10(np.convolve(e, np.ones(n10) / n10, mode="valid").max())
    rango = float(pico - lb.ruido_db)
    r = {"EDT": ajustar(edc, fs_i, 0, -10).T,
         "T20": ajustar(edc, fs_i, -5, -25).T,
         "T30": ajustar(edc, fs_i, -5, -35).T,
         "rango_dinamico_db": rango, "t_cruce_s": lb.t1 / fs}
    if rango < 35:
        r["T20"] = np.nan
    if rango < 45:
        r["T30"] = np.nan
    ec = e[:max(lb.t1, 2)]
    for te in (50, 80):
        n = int(te * 1e-3 * fs)
        temprana, total = ec[:n].sum(), ec.sum()
        tardia = total - temprana
        r[f"C{te}"] = 10 * np.log10(temprana / tardia) if tardia > 0 else np.nan
        if te == 50:
            r["D50"] = temprana / total
    r["edc_db"] = edc
    r["fs"] = fs
    return r


# ---------------------------------------------------------------- detección
@dataclass
class Reflexion:
    retardo: float      # s respecto al directo
    nivel_db: float     # respecto al directo
    prominencia_db: float

    def camino_extra(self, c: float = 343.4) -> float:
        return c * self.retardo


def detectar(etc: ETC, retardo_max: float = 0.05, prominencia_min: float = 1.5,
             nivel_min: float = -30.0, retardo_min: float | None = None) -> list[Reflexion]:
    """Picos de la ETC después del directo, ordenados por retardo.

    ``retardo_min``: por defecto, el suavizado de la ETC (o 0,5 ms), para no
    confundir la cola del directo con una reflexión.
    """
    i0 = indice_directo(etc)
    t = etc.t - etc.t[i0]
    y = etc.db - etc.db[i0]
    suav = etc.suavizado or 0.0005
    if retardo_min is None:
        retardo_min = max(suav, 0.0005)
    dist = max(int(0.5 * suav * etc.fs), 1)
    picos, props = signal.find_peaks(y, prominence=prominencia_min, distance=dist)
    return [Reflexion(float(t[p]), float(y[p]), float(pr))
            for p, pr in zip(picos, props["prominences"])
            if retardo_min <= t[p] <= retardo_max and y[p] >= nivel_min]


# ---------------------------------------------------------------- geometría
@dataclass
class Superficie:
    """Plano perpendicular al eje ``eje`` en ``eje = coord``.

    ``rango_u`` y ``rango_v`` limitan el rectángulo en los otros dos ejes, en
    orden (para z: x e y; para x: y y z; para y: x y z). None = sin límite.
    """
    nombre: str
    eje: str
    coord: float
    rango_u: tuple | None = None
    rango_v: tuple | None = None

    @property
    def limitada(self) -> bool:
        return self.rango_u is not None or self.rango_v is not None

    def espejo(self, p) -> np.ndarray:
        q = np.array(p, dtype=float)
        k = EJES.index(self.eje)
        q[k] = 2 * self.coord - q[k]
        return q

    def contiene(self, p, tol: float = 1e-9) -> bool:
        otros = [i for i in range(3) if i != EJES.index(self.eje)]
        for i, r in zip(otros, (self.rango_u, self.rango_v)):
            if r is not None and not (min(r) - tol <= p[i] <= max(r) + tol):
                return False
        return True


def superficies_sala(largo: float, ancho: float, alto: float) -> list[Superficie]:
    return [Superficie("suelo", "z", 0.0), Superficie("techo", "z", float(alto)),
            Superficie("pared x=0", "x", 0.0), Superficie(f"pared x={largo:g}", "x", float(largo)),
            Superficie("pared y=0", "y", 0.0), Superficie(f"pared y={ancho:g}", "y", float(ancho))]


def mesa(nombre: str, x: tuple, y: tuple, altura: float) -> Superficie:
    """Tablero horizontal (mesa) entre x[0]–x[1] e y[0]–y[1] a ``altura`` m."""
    return Superficie(nombre, "z", float(altura), tuple(x), tuple(y))


@dataclass
class ReflexionPrevista:
    nombre: str
    orden: int
    camino: float     # m
    retardo: float    # s respecto al directo
    nivel_db: float   # solo divergencia esférica
    punto: tuple      # punto de reflexión (primer orden)


def _primer_orden(src, mic, s: Superficie, c: float, d: float):
    k = EJES.index(s.eje)
    if (src[k] - s.coord) * (mic[k] - s.coord) <= 0:
        return None  # fuente y micrófono a distinto lado del plano
    img = s.espejo(src)
    camino = float(np.linalg.norm(mic - img))
    lam = (s.coord - img[k]) / (mic[k] - img[k])
    punto = img + lam * (mic - img)
    if not s.contiene(punto):
        return None
    return ReflexionPrevista(s.nombre, 1, camino, (camino - d) / c, 20 * np.log10(d / camino),
                             tuple(float(v) for v in np.round(punto, 3)))


def predecir(fuente, microfono, superficies: list[Superficie], c: float = 343.4,
             orden_max: int = 1, retardo_max: float | None = None) -> list[ReflexionPrevista]:
    """Reflexiones especulares previstas, ordenadas por retardo.

    Primer orden en todas las superficies (comprobando que el punto cae dentro
    de los objetos). Con ``orden_max=2`` añade las de segundo orden entre las
    superficies de la sala, que en una sala paralelepipédica siempre son
    válidas.
    """
    src, mic = np.asarray(fuente, float), np.asarray(microfono, float)
    d = float(np.linalg.norm(mic - src))
    if d <= 0:
        raise ValueError("La fuente y el micrófono están en el mismo punto")
    out = [r for s in superficies if (r := _primer_orden(src, mic, s, c, d)) is not None]
    if orden_max >= 2:
        paredes = [s for s in superficies if not s.limitada]
        vistos = set()
        for s1, s2 in permutations(paredes, 2):
            if s1.eje == s2.eje and s1.coord == s2.coord:
                continue
            img = s2.espejo(s1.espejo(src))
            camino = float(np.linalg.norm(mic - img))
            clave = tuple(np.round(img, 6))
            if clave in vistos:
                continue  # dos órdenes de reflexión dan la misma imagen (Allen y Berkley 1979)
            vistos.add(clave)
            out.append(ReflexionPrevista(f"{s1.nombre} + {s2.nombre}", 2, camino, (camino - d) / c,
                                         20 * np.log10(d / camino), ()))
    if retardo_max is not None:
        out = [r for r in out if r.retardo <= retardo_max]
    return sorted(out, key=lambda r: r.retardo)


def asignar(detectadas: list[Reflexion], previstas: list[ReflexionPrevista],
            tol: float = 0.0005) -> list[dict]:
    """Para cada reflexión detectada, la superficie prevista más cercana en
    retardo (a menos de ``tol`` s) y las demás candidatas."""
    filas = []
    for r in detectadas:
        cand = sorted((p for p in previstas if abs(p.retardo - r.retardo) <= tol),
                      key=lambda p: abs(p.retardo - r.retardo))
        mejor = cand[0] if cand else None
        filas.append({"reflexion": r, "superficie": mejor.nombre if mejor else None,
                      "error_s": (r.retardo - mejor.retardo) if mejor else None,
                      "otras": [p.nombre for p in cand[1:]]})
    return filas
