"""Filtros de banda de octava (IEC 61260, base 10).

Butterworth de orden 3 por sección (6 en paso banda) aplicado en fase cero
(ida y vuelta). La fase cero evita el retardo de grupo del filtro, que es el
problema que ISO 3382-1 A.3.4 señala para C50/C80, y el paso en tiempo
invertido reduce el alargamiento del decaimiento en salas secas (Jacobsen y
Rindel). Se usa exactamente igual para medidas y simulaciones.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy import signal

G = 10 ** (3 / 10)  # razón de octava en base 10


def frecuencia_exacta(fc_nominal: float, fraccion: int = 1) -> float:
    """Frecuencia central exacta en base 10 (IEC 61260): 1000·G^(k/fraccion)."""
    k = round(fraccion * np.log(fc_nominal / 1000.0) / np.log(G))
    return 1000.0 * G ** (k / fraccion)


def bordes(fc_nominal: float, fraccion: int = 1) -> tuple[float, float]:
    fm = frecuencia_exacta(fc_nominal, fraccion)
    return fm * G ** (-1 / (2 * fraccion)), fm * G ** (1 / (2 * fraccion))


def ancho_banda(fc: float, fraccion: int = 1) -> float:
    """B usado por ISO 3382-2 §7: 0,71·fc en octava, 0,23·fc en tercio."""
    return (0.71 if fraccion == 1 else 0.23) * fc


@lru_cache(maxsize=64)
def _sos(fc: float, fs: int, orden: int, fraccion: int):
    """Diseño corregido para que, tras ida y vuelta (|H|²), los bordes queden a −3 dB."""
    lo, hi = bordes(fc, fraccion)
    # en el prototipo paso bajo, |H|² = 1/(1+Ω^2N) debe valer 10^(-0,15) en el borde
    k = (10 ** 0.15 - 1) ** (1 / (2 * orden))
    f0 = np.sqrt(lo * hi)
    bw = (hi - lo) / k
    lo_d = (-bw + np.sqrt(bw ** 2 + 4 * f0 ** 2)) / 2
    hi_d = lo_d + bw
    hi_d = min(hi_d, 0.499 * fs)
    return signal.butter(orden, [lo_d, hi_d], btype="bandpass", fs=fs, output="sos")


def filtrar_octava(x: np.ndarray, fs: int, fc: float, orden: int = 3,
                   fraccion: int = 1) -> np.ndarray:
    """Filtra en la banda ``fc`` (octava o 1/``fraccion`` de octava). fc = 0: sin filtrar."""
    if fc == 0:
        return np.asarray(x, float)
    return signal.sosfiltfilt(_sos(float(fc), int(fs), orden, fraccion), x)
