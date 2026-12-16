"""Registro de tomas: nombre de archivo y JSON (sección 10.5 del documento VAP-SIM).

Nombre: ``<sesion>_<medida>_<fuente>_<pos.fuente>_<pos.mic>_<orient>_<toma>.wav``
p. ej. ``S01_A1_dodeca_F1_M3_024_t2.wav``. Junto a cada WAV, un JSON con
posiciones, equipos, condiciones y señal. Una toma anómala se repite, no se
corrige: se marca ``"descartada": true`` y se graba otra.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from dataclasses import asdict, dataclass, field

PATRON = re.compile(
    r"^(?P<sesion>S\d{2})_(?P<medida>[A-D]\d?|L\d|V\d)_(?P<fuente>[A-Za-z0-9-]+)_"
    r"(?P<pos_fuente>F\d+|[A-Za-z0-9-]+)_(?P<pos_mic>M\d+|[A-Za-z0-9-]+)_"
    r"(?P<orient>-?\d{3})_t(?P<toma>\d+)$")

MEDIDAS = {
    "A1": "Sala: posiciones normalizadas ISO 3382-2 (dodecaedro → OmniMic)",
    "A2": "Sala: geometría de la comparación con VAP-SIM",
    "B":  "Altavoz del dispositivo en la sala → OmniMic",
    "C1": "Micrófono MEMS del dispositivo in situ",
    "C2": "Micrófono MEMS por sustitución",
    "D":  "Altavoz del dispositivo sin sala (ventana temporal / campo cercano)",
    "L1": "Fase 1: respuesta y directividad de altavoces (semianecoica)",
    "L2": "Fase 1: distorsión y compresión a varios niveles",
    "V1": "Fase 4: voz reproducida por el dispositivo en la sala (validación)",
}

CAMPOS_OBLIGATORIOS = ["sesion", "medida", "fuente", "pos_fuente", "pos_mic", "orientacion",
                       "toma", "coord_fuente", "coord_mic", "equipos", "temperatura_c",
                       "humedad_pct", "personas_en_sala", "senal"]


CODIGO_SESION = re.compile(r"^S\d{2}$")
CAMPO = re.compile(r"^[A-Za-z0-9-]+$")


def error_codigo_sesion(codigo: str) -> str | None:
    """Mensaje si el código de sesión no vale para los nombres de archivo; None si vale."""
    if CODIGO_SESION.match(codigo or ""):
        return None
    return (f"El código de sesión «{codigo}» no vale: tiene que ser una S y dos cifras (S01, S02…), "
            "porque va al principio del nombre de cada archivo. La descripción («Prueba de "
            "funcionamiento»…) va en el campo Descripción.")


def nombre_toma(sesion: str, medida: str, fuente: str, pos_fuente: str, pos_mic: str,
                orientacion: int, toma: int) -> str:
    """Nombre de la toma. Si algún campo no vale, explica cuál y por qué."""
    if (e := error_codigo_sesion(sesion)):
        raise ValueError(e)
    if medida not in MEDIDAS:
        raise ValueError(f"Medida «{medida}» desconocida: {', '.join(MEDIDAS)}")
    for etiqueta, v in (("fuente", fuente), ("posición de la fuente", pos_fuente),
                        ("posición del micrófono", pos_mic)):
        if not CAMPO.match(str(v)):
            raise ValueError(f"El campo {etiqueta} («{v}») solo puede llevar letras sin tilde, números y "
                             "guiones (sin espacios ni «_»), porque forma parte del nombre del archivo.")
    n = f"{sesion}_{medida}_{fuente}_{pos_fuente}_{pos_mic}_{int(orientacion):03d}_t{toma}"
    if not PATRON.match(n):
        raise ValueError(f"Nombre no válido: {n}")
    return n


def analizar_nombre(nombre: str) -> dict:
    base = os.path.splitext(os.path.basename(nombre))[0]
    m = PATRON.match(base)
    if not m:
        raise ValueError(f"El nombre {base} no sigue la convención")
    d = m.groupdict()
    d["orient"] = int(d["orient"])
    d["toma"] = int(d["toma"])
    return d


@dataclass
class Toma:
    sesion: str
    medida: str
    fuente: str
    pos_fuente: str
    pos_mic: str
    orientacion: int
    toma: int
    coord_fuente: list[float]
    coord_mic: list[float]
    orientacion_mic: str = "techo (incidencia aleatoria)"
    equipos: dict = field(default_factory=dict)
    ganancias: dict = field(default_factory=dict)
    volumen_dispositivo: str | None = None
    sensibilidad_dbfs_pa: float | None = None
    temperatura_c: float | None = None
    humedad_pct: float | None = None
    personas_en_sala: int = 0
    hora: str = field(default_factory=lambda: dt.datetime.now().isoformat(timespec="seconds"))
    senal: dict = field(default_factory=dict)
    ruta_captura: str = "omnimic_crudo"   # "simulado", "dispositivo" (importada) u "omnimic_software"
    reproduce: str = "tarjeta"            # quién emite el archivo: "tarjeta" o "dispositivo"
    receptor: str = "omnimic"             # quién graba: "omnimic" o el nombre del dispositivo
    descartada: bool = False
    incidencias: str = ""

    @property
    def nombre(self) -> str:
        return nombre_toma(self.sesion, self.medida, self.fuente, self.pos_fuente,
                           self.pos_mic, self.orientacion, self.toma)

    def guardar_json(self, carpeta: str) -> str:
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, self.nombre + ".json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        return ruta


def validar(meta: dict) -> list[str]:
    """Campos obligatorios ausentes o vacíos."""
    return [c for c in CAMPOS_OBLIGATORIOS if meta.get(c) in (None, "", [], {})]


def cargar(ruta_json: str) -> dict:
    with open(ruta_json, encoding="utf-8") as f:
        return json.load(f)


def listar_tomas(carpeta: str, incluir_descartadas: bool = False) -> list[dict]:
    out = []
    for n in sorted(os.listdir(carpeta)):
        if n.endswith(".json") and PATRON.match(n[:-5]):
            d = cargar(os.path.join(carpeta, n))
            if incluir_descartadas or not d.get("descartada"):
                d["_ruta_json"] = os.path.join(carpeta, n)
                out.append(d)
    return out
