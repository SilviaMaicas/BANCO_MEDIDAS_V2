"""Comprobaciones de calidad de cada toma (sección 9.5 VAP-SIM + ISO 3382).

Se ejecutan nada más grabar para decidir en el momento si la toma vale o se
repite («una toma con algo anómalo se repite, no se corrige»).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .deconv import ResultadoToma
from .iso3382 import Banda


@dataclass
class Comprobacion:
    nombre: str
    valor: str
    ok: bool
    criterio: str
    grave: bool = True  # si falla, la toma se repite


def comprobar(grabacion: np.ndarray, res: ResultadoToma, bandas: list[Banda],
              medida: str = "A1") -> list[Comprobacion]:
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
    for b in bandas:
        req = 45.0 if 250 <= b.fc <= 4000 else 35.0
        out.append(Comprobacion(f"Rango dinámico {int(b.fc)} Hz", f"{b.rango_dinamico_db:.0f} dB",
                                b.rango_dinamico_db >= req,
                                f"≥ {req:.0f} dB (T30 necesita 45 dB; T20, 35 dB)",
                                grave=250 <= b.fc <= 4000))
    if 2 in res.armonicos:
        h2 = np.max(np.abs(res.armonicos[2]))
        h1 = np.max(np.abs(res.rir_media))
        rel = 20 * np.log10(h2 / (h1 + 1e-30) + 1e-30)
        out.append(Comprobacion("2.º armónico", f"{rel:.0f} dB", rel <= -40,
                                "≥ 40 dB por debajo del lineal; si no, bajar el nivel (VAP-SIM 9.5)",
                                grave=medida not in ("D", "L2")))
    return out


def toma_valida(comprobaciones: list[Comprobacion]) -> bool:
    return all(c.ok for c in comprobaciones if c.grave)
