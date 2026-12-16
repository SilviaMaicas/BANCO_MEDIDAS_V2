"""Deconvolución de barridos exponenciales y separación de armónicos.

Inversión regularizada (Kirkeby et al. 1998), ec. (3) y (7) del documento
VAP-SIM. Con OmniMic no hay canal de loopback (la grabación es el propio
micrófono USB), así que la referencia es siempre el barrido digital del
archivo de medida, tras corregir la deriva.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal

from .deriva import Deriva, corregir, estimar_deriva
from .senal import ArchivoMedida, Barrido


def _beta(n_fft: int, fs: int, f1: float, f2: float, dentro: float = 1e-6,
          fuera: float = 1.0, transicion: float = 1 / 3) -> np.ndarray:
    """β(f): pequeño dentro de [f1, f2] y grande fuera, con transición suave en octavas."""
    f = np.fft.rfftfreq(n_fft, 1 / fs)
    with np.errstate(divide="ignore"):
        lf = np.log2(np.maximum(f, 1e-3))
    a = np.clip((np.log2(f1) - lf) / transicion, 0, 1)
    b = np.clip((lf - np.log2(f2)) / transicion, 0, 1)
    w = np.maximum(a, b)
    return dentro + (fuera - dentro) * (0.5 - 0.5 * np.cos(np.pi * w))


def deconvolucionar(y: np.ndarray, x: np.ndarray, fs: int, f1: float, f2: float,
                    n_fft: int | None = None, beta_rel: float = 1e-6) -> np.ndarray:
    """Ĥ = Y X* / (|X|² + β). Devuelve la respuesta (circular) de longitud n_fft.

    La parte lineal empieza en el índice 0; los armónicos quedan al final
    (tiempos negativos envueltos).
    """
    n = n_fft or int(2 ** np.ceil(np.log2(len(y) + len(x))))
    Y = np.fft.rfft(y, n)
    X = np.fft.rfft(x, n)
    pot = np.abs(X) ** 2
    beta = _beta(n, fs, f1, f2, dentro=beta_rel, fuera=1.0) * np.max(pot)
    return np.fft.irfft(Y * np.conj(X) / (pot + beta), n)


@dataclass
class ResultadoToma:
    rirs: list[np.ndarray]          # una por barrido, parte lineal
    rir_media: np.ndarray           # promedio alineado
    armonicos: dict[int, np.ndarray]  # respuestas armónicas del primer barrido
    deriva: Deriva | None
    fs: int
    pre: int                        # muestras antes del directo conservadas
    dif_tomas_db: np.ndarray | None  # diferencia máx. entre barridos por octava


def procesar_grabacion(y: np.ndarray, am: ArchivoMedida, duracion_rir: float = 1.5,
                       pre_s: float = 0.01, corregir_deriva: bool = True,
                       n_armonicos: int = 5) -> ResultadoToma:
    """Cadena completa para una grabación mono del archivo de medida.

    1. estima la deriva con los marcadores y remuestrea;
    2. recorta cada barrido (desde el marcador 1 como ancla);
    3. deconvoluciona cada barrido por separado;
    4. alinea por el directo (resolución fraccionaria) y promedia.
    """
    fs = am.fs
    der = None
    if corregir_deriva:
        der = estimar_deriva(y, am.marcador.x, am.inicio_marcadores, fs=fs)
        y = corregir(y, der.alpha)
        # tras remuestrear, el primer marcador queda en offset/alpha
        ancla = der.offset / der.alpha
    else:
        from .deriva import localizar
        ancla = localizar(y, am.marcador.x, primero=True)
    desplaz = ancla - am.inicio_marcadores[0]

    b: Barrido = am.barrido
    pre = int(round(pre_s * fs))
    n_seg = len(b.x) + int(am.silencio_tras_barrido * fs)
    n_fft = int(2 ** np.ceil(np.log2(n_seg + pre + len(b.x))))
    ref = np.zeros(n_seg + pre)
    ref[pre:pre + len(b.x)] = b.x
    n_rir = int(duracion_rir * fs)

    rirs, armon = [], {}
    for i, ini in enumerate(am.inicio_barridos):
        s = int(round(ini + desplaz)) - pre
        seg = y[max(s, 0): s + n_seg + pre]
        if len(seg) < n_seg + pre:
            seg = np.pad(seg, (0, n_seg + pre - len(seg)))
        h = deconvolucionar(seg, ref, fs, b.f1, b.f2, n_fft)
        rirs.append(np.concatenate([h[-pre:], h[:n_rir]]) if pre else h[:n_rir])
        if i == 0:
            armon = extraer_armonicos(h, b, n_armonicos)

    rir_media = promediar_alineado(rirs, fs)
    dif = diferencia_entre_tomas(rirs, fs) if len(rirs) > 1 else None
    return ResultadoToma(rirs, rir_media, armon, der, fs, pre, dif)


def extraer_armonicos(h: np.ndarray, b: Barrido, n: int = 5) -> dict[int, np.ndarray]:
    """Recorta las respuestas armónicas k = 2..n (aparecen adelantadas L·ln k)."""
    fs = b.fs
    N = len(h)
    out = {}
    for k in range(2, n + 1):
        c = int(round(b.L * np.log(k) * fs))
        siguiente = int(round(b.L * np.log(k + 1) * fs))
        ancho = max(16, (siguiente - c) // 2)  # mitad de la separación al siguiente
        idx = (np.arange(-ancho // 4, ancho) - c) % N
        out[k] = h[idx]
    return out


def _desplazar_fraccional(x: np.ndarray, d: float) -> np.ndarray:
    n = len(x)
    f = np.fft.rfftfreq(n)
    return np.fft.irfft(np.fft.rfft(x) * np.exp(-2j * np.pi * f * d), n)


def promediar_alineado(rirs: list[np.ndarray], fs: int = 48000,
                       semiventana_s: float = 0.0025) -> np.ndarray:
    """Alinea cada RIR con la primera por el sonido directo y promedia.

    La correlación se hace solo en ±``semiventana_s`` alrededor del máximo de la
    primera RIR (ventana de Hann), para que la cola no sesgue el desfase
    fraccionario. Con un único reloj (deriva corregida) el desfase es ~0.
    """
    return np.mean(alinear(rirs, fs, semiventana_s), axis=0)


def desfases(rirs: list[np.ndarray], fs: int = 48000, semiventana_s: float = 0.0025) -> list[float]:
    """Retardo fraccionario (muestras) de cada RIR respecto a la primera, medido
    por correlación en ±``semiventana_s`` alrededor del directo."""
    from .deriva import _pico_parabolico

    ref = rirs[0]
    n = len(ref)
    ipk = int(np.argmax(np.abs(ref)))
    w = int(semiventana_s * fs)
    lo, hi = max(ipk - w, 0), min(ipk + w, n)
    win = np.hanning(hi - lo)
    seg_ref = ref[lo:hi] * win
    out = [0.0]
    for r in rirs[1:]:
        seg = r[lo:hi] * win
        c = np.correlate(seg_ref, seg, mode="full")  # retardo de r respecto a ref
        out.append(float(_pico_parabolico(c) - (len(seg) - 1)))
    return out


def alinear(rirs: list[np.ndarray], fs: int = 48000, semiventana_s: float = 0.0025) -> list[np.ndarray]:
    """Las RIR desplazadas para que su directo coincida con el de la primera."""
    return [r if abs(d) <= 1e-3 else _desplazar_fraccional(r, -d)
            for r, d in zip(rirs, desfases(rirs, fs, semiventana_s))]


def diferencia_entre_tomas(rirs: list[np.ndarray], fs: int) -> np.ndarray:
    """Máxima diferencia de nivel por octava entre barridos (criterio < 0,5 dB)."""
    from .filtros import filtrar_octava
    from . import BANDAS_OCTAVA

    niveles = np.array([[10 * np.log10(np.sum(filtrar_octava(r, fs, fc) ** 2) + 1e-30)
                         for fc in BANDAS_OCTAVA] for r in rirs])
    return niveles.max(axis=0) - niveles.min(axis=0)


def delta_de_la_cadena(am: ArchivoMedida, duracion_rir: float = 1.5) -> np.ndarray:
    """Respuesta de la cadena de procesado a un sistema ideal (δ), con el mismo pre.

    El barrido solo excita [f1, f2] y la deconvolución regularizada limita la
    banda: un impulso ideal sale con pico ≈ (f2−f1)/(fs/2) y algo de rizado.
    Convolucionar la RIR simulada con esta δ hace que medida y simulación
    pasen por el mismo limitado en banda antes de calcular DRR, C50, etc.
    """
    y = np.concatenate([np.zeros(am.fs), am.senal, np.zeros(am.fs)])
    return procesar_grabacion(y, am, duracion_rir=duracion_rir).rir_media


def limitar_como_medida(h_sim: np.ndarray, am: ArchivoMedida) -> np.ndarray:
    """Aplica a una RIR simulada (directo en la muestra 0) el limitado en banda de la medida."""
    d = delta_de_la_cadena(am, duracion_rir=len(h_sim) / am.fs)
    return signal.fftconvolve(d, h_sim)[: len(d)]
