"""Medida V1 (voz con marcadores) e importación de grabaciones del dispositivo (C1/C2)."""

import numpy as np
from scipy.signal import resample_poly

from banco_medidas import captura
from banco_medidas.deriva import simular_deriva
from banco_medidas.metadatos import Toma, nombre_toma
from banco_medidas.proyecto import Sesion
from banco_medidas.voz import archivo_voz, procesar_voz

FS = 48000


def _voz(fs=FS, dur=3.0, semilla=1):
    rng = np.random.default_rng(semilla)
    t = np.arange(int(dur * fs)) / fs
    env = 0.5 * (1 + np.sin(2 * np.pi * 3 * t))
    return env * np.sin(2 * np.pi * 220 * t * (1 + 0.1 * np.sin(2 * np.pi * 0.7 * t))) \
        + 0.05 * rng.standard_normal(len(t))


def _sesion(tmp_path):
    s = Sesion(str(tmp_path), "S01")
    sala = {"nombre": "despacho", "largo": 6.0, "ancho": 5.0, "alto": 2.8, "T_est": 0.5,
            "volumen_m3": 84.0, "estado": "amueblada"}
    s.crear({"id": "S01", "sala": sala, "fs": FS, "temperatura_c": 21, "humedad_pct": 45,
             "personas_en_sala": 1, "omnimic": "V2", "equipos": "prueba"})
    return s


def test_procesar_voz_corrige_deriva():
    voz = _voz()
    av = archivo_voz(voz, FS, "prueba")
    for ppm in (0.0, 120.0, -250.0):
        y = np.concatenate([np.zeros(int(1.7 * FS)), simular_deriva(av.senal, ppm), np.zeros(FS)])
        rv = procesar_voz(y, av)
        assert abs(rv.deriva.ppm - ppm) < 2
        ref = av.senal[av.inicio_voz: av.inicio_voz + av.n_voz]
        n = min(len(ref), len(rv.alineada))
        assert np.corrcoef(ref[:n], rv.alineada[:n])[0, 1] > 0.99


def test_importar_toma_remuestrea(tmp_path):
    s = _sesion(tmp_path)
    am = s.archivo_medida()
    g = captura.simular_solo_grabar(am.senal, FS, len(am.senal) / FS + 6, T60=0.5, semilla=3)
    g16 = resample_poly(g, 1, 3, axis=0)            # como si el dispositivo grabase a 16 kHz
    n = nombre_toma("S01", "C1", "dodeca", "F1", "MC-portatil-x", 0, 1)
    t = Toma("S01", "C1", "dodeca", "F1", "MC-portatil-x", 0, 1, [1, 1, 1.5], [2, 2, 1.0],
             temperatura_c=21, humedad_pct=45, senal={"archivo": "medida_v1"},
             ruta_captura="dispositivo", receptor="portatil-x")
    s.importar_toma(n, g16, 16000, t.__dict__)
    meta = s.cargar("tomas/" + n + ".json")
    assert meta["fs_original"] == 16000 and meta["receptor"] == "portatil-x"
    r = s.procesar_toma(n)
    assert r["fs"] == FS
    assert r["parametros"]                              # se analiza como cualquier toma


def test_toma_v1(tmp_path):
    s = _sesion(tmp_path)
    s.crear_voz("corpus1", _voz(fs=16000), 16000)
    assert s.voces() == ["corpus1"]
    av = s.archivo_voz("corpus1")
    g = captura.simular_solo_grabar(av.senal, FS, len(av.senal) / FS + 8, T60=0.5, semilla=2)
    n = nombre_toma("S01", "V1", "disp", "FC", "MC", 0, 1)
    t = Toma("S01", "V1", "disp", "FC", "MC", 0, 1, [0.5, 3, 1], [0.85, 3, 1.2],
             temperatura_c=21, humedad_pct=45, senal={"archivo": "voz_corpus1", **av.descripcion()},
             reproduce="dispositivo")
    s.guardar_toma(n, g, FS, t.__dict__)
    r = s.procesar_toma(n)
    assert r["tipo"] == "voz"
    assert r["valida"], [c for c in r["comprobaciones"] if not c["ok"]]
    assert abs(r["ppm"] - 60) < 5                       # simular aplica 60 ppm
    import os
    assert os.path.exists(s.ruta("tomas", n + ".voz.wav"))
    assert s.resultados_sala("V1")["por_combinacion"] == {}
