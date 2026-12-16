"""Promediado espacial e informe de ensayo (ISO 3382-2 §8 y §9; ISO 3382-1 §9).

* T por banda: media aritmética de las combinaciones independientes y
  desviación típica espacial (§8 a).
* Incertidumbre nominal por la ec. (A.4) con n = 10 (respuesta impulsiva).
* EDT, C50, C80, D50, Ts y DRR: solo por posición. ISO 3382-1 A.5 pide no
  promediarlos sobre todas las posiciones porque describen condiciones
  locales. La media y σ que calcula ``promediar`` son internas (para VAP-SIM)
  y no salen en la tabla de resultados del recinto.
* El informe incluye los puntos a)–o) de ISO 3382-2 §9.2.
"""

from __future__ import annotations

import datetime as dt

import numpy as np

from .planificacion import incertidumbre_relativa

PARAMS = ["EDT", "T20", "T30", "T_karj", "C50", "C80", "D50", "Ts_ms", "DRR"]


def promediar(resultados: dict[str, dict], fraccion: int = 1) -> dict:
    """``resultados``: {combinación: salida de iso3382.a_diccionario}. Devuelve media, σ y N por banda.

    ``fraccion``: 1 octavas, 3 tercios (para el ancho de banda de la ec. A.4). En la
    banda ancha (fc = 0) la ec. A.4 no se aplica."""
    bandas = sorted({int(b) for r in resultados.values() for b in r}, key=int)
    out = {}
    for fc in bandas:
        fila = {}
        for p in PARAMS:
            v = np.array([r[str(fc)][p] for r in resultados.values()   # .get: cachés antiguas sin T_karj
                          if str(fc) in r and r[str(fc)].get(p) is not None], float)
            v = v[np.isfinite(v)]
            fila[p] = {"media": float(v.mean()) if len(v) else None,
                       "sigma": float(v.std(ddof=1)) if len(v) > 1 else None, "N": int(len(v))}
        for p, rango in (("T20", 20), ("T30", 30)):
            m, N = fila[p]["media"], fila[p]["N"]
            fila[p]["u_rel_iso"] = (float(incertidumbre_relativa(m, fc, N, rango, fraccion=fraccion))
                                    if m and N and fc > 0 else None)
        out[fc] = fila
    return out


def _fmt(x, nd=2):
    return "—" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{nd}f}"


def tabla_markdown(prom: dict, params=("T20", "T30")) -> str:
    """Tabla del recinto (ISO 3382-2 §9.1): solo tiempos de reverberación, media espacial ± σ."""
    bandas = list(prom)
    cab = "| Parámetro | " + " | ".join("Banda ancha" if int(b) == 0 else f"{b} Hz" for b in bandas) + " |\n"
    cab += "|---|" + "---|" * len(bandas) + "\n"
    filas = []
    for p in params:
        filas.append(f"| {p} | " + " | ".join(
            _fmt(prom[b][p]["media"], 3 if p.startswith(("T", "E")) and p != "Ts_ms" else 2)
            + (f" ± {_fmt(prom[b][p]['sigma'], 3)}" if prom[b][p]["sigma"] is not None else "")
            for b in bandas) + " |")
    filas.append("| u(T20)/T20 ISO A.4 | " + " | ".join(
        _fmt(100 * prom[b]["T20"]["u_rel_iso"], 1) + " %" if prom[b]["T20"]["u_rel_iso"] else "—"
        for b in bandas) + " |")
    return cab + "\n".join(filas) + "\n"


def grafica_T(prom: dict, ruta_png: str, param: str = "T20") -> None:
    """Gráfica según §9.1: frecuencia en escala log, T lineal desde 0, puntos unidos por rectas."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f = np.array(list(prom), float)
    m = np.array([prom[b][param]["media"] or np.nan for b in prom], float)
    s = np.array([prom[b][param]["sigma"] or 0 for b in prom], float)
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.errorbar(f, m, yerr=s, marker="o", capsize=3)
    ax.set_xscale("log")
    ax.set_xticks(f)
    ax.set_xticklabels([f"{int(x)}" for x in f])
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Frecuencia central de banda de octava (Hz)")
    ax.set_ylabel(f"{param} (s)")
    ax.set_title(f"Tiempo de reverberación {param} (media espacial ± σ)")
    ax.grid(True, which="both", alpha=0.3)
    fig.tight_layout()
    fig.savefig(ruta_png, dpi=150)
    plt.close(fig)


PARAMS_LOCALES = (("EDT", "s", 3), ("C50", "dB", 1), ("C80", "dB", 1), ("D50", "", 2),
                  ("Ts_ms", "ms", 0), ("DRR", "dB", 1))


def tabla_por_posicion(por_posicion: dict[str, dict]) -> str:
    """Una tabla por parámetro local (ISO 3382-1 A.5): filas = combinación, columnas = bandas."""
    if not por_posicion:
        return ""
    bandas = list(next(iter(por_posicion.values())))
    out = []
    for p, u, nd in PARAMS_LOCALES:
        out.append(f"**{p}**" + (f" ({u})" if u else ""))
        out.append("")
        out.append("| Fuente–micrófono | " + " | ".join(f"{b} Hz" for b in bandas) + " |")
        out.append("|---|" + "---|" * len(bandas))
        for comb, res in por_posicion.items():
            out.append(f"| {comb} | " + " | ".join(_fmt(res.get(b, {}).get(p), nd) for b in bandas) + " |")
        out.append("")
    return "\n".join(out)


def informe_markdown(sala: dict, sesion: dict, plan: dict, prom: dict,
                     por_posicion: dict[str, dict], ruta_png: str | None = None) -> str:
    """Informe con los apartados a)–o) de ISO 3382-2 §9.2."""
    hoy = dt.date.today().isoformat()
    metodo = plan.get("metodo", "ingenieria")
    lineas = [
        f"# Informe de medida acústica — {sala.get('nombre', '')}",
        "",
        "**a)** Medidas realizadas según UNE-EN ISO 3382-2:2008 (+ Erratum V2:2009, "
        "ISO 3382-2:2008/Cor.1:2009), método de la respuesta impulsiva integrada; "
        "parámetros adicionales según UNE-EN ISO 3382-1:2010, anexo A. "
        "Desviaciones respecto a la norma: ver apartado final.",
        f"**b)** Recinto: {sala.get('nombre', '')}, {sala.get('ubicacion', '')}.",
        f"**c)** Plano a escala: {sala.get('plano', '(adjuntar plano)')}.",
        f"**d)** Volumen: {sala.get('volumen_m3', '—')} m³ "
        f"({sala.get('largo')} × {sala.get('ancho')} × {sala.get('alto')} m).",
        f"**e)** Estado: {sala.get('estado', '')}; personas presentes: {sesion.get('personas_en_sala', 0)}.",
        f"**f)** Temperatura {sesion.get('temperatura_c', '—')} °C, humedad {sesion.get('humedad_pct', '—')} % "
        "(obligatorio solo en precisión; se anota siempre).",
        f"**g)** Fuente: {sesion.get('fuente', 'dodecaedro B&K 4296 + amplificador')}.",
        f"**h)** Señal: barrido senoidal exponencial sincronizado {sesion.get('senal', '')}.",
        f"**i)** Grado de precisión: **{metodo}**; {len(plan.get('combinaciones', []))} combinaciones "
        f"fuente-micrófono; fuentes {plan.get('fuentes')}; micrófonos {plan.get('microfonos')}.",
        f"**j)** Equipo: {sesion.get('equipos', '')}.",
        "**k)** Evaluación de las curvas: recta de mínimos cuadrados (anexo C) sobre la curva de "
        "Schroeder con corte y corrección de Lundeby (ISO 3382-1 §5.3.3).",
        "**l)** Promedio en cada posición (§5.2.2): en cada toma, promediado síncrono de los 4 barridos "
        "después de corregir la deriva de reloj y alinear por el directo. Se ha verificado en cada toma que "
        "el promediado no altera la respuesta (§5.3.2): EDT, T20 y T30 de la media a ≤ 1 JND (5 %) de la "
        "media de los barridos por separado, y energía de los primeros 80 ms a ≤ 0,5 dB, en cada octava de "
        "125 Hz a 4 kHz. Las tomas repetidas y las orientaciones de la fuente se combinan con la media "
        "aritmética de los tiempos de reverberación individuales (§5.2.2, primera opción; ISO 3382-1 A.4).",
        "**m)** Promedio espacial: media aritmética de los tiempos de reverberación de todas las "
        "combinaciones fuente–micrófono independientes, con su desviación típica (§8 a). EDT, C50, C80, "
        "D50, Ts y DRR no se promedian en el recinto (ISO 3382-1 A.5): se dan por posición.",
        "**n)** Resultados:",
        "",
        tabla_markdown(prom),
    ]
    if ruta_png:
        lineas += [f"![T20]({ruta_png})", ""]
    lineas += ["### Resultados por posición (ISO 3382-1 A.5: condiciones locales, sin promediar)", "",
               tabla_por_posicion(por_posicion), ""]
    lineas += [
        f"**o)** Fecha: {sesion.get('fecha', hoy)}. Organismo: {sesion.get('organismo', 'Universidad de Zaragoza — TFG')}.",
        "",
        "### Desviaciones y notas",
        "",
        "- Micrófono OmniMic (USB, calibración de fábrica por número de serie): cumple ISO 3382-2 "
        "§4.2.2 (micrófono omnidireccional pequeño), pero no está declarado como sonómetro de tipo 1 "
        "IEC 61672-1 que exige ISO 3382-1 §4.2.2.2 para los parámetros del anexo A.",
        "- Banda de 8 kHz: calculada para VAP-SIM, fuera del alcance de ISO 3382 (dodecaedro no "
        "omnidireccional por encima de 4 kHz).",
    ]
    for d in sesion.get("desviaciones", []):
        lineas.append(f"- {d}")
    return "\n".join(lineas) + "\n"
