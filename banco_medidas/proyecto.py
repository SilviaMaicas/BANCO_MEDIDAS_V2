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
from .calidad import Comprobacion, comprobar, comprobar_voz, toma_valida, verificar_promediado
from .deconv import procesar_grabacion
from .informe import promediar
from .iso3382 import a_diccionario, analizar, analizar_banda_ancha, analizar_tercios
from .senal import ArchivoMedida, archivo_medida, reconstruir
from .validacion import comprobaciones as comprobaciones_validacion
from .validacion import estado, repetibilidad_tomas, validar
from .voz import ArchivoVoz, archivo_voz, desde_descripcion, procesar_voz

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

    @property
    def fs(self) -> int:
        return int((self.cargar("sesion.json") or {}).get("fs", 48000))

    # ---------------------------------------------------------------- voz (V1)
    def crear_voz(self, nombre: str, voz: np.ndarray, fs_original: int) -> ArchivoVoz:
        """Genera ``senal/voz_<nombre>.wav`` (corpus + marcadores) a la fs de la sesión."""
        from scipy.signal import resample_poly

        from .metadatos import CAMPO

        if not CAMPO.match(nombre):
            raise ValueError("El nombre del corpus solo puede llevar letras sin tilde, números y guiones")
        voz = np.asarray(voz, float)
        if voz.ndim > 1:
            voz = voz.mean(axis=1)
        if fs_original != self.fs:
            g = np.gcd(int(fs_original), self.fs)
            voz = resample_poly(voz, self.fs // g, int(fs_original) // g)
        av = archivo_voz(voz, self.fs, nombre)
        os.makedirs(self.ruta("senal"), exist_ok=True)
        av.guardar(self.ruta("senal", f"voz_{nombre}.wav"))
        return av

    def voces(self) -> list[str]:
        d = self.ruta("senal")
        if not os.path.isdir(d):
            return []
        return sorted(n[4:-5] for n in os.listdir(d) if n.startswith("voz_") and n.endswith(".json"))

    def archivo_voz(self, nombre: str) -> ArchivoVoz:
        import soundfile as sf

        x, _ = sf.read(self.ruta("senal", f"voz_{nombre}.wav"))
        return desde_descripcion(x, self.cargar(os.path.join("senal", f"voz_{nombre}.json")))

    # ---------------------------------------------------------------- tomas
    def importar_toma(self, nombre: str, grabacion: np.ndarray, fs_original: int, meta: dict) -> str:
        """Guarda como toma una grabación hecha por otro aparato (micrófono MEMS del
        dispositivo en C1/C2). Si su fs no es la de la sesión, se remuestrea y se
        anota ``fs_original`` (la deriva de reloj se corrige después igual)."""
        from scipy.signal import resample_poly

        x = np.asarray(grabacion, np.float32)
        if x.ndim == 1:
            x = x[:, None]
        if int(fs_original) != self.fs:
            g = np.gcd(int(fs_original), self.fs)
            x = resample_poly(x, self.fs // g, int(fs_original) // g, axis=0).astype(np.float32)
        meta = {**meta, "fs_original": int(fs_original)}
        return self.guardar_toma(nombre, x, self.fs, meta)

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
        meta = self.cargar(os.path.join("tomas", nombre + ".json"), {})
        if meta.get("medida") == "V1":
            return self._procesar_voz(nombre, x, y, fs, meta, cache)
        am = self.archivo_medida()
        if fs != am.fs:
            raise ValueError(f"La toma está a {fs} Hz y la señal a {am.fs} Hz")
        res = procesar_grabacion(y, am)
        bandas = analizar(res.rir_media, fs)
        # ISO 3382-2 §5.3.2: cada barrido por separado, para verificar el promedio
        bandas_barridos = [analizar(r, fs) for r in res.rirs]
        ver = verificar_promediado(res, bandas, bandas_barridos)
        comp = comprobar(x, res, bandas, meta.get("medida", "A1"), ver)
        val = validar(res, x, list(am.inicio_marcadores))
        np.save(self.ruta("tomas", nombre + ".rirs.npy"), np.array(res.rirs, np.float32))
        comp += comprobaciones_validacion(val)
        np.save(self.ruta("tomas", nombre + ".rir.npy"), res.rir_media.astype(np.float32))
        salida = {
            "nombre": nombre,
            "fs": fs,
            "ppm": res.deriva.ppm if res.deriva else None,
            "residuo_deriva": res.deriva.residuo_central if res.deriva else None,
            "parametros": a_diccionario(bandas),
            # para la fase 6 (estimación ciega): sin filtrar y en tercios de octava
            "banda_ancha": a_diccionario([analizar_banda_ancha(res.rir_media, fs)]),
            "tercios": a_diccionario(analizar_tercios(res.rir_media, fs)),
            "parametros_por_barrido": [a_diccionario(b) for b in bandas_barridos],
            "verificacion_promedio": ver,
            "validacion": val,
            "comprobaciones": [asdict(c) for c in comp],
            "estado": estado(comp),
            "valida": toma_valida(comp),
        }
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(salida, f, indent=2, ensure_ascii=False, default=_json_default)
        return salida

    def _procesar_voz(self, nombre, x, y, fs, meta, cache) -> dict:
        import soundfile as sf

        voz = (meta.get("senal") or {}).get("archivo", "")
        if not voz.startswith("voz_"):
            raise ValueError("La toma V1 no indica qué archivo de voz se reprodujo")
        av = self.archivo_voz(voz[4:])
        try:
            rv = procesar_voz(y, av)
            comp = comprobar_voz(x, rv)
            sf.write(self.ruta("tomas", nombre + ".voz.wav"), rv.alineada.astype(np.float32), fs,
                     subtype="FLOAT")
            ppm = rv.deriva.ppm
        except ValueError as e:
            comp = [Comprobacion("Marcadores", str(e), False, "se encuentran los dos marcadores")]
            ppm = None
        salida = {"nombre": nombre, "fs": fs, "tipo": "voz", "ppm": ppm, "parametros": {},
                  "comprobaciones": [asdict(c) for c in comp], "estado": estado(comp),
                  "valida": toma_valida(comp)}
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(salida, f, indent=2, ensure_ascii=False, default=_json_default)
        return salida

    def repetibilidad(self, nombre: str) -> dict:
        """Compara la toma con sus repeticiones (misma medida, fuente, posiciones y
        orientación), sin las descartadas ni las que hay que repetir."""
        meta = self.cargar(os.path.join("tomas", nombre + ".json"), {})
        clave = lambda t: (t["medida"], t["fuente"], t["pos_fuente"], t["pos_mic"], int(t["orientacion"]))  # noqa: E731
        rirs, params, fs = {}, {}, self.fs
        for t in self.tomas(meta.get("medida")):
            if clave(t) != clave(meta):
                continue
            n = os.path.basename(t["_ruta_json"])[:-5]
            r = self.procesar_toma(n)
            if not r["valida"] or r.get("tipo") == "voz":
                continue
            rirs[n], params[n] = self.rir(n), r["parametros"]
        return repetibilidad_tomas(rirs, params, fs)

    def rir(self, nombre: str) -> np.ndarray:
        return np.load(self.ruta("tomas", nombre + ".rir.npy"))

    def rirs_barridos(self, nombre: str) -> np.ndarray | None:
        """RIR de cada barrido (sin alinear), si la toma se procesó con esta versión."""
        r = self.ruta("tomas", nombre + ".rirs.npy")
        return np.load(r) if os.path.exists(r) else None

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
        validas = []
        for t in self.tomas(medida):
            nombre = os.path.basename(t["_ruta_json"])[:-5]
            r = self.procesar_toma(nombre)
            if not r["valida"] or r.get("tipo") == "voz":
                continue
            if "T_karj" not in (r.get("banda_ancha") or {}).get("0", {}):   # caché anterior a estos cálculos
                r = self.procesar_toma(nombre, forzar=True)
            validas.append((f"{t['pos_fuente']}-{t['pos_mic']}", r))
        salida = self._promediar_tomas(validas, "parametros")
        for clave in ("banda_ancha", "tercios"):
            extra = self._promediar_tomas(validas, clave)
            salida[clave] = extra["espacial"]
            salida[clave + "_por_combinacion"] = extra["por_combinacion"]
        return salida

    @staticmethod
    def _promediar_tomas(validas: list, clave: str) -> dict:
        fraccion = 3 if clave == "tercios" else 1
        por_comb: dict[str, list[dict]] = {}
        for comb, r in validas:
            por_comb.setdefault(comb, []).append(r[clave])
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
        return {"por_combinacion": medias, "espacial": promediar(medias, fraccion) if medias else {},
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
