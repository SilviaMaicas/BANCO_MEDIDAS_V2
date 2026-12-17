"""Prueba lo mismo que hace «▶ Medir»: reproducir por una salida y grabar a la vez con el OmniMic.

Uso (en la carpeta del proyecto, con Streamlit y el software de OmniMic cerrados):

    python scripts/probar_toma.py            # prueba todas las salidas
    python scripts/probar_toma.py 15         # prueba solo la salida 15

Reproduce un barrido de 2 s (a −20 dBFS: baja el volumen de los altavoces antes) por cada salida,
graba con el OmniMic en WASAPI exclusivo y dice si la grabación contiene el barrido.
"""

import sys
import traceback

import numpy as np

sys.path.insert(0, __file__.rsplit("scripts", 1)[0])
from banco_medidas import captura  # noqa: E402
from banco_medidas.senal import barrido_exponencial  # noqa: E402

FS = 48000
devs = captura.dispositivos()
om = sorted(captura.buscar_omnimic(), key=lambda d: "WASAPI" not in d["api"].upper())
if not om:
    sys.exit("No aparece el OmniMic.")
ent = om[0]
print(f"Entrada: {ent['id']}: {ent['nombre'].strip()} [{ent['api']}]")

b = barrido_exponencial(100.0, 10000.0, 2.0, FS, sincronizado=False)
senal = (0.1 * b.x / np.max(np.abs(b.x))).astype(np.float32)

if len(sys.argv) > 1:
    salidas = [devs[int(a)] for a in sys.argv[1:]]
else:
    salidas = [d for d in devs if d["salidas"] > 0 and "WDM-KS" not in d["api"]]

for sal in salidas:
    for excl in (True, False):
        if not excl and "WASAPI" not in sal["api"].upper():
            continue
        modo = "exclusivo" if excl else "compartido"
        print(f"\n--- Salida {sal['id']}: {sal['nombre'].strip()} [{sal['api']}] ({modo})")
        problemas = captura.comprobar_dispositivos(FS, ent["id"], sal["id"], 2, excl)
        for p in problemas:
            print("   comprobación previa:", p.splitlines()[0])
        try:
            g = captura.reproducir_y_grabar(senal, FS, sal["id"], ent["id"], margen_s=1.0, exclusivo=excl)
        except Exception as e:  # noqa: BLE001
            print("   FALLA:", str(e).splitlines()[0])
            if not isinstance(e, captura.ErrorCaptura):
                traceback.print_exc()
            continue
        y = g[:, 0]
        n = len(senal)
        ruido = np.sqrt(np.mean(y[: FS // 2] ** 2)) + 1e-12
        pico = float(np.max(np.abs(g)))
        snr = 20 * np.log10(np.sqrt(np.mean(y[FS:FS + n] ** 2)) / ruido) if len(y) > FS + n else float("nan")
        print(f"   OK: {len(g) / FS:.2f} s grabados, pico {20 * np.log10(pico + 1e-12):.1f} dBFS, "
              f"barrido {snr:.1f} dB sobre el ruido"
              + ("   ← el micro oye el barrido" if snr > 10 else "   ← no se oye el barrido (¿volumen? ¿salida equivocada?)"))
        if captura.aviso:
            print("   aviso:", captura.aviso.split(".")[0])
