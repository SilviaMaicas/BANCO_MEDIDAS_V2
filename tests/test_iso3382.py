import numpy as np

from banco_medidas.iso3382 import analizar, valor_unico
from banco_medidas.planificacion import (Plan, Sala, combinaciones_necesarias, d_min,
                                         incertidumbre_relativa, sugerir_microfonos,
                                         verificar_plan)

FS = 48000


def decaimiento(T, ruido_db=-60.0, semilla=0):
    rng = np.random.default_rng(semilla)
    n = int(2.5 * FS)
    t = np.arange(n) / FS
    h = rng.standard_normal(n) * np.exp(-6.91 * t / T)
    return h + 10 ** (ruido_db / 20) * rng.standard_normal(n) * np.std(h[:4800])


def test_tiempos_sin_sesgo():
    """Media de 10 realizaciones: T20 y T30 dentro del 5 % en 500 Hz–4 kHz."""
    for T in (0.3, 0.6, 1.0):
        acc = np.array([[[b.T20, b.T30] for b in analizar(decaimiento(T, semilla=s), FS)
                         if 500 <= b.fc <= 4000] for s in range(10)])
        err = np.abs(np.nanmean(acc, 0) - T) / T
        assert np.all(err < 0.05), (T, err)


def test_rango_dinamico_insuficiente():
    r = analizar(decaimiento(0.5, ruido_db=-30), FS)
    b = [x for x in r if x.fc == 1000][0]
    assert np.isnan(b.T30) and any("T30 no válido" in a for a in b.avisos)


def test_valor_unico():
    r = analizar(decaimiento(0.5), FS)
    assert 0.4 < valor_unico(r, "T20") < 0.6


def test_dmin_ejemplo_vapsim():
    # small_office: V = 37,8 m³, T = 0,3 s → ≈ 1,2 m
    assert abs(d_min(37.8, 0.3, 20.0) - 1.21) < 0.02


def test_incertidumbre_tabla_A1():
    u = incertidumbre_relativa(1.0, 1000, 6, 20)
    assert abs(u - 0.88 * np.sqrt((1 + 1.90 / 10) / (6 * 710))) < 1e-12
    assert combinaciones_necesarias(0.5, 125, 0.05) >= 1


def test_plan_ingenieria():
    s = Sala("despacho", 6.0, 5.0, 2.8, T_est=0.5)
    f = {"F1": (1.2, 1.3, 1.5), "F2": (4.9, 3.8, 1.5)}
    m = sugerir_microfonos(s, f, 3)
    v = verificar_plan(Plan(s, f, m, "ingenieria"))
    assert v["cumple"], v["errores"]
    # control con 1 fuente y 2 micrófonos vale tras el Cor.1:2009
    v2 = verificar_plan(Plan(s, {"F1": f["F1"]}, dict(list(m.items())[:2]), "control"))
    assert v2["cumple"], v2["errores"]


def test_banda_ancha_y_tercios():
    """Fase 6: T60 sin filtrar y en tercios (como en ACE, Gamper, Löllmann)."""
    import numpy as np
    from banco_medidas.filtros import bordes, frecuencia_exacta
    from banco_medidas.iso3382 import analizar_banda_ancha, analizar_tercios

    fs, T = 48000, 0.6
    rng = np.random.default_rng(0)
    t = np.arange(int(1.5 * fs)) / fs
    h = rng.standard_normal(len(t)) * np.exp(-6.91 * t / T)
    h[0] = 5.0
    fb = analizar_banda_ancha(h, fs)
    assert fb.fc == 0 and abs(fb.T30 - T) / T < 0.03
    assert not any("B·T" in a for a in fb.avisos)
    ter = analizar_tercios(h, fs, bandas=(500.0, 1000.0, 2000.0))
    # en tercios la varianza espacial/estadística es mayor (Davy): cada banda ±15 %, la media ±5 %
    assert all(abs(b.T20 - T) / T < 0.15 for b in ter)
    assert abs(np.mean([b.T20 for b in ter]) - T) / T < 0.05
    # bordes de tercio exactos en base 10 (IEC 61260)
    assert abs(frecuencia_exacta(1250, 3) - 1258.9) < 0.1
    lo, hi = bordes(1000, 3)
    assert abs(hi / lo - 10 ** 0.1) < 1e-9


def test_karjalainen_con_ruido():
    """T60 por Karjalainen et al. (2002): sin cortar la respuesta, con ruido de fondo."""
    import numpy as np
    from banco_medidas.iso3382 import analizar_banda_ancha, karjalainen

    fs = 48000
    rng = np.random.default_rng(1)
    for T, snr in ((0.3, 40), (0.6, 60), (1.2, 40)):
        t = np.arange(int(2.5 * fs)) / fs
        h = rng.standard_normal(len(t)) * np.exp(-6.91 * t / T)
        h[0] = 3.0
        h += 10 ** (-snr / 20) * rng.standard_normal(len(t))
        b = analizar_banda_ancha(h, fs)
        assert abs(b.T_karj - T) / T < 0.02, (T, snr, b.T_karj)
        assert b.residuo_karj_db < 1.0
    # solo ruido: no hay decaimiento que ajustar
    kj = karjalainen(rng.standard_normal(fs) ** 2, fs)
    assert not kj.valido
