"""Medida V1: voz reproducida por el dispositivo en la sala (validación, fase 4).

El corpus de voz seca (el mismo para todos los dispositivos) se envuelve con un
marcador al principio y otro al final, iguales a los del archivo de medida:

    1 s | marcador | 1 s | voz | 1 s | marcador | 1 s

Al grabarlo, los dos marcadores dan la deriva de reloj entre el reproductor
(el dispositivo) y el OmniMic. Se corrige como en las tomas de barridos y se
recorta la voz alineada muestra a muestra con el archivo original, más una cola
para la reverberación. Esa grabación alineada es la que se compara con la
simulación de VAP-SIM (SI-SDR, LSD, ViSQOL, espectro por octavas).

Con solo dos marcadores no se puede comprobar que la deriva sea constante (no
hay marcador central); si el dispositivo remuestrea de forma adaptativa, la
alineación se degradará hacia el centro del archivo.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from .deriva import Deriva, corregir, estimar_deriva, localizar
from .senal import barrido_exponencial

SILENCIO_S = 1.0


def _marcador(fs: int) -> np.ndarray:
    """El mismo marcador que el archivo de medida (500 Hz–10 kHz, 0,5 s)."""
    return barrido_exponencial(500.0, 10000.0, 0.5, fs, sincronizado=False,
                               fundido_entrada=0.01, fundido_salida=0.005).x


@dataclass
class ArchivoVoz:
    senal: np.ndarray
    fs: int
    nombre: str
    inicio_marcadores: list[int]
    inicio_voz: int
    n_voz: int
    escala_marcador: float
    nivel_pico_dbfs: float = -3.0

    @property
    def marcador(self) -> np.ndarray:
        return _marcador(self.fs) * self.escala_marcador

    def descripcion(self) -> dict:
        return {"tipo": "voz", "nombre": self.nombre, "fs": self.fs,
                "duracion_s": len(self.senal) / self.fs, "nivel_pico_dbfs": self.nivel_pico_dbfs,
                "inicio_marcadores": self.inicio_marcadores, "inicio_voz": self.inicio_voz,
                "n_voz": self.n_voz, "escala_marcador": self.escala_marcador}

    def guardar(self, ruta_wav: str) -> None:
        import soundfile as sf

        sf.write(ruta_wav, self.senal, self.fs, subtype="PCM_24")
        with open(ruta_wav.rsplit(".", 1)[0] + ".json", "w", encoding="utf-8") as f:
            json.dump(self.descripcion(), f, indent=2, ensure_ascii=False)


def archivo_voz(voz: np.ndarray, fs: int, nombre: str, nivel_pico_dbfs: float = -3.0) -> ArchivoVoz:
    """Envuelve la voz (mono, a ``fs``) con los dos marcadores."""
    voz = np.asarray(voz, dtype=float)
    if voz.ndim > 1:
        voz = voz.mean(axis=1)
    if not np.any(voz):
        raise ValueError("El archivo de voz está vacío o en silencio")
    pico = 10 ** (nivel_pico_dbfs / 20)
    voz = voz * pico / np.max(np.abs(voz))
    m = _marcador(fs)
    esc = pico / np.max(np.abs(m))
    s = np.zeros(int(SILENCIO_S * fs))
    trozos = [s, m * esc, s, voz, s, m * esc, s]
    pos = np.cumsum([0] + [len(t) for t in trozos])
    return ArchivoVoz(np.concatenate(trozos), fs, nombre, [int(pos[1]), int(pos[5])], int(pos[3]),
                      len(voz), float(esc), nivel_pico_dbfs)


def desde_descripcion(senal: np.ndarray, desc: dict) -> ArchivoVoz:
    return ArchivoVoz(np.asarray(senal, float), desc["fs"], desc["nombre"], desc["inicio_marcadores"],
                      desc["inicio_voz"], desc["n_voz"], desc["escala_marcador"], desc["nivel_pico_dbfs"])


@dataclass
class ResultadoVoz:
    alineada: np.ndarray   # voz grabada, alineada con el original (+ cola)
    deriva: Deriva
    fs: int
    retardo_s: float       # dónde empezaba la voz en la grabación


def procesar_voz(y: np.ndarray, av: ArchivoVoz, cola_s: float = 1.0) -> ResultadoVoz:
    """Corrige la deriva con los dos marcadores y recorta la voz alineada."""
    y = np.asarray(y, dtype=float)
    if y.ndim > 1:
        y = y[:, 0]
    der = estimar_deriva(y, av.marcador, av.inicio_marcadores, fs=av.fs)
    yc = corregir(y, der.alpha)
    p0 = localizar(yc, av.marcador, primero=True)
    ini = p0 + (av.inicio_voz - av.inicio_marcadores[0])
    n = av.n_voz + int(cola_s * av.fs)
    i0 = int(np.floor(ini))
    frac = ini - i0
    seg = yc[i0:i0 + n + 1]
    if len(seg) < n + 1:
        raise ValueError("La grabación termina antes que la voz: empieza a grabar antes y para después")
    # desplazamiento fraccionario por interpolación lineal (suficiente para alinear)
    alineada = (1 - frac) * seg[:-1] + frac * seg[1:]
    return ResultadoVoz(alineada, der, av.fs, ini / av.fs)
