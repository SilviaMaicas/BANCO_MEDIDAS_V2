"""Pruebas de aceptación de la validación: medidas sintéticas buenas y defectuosas.

Cada escenario reproduce un fallo que puede ocurrir en el laboratorio y comprueba
(1) el estado de la toma, (2) qué comprobación lo detecta y (3) que el
diagnóstico atribuye la causa correcta. Si algún cambio del procesado hace que
una medida defectuosa pase por buena, falla aquí.
"""

import numpy as np
import pytest
from scipy import signal as sg

from banco_medidas import captura
from banco_medidas.calidad import comprobar
from banco_medidas.deconv import procesar_grabacion
from banco_medidas.iso3382 import analizar
from banco_medidas.senal import archivo_medida
from banco_medidas.validacion import comprobaciones, estado, validar

AM = archivo_medida()
FS = AM.fs


def _base(**kw):
    return captura.simular(AM.senal, FS, T60=0.5, semilla=1, **kw)[:, 0]


def _sala_que_cambia(estiramiento=0.001):
    """Barridos 2 y 4 con la cola estirada (como un cambio de temperatura)."""
    rng = np.random.default_rng(0)
    n = int(0.8 * FS)
    t = np.arange(n) / FS
    cola = rng.standard_normal(n) * np.exp(-6.91 * t / 0.5) * 0.08
    cola[:150] = 0

    def rir(e):
        h = np.zeros(n + 210)
        h[210] = 0.7
        h[210:] += sg.resample(cola, int(round(n * (1 + e))))[:n] if e else cola   # estiramiento de banda limitada
        return h

    lim = [0] + [(AM.inicio_barridos[i] + AM.inicio_barridos[i + 1]) // 2 for i in range(3)] + [len(AM.senal)]
    y = np.zeros(len(AM.senal) + n + 210 - 1)
    for k in range(4):
        x = np.zeros(len(AM.senal))
        x[lim[k]:lim[k + 1]] = AM.senal[lim[k]:lim[k + 1]]
        y += sg.fftconvolve(x, rir(estiramiento if k % 2 else 0.0))
    y = np.concatenate([np.zeros(int(0.7 * FS)), y])
    y += 1e-4 * np.std(y) * rng.standard_normal(len(y))
    return y * 10 ** (-9 / 20) / np.abs(y).max()


def _xrun(muestras=50):
    x = _base()
    i = len(x) // 2
    return np.concatenate([x[:i], x[i + muestras:]])


def _evaluar(g):
    r = procesar_grabacion(g, AM)
    v = validar(r, g, list(AM.inicio_marcadores))
    comp = comprobar(g[:, None], r, analizar(r.rir_media, FS), "A1") + comprobaciones(v)
    fallos = {c.nombre for c in comp if not c.ok}
    return estado(comp), fallos, " ".join(v["diagnostico"])


ESCENARIOS = [
    # nombre, generador, estado esperado, comprobación que debe fallar, palabra del diagnóstico
    ("buena", _base, "valida", None, "coherentes"),
    ("ruido de fondo alto", lambda: _base(snr_db=-5), "repetir", "Rango dinámico 1000 Hz", "ruido"),
    ("recorte", lambda: np.clip(_base() * 4, -1, 1), "repetir", "Muestras recortadas", None),
    ("nivel bajo", lambda: _base() * 10 ** (-25 / 20), "revisar", "Nivel de pico", "coherentes"),
    ("saturación simétrica", lambda: np.tanh(3 * _base() / np.abs(_base()).max()) * 0.35, "repetir",
     "Armónicos (2.º a 5.º)", None),
    ("distorsión de 2.º orden", lambda: (lambda b: b + 0.3 * b ** 2 / np.abs(b).max())(_base()), "repetir",
     "Armónicos (2.º a 5.º)", None),
    ("muestras perdidas (xrun)", _xrun, "repetir", "Deriva constante", "sincronización"),
    ("deriva fuera de rango", lambda: captura.simular(AM.senal, FS, T60=0.5, ppm=900, semilla=1)[:, 0],
     "repetir", "Deriva de reloj", "sincronización"),
    # la repetibilidad de nivel (< 0,5 dB) no lo ve; la coherencia sí (umbral provisional: Revisar)
    ("la sala cambia entre barridos", _sala_que_cambia, "revisar", "Coherencia entre barridos", "cambiado"),
    ("solo ruido (no sonó la fuente)", lambda: np.random.default_rng(0).standard_normal(len(_base())) * 0.05,
     "repetir", "Rango dinámico 1000 Hz", "relación con la señal"),
]


@pytest.mark.parametrize("nombre,gen,esperado,falla,diag", ESCENARIOS, ids=[e[0] for e in ESCENARIOS])
def test_escenario(nombre, gen, esperado, falla, diag):
    est, fallos, texto = _evaluar(gen())
    assert est == esperado, (nombre, est, fallos)
    if falla is None:
        assert not fallos, fallos
    else:
        assert falla in fallos, (nombre, fallos)
    if diag:
        assert diag in texto, (nombre, texto)


def test_la_coherencia_ve_lo_que_el_nivel_no():
    """Un cambio del 0,02 % (≈ 0,1 °C) no mueve el nivel por octava entre barridos,
    pero la coherencia lo ve: Revisar, con el diagnóstico de cambio en la sala."""
    est, fallos, texto = _evaluar(_sala_que_cambia(0.0002))
    assert "Coherencia entre barridos" in fallos
    assert "Repetibilidad entre barridos" not in fallos
    assert est == "revisar" and "cambiado" in texto
