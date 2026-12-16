"""Errores de audio explicados (sin hardware: sounddevice simulado)."""
import sys
import types

import numpy as np
import pytest

from banco_medidas import captura


class _PortAudioError(Exception):
    pass


def _sd_falso(monkeypatch, fallo_entrada=True):
    sd = types.ModuleType("sounddevice")
    sd.PortAudioError = _PortAudioError
    sd.query_hostapis = lambda: [{"name": "MME"}, {"name": "Windows WASAPI"}]
    sd.query_devices = lambda: [
        {"name": "Asignador de sonido Microsoft - Input", "hostapi": 0, "max_input_channels": 2,
         "max_output_channels": 0, "default_samplerate": 44100.0},
        {"name": "Altavoces (Realtek)", "hostapi": 1, "max_input_channels": 0,
         "max_output_channels": 2, "default_samplerate": 48000.0},
    ]
    sd.WasapiSettings = lambda exclusive=True: None

    def check_in(**kw):
        if fallo_entrada:
            raise _PortAudioError("Unanticipated host error [PaErrorCode -9999]: MME error 1")
    sd.check_input_settings = check_in
    sd.check_output_settings = lambda **kw: None

    class InputStream:
        def __init__(self, **kw):
            raise _PortAudioError("Error opening InputStream: MME error 1")
    sd.InputStream = InputStream
    monkeypatch.setitem(sys.modules, "sounddevice", sd)


def test_sin_omnimic_se_explica(monkeypatch):
    _sd_falso(monkeypatch)
    assert captura.buscar_omnimic() == []
    problemas = captura.comprobar_dispositivos(48000, 0, 1)
    assert len(problemas) == 1
    assert "no es el OmniMic" in problemas[0] and "software de OmniMic esté cerrado" in problemas[0]
    with pytest.raises(captura.ErrorCaptura, match="Privacidad"):
        captura.reproducir_y_grabar(np.zeros(4800, np.float32), 48000, 1, 0)


def test_canales_no_superan_los_del_dispositivo():
    assert captura.canales_validos({"entradas": 1}, 2) == 1
    assert captura.canales_validos({"entradas": 2}, 2) == 2
