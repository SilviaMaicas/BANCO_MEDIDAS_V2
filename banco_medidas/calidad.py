"""Comprobaciones de calidad de cada toma (sección 9.5 VAP-SIM + ISO 3382).

Se ejecutan nada más grabar para decidir en el momento si la toma vale o se
repite («una toma con algo anómalo se repite, no se corrige»).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .deconv import ResultadoToma
from .iso3382 import JND, Banda, inicio_directo


@dataclass
class Comprobacion:
    nombre: str
    valor: str
    ok: bool
    criterio: str
    grave: bool = True  # si falla, la toma se repite


# ---------------------------------------------------------------- ISO 3382-2 §5.3.2
BANDAS_VERIFICACION = (125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0)  # alcance ISO 3382
TOL_ENERGIA_TEMPRANA_DB = 0.5


def verificar_promediado(res: ResultadoToma, bandas_media: list[Banda],
                         bandas_barridos: list[list[Banda]]) -> dict:
    """Comprueba que el promediado síncrono no altera la respuesta impulsiva
    (ISO 3382-2 §5.3.2: «si se utiliza el promediado temporal, es necesario
    verificar...»).

    Por banda de octava de 125 Hz a 4 kHz compara la respuesta promediada con
    los barridos por separado:

    * EDT, T20 y T30 de la media frente a la media de los valores de cada
      barrido, en JND (ISO 3382-1 tabla A.1: 5 %). Debe ser ≤ 1 JND.
    * Energía de los primeros 80 ms desde el directo (directo y primeras
      reflexiones, donde un mal alineamiento se notaría en agudos): la de la
      media frente a la media de las energías de cada barrido. Debe ser
      ≤ 0,5 dB.

    Devuelve {fc: {"EDT": jnd, "T20": jnd, "T30": jnd, "E80_db": dB}}.
    """
    from .filtros import filtrar_octava

    fs = res.fs
    t0 = inicio_directo(res.rir_media)
    n80 = t0 + int(0.08 * fs)
    out = {}
    for j, bm in enumerate(bandas_media):
        if bm.fc not in BANDAS_VERIFICACION:
            continue
        fila = {}
        for p in ("EDT", "T20", "T30"):
            vals = np.array([bb[j].__dict__[p] for bb in bandas_barridos], float)
            vals = vals[np.isfinite(vals)]
            m = getattr(bm, p)
            fila[p] = (float(abs(m - vals.mean()) / vals.mean() / JND[p][1])
                       if np.isfinite(m) and len(vals) >= 2 else None)

        def e80(h):
            hb = filtrar_octava(np.concatenate([np.zeros(int(0.1 * fs)), h]), fs, bm.fc)[int(0.1 * fs):]
            return 10 * np.log10(np.sum(hb[max(t0 - int(0.0025 * fs), 0):n80] ** 2) + 1e-30)

        indiv = np.mean([e80(r) for r in res.rirs])
        fila["E80_db"] = float(e80(res.rir_media) - indiv)
        out[int(bm.fc)] = fila
    return out


def comprobaciones_promediado(ver: dict) -> list[Comprobacion]:
    out = []
    peor_jnd = max((v for f in ver.values() for k, v in f.items() if k != "E80_db" and v is not None),
                   default=None)
    if peor_jnd is not None:
        out.append(Comprobacion("Promedio sin alterar T (ISO 3382-2 §5.3.2)", f"{peor_jnd:.2f} JND",
                                peor_jnd <= 1.0,
                                "EDT, T20 y T30 de la media a ≤ 1 JND (5 %) de la media por barrido, 125 Hz–4 kHz"))
    if ver:
        peor_e = max(abs(f["E80_db"]) for f in ver.values())
        out.append(Comprobacion("Promedio sin alterar el directo (ISO 3382-2 §5.3.2)", f"{peor_e:.2f} dB",
                                peor_e <= TOL_ENERGIA_TEMPRANA_DB,
                                "energía de los primeros 80 ms de la media a ≤ 0,5 dB de la de cada "
                                "barrido, por octava de 125 Hz a 4 kHz"))
    return out


def comprobar(grabacion: np.ndarray, res: ResultadoToma, bandas: list[Banda],
              medida: str = "A1", verificacion: dict | None = None) -> list[Comprobacion]:
    out = []
    pico = 20 * np.log10(np.max(np.abs(grabacion)) + 1e-30)
    out.append(Comprobacion("Recorte", f"{pico:.1f} dBFS", pico < -0.5,
                            "sin recorte en ningún canal (ISO 3382 §4.2.2.3)"))
    out.append(Comprobacion("Nivel de pico", f"{pico:.1f} dBFS", -12.0 <= pico <= -6.0,
                            "pico entre −12 y −6 dBFS (VAP-SIM 9.5)", grave=False))
    if res.deriva is not None:
        out.append(Comprobacion("Deriva de reloj", f"{res.deriva.ppm:+.2f} ppm",
                                abs(res.deriva.ppm) < 500, "|ε| < 500 ppm (si no, revisar fs)"))
        out.append(Comprobacion("Deriva constante", f"{res.deriva.residuo_central:.3f} muestras",
                                res.deriva.es_constante(0.5),
                                "marcador central a < 0,5 muestras (sin remuestreo adaptativo ni xruns)"))
    if res.dif_tomas_db is not None:
        d = float(np.max(res.dif_tomas_db))
        out.append(Comprobacion("Repetibilidad entre barridos", f"{d:.2f} dB", d < 0.5,
                                "diferencia entre barridos < 0,5 dB por octava (VAP-SIM 11.3)"))
    if verificacion is not None:
        out += comprobaciones_promediado(verificacion)
    for b in bandas:
        req = 45.0 if 250 <= b.fc <= 4000 else 35.0
        out.append(Comprobacion(f"Rango dinámico {int(b.fc)} Hz", f"{b.rango_dinamico_db:.0f} dB",
                                b.rango_dinamico_db >= req,
                                f"≥ {req:.0f} dB (T30 necesita 45 dB; T20, 35 dB)",
                                grave=250 <= b.fc <= 4000))
    if res.armonicos:
        # VAP-SIM 9.5 fija el criterio para el 2.º armónico. Se aplica del 2.º al 5.º porque
        # una saturación simétrica (recorte suave del amplificador o del altavoz) solo produce
        # armónicos impares y el 2.º no la ve. Es distorsión de toda la cadena
        # (tarjeta-amplificador-altavoz-micrófono), no solo del altavoz.
        h1 = np.max(np.abs(res.rir_media)) + 1e-30
        niv = {k: 20 * np.log10(np.max(np.abs(h)) / h1 + 1e-30) for k, h in res.armonicos.items()}
        k = max(niv, key=niv.get)
        out.append(Comprobacion("Armónicos (2.º a 5.º)", f"{niv[k]:.0f} dB (el {k}.º)", niv[k] <= -40,
                                "todos ≥ 40 dB por debajo del lineal (VAP-SIM 9.5 lo pide para el 2.º; se "
                                "extiende al 5.º para detectar saturación simétrica); si no, bajar el nivel",
                                grave=medida not in ("D", "L2")))
    return out


def toma_valida(comprobaciones: list[Comprobacion]) -> bool:
    return all(c.ok for c in comprobaciones if c.grave)


def comprobar_voz(grabacion: np.ndarray, rv) -> list[Comprobacion]:
    """Comprobaciones de una toma V1 (voz con dos marcadores)."""
    pico = 20 * np.log10(np.max(np.abs(grabacion)) + 1e-30)
    return [
        Comprobacion("Recorte", f"{pico:.1f} dBFS", pico < -0.5, "sin recorte"),
        Comprobacion("Nivel de pico", f"{pico:.1f} dBFS", -18.0 <= pico <= -6.0,
                     "pico entre −18 y −6 dBFS (la voz tiene más factor de cresta que los barridos)",
                     grave=False),
        Comprobacion("Deriva de reloj", f"{rv.deriva.ppm:+.2f} ppm", abs(rv.deriva.ppm) < 500,
                     "|ε| < 500 ppm (si no, revisar fs)"),
        Comprobacion("Deriva constante", "no comprobable", True,
                     "con dos marcadores no hay marcador central de control", grave=False),
    ]
