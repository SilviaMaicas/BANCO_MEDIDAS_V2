"""Reproducción y grabación cruda con OmniMic como dispositivo USB.

Se reproduce el archivo de medida por la interfaz/tarjeta (o por el propio
dispositivo bajo prueba) y se graba OmniMic a la vez. Son dos relojes
distintos: la deriva se corrige después con los marcadores (deriva.py).

Requisitos (sección 9.2 VAP-SIM y manual OmniMic):
* Windows: usar WASAPI exclusivo para que el sistema no remuestree ni aplique
  efectos; OmniMic V2 configurado a 2 canales 48 kHz; OmniMic40k a 96 kHz.
* El archivo de medida se genera a la frecuencia del micrófono.
* No tocar la ganancia de entrada de Windows tras la calibración de nivel.

Si ``sounddevice`` no está instalado o no hay dispositivos (p. ej. en un
servidor), ``simular`` produce una grabación sintética para probar la cadena.
"""

from __future__ import annotations

import threading
import time

import numpy as np


def dispositivos() -> list[dict]:
    try:
        import sounddevice as sd
    except Exception:  # noqa: BLE001
        return []
    out = []
    hostapis = sd.query_hostapis()
    for i, d in enumerate(sd.query_devices()):
        out.append({"id": i, "nombre": d["name"], "api": hostapis[d["hostapi"]]["name"],
                     "entradas": d["max_input_channels"], "salidas": d["max_output_channels"],
                     "fs": d["default_samplerate"]})
    return out


def refrescar() -> None:
    """Vuelve a leer la lista de dispositivos de audio.

    PortAudio lee los dispositivos una sola vez, al iniciarse. Si el OmniMic se
    conecta o se reconecta con el programa abierto, los números de dispositivo
    que tiene guardados dejan de valer y Windows responde «Invalid device»
    (PaErrorCode -9996). Recargar la página no basta: hay que reiniciar PortAudio.
    """
    try:
        import sounddevice as sd
    except Exception:  # noqa: BLE001
        return
    sd._terminate()
    sd._initialize()


def _reubicar(d: dict) -> int | None:
    """Número actual del dispositivo con el mismo nombre y la misma API que ``d``."""
    for x in dispositivos():
        if x["nombre"] == d["nombre"] and x["api"] == d["api"]:
            return x["id"]
    return None


def _dispositivo_invalido(e: BaseException) -> bool:
    causa = e.__cause__ if isinstance(e, ErrorCaptura) else e
    txt = str(causa)
    return "-9996" in txt or "Invalid device" in txt


aviso: str | None = None
"""Aviso de la última captura (p. ej. que se grabó sin modo exclusivo); None si no hubo."""

AVISO_COMPARTIDO = (
    "Windows no ha dejado abrir {disp} en modo exclusivo y se ha grabado en modo compartido. "
    "La medida vale si en Windows › Sonido › Propiedades › Opciones avanzadas el formato es "
    "48000 Hz (así Windows no remuestrea) y las «mejoras de audio» están desactivadas; la deriva "
    "se corrige igual con los marcadores. Anótalo en Incidencias («sin modo exclusivo») y, para no "
    "ver este aviso, desactiva «Modo exclusivo» en la pestaña 4.")

AVISO_CONVERSION = (
    "{disp} no se abre a la frecuencia de la sesión ni en exclusivo ni en compartido, así que se ha "
    "grabado dejando que Windows convierta la frecuencia de muestreo. La toma sirve para probar, pero "
    "para medir en serio pon el formato a 48000 Hz en Windows › Sonido › (Grabación o Reproducción) › "
    "Propiedades › Opciones avanzadas y vuelve a medir. Anótalo en Incidencias («remuestreo de Windows»).")

CONVERTIR = "convertir"
"""Modo compartido de WASAPI dejando que Windows convierta la frecuencia (último recurso)."""


class SinSenal(RuntimeError):
    """El dispositivo se abrió pero no entregó audio (no se arregla cambiando de modo)."""


def _con_reintento(fn, ids: list[int], exclusivo: bool = False):
    """Llama a ``fn(*ids, modo)`` y, si falla, prueba lo que suele arreglarlo.

    1. «Invalid device» (-9996): el número de dispositivo ya no vale (el OmniMic se
       reconectó con el programa abierto). Refresca la lista y reintenta con el número nuevo.
    2. Con WASAPI, cualquier otro fallo de PortAudio al abrir (dispositivo ocupado,
       formato no admitido en exclusivo, frecuencia distinta de la de Windows…): prueba
       en modo compartido y, si tampoco, en compartido con conversión de frecuencia de
       Windows. Deja el motivo en ``aviso``.

    Antes solo se pasaba a compartido con -9996; con el OmniMic Windows suele responder
    -9999 («Unanticipated host error») o -9997 («Invalid sample rate») y la captura
    fallaba sin probar nada más.
    """
    global aviso
    aviso = None
    devs = dispositivos()
    antes = [devs[i] if i is not None and 0 <= i < len(devs) else None for i in ids]
    try:
        return fn(*ids, exclusivo)
    except ErrorCaptura as e:
        if isinstance(e.__cause__, SinSenal):
            raise
        primero = e
    actuales = list(ids)
    if _dispositivo_invalido(primero):
        refrescar()
        actuales = [_reubicar(d) if d is not None else None for d in antes]
        falta = [d for d, n in zip(antes, actuales) if d is not None and n is None]
        if falta:
            raise ErrorCaptura(
                f"«{falta[0]['nombre']}» [{falta[0]['api']}] ya no aparece entre los dispositivos de audio. "
                "Comprueba el cable USB, espera a que Windows lo reconozca y pulsa «Buscar dispositivos de "
                "nuevo» (pestaña 4 o 5).") from primero
        try:
            return fn(*actuales, exclusivo)
        except ErrorCaptura as e2:
            if isinstance(e2.__cause__, SinSenal):
                raise
            primero = e2
    hay_wasapi = any(d is not None and "WASAPI" in d["api"].upper() for d in antes)
    if not hay_wasapi:
        raise ErrorCaptura(
            f"{primero}\n\nSi acabas de conectar el OmniMic, cierra el programa (Ctrl+C en la terminal) y "
            "vuelve a arrancarlo con el OmniMic ya conectado. Si sigue igual, prueba la versión "
            "[Windows WASAPI] del OmniMic.") from primero
    nombres = " y ".join(f"«{d['nombre'].strip()}» [{d['api']}]" for d in antes if d is not None)
    modos = ([False] if exclusivo is True else []) + [CONVERTIR]
    for modo in modos:
        try:
            out = fn(*actuales, modo)
        except ErrorCaptura as e3:
            if isinstance(e3.__cause__, SinSenal):
                raise
            continue
        aviso = (AVISO_COMPARTIDO if modo is False else AVISO_CONVERSION).format(disp=nombres)
        return out
    raise ErrorCaptura(
        f"{primero}\n\nTampoco se abre en modo compartido. Cierra el software de OmniMic y el programa "
        "(Ctrl+C en la terminal), deja el OmniMic conectado y vuelve a arrancarlo. Para ver qué versión del "
        "OmniMic funciona, ejecuta «python scripts/probar_audio.py» y pásame lo que salga.") from primero


def buscar_omnimic() -> list[dict]:
    return [d for d in dispositivos() if "omnimic" in d["nombre"].lower() and d["entradas"] > 0]


class ErrorCaptura(RuntimeError):
    """Error de audio explicado en español, con qué revisar."""


CAUSAS = (
    "Revisa, por este orden:\n"
    "1. Que el OmniMic esté conectado por USB y aparezca en la lista de entradas como «OmniMic» "
    "(si no aparece o lo has reconectado, pulsa «Buscar dispositivos de nuevo»; si sigue igual, cierra "
    "el programa con Ctrl+C y vuelve a arrancarlo con el OmniMic ya conectado).\n"
    "2. Que el software de OmniMic esté cerrado: mientras está abierto tiene ocupado el micrófono.\n"
    "3. Windows › Configuración › Privacidad › Micrófono: «Permitir que las aplicaciones de escritorio "
    "accedan al micrófono» activado.\n"
    "4. Windows › Sonido › Grabación › OmniMic › Propiedades › Opciones avanzadas: «2 canales, 48000 Hz» "
    "(V2; 16 o 24 bits, los que ofrezca Windows, valen los dos) y marcadas las dos casillas del modo exclusivo.\n"
    "5. Si sigue fallando, elige la versión [Windows WASAPI] del OmniMic o desactiva «Modo exclusivo».")


def _explicar(e: Exception, que: str, disp: dict | None) -> ErrorCaptura:
    nombre = f"«{disp['nombre']}» [{disp['api']}]" if disp else "el dispositivo"
    extra = ""
    if disp and "omnimic" not in disp["nombre"].lower() and que == "grabar":
        extra = (f"\n\nOjo: la entrada elegida es {nombre}, que no es el OmniMic. "
                 "Si el micrófono no está conectado, usa el modo simulado.")
    return ErrorCaptura(f"No se ha podido {que} con {nombre}: {e}{extra}\n\n{CAUSAS}")


def canales_validos(disp: dict, pedidos: int) -> int:
    """No pedir más canales de los que tiene el dispositivo."""
    return max(1, min(pedidos, int(disp.get("entradas", pedidos) or pedidos)))


def comprobar_dispositivos(fs: int, entrada: int | None, salida: int | None = None,
                           canales_entrada: int = 2, exclusivo: bool = True) -> list[str]:
    """Problemas que impedirían abrir los dispositivos con este formato (lista vacía si ninguno).

    Si solo falla el modo pedido pero se abre en un modo de reserva (compartido o con
    conversión de Windows), devuelve un aviso que empieza por «AVISO: »."""
    try:
        import sounddevice as sd
    except Exception as e:  # noqa: BLE001
        return [f"sounddevice no está disponible: {e}"]
    devs = dispositivos()
    out = []
    pruebas = []
    if entrada is not None:
        pruebas.append((sd.check_input_settings, entrada, canales_validos(devs[entrada], canales_entrada), "grabar"))
    if salida is not None:
        pruebas.append((sd.check_output_settings, salida, max(1, min(2, devs[salida]["salidas"])), "reproducir"))
    for comprobar, i, ch, que in pruebas:
        d = devs[i]
        try:
            comprobar(device=i, channels=ch, samplerate=fs, dtype="float32", extra_settings=_extra(d["api"], exclusivo))
            continue
        except Exception as e:  # noqa: BLE001
            error = e
        nombre = f"«{d['nombre'].strip()}» [{d['api']}]"
        reserva = None
        if "WASAPI" in d["api"].upper():
            for modo, texto in (([(False, AVISO_COMPARTIDO)] if exclusivo is True else []) +
                                [(CONVERTIR, AVISO_CONVERSION)]):
                if _abre(comprobar, i, ch, fs, _extra(d["api"], modo)):
                    reserva = texto
                    break
        if reserva:
            out.append("AVISO: " + reserva.format(disp=nombre))
        else:
            out.append(str(_explicar(error, que, d)))
    return out


def _abre(comprobar, dispositivo: int, canales: int, fs: int, extra=None) -> bool:
    """¿Se abre con estos ajustes?"""
    try:
        comprobar(device=dispositivo, channels=canales, samplerate=fs, dtype="float32", extra_settings=extra)
        return True
    except Exception:  # noqa: BLE001
        return False


def _extra(api: str, exclusivo):
    """Ajustes de WASAPI: ``True`` exclusivo, ``False`` compartido, ``CONVERTIR`` compartido
    con conversión de frecuencia de Windows. Con otras API no hace nada."""
    import sounddevice as sd

    if "WASAPI" not in api.upper():
        return None
    if exclusivo == CONVERTIR:
        try:
            return sd.WasapiSettings(auto_convert=True)
        except TypeError:  # sounddevice < 0.5 no tiene auto_convert
            return None
    if exclusivo:
        return sd.WasapiSettings(exclusive=True)
    return None


def reproducir_y_grabar(senal: np.ndarray, fs: int, dispositivo_salida: int,
                        dispositivo_entrada: int, canales_entrada: int = 2,
                        margen_s: float = 2.0, exclusivo: bool = True,
                        canales_salida: int = 2) -> np.ndarray:
    return _con_reintento(
        lambda s_, e_, ex: _reproducir_y_grabar(senal, fs, s_, e_, canales_entrada, margen_s, ex, canales_salida),
        [dispositivo_salida, dispositivo_entrada], exclusivo)


def _reproducir_y_grabar(senal: np.ndarray, fs: int, dispositivo_salida: int,
                        dispositivo_entrada: int, canales_entrada: int = 2,
                        margen_s: float = 2.0, exclusivo: bool = True,
                        canales_salida: int = 2) -> np.ndarray:
    """Graba desde ``margen_s`` antes de reproducir hasta ``margen_s`` después.

    Devuelve (muestras × canales_entrada). La grabación empieza antes que la
    reproducción y termina después (sección 10.2, punto 4).
    """
    import sounddevice as sd

    devs = dispositivos()
    api_in = devs[dispositivo_entrada]["api"]
    api_out = devs[dispositivo_salida]["api"]
    canales_entrada = canales_validos(devs[dispositivo_entrada], canales_entrada)
    canales_salida = max(1, min(canales_salida, devs[dispositivo_salida]["salidas"]))
    n_total = len(senal) + int(2 * margen_s * fs)
    grab = np.zeros((n_total, canales_entrada), dtype=np.float32)
    pos = {"i": 0}
    fin = threading.Event()

    def cb_in(indata, frames, t, status):
        i = pos["i"]
        m = min(frames, n_total - i)
        grab[i:i + m] = indata[:m]
        pos["i"] += m
        if pos["i"] >= n_total:
            fin.set()
            raise sd.CallbackStop

    out = np.tile(senal.astype(np.float32)[:, None], (1, canales_salida))
    try:
        entrada = sd.InputStream(samplerate=fs, device=dispositivo_entrada, channels=canales_entrada,
                                 dtype="float32", callback=cb_in,
                                 extra_settings=_extra(api_in, exclusivo))
    except sd.PortAudioError as e:
        raise _explicar(e, "grabar", devs[dispositivo_entrada]) from e
    with entrada:
        time.sleep(margen_s)
        try:
            sd.play(out, fs, device=dispositivo_salida, blocking=True,
                    extra_settings=_extra(api_out, exclusivo))
        except sd.PortAudioError as e:
            raise _explicar(e, "reproducir", devs[dispositivo_salida]) from e
        finally:
            sd.stop()
        fin.wait(timeout=margen_s + 5)
    _comprobar_senal(grab[: pos["i"]], devs[dispositivo_entrada])
    return grab[: pos["i"]]


def grabar(duracion_s: float, fs: int, dispositivo_entrada: int, canales: int = 2,
           exclusivo: bool = True) -> np.ndarray:
    """Grabación simple (ruido de fondo, calibrador, tono de referencia)."""
    return _con_reintento(lambda e_, ex: _grabar(duracion_s, fs, e_, canales, ex), [dispositivo_entrada], exclusivo)


def _grabar(duracion_s: float, fs: int, dispositivo_entrada: int, canales: int = 2,
            exclusivo: bool = True) -> np.ndarray:
    import sounddevice as sd

    d = dispositivos()[dispositivo_entrada]
    try:
        x = sd.rec(int(duracion_s * fs), samplerate=fs, channels=canales_validos(d, canales),
                   device=dispositivo_entrada, dtype="float32", extra_settings=_extra(d["api"], exclusivo))
        sd.wait()
    except sd.PortAudioError as e:
        raise _explicar(e, "grabar", d) from e
    finally:
        sd.stop()  # suelta el micrófono aunque la grabación se interrumpa (en exclusivo nadie más puede abrirlo)
    _comprobar_senal(x, d)
    return x


def _comprobar_senal(x: np.ndarray, disp: dict) -> None:
    """El dispositivo se abrió pero no llegó audio, o llegó todo a cero.

    Lo segundo es lo que hace Windows cuando la privacidad del micrófono bloquea a
    las aplicaciones de escritorio: no da error, entrega silencio digital.
    """
    nombre = f"«{disp['nombre'].strip()}» [{disp['api']}]"
    if len(x) == 0:
        raise ErrorCaptura(
            f"{nombre} se ha abierto pero no ha enviado audio. Desconecta y vuelve a conectar el OmniMic "
            "(mejor en otro puerto USB), pulsa «Buscar dispositivos de nuevo» y repite; si sigue, desactiva "
            "«Modo exclusivo».") from SinSenal("sin muestras")
    if not np.any(x):
        raise ErrorCaptura(
            f"{nombre} graba, pero todo ceros. Casi siempre es la privacidad de Windows: Configuración › "
            "Privacidad y seguridad › Micrófono › activa «Acceso al micrófono» y «Permitir que las "
            "aplicaciones de escritorio accedan al micrófono». Cierra también el software de OmniMic.") \
            from SinSenal("todo ceros")


def reproducir(senal: np.ndarray, fs: int, dispositivo_salida: int, exclusivo: bool = True,
               canales_salida: int = 2) -> None:
    """Solo reproduce (C1/C2: graba el propio dispositivo bajo prueba)."""
    _con_reintento(lambda s_, ex: _reproducir(senal, fs, s_, ex, canales_salida), [dispositivo_salida], exclusivo)


def _reproducir(senal: np.ndarray, fs: int, dispositivo_salida: int, exclusivo: bool = True,
                canales_salida: int = 2) -> None:
    import sounddevice as sd

    d = dispositivos()[dispositivo_salida]
    ch = max(1, min(canales_salida, d["salidas"]))
    x = np.repeat(np.asarray(senal, np.float32)[:, None], ch, axis=1)
    try:
        sd.play(x, samplerate=fs, device=dispositivo_salida, extra_settings=_extra(d["api"], exclusivo))
        sd.wait()
    except sd.PortAudioError as e:
        raise _explicar(e, "reproducir", d) from e
    finally:
        sd.stop()


def simular_solo_grabar(senal: np.ndarray, fs: int, duracion_s: float, espera_s: float = 3.0,
                        **kw) -> np.ndarray:
    """Como ``simular``, pero la reproducción empieza ``espera_s`` después de
    arrancar la grabación (alguien pulsa «play» en el dispositivo)."""
    y = simular(senal, fs, **kw)
    n = int(duracion_s * fs)
    out = np.zeros((n, y.shape[1]), np.float32)
    i0 = int(espera_s * fs)
    m = min(len(y), n - i0)
    out[i0:i0 + m] = y[:m]
    rng = np.random.default_rng(kw.get("semilla", 0))
    out += (10 ** (-70 / 20) * rng.standard_normal(out.shape)).astype(np.float32)
    return out


def simular(senal: np.ndarray, fs: int, T60: float = 0.5, ppm: float = 60.0,
            snr_db: float = 50.0, distancia: float = 1.5, semilla: int = 0,
            semilla_ruido: int | None = None) -> np.ndarray:
    """Grabación sintética: sala exponencial + deriva + ruido (modo demostración).

    ``semilla`` fija la sala (la misma posición da la misma RIR) y
    ``semilla_ruido`` el ruido de fondo (cambia entre tomas repetidas)."""
    from scipy import signal as sg

    from .deriva import simular_deriva

    rng = np.random.default_rng(semilla)
    rng_ruido = rng if semilla_ruido is None else np.random.default_rng(semilla_ruido)
    n = int(1.5 * T60 * fs) + fs // 10
    t = np.arange(n) / fs
    retardo = int(distancia / 343 * fs)
    rir = np.zeros(n + retardo)
    rir[retardo] = 1.0 / distancia
    cola = rng.standard_normal(n) * np.exp(-6.91 * t / T60) * 0.08
    cola[: int(0.003 * fs)] = 0
    rir[retardo:] += cola
    y = sg.fftconvolve(senal, rir)
    y = simular_deriva(y, ppm, retardo=int(0.7 * fs))
    y += np.std(y) * 10 ** (-snr_db / 20) * rng_ruido.standard_normal(len(y))
    y *= 10 ** (-9 / 20) / np.max(np.abs(y))  # pico a −9 dBFS, como en una toma bien ajustada
    return np.stack([y, y], axis=1).astype(np.float32)
