"""Planificación de posiciones e incertidumbre según ISO 3382-2:2008 + Cor.1:2009.

* Tabla 1 (corregida por Cor.1:2009 en el método de control).
* Distancias: d_min = 2·sqrt(V/(c·T̂)) (ec. 1), micrófonos separados ≥ λ/2
  (≈ 2 m), a ≥ λ/4 (≈ 1 m) de cualquier superficie, sin simetrías.
* Incertidumbre del método de la respuesta impulsiva integrada (§7.2 y
  anexo A): ec. (A.4) con n = 10.
* Estimaciones previas de la sala (Sabine, Eyring, distancia crítica,
  frecuencia de Schroeder) del documento VAP-SIM, sección 4.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np

from .filtros import ancho_banda

# ------------------------------------------------------------------ tabla 1
METODOS = {
    # combinaciones, fuentes, micrófonos, decrecimientos por posición (ruido interrumpido)
    "control":   {"combinaciones": 2,  "fuentes": 1, "microfonos": 2, "decrecimientos": 1,
                  "precision_octava": 0.10, "bandas": (250, 500, 1000, 2000)},
    "ingenieria": {"combinaciones": 6,  "fuentes": 2, "microfonos": 2, "decrecimientos": 2,
                   "precision_octava": 0.05, "bandas": (125, 250, 500, 1000, 2000, 4000)},
    "precision": {"combinaciones": 12, "fuentes": 2, "microfonos": 3, "decrecimientos": 3,
                  "precision_octava": 0.025, "bandas": (125, 250, 500, 1000, 2000, 4000)},
}
"""ISO 3382-2 tabla 1 y §4.3. El método de control queda con ≥ 1 fuente y ≥ 2
combinaciones según el Cor.1:2009 (el texto original de §4.3.2 pedía 2 fuentes
y 6 combinaciones). Con la respuesta impulsiva integrada no hacen falta
decrecimientos repetidos (§7.2)."""


def velocidad_sonido(temp_c: float) -> float:
    return 331.3 + 0.606 * temp_c


def d_min(V: float, T_est: float, temp_c: float = 20.0) -> float:
    """Distancia mínima fuente-micrófono, ISO 3382-2 ec. (1)."""
    return 2.0 * np.sqrt(V / (velocidad_sonido(temp_c) * T_est))


def sabine(V: float, S_alpha: float, m: float = 0.0) -> float:
    return 0.161 * V / (S_alpha + 4 * m * V)


def eyring(V: float, S: float, alpha_media: float, m: float = 0.0) -> float:
    return 0.161 * V / (-S * np.log(1 - alpha_media) + 4 * m * V)


def distancia_critica(V: float, T: float, gamma: float = 1.0) -> float:
    return 0.057 * np.sqrt(gamma * V / T)


def frecuencia_schroeder(V: float, T: float) -> float:
    return 2000.0 * np.sqrt(T / V)


# ------------------------------------------------------------ incertidumbre
G_H = {10: (1.75, {3: 2.67, 5: 3.32, 10: 3.87}),
       20: (0.88, {3: 1.72, 5: 1.90, 10: 2.04}),
       30: (0.55, {3: 1.42, 5: 1.52, 10: 1.59})}
"""ISO 3382-2 tabla A.1: G (como fracción) y H según el rango y γ = T/Tdet."""


def incertidumbre_relativa(T: float, fc: float, N: int, rango_db: int = 20,
                           n: int = 10, gamma: int = 5, fraccion: int = 1) -> float:
    """σ(T)/T por la ec. (A.4). Con respuesta impulsiva integrada, n = 10 (§7.2)."""
    G, Hs = G_H[rango_db]
    H = Hs[gamma]
    B = ancho_banda(fc, fraccion)
    return G * np.sqrt((1 + H / n) / (N * B * T))


def combinaciones_necesarias(T: float, fc: float, objetivo: float, rango_db: int = 20,
                             n: int = 10) -> int:
    """N mínimo para que σ(T)/T ≤ objetivo en la banda fc."""
    G, Hs = G_H[rango_db]
    B = ancho_banda(fc)
    return int(np.ceil(G ** 2 * (1 + Hs[5] / n) / (B * T * objetivo ** 2)))


# ------------------------------------------------------------ posiciones
@dataclass
class Sala:
    nombre: str
    largo: float   # x
    ancho: float   # y
    alto: float    # z
    T_est: float = 0.5
    temp_c: float = 20.0

    @property
    def V(self) -> float:
        return self.largo * self.ancho * self.alto


@dataclass
class Plan:
    sala: Sala
    fuentes: dict[str, tuple[float, float, float]]
    microfonos: dict[str, tuple[float, float, float]]
    metodo: str = "ingenieria"
    excluir: list[tuple[str, str]] = field(default_factory=list)

    @property
    def combinaciones(self) -> list[tuple[str, str]]:
        return [(f, m) for f in self.fuentes for m in self.microfonos
                if (f, m) not in self.excluir]


def _dist(a, b) -> float:
    return float(np.linalg.norm(np.subtract(a, b)))


def _dist_superficie(p, sala: Sala) -> float:
    x, y, z = p
    return min(x, sala.largo - x, y, sala.ancho - y, z, sala.alto - z)


def verificar_plan(plan: Plan) -> dict:
    """Comprueba el plan frente a ISO 3382-2 §4.3 y devuelve errores y avisos."""
    s = plan.sala
    req = METODOS[plan.metodo]
    err, av = [], []
    dmin = d_min(s.V, s.T_est, s.temp_c)
    if len(plan.fuentes) < req["fuentes"]:
        err.append(f"{plan.metodo}: hacen falta ≥ {req['fuentes']} posiciones de fuente (tabla 1)")
    if len(plan.microfonos) < req["microfonos"]:
        err.append(f"{plan.metodo}: hacen falta ≥ {req['microfonos']} posiciones de micrófono (tabla 1)")
    if len(plan.combinaciones) < req["combinaciones"]:
        err.append(f"{plan.metodo}: hacen falta ≥ {req['combinaciones']} combinaciones independientes "
                   f"(hay {len(plan.combinaciones)})")
    for f, m in plan.combinaciones:
        d = _dist(plan.fuentes[f], plan.microfonos[m])
        if d < dmin:
            err.append(f"{f}-{m}: distancia {d:.2f} m < d_min = {dmin:.2f} m (ec. 1)")
    for (a, pa), (b, pb) in itertools.combinations(plan.microfonos.items(), 2):
        d = _dist(pa, pb)
        if d < 2.0:
            av.append(f"{a}-{b}: separación {d:.2f} m < 2 m (λ/2); posiciones no independientes")
    for nombre, p in {**plan.microfonos}.items():
        ds = _dist_superficie(p, s)
        if ds < 1.0:
            av.append(f"{nombre}: a {ds:.2f} m de la superficie más cercana (< 1 m, λ/4)")
        if any(c < 0 for c in p) or p[0] > s.largo or p[1] > s.ancho or p[2] > s.alto:
            err.append(f"{nombre}: fuera de la sala")
    for nombre, p in plan.fuentes.items():
        if abs(p[2] - 1.5) > 0.05:
            av.append(f"{nombre}: centro acústico a {p[2]:.2f} m (ISO 3382-1 §4.3 recomienda 1,5 m)")
    for nombre, p in plan.microfonos.items():
        if abs(p[2] - 1.2) > 0.05:
            av.append(f"{nombre}: altura {p[2]:.2f} m (ISO 3382-1 recomienda 1,2 m, oído sentado)")
    # simetrías respecto a los planos medios de la sala
    cx, cy = s.largo / 2, s.ancho / 2
    for nombre, p in plan.microfonos.items():
        if abs(p[0] - cx) < 0.1 or abs(p[1] - cy) < 0.1:
            av.append(f"{nombre}: sobre un plano de simetría de la sala (evitar posiciones simétricas)")
    for (a, pa), (b, pb) in itertools.combinations(plan.microfonos.items(), 2):
        if (abs(pa[0] + pb[0] - 2 * cx) < 0.1 and abs(pa[1] - pb[1]) < 0.1) or \
           (abs(pa[1] + pb[1] - 2 * cy) < 0.1 and abs(pa[0] - pb[0]) < 0.1):
            av.append(f"{a} y {b} son simétricas respecto a la sala")
    return {"d_min": dmin, "errores": err, "avisos": av, "cumple": not err,
            "combinaciones": plan.combinaciones}


def sugerir_microfonos(sala: Sala, fuentes: dict[str, tuple[float, float, float]],
                       n: int, altura: float = 1.2, paso: float = 0.1,
                       margen_pared: float = 1.0, sep: float = 2.0) -> dict[str, tuple]:
    """Búsqueda voraz de n posiciones que cumplan d_min, 1 m a paredes y 2 m entre sí.

    Si la sala es pequeña y no caben, relaja la separación hasta 1,5 m y lo avisa
    en el nombre (sufijo '*').
    """
    dmin = d_min(sala.V, sala.T_est, sala.temp_c)
    xs = np.arange(margen_pared, sala.largo - margen_pared + 1e-9, paso)
    ys = np.arange(margen_pared, sala.ancho - margen_pared + 1e-9, paso)
    cand = [(round(x, 2), round(y, 2), altura) for x in xs for y in ys
            if abs(x - sala.largo / 2) > 0.15 and abs(y - sala.ancho / 2) > 0.15]
    cand = [c for c in cand if all(_dist(c, f) >= dmin for f in fuentes.values())]
    for s in (sep, 1.75, 1.5):
        elegidos: list = []
        restantes = list(cand)
        while restantes and len(elegidos) < n:
            if not elegidos:
                # empezar por el más alejado de las fuentes
                c = max(restantes, key=lambda p: min(_dist(p, f) for f in fuentes.values()))
            else:
                c = max(restantes, key=lambda p: min(_dist(p, e) for e in elegidos))
            elegidos.append(c)
            restantes = [p for p in restantes if _dist(p, c) >= s]
        if len(elegidos) == n:
            marca = "" if s == sep else "*"
            return {f"M{i + 1}{marca}": p for i, p in enumerate(elegidos)}
    return {f"M{i + 1}*": p for i, p in enumerate(elegidos)}
