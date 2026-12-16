"""Integración con OmniMic (Dayton Audio, software v6; manual 390-794).

Lo que dice el manual y cómo lo usamos:

* El micrófono aparece en Windows como dispositivo de grabación USB
  («OmniMic»). V2: hay que fijar el formato por defecto a 2 canales 48 kHz
  («DVD Quality»); OmniMic40k: se configura solo y trabaja a 96 kHz.
  → Se puede grabar en crudo con ``captura.py`` (ruta ISO 3382).
* Calibración por número de serie en un archivo ``.omm`` (forma de la
  respuesta y referencia de SPL). → ``leer_omm`` intenta leerlo; si el
  formato no es texto numérico, se usa la referencia cruzada con el
  medidor SPL del propio software (ver protocolo, §OM-3).
* La IR se puede guardar en WAV con clic derecho sobre la gráfica de IR de
  *Frequency Response*: unos 620 ms, a la frecuencia de muestreo del
  micrófono, con «0 ms» en el pico (sin PhotoLink). → ``leer_ir_omnimic``.
* Las curvas se guardan como FRD de texto (frecuencia, dB[, fase]); con
  «Save Curve to Text File (auto-increment)» el número del nombre es el
  ángulo, que OmniMic usa para los polares. → ``leer_frd``,
  ``serie_polar_frd``.
* RT60 en *Reverb/ETC*: el usuario traza a mano una recta sobre la curva de
  decaimiento en un rango de frecuencias elegido. No es la evaluación por
  mínimos cuadrados en bandas IEC 61260 de ISO 3382; sirve solo como
  comprobación en sala.
* *Reverb/ETC* también exporta la ETC a texto (``.eto``): cabecera
  «OmniMic ETC data ver1.0», «Smoothing = 1msec», la banda («70.15Hz to
  5.657kHz») y columnas «Time[msec], dB». Formato confirmado con la medida
  de prueba del 1/12/2026. Es energía suavizada y sin signo: no se puede
  filtrar por octavas, así que solo da valores de banda ancha orientativos.
  → ``leer_eto`` y el módulo ``reflexiones``.
"""

from __future__ import annotations

import os
import re

from dataclasses import dataclass

import numpy as np

FS_OMNIMIC = {"V2": 48000, "40k": 96000}
DURACION_IR_EXPORTADA = 0.62  # s, según el manual


def leer_frd(ruta: str) -> dict:
    """Lee un FRD: líneas «f dB [fase]»; se ignoran las que empiezan por comilla o '*'."""
    f, m, p = [], [], []
    with open(ruta, encoding="utf-8", errors="ignore") as fh:
        for linea in fh:
            s = linea.strip()
            if not s or s[0] in "\"'*#;":
                continue
            nums = re.split(r"[\s,;]+", s)
            try:
                vals = [float(x) for x in nums if x]
            except ValueError:
                continue
            if len(vals) >= 2:
                f.append(vals[0]); m.append(vals[1])
                p.append(vals[2] if len(vals) > 2 else np.nan)
    return {"f": np.array(f), "db": np.array(m), "fase": np.array(p)}


def escribir_frd(ruta: str, f, db, fase=None, cabecera: str = "") -> None:
    with open(ruta, "w", encoding="utf-8") as fh:
        if cabecera:
            for l in cabecera.splitlines():
                fh.write(f"\" {l}\n")
        for i in range(len(f)):
            if fase is None:
                fh.write(f"{f[i]:.4f} {db[i]:.3f}\n")
            else:
                fh.write(f"{f[i]:.4f} {db[i]:.3f} {fase[i]:.2f}\n")


def angulo_desde_nombre(nombre: str) -> float | None:
    """OmniMic deduce el ángulo (−180…180) del número en el nombre: hacemos lo mismo."""
    m = re.findall(r"(-?\d+(?:\.\d+)?)", os.path.splitext(os.path.basename(nombre))[0])
    if not m:
        return None
    a = float(m[-1])
    return a if -360 <= a <= 360 else None


def serie_polar_frd(rutas: list[str]) -> dict:
    """Agrupa FRD de una serie polar en una matriz (ángulos × frecuencias)."""
    datos = []
    for r in rutas:
        a = angulo_desde_nombre(r)
        if a is None:
            raise ValueError(f"No se puede deducir el ángulo de {r}")
        datos.append((a, leer_frd(r)))
    datos.sort(key=lambda x: x[0])
    f = datos[0][1]["f"]
    M = np.array([np.interp(f, d["f"], d["db"]) for _, d in datos])
    return {"angulos": np.array([a for a, _ in datos]), "f": f, "db": M}


def leer_ir_omnimic(ruta_wav: str) -> tuple[np.ndarray, int]:
    """Lee una IR exportada por OmniMic (WAV). Devuelve mono y fs."""
    import soundfile as sf

    x, fs = sf.read(ruta_wav, always_2d=True)
    return x[:, 0].astype(float), int(fs)


def aviso_longitud_ir(T_est: float, fs: int, n_muestras: int) -> str | None:
    """La IR exportada (~620 ms) debe cubrir el decaimiento de T30 y una cola de ruido."""
    dur = n_muestras / fs
    necesaria = 45 / 60 * T_est + 0.1  # −45 dB + 100 ms de cola para Lundeby
    if dur < necesaria:
        return (f"IR de {dur * 1000:.0f} ms < {necesaria * 1000:.0f} ms necesarios para T30 con "
                f"T≈{T_est:.2f} s: usar la ruta de captura cruda")
    return None


def leer_omm(ruta: str) -> dict | None:
    """Intenta leer un archivo de calibración .omm como texto numérico (f, dB).

    El formato no está documentado en el manual: si no se reconoce, devuelve
    None y hay que usar la calibración cruzada con el medidor SPL de OmniMic.
    """
    try:
        d = leer_frd(ruta)
    except OSError:
        return None
    if len(d["f"]) < 10 or not np.all(np.diff(d["f"]) > 0):
        return None
    return {"f": d["f"], "db": d["db"]}


def corregir_respuesta(h: np.ndarray, fs: int, cal: dict) -> np.ndarray:
    """Aplica la inversa de la respuesta del micrófono (magnitud, fase cero) a una IR."""
    n = int(2 ** np.ceil(np.log2(len(h) * 2)))
    f = np.fft.rfftfreq(n, 1 / fs)
    g_db = np.interp(f, cal["f"], cal["db"], left=cal["db"][0], right=cal["db"][-1])
    H = np.fft.rfft(h, n) * 10 ** (-g_db / 20)
    return np.fft.irfft(H, n)[: len(h)]


# ---------------------------------------------------------------- ETC (.eto)
@dataclass
class ETC:
    """Curva energía-tiempo (de OmniMic o calculada con ``reflexiones.etc_desde_rir``)."""
    t: np.ndarray             # s; en el .eto, 0 al principio de la ventana
    db: np.ndarray            # nivel en dB (el directo, cerca del máximo)
    suavizado: float | None = None   # s
    f_baja: float | None = None      # banda usada por OmniMic (Hz)
    f_alta: float | None = None
    cabecera: tuple = ()

    @property
    def fs(self) -> float:
        return 1.0 / float(np.median(np.diff(self.t)))


def _frecuencia(txt: str) -> float | None:
    m = re.search(r"([\d.]+)\s*(k?)hz", txt, re.I)
    return float(m.group(1)) * (1e3 if m.group(2) else 1.0) if m else None


def es_eto(texto: str) -> bool:
    return texto.lstrip().lower().startswith("omnimic etc")


def interpretar_eto(texto: str) -> ETC:
    """Interpreta el texto de un .eto de OmniMic."""
    cab, filas = [], []
    for linea in texto.splitlines():
        partes = linea.replace(",", " ").split()
        try:
            filas.append([float(x) for x in partes[:2]])
        except ValueError:
            if not filas and linea.strip():
                cab.append(linea.strip())
    filas = [f for f in filas if len(f) == 2]
    if len(filas) < 10:
        raise ValueError("El archivo no tiene datos de una ETC (tiempo, dB)")
    d = np.array(filas)
    suav = fb = fa = None
    escala = 1e-3  # OmniMic escribe «Time[msec]»
    for h in cab:
        b = h.lower()
        m = re.search(r"smoothing\s*=\s*([\d.]+)\s*(msec|ms|sec|s)\b", b)
        if m:
            suav = float(m.group(1)) * (1.0 if m.group(2) in ("sec", "s") else 1e-3)
        if " to " in b and "hz" in b:
            x, y = b.split(" to ", 1)
            fb, fa = _frecuencia(x), _frecuencia(y)
        if b.startswith("time[") and "ms" not in b:
            escala = 1.0
    return ETC(d[:, 0] * escala, d[:, 1], suav, fb, fa, tuple(cab))


def leer_eto(ruta: str) -> ETC:
    with open(ruta, encoding="utf-8", errors="ignore") as fh:
        return interpretar_eto(fh.read())
