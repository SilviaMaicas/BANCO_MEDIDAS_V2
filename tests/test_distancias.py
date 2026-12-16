"""Distancia del micrófono por medida."""
import pytest

from banco_medidas import distancias
from banco_medidas.metadatos import MEDIDAS
from banco_medidas.planificacion import Sala, d_min

SALA = Sala("small_office", 6.0, 5.0, 2.8, 0.5)


def test_hay_regla_para_cada_medida():
    assert {r.medida for r in distancias.reglas(SALA)} == set(MEDIDAS)
    assert [r.medida for r in distancias.reglas(SALA) if r.es_iso] == ["A1"]


def test_a1_usa_d_min():
    r = distancias.regla("A1", SALA)
    assert r.d_m == pytest.approx(d_min(SALA.V, SALA.T_est, SALA.temp_c))


def test_comprobar_a1():
    ok = distancias.comprobar("A1", (1.2, 1.3, 1.5), (4.0, 3.5, 1.2), SALA, {"M2": (1.0, 4.0, 1.2)})
    assert all(o for o, _ in ok)
    mal = distancias.comprobar("A1", (1.2, 1.3, 1.5), (1.8, 1.3, 1.2), SALA, {"M2": (2.5, 1.3, 1.2)})
    textos = [t for o, t in mal if not o]
    assert any("d_min" in t for t in textos) and any("≥ 2 m" in t for t in textos)


def test_comprobar_d_y_c2():
    assert all(o for o, _ in distancias.comprobar("D", (3, 2.5, 1.4), (3.3, 2.5, 1.4), SALA))
    assert not all(o for o, _ in distancias.comprobar("C2", (3, 2.5, 1.4), (3.5, 2.5, 1.4), SALA))
