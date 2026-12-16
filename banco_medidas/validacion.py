"""Validación de la señal y calidad de la medida.

Responde a dos preguntas antes de calcular parámetros acústicos:

1. ¿La grabación es una respuesta razonable al estímulo que se envió?
   (coherencia entre repeticiones, sincronización, recorte, distorsión).
2. ¿La medida es fiable y reproducible? (SNR por banda, repetibilidad entre
   barridos y entre tomas).

La calidad de la señal no es la calidad acústica: una coherencia alta dice que
la grabación guarda una relación lineal y estable con su excitación, no que la
sala esté bien simulada.

Coherencia (magnitude-squared coherence) con los barridos como realizaciones
---------------------------------------------------------------------------
El barrido no es estacionario, así que no se usa el estimador de Welch sobre
la grabación. Cada uno de los K = 4 barridos da, tras corregir la deriva y
alinear por el directo, una respuesta H_k(f) = Y_k(f)/X(f). Como X es la misma
en las K realizaciones, la coherencia entre la referencia y la grabación queda

    γ²(f) = |Σ_k H_k(f)|² / (K · Σ_k |H_k(f)|²)

(la X se cancela). Vale 1 si las K respuestas son idénticas y tiende a 1/K si
solo hay ruido. Con señal S y ruido incorrelado N por realización,
E[γ²] = (K·S + N) / (K·(S + N)), de donde la SNR por barrido es

    S/N = (K·γ² − 1) / (K·(1 − γ²)).

Lo que baja la coherencia: ruido de fondo, variación temporal de la sala
(corrientes de aire, temperatura, personas que se mueven: Farina 2000 explica
por qué el promediado rechaza también esa parte variable) y errores de
sincronización. Se calcula por tercios de octava sobre la RIR enventanada
desde el directo hasta el punto de corte de Lundeby de la banda ancha.

Los umbrales de coherencia y de SNR coherente son **provisionales**: no están
en ninguna norma y hay que calibrarlos con medidas reales (UMBRALES). Por eso
sus avisos son «Revisar», nunca «Repetir».
"""

from __future__ import annotations

import numpy as np

from . import BANDAS_TERCIO
from .calidad import Comprobacion
from .deconv import ResultadoToma, alinear, desfases
from .filtros import bordes
from .iso3382 import inicio_directo, lundeby

# Umbrales configurables. Los marcados «provisional» deben ajustarse con medidas reales.
UMBRALES = {
    "coherencia_min": 0.999,         # provisional: por tercio en 125 Hz–4 kHz (≈ 29 dB de SNR por barrido con K = 4)
    "desfase_max_muestras": 0.5,     # entre barridos, tras corregir la deriva (−0,6 dB a 8 kHz)
    "deficit_coherencia_db": 6.0,    # SNR por ruido − SNR coherente: por encima, la sala cambia
    "muestras_recortadas_max": 0,    # ISO 3382: sin recorte
    "repetibilidad_db": 0.5,         # VAP-SIM §11.3, entre barridos y entre tomas
    "repetibilidad_jnd": 1.0,        # T20 entre tomas, ISO 3382-1 tabla A.1
}
BANDAS_COHERENCIA_ISO = (125.0, 4000.0)


def ventana_coherencia(res: ResultadoToma) -> tuple[int, int]:
    """[inicio, fin) en muestras: desde 2,5 ms antes del directo hasta el corte de Lundeby."""
    h = res.rir_media
    t0 = inicio_directo(h)
    lb = lundeby(h[t0:] ** 2, res.fs)
    ini = max(t0 - int(0.0025 * res.fs), 0)
    return ini, min(t0 + max(lb.t1, int(0.05 * res.fs)), len(h))


def coherencia(res: ResultadoToma, bandas=BANDAS_TERCIO, alineado: bool = True) -> dict:
    """γ² por banda y por frecuencia con los barridos como realizaciones.

    Devuelve {"f": frecuencias, "gamma2": por frecuencia, "bandas": {fc: γ²},
    "snr_db": {fc: SNR por barrido deducida de γ²}, "snr_ruido_db": {fc: SNR por
    barrido medida con el ruido de la cola}, "K", "ventana_s"}.

    ``alineado=False`` calcula la coherencia sin el alineamiento fraccionario,
    para ver si este está compensando un desfase entre barridos.

    La SNR por ruido de fondo es independiente de la coherencia: el ruido se mide
    en la cola de la RIR de cada barrido, después del corte de Lundeby, donde
    solo queda ruido, y se escala a la duración de la ventana. Si la SNR
    coherente queda muy por debajo, la falta de coherencia no la explica el
    ruido: la sala (o la cadena) ha cambiado entre barridos.
    """
    K = len(res.rirs)
    if K < 2:
        return {}
    fs = res.fs
    ini, fin = ventana_coherencia(res)
    todas = np.array(alinear(res.rirs, fs) if alineado else res.rirs)
    rr = todas[:, ini:fin]
    n = rr.shape[1]
    taper = np.ones(n)
    m = max(int(0.1 * n), 1)
    taper[-m:] = 0.5 * (1 + np.cos(np.linspace(0, np.pi, m)))   # fundido final (Tukey)
    nfft = int(2 ** np.ceil(np.log2(n)))
    H = np.fft.rfft(rr * taper, nfft, axis=1)
    f = np.fft.rfftfreq(nfft, 1 / fs)
    num = np.abs(H.sum(axis=0)) ** 2
    den = K * np.sum(np.abs(H) ** 2, axis=0)
    gamma2 = num / np.maximum(den, 1e-300)
    # ruido de fondo en la cola (tras el corte de Lundeby + 50 ms de margen)
    # se trocea en tramos de la misma duración que la ventana y con el mismo fundido,
    # para que la energía de ruido sea directamente comparable bin a bin
    cola = todas[:, min(fin + int(0.05 * fs), todas.shape[1]):]
    E_ruido = None
    n_tramos = cola.shape[1] // n
    if n_tramos >= 1:
        tramos = cola[:, : n_tramos * n].reshape(K * n_tramos, n)
        E_ruido = np.mean(np.abs(np.fft.rfft(tramos * taper, nfft, axis=1)) ** 2, axis=0)
    elif cola.shape[1] >= int(0.05 * fs):
        # cola más corta que la ventana: se usa entera y se escala a la duración de la
        # ventana (ruido blanco por banda: la energía crece con la duración)
        m = cola.shape[1]
        w = np.hanning(m) / np.sqrt(np.mean(np.hanning(m) ** 2)) * np.sqrt(np.mean(taper ** 2))
        Lc = int(2 ** np.ceil(np.log2(m)))
        Ec = np.mean(np.abs(np.fft.rfft(cola * w, Lc, axis=1)) ** 2, axis=0)
        fc_ = np.fft.rfftfreq(Lc, 1 / fs)
        E_ruido = np.interp(f, fc_, Ec) * (nfft / Lc) * (n / m)
    E_total = np.mean(np.abs(H) ** 2, axis=0)
    por_banda, snr, snr_ruido = {}, {}, {}
    for fc in bandas:
        lo, hi = bordes(fc, 3)
        sel = (f >= lo) & (f < hi)
        if not np.any(sel):
            continue
        g = float(num[sel].sum() / max(den[sel].sum(), 1e-300))   # ponderada por energía
        por_banda[int(fc)] = g
        snr[int(fc)] = snr_desde_coherencia(g, K)
        if E_ruido is not None:
            en = float(E_ruido[sel].sum())
            es = float(E_total[sel].sum()) - en
            snr_ruido[int(fc)] = float(10 * np.log10(es / en)) if es > 0 and en > 0 else float("-inf")
    return {"f": f, "gamma2": gamma2, "bandas": por_banda, "snr_db": snr, "snr_ruido_db": snr_ruido,
            "K": K, "ventana_s": n / fs}


def snr_desde_coherencia(g: float, K: int) -> float:
    """SNR por realización a partir de γ² con K realizaciones (ver docstring del módulo)."""
    if g >= 1:
        return float("inf")
    r = (K * g - 1) / (K * (1 - g))
    return float(10 * np.log10(r)) if r > 0 else float("-inf")


def recorte(grabacion: np.ndarray, umbral: float = 0.999) -> dict:
    """Muestras a fondo de escala y racha más larga de muestras iguales en el pico."""
    x = np.abs(np.asarray(grabacion, float))
    sat = x >= umbral
    n = int(sat.sum())
    racha = 0
    if n:
        z = np.concatenate([[0], sat.ravel().astype(np.int8), [0]])
        dz = np.diff(z)
        racha = int(np.max(np.flatnonzero(dz == -1) - np.flatnonzero(dz == 1)))
    return {"muestras": n, "porcentaje": 100.0 * n / max(x.size, 1), "racha_max": racha,
            "pico_dbfs": float(20 * np.log10(x.max() + 1e-30))}


def armonicos_db(res: ResultadoToma) -> dict:
    """Nivel de pico de cada respuesta armónica respecto a la lineal (dB)."""
    h1 = np.max(np.abs(res.rir_media)) + 1e-30
    return {k: float(20 * np.log10(np.max(np.abs(h)) / h1 + 1e-30)) for k, h in res.armonicos.items()}


def marcadores(res: ResultadoToma, inicio_marcadores: list[int] | None) -> dict | None:
    """Posición teórica (reloj ideal), detectada y ajustada de cada marcador, en
    muestras de la grabación. La teórica parte del primer marcador detectado."""
    if res.deriva is None or not inicio_marcadores:
        return None
    d = res.deriva
    n0 = inicio_marcadores[0]
    teor = [d.offset + (n - n0) for n in inicio_marcadores]
    ajus = [d.offset + d.alpha * (n - n0) for n in inicio_marcadores]
    return {"tiempo_s": [(n - n0) / res.fs for n in inicio_marcadores],
            "teorica": teor, "detectada": list(d.posiciones), "ajuste": ajus,
            "error_teorica": [p - t for p, t in zip(d.posiciones, teor)],
            "residuo": [p - a for p, a in zip(d.posiciones, ajus)]}


def diagnostico(coh: dict, coh_sin: dict, des: list[float], residuo_central: float | None = None,
                ppm: float | None = None) -> list[str]:
    """Explica, en palabras, por qué la coherencia es la que es (125 Hz–4 kHz).

    Orden: 1) ¿hay señal de medida?; 2) ¿la sincronización es correcta?; solo si
    lo es, 3) ¿la falta de coherencia la explica el ruido o la sala ha cambiado?
    """
    lo, hi = BANDAS_COHERENCIA_ISO
    sel = [fc for fc in coh.get("bandas", {}) if lo <= fc <= hi]
    if not sel:
        return []
    out = []
    peor = min(sel, key=lambda fc: coh["bandas"][fc])
    g = coh["bandas"][peor]
    sr = coh.get("snr_ruido_db", {}).get(peor)
    sc = coh["snr_db"][peor]
    sin_senal = [fc for fc in sel if coh["bandas"][fc] < 0.5
                 and (coh.get("snr_ruido_db", {}).get(fc) is None or coh["snr_ruido_db"][fc] < 10)]
    if len(sin_senal) > len(sel) / 2:
        return ["La grabación apenas tiene relación con la señal de medida (γ² < 0,5 y SNR < 10 dB en la "
                "mayoría de las bandas): comprueba que sonó la fuente, que se grabó la entrada correcta y "
                "que el volumen no estaba a cero."]
    dmax = max((abs(x) for x in des), default=0.0)
    problemas = []
    if residuo_central is not None and abs(residuo_central) >= 0.5:
        problemas.append(f"el marcador central se desvía {abs(residuo_central):.1f} muestras de la recta (la deriva "
                         "no es constante: muestras perdidas o remuestreo de Windows)")
    if ppm is not None and abs(ppm) >= 500:
        problemas.append(f"la deriva es de {ppm:+.0f} ppm (frecuencias de muestreo distintas)")
    if dmax > UMBRALES["desfase_max_muestras"]:
        problemas.append(f"los barridos estaban desfasados hasta {dmax:.2f} muestras")
    if problemas:
        out.append("Problema de sincronización: " + "; ".join(problemas) + ". Mientras no se resuelva, una "
                   "coherencia baja no se puede atribuir a la sala.")
    elif g >= UMBRALES["coherencia_min"]:
        out.append("Los barridos son coherentes: la sala y la cadena no cambian durante la toma.")
    elif sr is None:
        out.append(f"En {peor} Hz la coherencia es baja (γ² = {g:.3f}). No queda cola de ruido tras el corte de "
                   "Lundeby para medir el ruido de fondo, así que no se puede decir si la causa es el ruido o un "
                   "cambio en la sala.")
    elif np.isfinite(sr) and sr - sc > UMBRALES["deficit_coherencia_db"]:
        out.append(f"En {peor} Hz la coherencia es baja (γ² = {g:.3f}) y el ruido de fondo no lo explica "
                   f"(SNR por ruido {sr:.0f} dB frente a {sc:.0f} dB coherente): la sala o la cadena ha "
                   "cambiado entre barridos (aire, temperatura, alguien que se mueve).")
    else:
        out.append(f"En {peor} Hz la coherencia es baja (γ² = {g:.3f}) y cuadra con el nivel de ruido de fondo: "
                   "falta señal o sobra ruido en esa banda.")
    gs = coh_sin.get("bandas", {}).get(peor)
    if gs is not None and des and not problemas:
        out.append("El alineamiento apenas actúa (desfases < "
                   f"{UMBRALES['desfase_max_muestras']} muestras; γ² sin alinear {gs:.4f}, alineado {g:.4f}). "
                   "Un desfase solo desplaza la RIR entera: no puede ocultar cambios en la cola.")
    return out


def validar(res: ResultadoToma, grabacion: np.ndarray, inicio_marcadores: list[int] | None = None) -> dict:
    """Todos los indicadores de una toma (se guardan en la caché de la toma)."""
    coh = coherencia(res)
    coh_sin = coherencia(res, alineado=False)
    des = desfases(res.rirs, res.fs) if len(res.rirs) > 1 else []
    des_tras = desfases(alinear(res.rirs, res.fs), res.fs) if len(res.rirs) > 1 else []
    return {
        "coherencia": {"bandas": coh.get("bandas", {}), "snr_db": coh.get("snr_db", {}),
                       "snr_ruido_db": coh.get("snr_ruido_db", {}),
                       "bandas_sin_alinear": coh_sin.get("bandas", {}),
                       "K": coh.get("K"), "ventana_s": coh.get("ventana_s")},
        "diagnostico": diagnostico(coh, coh_sin, des,
                                   res.deriva.residuo_central if res.deriva else None,
                                   res.deriva.ppm if res.deriva else None),
        "sincronizacion": {
            "ppm": res.deriva.ppm if res.deriva else None,
            "residuo_central": res.deriva.residuo_central if res.deriva else None,
            "desfases_muestras": des,
            "desfases_tras_alinear": des_tras,
            "marcadores": marcadores(res, inicio_marcadores),
        },
        "recorte": recorte(grabacion),
        "armonicos_db": armonicos_db(res),
        "repetibilidad_barridos_db": ([float(v) for v in res.dif_tomas_db]
                                      if res.dif_tomas_db is not None else None),
    }


def comprobaciones(v: dict) -> list[Comprobacion]:
    """Comprobaciones nuevas de validación (las clásicas siguen en calidad.comprobar)."""
    out = []
    lo, hi = BANDAS_COHERENCIA_ISO
    coh = {int(k): g for k, g in v["coherencia"]["bandas"].items() if lo <= int(k) <= hi}
    if coh:
        fc_min = min(coh, key=coh.get)
        g = coh[fc_min]
        snr = v["coherencia"]["snr_db"].get(fc_min, v["coherencia"]["snr_db"].get(str(fc_min)))
        out.append(Comprobacion("Coherencia entre barridos",
                                f"mín. γ² = {g:.4f} en {fc_min} Hz (SNR "
                                + (f"≈ {snr:.0f} dB" if np.isfinite(snr) else "< 0 dB") + " por barrido)",
                                g >= UMBRALES["coherencia_min"],
                                f"γ² ≥ {UMBRALES['coherencia_min']} por tercio en 125 Hz–4 kHz (provisional, a "
                                "calibrar). Si baja: ruido o la sala cambia entre barridos (aire, temperatura, "
                                "personas)", grave=False))
    des = v["sincronizacion"]["desfases_muestras"]
    if des:
        d = max(abs(x) for x in des)
        out.append(Comprobacion("Desfase entre barridos", f"{d:.2f} muestras",
                                d <= UMBRALES["desfase_max_muestras"],
                                f"≤ {UMBRALES['desfase_max_muestras']} muestras tras corregir la deriva; "
                                "si no, la deriva no es constante", grave=False))
    rc = v["recorte"]
    out.append(Comprobacion("Muestras recortadas", f"{rc['muestras']} ({rc['porcentaje']:.4f} %)",
                            rc["muestras"] <= UMBRALES["muestras_recortadas_max"],
                            "ninguna muestra a fondo de escala (ISO 3382 §4.2.2.3)"))
    return out


# ---------------------------------------------------------------- estados
ESTADOS = {"valida": "Válida", "revisar": "Revisar", "repetir": "Repetir"}


def estado(comp: list) -> str:
    """«repetir» si falla una comprobación grave, «revisar» si falla un aviso, si no «valida»."""
    def campo(c, k):
        return c[k] if isinstance(c, dict) else getattr(c, k)

    if any(not campo(c, "ok") and campo(c, "grave") for c in comp):
        return "repetir"
    if any(not campo(c, "ok") for c in comp):
        return "revisar"
    return "valida"


# ---------------------------------------------------------------- entre tomas
def repetibilidad_tomas(rirs: dict[str, np.ndarray], parametros: dict[str, dict], fs: int) -> dict:
    """Compara tomas repetidas de la misma combinación (VAP-SIM §10: ≥ 3 tomas).

    Por octava: diferencia máxima de nivel entre tomas (criterio < 0,5 dB,
    VAP-SIM §11.3) y dispersión de T20 en JND (ISO 3382-1 tabla A.1).
    """
    from . import BANDAS_OCTAVA
    from .filtros import filtrar_octava

    nombres = list(rirs)
    if len(nombres) < 2:
        return {"n": len(nombres), "bandas": {}}
    bandas = {}
    for fc in BANDAS_OCTAVA:
        niv = [10 * np.log10(np.sum(filtrar_octava(rirs[n], fs, fc) ** 2) + 1e-30) for n in nombres]
        t20 = [parametros[n].get(str(int(fc)), {}).get("T20") for n in nombres]
        t20 = np.array([t for t in t20 if t is not None], float)
        jnd = (float((t20.max() - t20.min()) / t20.mean() / 0.05) if len(t20) >= 2 else None)
        bandas[int(fc)] = {"dif_nivel_db": float(max(niv) - min(niv)), "dif_T20_jnd": jnd}
    return {"n": len(nombres), "tomas": nombres, "bandas": bandas}


def comprobaciones_repetibilidad(rep: dict) -> list[Comprobacion]:
    if rep["n"] < 2:
        return [Comprobacion("Repetibilidad entre tomas", f"{rep['n']} toma(s)", False,
                             "pendiente: VAP-SIM §10 pide al menos 3 tomas por posición", grave=False)]
    iso = {fc: b for fc, b in rep["bandas"].items() if 125 <= fc <= 4000}
    d = max(b["dif_nivel_db"] for b in iso.values())
    j = [b["dif_T20_jnd"] for b in iso.values() if b["dif_T20_jnd"] is not None]
    out = [Comprobacion("Repetibilidad entre tomas (nivel)", f"{d:.2f} dB con {rep['n']} tomas",
                        d < UMBRALES["repetibilidad_db"],
                        "diferencia de nivel por octava < 0,5 dB en 125 Hz–4 kHz (VAP-SIM §11.3)",
                        grave=False)]
    if j:
        out.append(Comprobacion("Repetibilidad entre tomas (T20)", f"{max(j):.2f} JND",
                                max(j) <= UMBRALES["repetibilidad_jnd"],
                                "dispersión de T20 ≤ 1 JND (5 %) por octava (ISO 3382-1 tabla A.1)",
                                grave=False))
    if rep["n"] < 3:
        out.append(Comprobacion("Número de tomas", f"{rep['n']}", False,
                                "VAP-SIM §10 pide al menos 3 tomas por posición", grave=False))
    return out
