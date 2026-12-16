"""Calibración de nivel y ruido de fondo (sección 9.3 VAP-SIM).

Con OmniMic hay dos opciones:

1. Calibrador acústico (94 dB SPL = 1 Pa a 1 kHz) con un adaptador al
   diámetro del cuerpo de OmniMic (el manual indica que Dayton usa un
   adaptador especial). Grabar 10 s → sensibilidad en dBFS/Pa.
2. Calibración cruzada con el software de OmniMic, que ya aplica su .omm:
   reproducir un tono de 1 kHz estable, leer el nivel en *SPL Meter* y grabar
   el mismo tono en crudo con la misma ganancia de Windows.
"""

from __future__ import annotations

import numpy as np

from . import BANDAS_OCTAVA
from .filtros import filtrar_octava

P_REF = 20e-6


def nivel_dbfs(x: np.ndarray, fc: float | None = 1000.0, fs: int = 48000) -> float:
    """Nivel RMS en dBFS (filtrado en la octava fc si se da)."""
    if fc:
        x = filtrar_octava(np.asarray(x, float), fs, fc)
    x = x[len(x) // 10: -len(x) // 10 or None]  # descartar transitorios
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-30))


def sensibilidad(x_tono: np.ndarray, fs: int, spl_referencia_db: float = 94.0,
                 fc: float = 1000.0) -> float:
    """Sensibilidad del canal en dBFS/Pa a partir de un tono de nivel conocido."""
    nivel_pa_db = spl_referencia_db - 20 * np.log10(1 / P_REF)  # dB re 1 Pa
    return nivel_dbfs(x_tono, fc, fs) - nivel_pa_db


def a_pascales(x: np.ndarray, sens_dbfs_pa: float) -> np.ndarray:
    return x / 10 ** (sens_dbfs_pa / 20)


def ruido_por_octava(x: np.ndarray, fs: int, sens_dbfs_pa: float | None = None,
                     bandas=BANDAS_OCTAVA) -> dict:
    """Nivel de ruido de fondo por octava (dBFS o dB SPL si hay sensibilidad)."""
    out = {}
    for fc in bandas:
        L = nivel_dbfs(x, fc, fs)
        # dB SPL = dBFS − (dBFS/Pa) + 93,98 dB (1 Pa)
        out[int(fc)] = L - sens_dbfs_pa + 20 * np.log10(1 / P_REF) if sens_dbfs_pa is not None else L
    return out


def tono(fs: int, f: float = 1000.0, dur: float = 10.0, dbfs: float = -12.0) -> np.ndarray:
    t = np.arange(int(dur * fs)) / fs
    x = np.sin(2 * np.pi * f * t) * 10 ** (dbfs / 20) * np.sqrt(2)
    n = int(0.05 * fs)
    x[:n] *= np.hanning(2 * n)[:n]
    x[-n:] *= np.hanning(2 * n)[n:]
    return x
