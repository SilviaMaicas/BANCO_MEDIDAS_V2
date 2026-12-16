"""Pruebas de la cadena de medida con señales sintéticas."""

import numpy as np
import pytest
from scipy import signal

from banco_medidas.deconv import limitar_como_medida, procesar_grabacion
from banco_medidas.deriva import estimar_deriva, simular_deriva
from banco_medidas.iso3382 import analizar
from banco_medidas.senal import archivo_medida, barrido_exponencial

FS = 48000


@pytest.fixture(scope="module")
def am():
    return archivo_medida(fs=FS)


def rir_sintetica(T=0.5, fs=FS, semilla=3):
    rng = np.random.default_rng(semilla)
    n = int(1.2 * fs)
    t = np.arange(n) / fs
    h = rng.standard_normal(n) * np.exp(-6.91 * t / T) * 0.05
    h[0] = 1.0
    return h


def test_barrido_sincronizado():
    b = barrido_exponencial(20, 20000, 10, FS)
    assert abs(b.f1 * b.L - round(b.f1 * b.L)) < 1e-9
    assert abs(b.retardo_armonico(2) - b.L * np.log(2)) < 1e-12


def test_estructura_archivo(am):
    assert len(am.inicio_barridos) == 4 and len(am.inicio_marcadores) == 3
    assert 50 < len(am.senal) / FS < 60
    assert np.isclose(np.max(np.abs(am.senal)), 10 ** (-3 / 20))


@pytest.mark.parametrize("ppm", [-250.0, -20.0, 0.0, 50.0, 150.0])
def test_deriva(am, ppm):
    y = simular_deriva(am.senal, ppm, retardo=7777)
    d = estimar_deriva(y, am.marcador.x, am.inicio_marcadores, fs=FS)
    assert abs(d.ppm - ppm) < 0.1
    assert d.es_constante()


@pytest.mark.parametrize("ppm", [0.0, 80.0, -250.0])
def test_cadena_completa(am, ppm):
    rir = rir_sintetica()
    y = signal.fftconvolve(am.senal, rir)
    y = simular_deriva(y, ppm, retardo=12345)
    y = y + 1e-5 * np.random.default_rng(1).standard_normal(len(y))
    res = procesar_grabacion(y, am)
    ref = analizar(limitar_como_medida(rir, am), FS)
    med = analizar(res.rir_media, FS)
    for a, b in zip(med, ref):
        if b.fc >= 250:
            assert abs(a.T30 - b.T30) / b.T30 < 0.02
            assert abs(a.EDT - b.EDT) / b.EDT < 0.05
            assert abs(a.C50 - b.C50) < 0.3
            assert abs(a.DRR - b.DRR) < 0.5
    assert np.all(res.dif_tomas_db < 0.5)


def test_armonicos(am):
    rir = np.zeros(2000)
    rir[100] = 1.0
    y = signal.fftconvolve(am.senal, rir)
    y = y + 0.05 * y ** 2  # distorsión de 2.º orden
    res = procesar_grabacion(np.concatenate([np.zeros(5000), y]), am, corregir_deriva=False)
    assert np.max(np.abs(res.armonicos[2])) > 10 * np.max(np.abs(res.armonicos[3]))


def test_verificacion_promediado_iso_5_3_2():
    """ISO 3382-2 §5.3.2: con la deriva corregida el promedio no altera la
    respuesta; sin corregirla, la comprobación lo detecta."""
    from banco_medidas import captura, iso3382, senal
    from banco_medidas.calidad import comprobaciones_promediado, verificar_promediado
    from banco_medidas.deconv import procesar_grabacion

    am = senal.archivo_medida()
    y = captura.simular(am.senal, am.fs, T60=0.5, ppm=-250, snr_db=40, semilla=5)[:, 0].astype(float)
    for corregir, debe_valer in ((True, True), (False, False)):
        r = procesar_grabacion(y, am, corregir_deriva=corregir)
        ver = verificar_promediado(r, iso3382.analizar(r.rir_media, am.fs),
                                   [iso3382.analizar(h, am.fs) for h in r.rirs])
        assert set(ver) == {125, 250, 500, 1000, 2000, 4000}
        assert all(c.ok for c in comprobaciones_promediado(ver)) == debe_valer
