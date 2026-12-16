"""Flujo completo de una sesión con capturas simuladas."""

import numpy as np

from banco_medidas import captura
from banco_medidas.informe import informe_markdown
from banco_medidas.metadatos import Toma, nombre_toma
from banco_medidas.planificacion import Plan, Sala, sugerir_microfonos, verificar_plan
from banco_medidas.proyecto import Sesion


def test_sesion_completa(tmp_path):
    s = Sesion(str(tmp_path), "S01")
    sala = {"nombre": "despacho", "largo": 6.0, "ancho": 5.0, "alto": 2.8, "T_est": 0.5,
            "volumen_m3": 84.0, "estado": "amueblada"}
    s.crear({"id": "S01", "sala": sala, "fs": 48000, "temperatura_c": 21, "humedad_pct": 45,
             "personas_en_sala": 1, "omnimic": "V2", "equipos": "prueba"})
    sa = Sala("despacho", 6.0, 5.0, 2.8, 0.5)
    f = {"F1": (1.2, 1.3, 1.5), "F2": (4.9, 3.8, 1.5)}
    m = sugerir_microfonos(sa, f, 3)
    v = verificar_plan(Plan(sa, f, m, "ingenieria"))
    s.guardar("plan.json", {"metodo": "ingenieria", "fuentes": f, "microfonos": m,
                            "combinaciones": v["combinaciones"]})
    am = s.archivo_medida()
    assert s.archivo_medida().inicio_barridos == am.inicio_barridos  # reconstruible
    for i, (pf, pm) in enumerate(v["combinaciones"]):
        g = captura.simular(am.senal, am.fs, T60=0.5, ppm=40 + 10 * i, semilla=i)
        g = g / np.max(np.abs(g)) * 10 ** (-9 / 20)
        n = nombre_toma("S01", "A1", "dodeca", pf, pm, 0, 1)
        t = Toma("S01", "A1", "dodeca", pf, pm, 0, 1, list(f[pf]), list(m[pm]),
                 temperatura_c=21, humedad_pct=45, senal={"archivo": "medida_v1"})
        s.guardar_toma(n, g, am.fs, t.__dict__)
        r = s.procesar_toma(n)
        assert r["valida"], [c for c in r["comprobaciones"] if not c["ok"]]
    res = s.resultados_sala("A1")
    assert len(res["por_combinacion"]) == 6
    T = res["espacial"][1000]["T20"]["media"]
    assert abs(T - 0.5) / 0.5 < 0.1
    assert abs(res["banda_ancha"][0]["T20"]["media"] - 0.5) / 0.5 < 0.1
    assert res["banda_ancha"][0]["T20"]["u_rel_iso"] is None
    assert 1000 in res["tercios"] and res["tercios"][1000]["T20"]["u_rel_iso"] > 0
    md = informe_markdown(sala, {"personas_en_sala": 1}, {"metodo": "ingenieria",
                          "combinaciones": v["combinaciones"]}, res["espacial"], res["por_combinacion"])
    assert "ISO 3382-2" in md and "**o)**" in md
    assert s.siguiente_toma("A1", "dodeca", "F1", list(m)[0], 0) == 2


def test_informe_no_promedia_parametros_locales():
    """ISO 3382-1 A.5: EDT, C50… por posición; la tabla del recinto solo da T."""
    from banco_medidas.informe import promediar, tabla_markdown, tabla_por_posicion

    pos = {f"F1-M{i}": {"500": {"EDT": 0.5 + i / 100, "T20": 0.5, "T30": 0.5, "C50": i, "C80": 1.0,
                               "D50": 0.5, "Ts_ms": 30.0, "DRR": 0.0}} for i in range(1, 4)}
    tabla = tabla_markdown(promediar(pos))
    assert "T20" in tabla and "EDT" not in tabla and "C50" not in tabla
    loc = tabla_por_posicion(pos)
    assert all(f"F1-M{i}" in loc for i in range(1, 4)) and "**C50**" in loc


def test_codigo_de_sesion_y_campos():
    """Un código con espacios (p. ej. «PRUEBA FUNCIONAMIENTO») da un mensaje claro."""
    import pytest

    from banco_medidas.metadatos import error_codigo_sesion, nombre_toma

    assert error_codigo_sesion("S01") is None
    assert "S01, S02" in error_codigo_sesion("PRUEBA FUNCIONAMIENTO")
    with pytest.raises(ValueError, match="S01, S02"):
        nombre_toma("PRUEBA FUNCIONAMIENTO", "A1", "dodeca", "F1", "M1", 0, 1)
    with pytest.raises(ValueError, match="fuente"):
        nombre_toma("S01", "A1", "dodeca grande", "F1", "M1", 0, 1)
    assert nombre_toma("S01", "A1", "dodeca", "F1", "M1", 0, 1) == "S01_A1_dodeca_F1_M1_000_t1"


def test_renombrar_sesion_sin_tomas(tmp_path):
    from banco_medidas.proyecto import Sesion

    s = Sesion(str(tmp_path), "PRUEBA FUNCIONAMIENTO")
    s.crear({"id": s.id, "sala": {}})
    s.renombrar("S05")
    assert s.id == "S05" and Sesion.listar(str(tmp_path)) == ["S05"]
    assert s.cargar("sesion.json")["id"] == "S05"
