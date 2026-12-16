"""Estimación y corrección de la deriva entre relojes (sección 7 del documento VAP-SIM).

Con OmniMic la grabación la hace el propio micrófono USB (su A/D tiene su
propio cuarzo) y la reproducción otro dispositivo, así que *todas* las medidas
tienen dos relojes, también la medida A. Por eso el archivo de medida lleva
marcadores al principio, en medio y al final.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal


def _pico_parabolico(c: np.ndarray) -> float:
    i = int(np.argmax(np.abs(c)))
    if 0 < i < len(c) - 1:
        y0, y1, y2 = np.abs(c[i - 1 : i + 2])
        den = y0 - 2 * y1 + y2
        if den != 0:
            return i + 0.5 * (y0 - y2) / den
    return float(i)


def localizar(y: np.ndarray, patron: np.ndarray, centro: int | None = None,
              semiancho: int | None = None, primero: bool = False) -> float:
    """Posición (muestras, fraccionaria) de ``patron`` en ``y`` por correlación cruzada.

    Si se da ``centro`` solo se busca en ``[centro-semiancho, centro+semiancho]``.
    Con ``primero=True`` se devuelve el primer pico que supere la mitad del
    máximo (los tres marcadores son iguales y dan picos casi iguales).
    """
    ini = 0
    if centro is not None:
        semiancho = semiancho or len(patron)
        ini = max(0, int(centro) - semiancho)
        fin = min(len(y), int(centro) + semiancho + len(patron))
        y = y[ini:fin]
    if len(y) < len(patron):
        raise ValueError("Grabación demasiado corta: no contiene el marcador buscado")
    c = signal.correlate(y, patron, mode="valid", method="fft")
    if primero:
        a = np.abs(c)
        i = int(np.argmax(a >= 0.5 * a.max()))
        lo = max(0, i - len(patron) // 4)
        sub = c[lo:i + len(patron) // 4]
        return ini + lo + _pico_parabolico(sub)
    return ini + _pico_parabolico(c)


@dataclass
class Deriva:
    alpha: float              # fr/fp, ec. (19)
    posiciones: list[float]   # marcadores encontrados en la grabación
    residuo_central: float    # muestras; error del marcador de control
    offset: float             # posición del primer marcador en la grabación

    @property
    def ppm(self) -> float:
        return (self.alpha - 1.0) * 1e6

    def es_constante(self, tolerancia: float = 0.5) -> bool:
        return abs(self.residuo_central) < tolerancia


def estimar_deriva(y: np.ndarray, marcador: np.ndarray, inicio_marcadores: list[int],
                   busqueda_s: float = 0.05, fs: int = 48000) -> Deriva:
    """Estima α = Nr/Np (ec. 25) con los marcadores del archivo de medida.

    El primer marcador se busca en toda la grabación (no se sabe cuándo empezó
    a sonar); los demás en ±``busqueda_s`` alrededor de su posición prevista
    (300 ppm durante 55 s son 16 ms).
    """
    p0 = localizar(y, marcador, primero=True)
    pos = [p0]
    alpha = 1.0
    for n in inicio_marcadores[1:]:
        prev = p0 + alpha * (n - inicio_marcadores[0])
        p = localizar(y, marcador, int(prev), int(busqueda_s * fs))
        pos.append(p)
        alpha = (p - p0) / (n - inicio_marcadores[0])
    # α con el primero y el último; el resto como control
    alpha = (pos[-1] - pos[0]) / (inicio_marcadores[-1] - inicio_marcadores[0])
    residuo = 0.0
    for p, n in zip(pos[1:-1], inicio_marcadores[1:-1]):
        residuo = max(residuo, abs(p - (pos[0] + alpha * (n - inicio_marcadores[0]))), key=abs)
    return Deriva(alpha, pos, residuo, p0)


def corregir(y: np.ndarray, alpha: float) -> np.ndarray:
    """Remuestrea por FFT a longitud round(M/α) (sección 7.7, opción 1).

    Tras la corrección la grabación queda en el reloj del reproductor.
    Funciona con señales 1-D o (muestras, canales).
    """
    if abs(alpha - 1.0) < 1e-12:
        return y
    n = int(round(y.shape[0] / alpha))
    return signal.resample(y, n, axis=0)


def simular_deriva(x: np.ndarray, ppm: float, retardo: int = 0) -> np.ndarray:
    """Utilidad para pruebas: graba ``x`` con un reloj desviado ``ppm``."""
    alpha = 1 + ppm * 1e-6
    # se rellena hasta una longitud N con N·α casi entero, para que la razón
    # de remuestreo sea exactamente α (redondear la longitud metería ~0,2 ppm)
    N = np.arange(len(x), len(x) + 20000)
    N = int(N[np.argmin(np.abs(N * alpha - np.round(N * alpha)))])
    x = np.pad(x, (0, N - len(x)))
    y = signal.resample(x, int(round(N * alpha)))
    return np.concatenate([np.zeros(retardo), y])
