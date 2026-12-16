"""Reproducción y grabación cruda con OmniMic como dispositivo USB.

Se reproduce el archivo de medida por la interfaz/tarjeta (o por el propio
dispositivo bajo prueba) y se graba OmniMic a la vez. Son dos relojes
distintos: la deriva se corrige después con los marcadores (deriva.py).

Requisitos (sección 9.2 VAP-SIM y manual OmniMic):
* Windows: usar WASAPI exclusivo para que el sistema no remuestree ni aplique
  efectos; OmniMic V2 configurado a 2 canales 48 kHz; OmniMic40k a 96 kHz.
* El archivo de medida se genera a la frecuencia del micrófono.
* No tocar la ganancia de entrada de Windows tras la calibración de nivel.

Si ``sounddevice`` no está instalado o no hay dispositivos (p. ej. en un
servidor), ``simular`` produce una grabación sintética para probar la cadena.
"""

from __future__ import annotations

import threading
import time

import numpy as np


def dispositivos() -> list[dict]:
    try:
        import sounddevice as sd
    except Exception:  # noqa: BLE001
        return []
    out = []
    hostapis = sd.query_hostapis()
    for i, d in enumerate(sd.query_devices()):
        out.append({"id": i, "nombre": d["name"], "api": hostapis[d["hostapi"]]["name"],
                     "entradas": d["max_input_channels"], "salidas": d["max_output_channels"],
                     "fs": d["default_samplerate"]})
    return out


def buscar_omnimic() -> list[dict]:
    return [d for d in dispositivos() if "omnimic" in d["nombre"].lower() and d["entradas"] > 0]


def _extra(api: str, exclusivo: bool):
    import sounddevice as sd

    if exclusivo and "WASAPI" in api.upper():
        return sd.WasapiSettings(exclusive=True)
    return None


def reproducir_y_grabar(senal: np.ndarray, fs: int, dispositivo_salida: int,
                        dispositivo_entrada: int, canales_entrada: int = 2,
                        margen_s: float = 2.0, exclusivo: bool = True,
                        canales_salida: int = 2) -> np.ndarray:
    """Graba desde ``margen_s`` antes de reproducir hasta ``margen_s`` después.

    Devuelve (muestras × canales_entrada). La grabación empieza antes que la
    reproducción y termina después (sección 10.2, punto 4).
    """
    import sounddevice as sd

    devs = dispositivos()
    api_in = devs[dispositivo_entrada]["api"]
    api_out = devs[dispositivo_salida]["api"]
    n_total = len(senal) + int(2 * margen_s * fs)
    grab = np.zeros((n_total, canales_entrada), dtype=np.float32)
    pos = {"i": 0}
    fin = threading.Event()

    def cb_in(indata, frames, t, status):
        i = pos["i"]
        m = min(frames, n_total - i)
        grab[i:i + m] = indata[:m]
        pos["i"] += m
        if pos["i"] >= n_total:
            fin.set()
            raise sd.CallbackStop

    out = np.tile(senal.astype(np.float32)[:, None], (1, canales_salida))
    with sd.InputStream(samplerate=fs, device=dispositivo_entrada, channels=canales_entrada,
                        dtype="float32", callback=cb_in,
                        extra_settings=_extra(api_in, exclusivo)):
        time.sleep(margen_s)
        sd.play(out, fs, device=dispositivo_salida, blocking=True,
                extra_settings=_extra(api_out, exclusivo))
        fin.wait(timeout=margen_s + 5)
    return grab[: pos["i"]]


def grabar(duracion_s: float, fs: int, dispositivo_entrada: int, canales: int = 2,
           exclusivo: bool = True) -> np.ndarray:
    """Grabación simple (ruido de fondo, calibrador, tono de referencia)."""
    import sounddevice as sd

    api = dispositivos()[dispositivo_entrada]["api"]
    x = sd.rec(int(duracion_s * fs), samplerate=fs, channels=canales, device=dispositivo_entrada,
               dtype="float32", extra_settings=_extra(api, exclusivo))
    sd.wait()
    return x


def simular(senal: np.ndarray, fs: int, T60: float = 0.5, ppm: float = 60.0,
            snr_db: float = 50.0, distancia: float = 1.5, semilla: int = 0) -> np.ndarray:
    """Grabación sintética: sala exponencial + deriva + ruido (modo demostración)."""
    from scipy import signal as sg

    from .deriva import simular_deriva

    rng = np.random.default_rng(semilla)
    n = int(1.5 * T60 * fs) + fs // 10
    t = np.arange(n) / fs
    retardo = int(distancia / 343 * fs)
    rir = np.zeros(n + retardo)
    rir[retardo] = 1.0 / distancia
    cola = rng.standard_normal(n) * np.exp(-6.91 * t / T60) * 0.08
    cola[: int(0.003 * fs)] = 0
    rir[retardo:] += cola
    y = sg.fftconvolve(senal, rir)
    y = simular_deriva(y, ppm, retardo=int(0.7 * fs))
    y += np.std(y) * 10 ** (-snr_db / 20) * rng.standard_normal(len(y))
    y *= 10 ** (-9 / 20) / np.max(np.abs(y))  # pico a −9 dBFS, como en una toma bien ajustada
    return np.stack([y, y], axis=1).astype(np.float32)
