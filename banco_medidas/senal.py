"""Generación de la señal de medida.

Barrido senoidal exponencial (ESS) sincronizado (Farina 2000; Novák et al. 2015)
y archivo de medida único con marcadores para estimar la deriva de reloj, tal y
como se describe en el documento VAP-SIM «Medida de respuestas al impulso de
sala», secciones 3.3 y 9.4.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

import numpy as np


@dataclass
class Barrido:
    """Barrido exponencial sincronizado y sus parámetros."""

    x: np.ndarray
    fs: int
    f1: float
    f2: float
    L: float  # tasa del barrido, s

    @property
    def T(self) -> float:
        return len(self.x) / self.fs

    def retardo_armonico(self, k: int) -> float:
        """Adelanto (s) con el que aparece el armónico k tras la deconvolución (ec. 8)."""
        return self.L * np.log(k)


def _fundidos(x: np.ndarray, fs: int, t_in: float, t_out: float) -> np.ndarray:
    x = x.copy()
    n_in = int(round(t_in * fs))
    n_out = int(round(t_out * fs))
    if n_in:
        x[:n_in] *= np.hanning(2 * n_in)[:n_in]
    if n_out:
        x[-n_out:] *= np.hanning(2 * n_out)[n_out:]
    return x


def barrido_exponencial(
    f1: float = 20.0,
    f2: float = 20000.0,
    T: float = 10.0,
    fs: int = 48000,
    sincronizado: bool = True,
    fundido_entrada: float = 0.05,
    fundido_salida: float = 0.005,
) -> Barrido:
    """Genera un ESS entre ``f1`` y ``f2`` de duración aproximada ``T``.

    Con ``sincronizado=True`` se redondea L para que f1·L sea entero (Novák),
    de modo que las respuestas armónicas conservan la fase. Con f1 = 20 Hz eso
    equivale a L múltiplo de 50 ms y la duración final cambia ligeramente.
    """
    if not 0 < f1 < f2 < fs / 2:
        raise ValueError("Se necesita 0 < f1 < f2 < fs/2")
    L = T / np.log(f2 / f1)
    if sincronizado:
        L = max(1, round(f1 * L)) / f1
    T_real = L * np.log(f2 / f1)
    t = np.arange(int(round(T_real * fs))) / fs
    x = np.sin(2 * np.pi * f1 * L * (np.exp(t / L) - 1.0))
    x = _fundidos(x, fs, fundido_entrada, fundido_salida)
    return Barrido(x=x, fs=fs, f1=f1, f2=f2, L=L)


@dataclass
class ArchivoMedida:
    """Archivo de reproducción con barridos y marcadores (sección 9.4 VAP-SIM)."""

    senal: np.ndarray
    fs: int
    barrido: Barrido
    marcador: Barrido
    inicio_barridos: list[int] = field(default_factory=list)
    inicio_marcadores: list[int] = field(default_factory=list)
    silencio_tras_barrido: float = 2.0
    nivel_pico_dbfs: float = -3.0
    version: str = "v1"

    @property
    def Np(self) -> int:
        """Separación nominal entre el primer y el último marcador, en muestras."""
        return self.inicio_marcadores[-1] - self.inicio_marcadores[0]

    def descripcion(self) -> dict:
        """Metadatos para guardar junto al WAV (JSON)."""
        return {
            "version": self.version,
            "fs": self.fs,
            "nivel_pico_dbfs": self.nivel_pico_dbfs,
            "duracion_s": len(self.senal) / self.fs,
            "barrido": {
                "f1": self.barrido.f1,
                "f2": self.barrido.f2,
                "L": self.barrido.L,
                "T": self.barrido.T,
                "n_muestras": len(self.barrido.x),
                "silencio_s": self.silencio_tras_barrido,
            },
            "marcador": {
                "f1": self.marcador.f1,
                "f2": self.marcador.f2,
                "L": self.marcador.L,
                "T": self.marcador.T,
                "n_muestras": len(self.marcador.x),
            },
            "inicio_barridos": self.inicio_barridos,
            "inicio_marcadores": self.inicio_marcadores,
            "Np": self.Np,
        }

    def guardar(self, ruta_wav: str) -> None:
        import soundfile as sf

        sf.write(ruta_wav, self.senal, self.fs, subtype="PCM_24")
        with open(ruta_wav.rsplit(".", 1)[0] + ".json", "w", encoding="utf-8") as f:
            json.dump(self.descripcion(), f, indent=2, ensure_ascii=False)


def archivo_medida(
    fs: int = 48000,
    T_barrido: float = 10.0,
    silencio_tras_barrido: float = 2.0,
    barridos_por_bloque: int = 2,
    nivel_pico_dbfs: float = -3.0,
    f1: float = 20.0,
    f2: float = 20000.0,
) -> ArchivoMedida:
    """Construye el archivo de medida único de la tabla de la sección 9.4.

    Estructura: 1 s silencio | marcador 1 | 1 s | 2×(barrido + 2 s) | marcador 2 |
    1 s | 2×(barrido + 2 s) | marcador 3 | 1 s.  Total ≈ 55 s con los valores
    por defecto.  El silencio tras cada barrido debe ser ≥ 1,5·T60 + latencia.
    """
    b = barrido_exponencial(f1, f2, T_barrido, fs)
    m = barrido_exponencial(500.0, 10000.0, 0.5, fs, sincronizado=False,
                            fundido_entrada=0.01, fundido_salida=0.005)
    s1 = np.zeros(fs)
    sil_b = np.zeros(int(round(silencio_tras_barrido * fs)))

    trozos: list[np.ndarray] = []
    pos = 0
    ini_b: list[int] = []
    ini_m: list[int] = []

    def add(seg, lista=None):
        nonlocal pos
        if lista is not None:
            lista.append(pos)
        trozos.append(seg)
        pos += len(seg)

    add(s1)
    add(m.x, ini_m)
    add(s1)
    for _ in range(barridos_por_bloque):
        add(b.x, ini_b)
        add(sil_b)
    add(m.x, ini_m)
    add(s1)
    for _ in range(barridos_por_bloque):
        add(b.x, ini_b)
        add(sil_b)
    add(m.x, ini_m)
    add(s1)

    senal = np.concatenate(trozos)
    senal *= 10 ** (nivel_pico_dbfs / 20) / np.max(np.abs(senal))
    escala = 10 ** (nivel_pico_dbfs / 20) / max(np.max(np.abs(b.x)), 1e-12)
    b = Barrido(b.x * escala, fs, b.f1, b.f2, b.L)
    m = Barrido(m.x * escala, fs, m.f1, m.f2, m.L)
    return ArchivoMedida(senal, fs, b, m, ini_b, ini_m, silencio_tras_barrido,
                         nivel_pico_dbfs)


def descripcion_desde_json(ruta_json: str) -> dict:
    with open(ruta_json, encoding="utf-8") as f:
        return json.load(f)


def reconstruir(desc: dict) -> ArchivoMedida:
    """Regenera el archivo de medida a partir de su JSON (reproducible bit a bit)."""
    am = archivo_medida(
        fs=desc["fs"],
        T_barrido=desc["barrido"]["T"],
        silencio_tras_barrido=desc["barrido"]["silencio_s"],
        barridos_por_bloque=len(desc["inicio_barridos"]) // 2,
        nivel_pico_dbfs=desc["nivel_pico_dbfs"],
        f1=desc["barrido"]["f1"],
        f2=desc["barrido"]["f2"],
    )
    if am.inicio_barridos != desc["inicio_barridos"]:
        raise ValueError("El JSON no corresponde a la versión actual del generador")
    return am


__all__ = ["Barrido", "ArchivoMedida", "barrido_exponencial", "archivo_medida",
           "reconstruir", "descripcion_desde_json", "asdict"]
