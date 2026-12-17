"""El OmniMic reconectado con el programa abierto da «Invalid device» (-9996):
la captura vuelve a leer los dispositivos y reintenta con el número nuevo."""

import numpy as np
import pytest

from banco_medidas import captura


def _lista(id_om):
    return [{"id": 0, "nombre": "Altavoces", "api": "Windows WASAPI", "entradas": 0, "salidas": 2, "fs": 48000},
            {"id": id_om, "nombre": "Micrófono (OmniMic )", "api": "Windows WASAPI", "entradas": 2,
             "salidas": 0, "fs": 48000}]


def _fallo():
    e = captura.ErrorCaptura("No se ha podido grabar")
    e.__cause__ = RuntimeError("Error opening InputStream: Invalid device [PaErrorCode -9996]")
    return e


def test_reintenta_con_el_numero_nuevo(monkeypatch):
    estado = {"lista": _lista(1), "refrescos": 0, "usados": []}
    monkeypatch.setattr(captura, "dispositivos", lambda: estado["lista"])

    def refrescar():
        estado["refrescos"] += 1
        estado["lista"] = _lista(5) + [{"id": 1, "nombre": "x", "api": "y", "entradas": 0, "salidas": 0, "fs": 0}]
    monkeypatch.setattr(captura, "refrescar", refrescar)

    def grabar(d, fs, ent, canales, exclusivo):
        estado["usados"].append(ent)
        if ent == 1:
            raise _fallo()
        return np.zeros((10, 2))
    monkeypatch.setattr(captura, "_grabar", grabar)

    x = captura.grabar(1, 48000, 1)
    assert x.shape == (10, 2)
    assert estado["refrescos"] == 1 and estado["usados"] == [1, 5]


def test_si_ya_no_esta_lo_dice(monkeypatch):
    estado = {"lista": _lista(1)}
    monkeypatch.setattr(captura, "dispositivos", lambda: estado["lista"])
    monkeypatch.setattr(captura, "refrescar", lambda: estado.update(lista=_lista(1)[:1]))

    def grabar(*a):
        raise _fallo()
    monkeypatch.setattr(captura, "_grabar", grabar)
    with pytest.raises(captura.ErrorCaptura, match="ya no aparece"):
        captura.grabar(1, 48000, 1)


def test_otros_errores_no_se_reintentan(monkeypatch):
    monkeypatch.setattr(captura, "dispositivos", lambda: _lista(1))
    llamadas = []
    monkeypatch.setattr(captura, "refrescar", lambda: llamadas.append(1))

    def grabar(*a):
        e = captura.ErrorCaptura("otro")
        e.__cause__ = RuntimeError("Invalid sample rate [PaErrorCode -9997]")
        raise e
    monkeypatch.setattr(captura, "_grabar", grabar)
    with pytest.raises(captura.ErrorCaptura, match="otro"):
        captura.grabar(1, 48000, 1)
    assert not llamadas


def test_sin_exclusivo_graba_en_compartido_y_avisa(monkeypatch):
    monkeypatch.setattr(captura, "dispositivos", lambda: _lista(1))
    monkeypatch.setattr(captura, "refrescar", lambda: None)
    modos = []

    def grabar(d, fs, ent, canales, exclusivo):
        modos.append(exclusivo)
        if exclusivo:
            raise _fallo()
        return np.zeros((10, 2))
    monkeypatch.setattr(captura, "_grabar", grabar)
    captura.grabar(1, 48000, 1, exclusivo=True)
    assert modos == [True, True, False]
    assert captura.aviso and "modo compartido" in captura.aviso
    captura.grabar(1, 48000, 1, exclusivo=False)
    assert captura.aviso is None
