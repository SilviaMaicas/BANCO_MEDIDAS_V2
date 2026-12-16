"""Dónde va el micrófono en cada medida, y de dónde sale cada regla.

Solo la medida A1 (sala, posiciones normalizadas) se rige por ISO 3382:

* ISO 3382-2 §4.3.1, ec. (1): fuente–micrófono ≥ d_min = 2·√(V/(c·T̂)).
* ISO 3382-2 §4.3.1 y §5.1; ISO 3382-1 §4.3: micrófonos separados ≥ 2 m
  (media longitud de onda) y a ≥ 1 m (un cuarto de longitud de onda) de la
  superficie más cercana, suelo incluido; sin posiciones simétricas.
* Alturas: fuente a 1,5 m (ISO 3382-2 §5.1) y micrófono a 1,2 m
  (ISO 3382-1 §4.3, altura del oído de un oyente sentado).

El resto de medidas no son de ISO 3382: sus distancias vienen del documento
de VAP-SIM (§10) o del protocolo del TFG, y así se indica. Si un valor está
por debajo de d_min es a propósito (geometría de la comparación) y esa medida
no da tiempos de reverberación ISO.

La norma de medida de altavoces (IEC 60268-21) no se ha podido consultar: las
distancias de L1 y L2 quedan marcadas como «por confirmar».
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .altavoz import retardo_primera_reflexion
from .planificacion import Sala, d_min, velocidad_sonido

ALTURA_FUENTE_ISO = 1.5
ALTURA_MIC_ISO = 1.2
SEPARACION_MICS_ISO = 2.0
DIST_SUPERFICIE_ISO = 1.0


@dataclass
class Regla:
    medida: str
    distancia: str          # texto para la tabla
    d_m: float | None       # distancia nominal fuente–micrófono (m), si es fija
    tolerancia_m: float | None
    altura_mic: str
    otras: str
    referencia: str
    es_iso: bool


def _fmin_ventana(d: float, h: float, c: float) -> float:
    """Frecuencia mínima fiable con ventana hasta la primera reflexión (≈ 2/Δτ)."""
    return 2.0 / retardo_primera_reflexion(d, h, c)


def reglas(sala: Sala) -> list[Regla]:
    """Regla de distancia de cada medida para esta sala."""
    dm = d_min(sala.V, sala.T_est, sala.temp_c)
    c = velocidad_sonido(sala.temp_c)
    h_disp = sala.alto / 2  # VAP-SIM §10.4: dispositivo a media altura
    fmin_d = _fmin_ventana(0.30, min(h_disp, sala.alto - h_disp), c)
    return [
        Regla("A1", f"≥ d_min = {dm:.2f} m de cada fuente", dm, None,
              "1,2 m (fuente a 1,5 m)",
              "≥ 2 m entre micrófonos; ≥ 1 m de paredes, techo y suelo; sin simetrías",
              "ISO 3382-2 §4.3.1 ec. (1) y §5.1; ISO 3382-1 §4.3", True),
        Regla("A2", "0,40 m (fuente pequeña de referencia). Sin ella: dodecaedro y micrófonos a 1,0 y 1,5 m "
              "en la misma recta", 0.40, 0.01, "1,2 m (fuente a 1,0 m, como el altavoz del dispositivo)",
              f"Más cerca que d_min ({dm:.2f} m) a propósito: no da T ISO, sirve para comparar con VAP-SIM. "
              "Con el dodecaedro a 0,40 m el micrófono estaría en su campo cercano",
              "VAP-SIM §10.1 (A2)", False),
        Regla("B", "En la posición del micrófono de la comparación (la de A2, p. ej. 0,40 m del dispositivo); "
              "además en las posiciones de micrófono de A1", None, None, "1,2 m",
              "Opcional: micrófono de referencia a unos 5 cm del altavoz, fuera de su eje",
              "VAP-SIM §10.2", False),
        Regla("C1", "Dispositivo en la posición del micrófono y fuente de referencia en la del altavoz: "
              "la misma distancia que en A2", None, None, "la del micrófono del dispositivo",
              "Mismas restricciones de distancia que A2", "VAP-SIM §10.3 (C1)", False),
        Regla("C2", "1,00 m en el eje de la fuente pequeña", 1.0, 0.01, "altura media de la sala (la de la fuente)",
              "Cápsula del OmniMic y puerto del MEMS exactamente en el mismo punto (láser en cruz o plantilla)",
              "VAP-SIM §10.3 (C2)", False),
        Regla("D", "0,30 m en el eje (campo lejano) y unos 5 mm de cada rejilla o puerto (campo cercano, "
              "f < 500 Hz)", 0.30, 0.005, f"dispositivo y micrófono a media altura ({h_disp:.2f} m)",
              f"Con la ventana hasta la primera reflexión vale desde ≈ {fmin_d:.0f} Hz; empalme 300–600 Hz",
              "VAP-SIM §10.4", False),
        Regla("L1", "1,00 m en el eje (o del centro entre los dos altavoces si es estéreo)", 1.0, 0.01,
              "la del eje del altavoz",
              "Semianecoica; ventana temporal o dispositivo en el plano del suelo. "
              "Distancia por confirmar con IEC 60268-21 (no consultada)",
              "Protocolo del TFG (fase 1)", False),
        Regla("L2", "Campo cercano (pocos mm a pocos cm), sin pasar de ≈ 120 dB SPL en el OmniMic V2", None, None,
              "la del eje del altavoz",
              "Niveles de referencia: 66 dB SPL de voz a 1 m, ±6 dB. Distancia por confirmar con IEC 60268-21",
              "Manual de OmniMic (Compression Testing); VAP-SIM §10.2", False),
        Regla("V1", "En la posición del micrófono de la comparación (como B)", None, None, "1,2 m",
              "La misma posición para todos los dispositivos", "Propuesta del TFG (fase 4)", False),
    ]


def regla(medida: str, sala: Sala) -> Regla:
    for r in reglas(sala):
        if r.medida == medida:
            return r
    raise KeyError(medida)


def comprobar(medida: str, fuente, microfono, sala: Sala,
              otros_mics: dict | None = None) -> list[tuple[bool, str]]:
    """Comprueba unas coordenadas concretas frente a la regla de la medida.

    Devuelve (ok, mensaje). ``otros_mics`` (solo A1): resto de micrófonos del
    plan, para comprobar la separación de 2 m.
    """
    f, m = np.asarray(fuente, float), np.asarray(microfono, float)
    d = float(np.linalg.norm(m - f))
    r = regla(medida, sala)
    out = [(True, f"Distancia fuente–micrófono: {d:.2f} m")]
    if medida == "A1":
        dm = r.d_m
        out.append((d >= dm, f"{'≥' if d >= dm else '<'} d_min = {dm:.2f} m (ISO 3382-2 ec. 1)"))
        sup = min(m[0], sala.largo - m[0], m[1], sala.ancho - m[1], m[2], sala.alto - m[2])
        out.append((sup >= DIST_SUPERFICIE_ISO - 1e-9,
                    f"Micrófono a {sup:.2f} m de la superficie más cercana (≥ 1 m, ISO 3382-2 §4.3.1)"))
        out.append((abs(m[2] - ALTURA_MIC_ISO) <= 0.05, f"Micrófono a {m[2]:.2f} m de altura (1,2 m, ISO 3382-1 §4.3)"))
        out.append((abs(f[2] - ALTURA_FUENTE_ISO) <= 0.05, f"Fuente a {f[2]:.2f} m de altura (1,5 m, ISO 3382-2 §5.1)"))
        for n, o in (otros_mics or {}).items():
            s = float(np.linalg.norm(m - np.asarray(o, float)))
            if s > 1e-9:
                out.append((s >= SEPARACION_MICS_ISO - 1e-9, f"A {s:.2f} m de {n} (≥ 2 m, ISO 3382-2 §4.3.1)"))
    elif r.d_m is not None:
        ok = abs(d - r.d_m) <= r.tolerancia_m
        out.append((ok, f"Debe estar a {r.d_m:.2f} m ± {r.tolerancia_m * 100:.0f} cm ({r.referencia})"))
    return out


def tabla(sala: Sala) -> list[dict]:
    return [{"Medida": r.medida, "Distancia del micrófono": r.distancia, "Altura": r.altura_mic,
             "Además": r.otras, "Regla": r.referencia, "ISO 3382": "sí" if r.es_iso else "no"}
            for r in reglas(sala)]
