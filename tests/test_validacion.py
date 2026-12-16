"""Validación de la señal y calidad de la medida."""

import numpy as np
from scipy import signal as sg

from banco_medidas import captura
from banco_medidas.deconv import procesar_grabacion
from banco_medidas.senal import archivo_medida
from banco_medidas.validacion import (comprobaciones, comprobaciones_repetibilidad, estado,
                                      recorte, repetibilidad_tomas, snr_desde_coherencia, validar)

AM = archivo_medida()


def test_snr_desde_coherencia():
    K = 4
    for r_db in (0, 20, 40):
        r = 10 ** (r_db / 10)
        g = (K * r + 1) / (K * (r + 1))          # E[γ²] con señal r y ruido 1
        assert abs(snr_desde_coherencia(g, K) - r_db) < 1e-6
    assert snr_desde_coherencia(1 / K, K) == float("-inf")   # solo ruido


def test_toma_buena_es_valida():
    g = captura.simular(AM.senal, AM.fs, T60=0.5, semilla=1)[:, 0]
    v = validar(procesar_grabacion(g, AM), g)
    assert min(v["coherencia"]["bandas"][fc] for fc in (125, 1000, 4000)) > 0.999
    assert max(abs(d) for d in v["sincronizacion"]["desfases_muestras"]) < 0.1
    assert estado(comprobaciones(v)) == "valida"


def test_la_coherencia_detecta_una_sala_que_cambia():
    """La sala se estira un 0,1 % en los barridos 2 y 4 (como un cambio de temperatura):
    el rango dinámico sigue siendo bueno, pero la coherencia en agudos cae."""
    fs, rng = AM.fs, np.random.default_rng(0)
    n = int(0.8 * fs)
    t = np.arange(n) / fs
    cola = rng.standard_normal(n) * np.exp(-6.91 * t / 0.5) * 0.08
    cola[:150] = 0

    def rir(e):
        h = np.zeros(n + 210)
        h[210] = 0.7
        h[210:] += sg.resample(cola, int(round(n * (1 + e))))[:n] if e else cola   # estiramiento de banda limitada
        return h

    lim = [0] + [(AM.inicio_barridos[i] + AM.inicio_barridos[i + 1]) // 2 for i in range(3)] + [len(AM.senal)]
    y = np.zeros(len(AM.senal) + len(rir(0)) - 1)
    for k in range(4):
        x = np.zeros(len(AM.senal))
        x[lim[k]:lim[k + 1]] = AM.senal[lim[k]:lim[k + 1]]
        y += sg.fftconvolve(x, rir(0.001 if k % 2 else 0.0))
    y = np.concatenate([np.zeros(int(0.7 * fs)), y])
    y *= 10 ** (-9 / 20) / np.abs(y).max()
    v = validar(procesar_grabacion(y, AM), y)
    assert v["coherencia"]["bandas"][4000] < 0.9
    c = {x.nombre: x for x in comprobaciones(v)}
    assert not c["Coherencia entre barridos"].ok and not c["Coherencia entre barridos"].grave
    assert estado(comprobaciones(v)) == "revisar"


def test_recorte_y_estados():
    x = np.zeros(1000)
    x[100:105] = 1.0
    rc = recorte(x)
    assert rc["muestras"] == 5 and rc["racha_max"] == 5
    ok = {"ok": True, "grave": True}
    assert estado([ok]) == "valida"
    assert estado([ok, {"ok": False, "grave": False}]) == "revisar"
    assert estado([{"ok": False, "grave": False}, {"ok": False, "grave": True}]) == "repetir"


def test_repetibilidad_entre_tomas():
    """Misma sala y distinto ruido: repetible; otra sala: no."""
    def toma(sala, ruido):
        g = captura.simular(AM.senal, AM.fs, T60=0.5, semilla=sala, semilla_ruido=ruido)[:, 0]
        return procesar_grabacion(g, AM).rir_media

    from banco_medidas.iso3382 import a_diccionario, analizar
    rirs = {f"t{i}": toma(7, i) for i in (1, 2, 3)}
    par = {k: a_diccionario(analizar(h, AM.fs)) for k, h in rirs.items()}
    rep = repetibilidad_tomas(rirs, par, AM.fs)
    assert all(c.ok for c in comprobaciones_repetibilidad(rep))
    rirs["t4"] = toma(8, 4)
    par["t4"] = a_diccionario(analizar(rirs["t4"], AM.fs))
    rep = repetibilidad_tomas(rirs, par, AM.fs)
    assert not all(c.ok for c in comprobaciones_repetibilidad(rep))
    assert not comprobaciones_repetibilidad(repetibilidad_tomas({"t1": rirs["t1"]}, par, AM.fs))[0].ok
