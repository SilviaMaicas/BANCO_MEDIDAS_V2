"""Organización de una sesión de medida en disco y procesado de tomas.

datos/<sesion>/
    sesion.json          sala, condiciones, equipos, modelo de OmniMic
    plan.json            posiciones de fuente y micrófono, método ISO
    senal/medida_v1.wav  archivo de medida (+ .json con su descripción)
    calibracion/         tono/calibrador, ruido de fondo, sensibilidad.json
    tomas/               <nombre>.wav + <nombre>.json (+ <nombre>.res.json)
    omnimic/             exportaciones del software (IR .wav, curvas .frd)
    resultados/          tablas, gráficas, informe.md
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict

import numpy as np

from . import BANDAS_OCTAVA
from .calidad import comprobar, toma_valida, verificar_promediado
from .deconv import procesar_grabacion
from .informe import promediar
from .iso3382 import a_diccionario, analizar
from .senal import ArchivoMedida, archivo_medida, reconstruir

SUBCARPETAS = ("senal", "calibracion", "tomas", "omnimic", "resultados")


class Sesion:
    def __init__(self, raiz: str, sesion_id: str):
        self.raiz = raiz
        self.id = sesion_id
        self.dir = os.path.join(raiz, sesion_id)

    # ---------------------------------------------------------------- disco
    def crear(self, datos: dict) -> None:
        for s in SUBCARPETAS:
            os.makedirs(os.path.join(self.dir, s), exist_ok=True)
        self.guardar("sesion.json", datos)

    def renombrar(self, nuevo: str) -> None:
        """Cambia el código de la sesión (carpeta e id). Solo si no tiene tomas,
        porque el código va dentro del nombre de cada archivo de toma."""
        destino = os.path.join(self.raiz, nuevo)
        if os.path.exists(destino):
            raise ValueError(f"Ya existe una sesión {nuevo}")
        if self.tomas(incluir_descartadas=True):
            raise ValueError("La sesión ya tiene tomas: crea una sesión nueva en vez de renombrarla")
        os.rename(self.dir, destino)
        self.id, self.dir = nuevo, destino
        datos = self.cargar("sesion.json") or {}
        datos["id"] = nuevo
        self.guardar("sesion.json", datos)

    def ruta(self, *partes) -> str:
        return os.path.join(self.dir, *partes)

    def guardar(self, nombre: str, datos: dict) -> None:
        os.makedirs(self.dir, exist_ok=True)
        with open(self.ruta(nombre), "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=2, ensure_ascii=False, default=_json_default)

    def cargar(self, nombre: str, defecto=None):
        try:
            with open(self.ruta(nombre), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return defecto

    @staticmethod
    def listar(raiz: str) -> list[str]:
        if not os.path.isdir(raiz):
            return []
        return sorted(d for d in os.listdir(raiz) if os.path.isfile(os.path.join(raiz, d, "sesion.json")))

    # ---------------------------------------------------------------- señal
    def archivo_medida(self) -> ArchivoMedida:
        desc = self.cargar(os.path.join("senal", "medida_v1.json"))
        if desc:
            return reconstruir(desc)
        fs = int((self.cargar("sesion.json") or {}).get("fs", 48000))
        am = archivo_medida(fs=fs)
        os.makedirs(self.ruta("senal"), exist_ok=True)
        am.guardar(self.ruta("senal", "medida_v1.wav"))
        return am

    # ---------------------------------------------------------------- tomas
    def guardar_toma(self, nombre: str, grabacion: np.ndarray, fs: int, meta: dict) -> str:
        import soundfile as sf

        os.makedirs(self.ruta("tomas"), exist_ok=True)
        ruta = self.ruta("tomas", nombre + ".wav")
        sf.write(ruta, grabacion, fs, subtype="FLOAT")
        with open(self.ruta("tomas", nombre + ".json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False, default=_json_default)
        return ruta

    def procesar_toma(self, nombre: str, canal: int = 0, forzar: bool = False) -> dict:
        """Procesa una toma (o lee la caché) y devuelve parámetros y comprobaciones."""
        import soundfile as sf

        cache = self.ruta("tomas", nombre + ".res.json")
        if os.path.exists(cache) and not forzar:
            with open(cache, encoding="utf-8") as f:
                return json.load(f)
        x, fs = sf.read(self.ruta("tomas", nombre + ".wav"), always_2d=True)
        y = x[:, min(canal, x.shape[1] - 1)]
        am = self.archivo_medida()
        if fs != am.fs:
            raise ValueError(f"La toma está a {fs} Hz y la señal a {am.fs} Hz")
        res = procesar_grabacion(y, am)
        bandas = analizar(res.rir_media, fs)
        # ISO 3382-2 §5.3.2: cada barrido por separado, para verificar el promedio
        bandas_barridos = [analizar(r, fs) for r in res.rirs]
        ver = verificar_promediado(res, bandas, bandas_barridos)
        meta = self.cargar(os.path.join("tomas", nombre + ".json"), {})
        comp = comprobar(x, res, bandas, meta.get("medida", "A1"), ver)
        np.save(self.ruta("tomas", nombre + ".rir.npy"), res.rir_media.astype(np.float32))
        salida = {
            "nombre": nombre,
            "fs": fs,
            "ppm": res.deriva.ppm if res.deriva else None,
            "residuo_deriva": res.deriva.residuo_central if res.deriva else None,
            "parametros": a_diccionario(bandas),
            "parametros_por_barrido": [a_diccionario(b) for b in bandas_barridos],
            "verificacion_promedio": ver,
            "comprobaciones": [asdict(c) for c in comp],
            "valida": toma_valida(comp),
        }
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(salida, f, indent=2, ensure_ascii=False, default=_json_default)
        return salida

    def rir(self, nombre: str) -> np.ndarray:
        return np.load(self.ruta("tomas", nombre + ".rir.npy"))

    def tomas(self, medida: str | None = None, incluir_descartadas: bool = False) -> list[dict]:
        from .metadatos import listar_tomas

        d = self.ruta("tomas")
        if not os.path.isdir(d):
            return []
        t = listar_tomas(d, incluir_descartadas)
        return [x for x in t if medida is None or x.get("medida") == medida]

    def siguiente_toma(self, medida, fuente, pos_fuente, pos_mic, orient) -> int:
        n = 0
        for t in self.tomas(medida, incluir_descartadas=True):
            if (t["fuente"], t["pos_fuente"], t["pos_mic"], int(t["orientacion"])) == \
               (fuente, pos_fuente, pos_mic, int(orient)):
                n = max(n, int(t["toma"]))
        return n + 1

    # ---------------------------------------------------------------- sala
    def resultados_sala(self, medida: str = "A1") -> dict:
        """Media por combinación (orientaciones y tomas válidas) y media espacial.

        Las orientaciones del dodecaedro se promedian aritméticamente por
        parámetro (ISO 3382-1 A.4) y las tomas repetidas también; cada
        combinación fuente-micrófono cuenta una vez en el promedio espacial.
        """
        por_comb: dict[str, list[dict]] = {}
        for t in self.tomas(medida):
            nombre = os.path.basename(t["_ruta_json"])[:-5]
            r = self.procesar_toma(nombre)
            if not r["valida"]:
                continue
            por_comb.setdefault(f"{t['pos_fuente']}-{t['pos_mic']}", []).append(r["parametros"])
        medias = {}
        for comb, lista in por_comb.items():
            medias[comb] = {}
            for b in lista[0]:
                medias[comb][b] = {}
                for p in lista[0][b]:
                    vals = [l[b][p] for l in lista if isinstance(l[b].get(p), (int, float))]
                    if p == "avisos":
                        medias[comb][b][p] = sorted({a for l in lista for a in l[b].get("avisos", [])})
                    elif p == "fc":
                        medias[comb][b][p] = lista[0][b][p]
                    else:
                        medias[comb][b][p] = float(np.mean(vals)) if vals else None
        return {"por_combinacion": medias, "espacial": promediar(medias) if medias else {},
                "n_tomas": {k: len(v) for k, v in por_comb.items()}}


def _json_default(o):
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    raise TypeError(type(o))


__all__ = ["Sesion", "BANDAS_OCTAVA"]
