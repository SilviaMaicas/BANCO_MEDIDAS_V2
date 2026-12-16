"""ETC de OmniMic (.eto) y primeras reflexiones."""
import os

import numpy as np
import pytest

from banco_medidas.omnimic import interpretar_eto, leer_eto
from banco_medidas.reflexiones import (analizar_etc, asignar, detectar, etc_desde_rir, mesa,
                                       predecir, superficies_sala, velocidad_sonido)

ETO_REAL = os.environ.get("ETO_PRUEBA", "")


def _texto_eto(t_ms, db):
    cab = "OmniMic ETC data ver1.0\nSmoothing = 1msec\n70.15Hz to 5.657kHz\nTime[msec], dB\n"
    return cab + "\n".join(f"{a:.5f}\t{b:.3f}" for a, b in zip(t_ms, db))


def test_interpretar_eto_cabecera():
    t = np.arange(200) / 48.0
    etc = interpretar_eto(_texto_eto(t, -0.1 * t))
    assert etc.suavizado == pytest.approx(0.001)
    assert etc.f_baja == pytest.approx(70.15)
    assert etc.f_alta == pytest.approx(5657)
    assert etc.t[-1] == pytest.approx(t[-1] / 1000)
    assert etc.fs == pytest.approx(48000, rel=1e-3)


def test_eto_sin_datos():
    with pytest.raises(ValueError):
        interpretar_eto("OmniMic ETC data ver1.0\nTime[msec], dB\n")


def test_prediccion_suelo():
    # fuente y micrófono a 1,5 m de altura y 3 m: suelo con camino 2·√(1,5²+1,5²)
    src, mic = (1, 2, 1.5), (4, 2, 1.5)
    prev = predecir(src, mic, superficies_sala(8, 6, 3), c=343.0)
    suelo = next(p for p in prev if p.nombre == "suelo")
    assert suelo.camino == pytest.approx(2 * np.hypot(1.5, 1.5))
    assert suelo.punto == pytest.approx((2.5, 2.0, 0.0))


def test_mesa_fuera_no_refleja():
    src, mic = (1, 1, 1.5), (3, 1, 1.2)
    dentro = predecir(src, mic, [mesa("mesa", (1.5, 2.5), (0.5, 1.5), 0.75)])
    fuera = predecir(src, mic, [mesa("mesa", (5, 6), (4, 5), 0.75)])
    assert [p.nombre for p in dentro] == ["mesa"] and fuera == []


def test_segundo_orden_sin_duplicados():
    prev = predecir((1, 2, 1.5), (4, 3, 1.2), superficies_sala(8, 6, 3), orden_max=2)
    seg = [p for p in prev if p.orden == 2]
    # x-y y y-x dan la misma imagen: una sola entrada por cada par de paredes de distinto eje
    eje = {"suelo": "z", "techo": "z"}
    pares = [frozenset(p.nombre.split(" + ")) for p in seg]
    distinto_eje = [q for q in pares if len({eje.get(n, n.split("=")[0]) for n in q}) == 2]
    assert len(distinto_eje) == len(set(distinto_eje))
    # dos imágenes distintas pueden tener el mismo camino: ambas se conservan
    nombres = {p.nombre for p in seg}
    assert "pared x=0 + pared x=8" in nombres and "pared x=8 + pared y=6" in nombres


def test_reflexiones_de_una_rir_sintetica():
    """RIR con directo + reflexiones de suelo y techo: se detectan y asignan."""
    fs, c = 48000, velocidad_sonido(20)
    src, mic = np.array([1.0, 2.0, 1.5]), np.array([4.0, 2.5, 1.2])
    sup = superficies_sala(8, 6, 3)
    prev = predecir(src, mic, sup, c=c)
    d = np.linalg.norm(mic - src)
    h = np.zeros(int(0.3 * fs))
    n0 = int(0.01 * fs)
    h[n0] = 1.0
    for p in prev:
        if p.nombre in ("suelo", "techo"):
            h[n0 + int(round(p.retardo * fs))] += 0.5 * d / p.camino
    rng = np.random.default_rng(1)
    cola = rng.standard_normal(len(h) - n0 - int(0.02 * fs)) * np.exp(-np.arange(len(h) - n0 - int(0.02 * fs)) / fs * 6.9 / 0.4)
    h[n0 + int(0.02 * fs):] += 0.02 * cola
    etc = etc_desde_rir(h, fs, 0.0005)
    filas = asignar(detectar(etc, prominencia_min=3), prev)
    asignadas = {f["superficie"] for f in filas}
    assert {"suelo", "techo"} <= asignadas


def test_analizar_etc_decaimiento():
    fs, T = 48000, 0.5
    rng = np.random.default_rng(0)
    n = int(1.5 * fs)
    h = rng.standard_normal(n) * 10 ** (-3 * np.arange(n) / fs / T)
    h += 1e-4 * rng.standard_normal(n)
    r = analizar_etc(etc_desde_rir(h, fs, 0.001))
    assert r["T30"] == pytest.approx(T, rel=0.08)
    assert r["rango_dinamico_db"] > 45


@pytest.mark.skipif(not os.path.exists(ETO_REAL), reason="sin el .eto real (variable ETO_PRUEBA)")
def test_eto_real_prueba_1_12():
    etc = leer_eto(ETO_REAL)
    det = detectar(etc)
    # Diario 03/12: pico a 6,0 ms (≈ 2,06 m de camino extra)
    assert any(abs(r.retardo - 0.006) < 0.0005 for r in det)


def test_segundo_orden_no_fusiona_imagenes_simetricas():
    """Fuente y micrófono centrados: imágenes distintas con el mismo camino
    deben aparecer todas (método de las imágenes, Allen y Berkley 1979)."""
    from banco_medidas.reflexiones import predecir, superficies_sala
    sup = superficies_sala(4.0, 4.0, 3.0)
    prev = predecir((2.0, 1.0, 1.5), (2.0, 3.0, 1.5), sup, orden_max=2)
    seg = [p for p in prev if p.orden == 2]
    # pared x=0 + pared y=0 y pared x=4 + pared y=0 tienen el mismo camino pero imágenes distintas
    nombres = {p.nombre for p in seg}
    assert any("x=0" in n and "y=0" in n for n in nombres)
    assert any("x=4" in n and "y=0" in n for n in nombres)
