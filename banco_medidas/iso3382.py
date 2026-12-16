"""Parámetros acústicos de ISO 3382-1:2009 y 3382-2:2008 (+Cor.1:2009).

Por banda de octava, a partir de una respuesta al impulso:

* curva de decaimiento por integración inversa (Schroeder, 3382-1 §5.3.3),
  con punto de corte t1 y corrección C por Lundeby et al. (1995);
* EDT (0 a −10 dB), T20 (−5 a −25 dB), T30 (−5 a −35 dB) por mínimos
  cuadrados (3382-2 §6 y anexo C);
* indicadores de no linealidad ξ y de curvatura C (3382-2 anexo B);
* C50, C80, D50, Ts (3382-1 anexo A.2.3) y DRR (no normalizado, VAP-SIM ec. 15);
* T60 por ajuste no lineal de un decaimiento exponencial más ruido de fondo
  (Karjalainen et al. 2002), el método de referencia del ACE Challenge;
* comprobaciones de validez: rango dinámico (35 dB para T20, 45 dB para T30),
  B·T > 16 (3382-2 §7.3) y ξ, C.

El instante de inicio t0 se toma de la respuesta de banda ancha como el primer
punto que queda a menos de 20 dB del máximo (3382-1 A.3.4).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

from . import BANDAS_OCTAVA
from .filtros import ancho_banda, filtrar_octava

DB_MIN = -300.0


def _db(x):
    return 10 * np.log10(np.maximum(x, 10 ** (DB_MIN / 10)))


def inicio_directo(h: np.ndarray, umbral_db: float = -20.0) -> int:
    """t0 según ISO 3382-1 A.3.4: primer cruce de (máx − 20 dB) en |h|²."""
    e = h ** 2
    return int(np.argmax(e >= e.max() * 10 ** (umbral_db / 10)))


# ---------------------------------------------------------------- Lundeby
@dataclass
class Lundeby:
    t1: int              # punto de corte (muestras desde t0)
    ruido_db: float      # nivel de ruido (dB respecto al máximo suavizado)
    C: float             # energía compensada tras t1 (mismas unidades que Σh²)
    pendiente: float     # dB/s del tramo de regresión final
    convergio: bool


def _medias_por_intervalo(e: np.ndarray, n: int):
    m = len(e) // n
    if m < 2:
        return np.array([e.mean()]), np.array([len(e) / 2])
    v = e[: m * n].reshape(m, n).mean(axis=1)
    t = (np.arange(m) + 0.5) * n
    return v, t


def lundeby(e: np.ndarray, fs: int, max_iter: int = 5, p_por_10db: int = 5) -> Lundeby:
    """Algoritmo iterativo de Lundeby et al. (1995) sobre e = h² recortada desde t0.

    1. medias en intervalos de 10 ms; 2. ruido = media del último 10 %;
    3. regresión desde el máximo hasta ruido + 10 dB; 4. cruce con el ruido;
    5-6. nuevo intervalo con ``p_por_10db`` intervalos cada 10 dB;
    7. ruido desde el punto 5-10 dB (7,5) tras el cruce, con al menos el 10 % final;
    8. regresión entre ruido + 5 dB y ruido + 25 dB (o el máximo, si es menor);
    9-10. nuevo cruce e iteración hasta que converge.
    """
    n = len(e)
    emax = float(e.max()) if e.max() > 0 else 1.0
    en = e / emax
    v, t = _medias_por_intervalo(en, max(1, int(0.01 * fs)))
    L = _db(v)
    ruido = float(_db(en[int(0.9 * n):].mean()))
    i0 = int(np.argmax(L))
    sobre = np.where(L[i0:] <= ruido + 10)[0]
    fin = i0 + (sobre[0] if len(sobre) else len(L) - i0 - 1)
    fin = max(fin, i0 + 2)
    a, b = _recta(t[i0:fin] / fs, L[i0:fin])
    if b >= 0:
        return Lundeby(n, ruido, 0.0, b, False)
    cruce = (ruido - a) / b
    convergio = False
    for _ in range(max_iter):
        n_int = max(1, int(10.0 / -b / p_por_10db * fs))
        v, t = _medias_por_intervalo(en, n_int)
        L = _db(v)
        p_r = int((cruce + 7.5 / -b) * fs)
        p_r = min(max(p_r, 0), int(0.9 * n))
        ruido = float(_db(en[p_r:].mean()))
        # tramo contiguo del decaimiento: desde el primer cruce de ruido + 25 dB
        # (o el máximo) hasta el primer cruce de ruido + 5 dB
        im = int(np.argmax(L))
        cola = L[im:]
        ini = im + (int(np.argmax(cola <= ruido + 25.0)) if np.any(cola <= ruido + 25.0) else 0)
        fin = im + (int(np.argmax(cola <= ruido + 5.0)) if np.any(cola <= ruido + 5.0) else len(cola))
        if fin - ini < 2:
            ini = im
        sel = np.arange(ini, fin)
        if len(sel) < 2:
            break
        a, b2 = _recta(t[sel] / fs, L[sel])
        if b2 >= 0:
            break
        b = b2
        nuevo = (ruido - a) / b
        if abs(nuevo - cruce) < 0.001:
            cruce, convergio = nuevo, True
            break
        cruce = nuevo
    t1 = int(np.clip(round(cruce * fs), 2, n))
    # corrección C (3382-1 §5.3.3): exponencial con la pendiente del tramo final
    k = -b * np.log(10) / 10  # 1/s, energía
    L_t1 = a + b * t1 / fs     # dB respecto a emax (medias por muestra)
    C = emax * 10 ** (L_t1 / 10) * fs / k
    return Lundeby(t1, ruido, float(C), float(b), convergio)


def _recta(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Mínimos cuadrados (ISO 3382-2 anexo C). Devuelve (ordenada, pendiente)."""
    A = np.vstack([np.ones_like(x), x]).T
    (a, b), *_ = np.linalg.lstsq(A, y, rcond=None)
    return float(a), float(b)


# ---------------------------------------------------------------- decaimiento
def curva_decaimiento(e: np.ndarray, t1: int | None = None, C: float = 0.0) -> np.ndarray:
    """EDC(t) = ∫_t^{t1} h² + C, en dB normalizados a 0 dB en t = 0."""
    if t1 is None:
        t1 = len(e)
    edc = np.cumsum(e[:t1][::-1])[::-1] + C
    return _db(edc / edc[0])


@dataclass
class Ajuste:
    T: float          # s (extrapolado a 60 dB)
    xi: float         # no linealidad, ‰ (anexo B)
    valido: bool
    motivo: str = ""


def ajustar(edc_db: np.ndarray, fs: int, sup: float, inf: float) -> Ajuste:
    """Recta de mínimos cuadrados entre los primeros cruces de ``sup`` e ``inf`` dB."""
    try:
        i_sup = int(np.argmax(edc_db <= sup)) if sup < 0 else 0
        if not np.any(edc_db <= inf):
            return Ajuste(np.nan, np.nan, False, f"la curva no llega a {inf} dB")
        i_inf = int(np.argmax(edc_db <= inf))
    except ValueError:
        return Ajuste(np.nan, np.nan, False, "curva vacía")
    if i_inf - i_sup < 3:
        return Ajuste(np.nan, np.nan, False, "tramo de evaluación demasiado corto")
    t = np.arange(i_sup, i_inf + 1) / fs
    y = edc_db[i_sup:i_inf + 1]
    a, b = _recta(t, y)
    if b >= 0:
        return Ajuste(np.nan, np.nan, False, "pendiente no negativa")
    yhat = a + b * t
    r2 = np.sum((yhat - y.mean()) ** 2) / np.sum((y - y.mean()) ** 2)
    return Ajuste(-60.0 / b, 1000 * (1 - r2), True)


# ---------------------------------------------------------------- Karjalainen
@dataclass
class AjusteKarjalainen:
    T: float             # s
    ruido_db: float      # nivel de ruido ajustado (dB respecto al máximo de la envolvente)
    residuo_db: float    # error RMS del ajuste en dB
    rango_db: float      # nivel inicial del decaimiento sobre el ruido
    valido: bool
    motivo: str = ""


def karjalainen(e: np.ndarray, fs: int, T_ini: float | None = None, trama_s: float = 0.005,
                inicio_db: float = -5.0) -> AjusteKarjalainen:
    """T60 por ajuste no lineal del modelo E(t) = A·exp(−13,82·t/T) + N a la
    envolvente de energía (Karjalainen, Antsalo, Mäkivirta, Peltonen y Välimäki,
    JAES 2002), como en la referencia del ACE Challenge (Eaton et al. 2016).

    A diferencia de la integral de Schroeder, no hace falta cortar la respuesta:
    el ruido de fondo es un parámetro del modelo. La envolvente se toma en tramas
    de ``trama_s`` y el ajuste se hace en dB (mínimos cuadrados con
    ``scipy.optimize.least_squares``) desde que la envolvente cae ``inicio_db``
    por debajo de su máximo (fuera queda el sonido directo) hasta el final.
    Implementación propia a partir de la descripción publicada del método.
    """
    from scipy.optimize import least_squares

    n = max(1, int(trama_s * fs))
    v, tc = _medias_por_intervalo(np.asarray(e, float), n)
    if len(v) < 8 or v.max() <= 0:
        return AjusteKarjalainen(np.nan, np.nan, np.nan, np.nan, False, "respuesta demasiado corta")
    v, tc = v[v > 0], tc[v > 0]   # tramas de relleno a cero (no son ruido medido)
    L = _db(v / v.max())
    i0 = int(np.argmax(L <= inicio_db)) if np.any(L <= inicio_db) else 0
    i0 = max(i0, int(np.argmax(L)))
    t = (tc[i0:] - tc[i0]) / fs
    y = L[i0:]
    if len(y) < 6:
        return AjusteKarjalainen(np.nan, np.nan, np.nan, np.nan, False, "pocos puntos tras el directo")
    ruido0 = float(np.mean(y[-max(len(y) // 10, 1):]))
    T0 = T_ini if T_ini and np.isfinite(T_ini) and T_ini > 0 else max(t[-1] / 3, 0.05)

    def modelo(p, t):
        a, logT, nn = p
        return 10 * np.log10(10 ** (a / 10) * np.exp(-13.8155 * t / np.exp(logT)) + 10 ** (nn / 10))

    try:
        r = least_squares(lambda p: modelo(p, t) - y, x0=[y[0], np.log(T0), ruido0],
                          bounds=([y[0] - 20, np.log(0.01), -200], [y[0] + 20, np.log(30.0), 0]),
                          loss="soft_l1", f_scale=1.0)
    except ValueError as ex:
        return AjusteKarjalainen(np.nan, np.nan, np.nan, np.nan, False, str(ex))
    a, logT, nn = r.x
    T = float(np.exp(logT))
    res = float(np.sqrt(np.mean((modelo(r.x, t) - y) ** 2)))
    rango = float(a - nn)
    ok, motivo = r.success, "" if r.success else "el ajuste no converge"
    if ok and rango < 20:
        ok, motivo = False, f"solo {rango:.0f} dB de decaimiento sobre el ruido (< 20 dB)"
    return AjusteKarjalainen(T, float(nn), res, rango, ok, motivo)


# ---------------------------------------------------------------- resultados
@dataclass
class Banda:
    fc: float
    EDT: float = np.nan
    T20: float = np.nan
    T30: float = np.nan
    xi_T20: float = np.nan
    xi_T30: float = np.nan
    curvatura: float = np.nan     # C = 100 (T30/T20 − 1), %
    C50: float = np.nan
    C80: float = np.nan
    D50: float = np.nan
    Ts_ms: float = np.nan
    DRR: float = np.nan
    rango_dinamico_db: float = np.nan
    T_karj: float = np.nan        # T60 por Karjalainen et al. (2002)
    residuo_karj_db: float = np.nan
    t1_s: float = np.nan
    avisos: list[str] = field(default_factory=list)


def _energias(e: np.ndarray, fs: int, t1: int, C: float, delta_directo: float):
    n50, n80 = int(0.05 * fs), int(0.08 * fs)
    total = e[:t1].sum() + C
    temprana50 = e[:n50].sum()
    temprana80 = e[:n80].sum()
    C50 = 10 * np.log10(temprana50 / max(total - temprana50, 1e-30))
    C80 = 10 * np.log10(temprana80 / max(total - temprana80, 1e-30))
    D50 = temprana50 / total
    t = np.arange(t1) / fs
    Ts = (np.sum(t * e[:t1])) / total  # cola compensada ignorada en el momento (pequeña)
    return C50, C80, D50, Ts


def analizar(h: np.ndarray, fs: int, bandas=BANDAS_OCTAVA, delta_directo: float = 0.0025,
             t0: int | None = None, pre_directo: float = 0.0025, fraccion: int = 1) -> list[Banda]:
    """Calcula todos los parámetros por banda para una RIR.

    ``fraccion`` = 1 (octavas) o 3 (tercios). Una banda con fc = 0 es la
    respuesta sin filtrar (banda ancha)."""
    h = np.asarray(h, dtype=float)
    # relleno para que el filtrado de fase cero no refleje el directo en el borde
    relleno = int(0.1 * fs)
    h = np.concatenate([np.zeros(relleno), h, np.zeros(relleno)])
    if t0 is None:
        t0 = inicio_directo(h)
    else:
        t0 = t0 + relleno
    nd = int(round(delta_directo * fs))
    npre = int(round(pre_directo * fs))
    res = []
    for fc in bandas:
        b = Banda(fc)
        hb = filtrar_octava(h, fs, fc, fraccion=fraccion)
        e_full = hb ** 2
        e = e_full[t0:]
        lb = lundeby(e, fs)
        b.t1_s = lb.t1 / fs
        # rango dinámico: máximo de la energía media en 10 ms frente al ruido de Lundeby
        v10, _ = _medias_por_intervalo(e / max(e.max(), 1e-300), max(1, int(0.01 * fs)))
        b.rango_dinamico_db = float(_db(v10.max()) - lb.ruido_db)
        edc = curva_decaimiento(e, lb.t1, lb.C)
        edt = ajustar(edc, fs, 0.0, -10.0)
        t20 = ajustar(edc, fs, -5.0, -25.0)
        t30 = ajustar(edc, fs, -5.0, -35.0)
        b.EDT, b.T20, b.T30 = edt.T, t20.T, t30.T
        b.xi_T20, b.xi_T30 = t20.xi, t30.xi
        for nombre, aj in (("EDT", edt), ("T20", t20), ("T30", t30)):
            if not aj.valido:
                b.avisos.append(f"{nombre}: {aj.motivo}")
        kj = karjalainen(e[: max(len(e) - relleno, 1)], fs,   # sin el relleno de ceros final
                         T_ini=t20.T if np.isfinite(t20.T) else edt.T)
        b.T_karj = kj.T if kj.valido else np.nan
        b.residuo_karj_db = kj.residuo_db
        if not kj.valido:
            b.avisos.append(f"Karjalainen: {kj.motivo}")
        if np.isfinite(b.T20) and np.isfinite(b.T30):
            b.curvatura = 100 * (b.T30 / b.T20 - 1)
        # criterios de validez
        if b.rango_dinamico_db < 35:
            b.avisos.append(f"rango dinámico {b.rango_dinamico_db:.1f} dB < 35 dB: T20 no válido (ISO 3382-2 §5.3.2)")
            b.T20 = np.nan
        if b.rango_dinamico_db < 45:
            b.avisos.append(f"rango dinámico {b.rango_dinamico_db:.1f} dB < 45 dB: T30 no válido")
            b.T30 = np.nan
        Tref = b.T20 if np.isfinite(b.T20) else b.EDT
        if fc > 0 and np.isfinite(Tref) and ancho_banda(fc, fraccion) * Tref <= 16:
            b.avisos.append(f"B·T = {ancho_banda(fc, fraccion) * Tref:.1f} ≤ 16: el filtro puede sesgar el "
                            "decaimiento (ISO 3382-2 §7.3)")
        for nombre, xi in (("T20", b.xi_T20), ("T30", b.xi_T30)):
            if np.isfinite(xi) and xi > 10:
                b.avisos.append(f"ξ({nombre}) = {xi:.1f} ‰ > 10 ‰: decaimiento no lineal (anexo B)")
        if np.isfinite(b.curvatura) and abs(b.curvatura) > 10:
            b.avisos.append(f"curvatura C = {b.curvatura:.1f} % > 10 %: decaimiento doble (anexo B)")
        # energía
        b.C50, b.C80, b.D50, Ts = _energias(e, fs, lb.t1, lb.C, delta_directo)
        b.Ts_ms = 1000 * Ts
        # DRR: directo en [t_pico − Δ, t_pico + Δ] sobre la banda ancha alineada
        ipk = t0 + int(np.argmax(np.abs(h[t0:t0 + int(0.005 * fs) + 1])))
        d0, d1 = max(ipk - nd, 0), ipk + nd
        directo = e_full[d0:d1].sum()
        reverb = e_full[d1:t0 + lb.t1].sum() + lb.C
        b.DRR = 10 * np.log10(directo / max(reverb, 1e-30))
        res.append(b)
    return res


def analizar_banda_ancha(h: np.ndarray, fs: int, **kw) -> Banda:
    """Parámetros de la respuesta sin filtrar (T60 «fullband» de la estimación ciega)."""
    return analizar(h, fs, bandas=(0.0,), **kw)[0]


def analizar_tercios(h: np.ndarray, fs: int, bandas=None, **kw) -> list[Banda]:
    from . import BANDAS_TERCIO

    return analizar(h, fs, bandas=bandas or BANDAS_TERCIO, fraccion=3, **kw)


def a_diccionario(bandas: list[Banda]) -> dict:
    return {f"{int(b.fc)}": {k: (None if isinstance(v, float) and not np.isfinite(v) else v)
                             for k, v in asdict(b).items()} for b in bandas}


def valor_unico(bandas: list[Banda], param: str, fcs=(500.0, 1000.0)) -> float:
    """Promedio aritmético en 500–1000 Hz (ISO 3382-1 §9.1 y tabla A.1)."""
    v = [getattr(b, param) for b in bandas if b.fc in fcs]
    return float(np.nanmean(v)) if v else np.nan


# JND de ISO 3382-1 tabla A.1 (criterios de aceptación de la simulación)
JND = {"EDT": ("rel", 0.05), "T20": ("rel", 0.05), "T30": ("rel", 0.05),
       "C50": ("abs", 1.0), "C80": ("abs", 1.0), "D50": ("abs", 0.05),
       "Ts_ms": ("abs", 10.0)}


def diferencias_en_jnd(medida: list[Banda], simulada: list[Banda]) -> dict:
    """Diferencia simulada − medida expresada en JND por banda y parámetro."""
    out = {}
    for bm, bs in zip(medida, simulada):
        fila = {}
        for p, (tipo, j) in JND.items():
            m, s = getattr(bm, p), getattr(bs, p)
            if np.isfinite(m) and np.isfinite(s):
                fila[p] = ((s - m) / m / j) if tipo == "rel" else ((s - m) / j)
        out[int(bm.fc)] = fila
    return out
