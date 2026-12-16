import numpy as np

from banco_medidas.altavoz import retardo_primera_reflexion, verificar_omnidireccionalidad
from banco_medidas.metadatos import Toma, analizar_nombre, nombre_toma, validar
from banco_medidas.omnimic import angulo_desde_nombre, escribir_frd, leer_frd


def test_nombre():
    n = nombre_toma("S01", "A1", "dodeca", "F1", "M3", 24, 2)
    assert n == "S01_A1_dodeca_F1_M3_024_t2"
    assert analizar_nombre(n + ".wav")["orient"] == 24


def test_toma_json(tmp_path):
    t = Toma("S01", "A1", "dodeca", "F1", "M1", 0, 1, [1, 1, 1.5], [3, 3, 1.2],
             equipos={"mic": "OmniMic"}, temperatura_c=21, humedad_pct=40, senal={"v": "v1"})
    ruta = t.guardar_json(str(tmp_path))
    import json
    assert validar(json.load(open(ruta))) == []


def test_reflexion_vapsim():
    # ejemplo de la sección 6.2: h = 1,35 m, d = 0,3 m → 7,0 ms
    assert abs(retardo_primera_reflexion(0.3, 1.35) * 1000 - 7.0) < 0.1


def test_omni():
    ang = np.arange(0, 360, 5)
    niv = np.zeros((len(ang), 6))
    niv[:, 5] = 3 * np.cos(np.radians(ang * 6))  # lóbulos a 4 kHz
    r = verificar_omnidireccionalidad(ang, niv, [125, 250, 500, 1000, 2000, 4000])
    assert r[125]["cumple"] and r[4000]["max_desviacion_db"] < 6


def test_frd(tmp_path):
    p = tmp_path / "altavoz_-45.frd"
    escribir_frd(str(p), [100, 200, 400], [80, 81, 79.5], cabecera="prueba")
    d = leer_frd(str(p))
    assert list(d["db"]) == [80, 81, 79.5]
    assert angulo_desde_nombre(str(p)) == -45
