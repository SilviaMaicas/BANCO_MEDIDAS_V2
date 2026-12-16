"""Medida de altavoces (fase 1 del TFG, medida D de VAP-SIM).

* respuesta del directo con ventana temporal (cuasi anecoica) y su límite
  inferior de validez (≈ 2/Tw);
* retardo de la primera reflexión (ec. 17 VAP-SIM) para planificar la ventana;
* empalme campo cercano / campo lejano (Keele 1974) en la zona 300–600 Hz;
* distorsión armónica a partir de las respuestas armónicas del barrido;
* directividad por bandas de octava a partir de un conjunto de medidas
  angulares y verificación de omnidireccionalidad de ISO 3382-1 tabla 1.
"""

from __future__ import annotations

import numpy as np

from . import BANDAS_OCTAVA
from .filtros import bordes

LIMITES_DIRECTIVIDAD_ISO = {125: 1.0, 250: 1.0, 500: 1.0, 1000: 3.0, 2000: 5.0, 4000: 6.0}
"""ISO 3382-1:2009 tabla 1: desviación máxima (dB) promediada en arcos de 30°."""


def retardo_primera_reflexion(d: float, h: float, c: float = 343.0) -> float:
    """Δτ = (sqrt(d² + 4h²) − d)/c para fuente y micrófono a altura h sobre el plano más cercano."""
    return (np.sqrt(d ** 2 + 4 * h ** 2) - d) / c


def ventana_directo(h: np.ndarray, fs: int, Tw: float, pre: float = 0.001,
                    fundido: float = 0.3) -> tuple[np.ndarray, float]:
    """Recorta el directo con una ventana de duración Tw (s) desde ``pre`` antes del pico.

    La última fracción ``fundido`` de la ventana es una media Hann. Devuelve la
    respuesta enventanada y la frecuencia mínima fiable ≈ 2/Tw.
    """
    ipk = int(np.argmax(np.abs(h)))
    i0 = max(0, ipk - int(pre * fs))
    n = int(Tw * fs)
    seg = h[i0:i0 + n].copy()
    nf = max(1, int(fundido * len(seg)))
    seg[-nf:] *= np.hanning(2 * nf)[nf:]
    ni = max(1, int(pre * fs) // 2)
    seg[:ni] *= np.hanning(2 * ni)[:ni]
    return seg, 2.0 / Tw


def respuesta_frecuencia(h: np.ndarray, fs: int, n_fft: int | None = None,
                         suavizado_oct: float | None = 1 / 6) -> tuple[np.ndarray, np.ndarray]:
    """Magnitud en dB (con suavizado fraccional de octava opcional)."""
    n = n_fft or max(4096, int(2 ** np.ceil(np.log2(len(h)))))
    H = np.fft.rfft(h, n)
    f = np.fft.rfftfreq(n, 1 / fs)
    P = np.abs(H) ** 2
    if suavizado_oct:
        Ps = np.empty_like(P)
        cs = np.concatenate([[0], np.cumsum(P)])
        for i, fi in enumerate(f):
            if fi <= 0:
                Ps[i] = P[i]
                continue
            lo = np.searchsorted(f, fi * 2 ** (-suavizado_oct / 2))
            hi = np.searchsorted(f, fi * 2 ** (suavizado_oct / 2), side="right")
            Ps[i] = (cs[hi] - cs[lo]) / max(hi - lo, 1)
        P = Ps
    return f, 10 * np.log10(np.maximum(P, 1e-30))


def empalmar(f: np.ndarray, cerca_db: np.ndarray, lejos_db: np.ndarray,
             f_lo: float = 300.0, f_hi: float = 600.0) -> np.ndarray:
    """Empalme Keele: ajusta el nivel de campo cercano al lejano en [f_lo, f_hi] y funde."""
    zona = (f >= f_lo) & (f <= f_hi)
    offset = np.mean(lejos_db[zona] - cerca_db[zona])
    w = np.clip((np.log(np.maximum(f, 1e-9)) - np.log(f_lo)) / (np.log(f_hi) - np.log(f_lo)), 0, 1)
    return (1 - w) * (cerca_db + offset) + w * lejos_db


def distorsion_armonica(h_lineal: np.ndarray, armonicos: dict[int, np.ndarray], fs: int,
                        n_fft: int = 16384) -> dict:
    """THD y distorsión por orden en función de la frecuencia de excitación.

    El espectro de la respuesta armónica k evaluado en k·f da la componente
    generada por una excitación de frecuencia f (Farina 2000).
    """
    f = np.fft.rfftfreq(n_fft, 1 / fs)
    H1 = np.abs(np.fft.rfft(h_lineal, n_fft))
    out = {"f": f, "H1_db": 20 * np.log10(H1 + 1e-30)}
    suma = np.zeros_like(H1)
    for k, hk in armonicos.items():
        Hk = np.abs(np.fft.rfft(hk, n_fft))
        Hk_en_kf = np.interp(k * f, f, Hk, right=np.nan)
        out[f"H{k}_rel_db"] = 20 * np.log10(Hk_en_kf / (H1 + 1e-30) + 1e-30)
        suma += np.nan_to_num(Hk_en_kf) ** 2
    out["THD_pct"] = 100 * np.sqrt(suma) / (H1 + 1e-30)
    return out


def niveles_por_banda(h: np.ndarray, fs: int, bandas=BANDAS_OCTAVA) -> np.ndarray:
    """Energía por banda de octava (dB) por integración del espectro."""
    n = max(8192, int(2 ** np.ceil(np.log2(len(h)))))
    P = np.abs(np.fft.rfft(h, n)) ** 2
    f = np.fft.rfftfreq(n, 1 / fs)
    out = []
    for fc in bandas:
        lo, hi = bordes(fc)
        out.append(10 * np.log10(P[(f >= lo) & (f < hi)].sum() + 1e-30))
    return np.array(out)


def directividad(angulos_deg: list[float], respuestas: list[np.ndarray], fs: int,
                 bandas=BANDAS_OCTAVA, referencia: float = 0.0) -> dict:
    """Patrón por bandas normalizado al ángulo de referencia (eje)."""
    ang = np.asarray(angulos_deg, float)
    niveles = np.array([niveles_por_banda(r, fs, bandas) for r in respuestas])
    iref = int(np.argmin(np.abs(((ang - referencia) + 180) % 360 - 180)))
    return {"angulos": ang, "bandas": np.asarray(bandas), "niveles_db": niveles,
            "patron_db": niveles - niveles[iref]}


def verificar_omnidireccionalidad(angulos_deg, niveles_db: np.ndarray, bandas) -> dict:
    """ISO 3382-1 §4.2.1: desviaciones en arcos deslizantes de 30° frente a la media energética de 360°.

    ``niveles_db`` es (n_angulos × n_bandas) en un plano completo (p. ej. cada 5°).
    """
    ang = np.asarray(angulos_deg, float) % 360
    orden = np.argsort(ang)
    ang, niv = ang[orden], np.asarray(niveles_db)[orden]
    paso = np.median(np.diff(ang)) if len(ang) > 1 else 360
    k = max(1, int(round(30 / paso)))
    res = {}
    for j, fc in enumerate(bandas):
        if int(fc) not in LIMITES_DIRECTIVIDAD_ISO:
            continue
        e = 10 ** (niv[:, j] / 10)
        ref = 10 * np.log10(e.mean())
        arcos = np.array([10 * np.log10(np.mean(np.take(e, range(i, i + k), mode="wrap")))
                          for i in range(len(e))])
        dev = arcos - ref
        lim = LIMITES_DIRECTIVIDAD_ISO[int(fc)]
        res[int(fc)] = {"max_desviacion_db": float(np.max(np.abs(dev))), "limite_db": lim,
                        "cumple": bool(np.max(np.abs(dev)) <= lim)}
    return res
