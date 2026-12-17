"""Prueba qué versiones del OmniMic se pueden abrir para grabar.

Uso (en la carpeta del proyecto, con el OmniMic conectado y su software cerrado):

    python scripts/probar_audio.py

Para cada versión del OmniMic (MME, DirectSound, WASAPI, WDM-KS) intenta grabar
1 s a 48 kHz, 2 canales, y dice si funciona y con qué pico. Si ninguna funciona,
lo más probable es la privacidad del micrófono de Windows.
"""

import sounddevice as sd

FS = 48000
apis = sd.query_hostapis()
oms = [(i, d) for i, d in enumerate(sd.query_devices())
       if "omnimic" in d["name"].lower() and d["max_input_channels"] > 0]
print(f"PortAudio: {sd.get_portaudio_version()[1]}")
if not oms:
    print("No aparece ningún OmniMic. Conéctalo por USB y vuelve a probar.")
    raise SystemExit(1)

bien = []
for i, d in oms:
    api = apis[d["hostapi"]]["name"]
    modos = [("compartido", None)]
    if "WASAPI" in api:
        modos.insert(0, ("exclusivo", sd.WasapiSettings(exclusive=True)))
        try:
            modos.append(("convierte", sd.WasapiSettings(auto_convert=True)))
        except TypeError:  # sounddevice < 0.5
            pass
    for modo, extra in modos:
        etiqueta = f"{i:>3}  {api:<20} {modo:<10}"
        try:
            x = sd.rec(FS, samplerate=FS, channels=min(2, d["max_input_channels"]), device=i,
                       dtype="float32", extra_settings=extra, blocking=True)
            pico = abs(x).max(axis=0)
            print(f"{etiqueta} OK    pico por canal: {', '.join(f'{p:.5f}' for p in pico)}"
                  + ("   (¡todo ceros! privacidad del micrófono)" if pico.max() == 0 else ""))
            bien.append((i, api, modo, pico.max()))
        except Exception as e:  # noqa: BLE001
            print(f"{etiqueta} FALLA {e}")

print()
if not bien or all(p == 0 for *_, p in bien):
    print("Ninguna versión graba. Revisa:\n"
          " 1. Configuración › Privacidad y seguridad › Micrófono: «Acceso al micrófono» activado y\n"
          "    «Permitir que las aplicaciones de escritorio accedan al micrófono» activado.\n"
          " 2. El software de OmniMic, Teams, el navegador, etc. cerrados.\n"
          " 3. Desconectar y volver a conectar el OmniMic (mejor en otro puerto USB) y repetir.")
else:
    i, api, modo, _ = bien[0]
    print(f"Funciona: usa en el programa la entrada {i} [{api}]"
          + (" con «Modo exclusivo» desactivado." if modo == "compartido" and "WASAPI" in api else ".")
          + ("\nSolo funciona dejando que Windows convierta la frecuencia: pon el OmniMic a 2 canales, 48000 Hz\n"
             "en Windows › Sonido › Grabación › OmniMic › Propiedades › Opciones avanzadas." if modo == "convierte" else ""))
