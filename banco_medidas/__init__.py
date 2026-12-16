"""Banco de medidas del TFG (VAP-SIM).

Herramientas para generar la señal de medida, corregir la deriva de reloj,
deconvolucionar barridos exponenciales y calcular los parámetros de
ISO 3382-1:2009 / ISO 3382-2:2008 (+ Cor.1:2009) por bandas de octava.

El mismo código se usa para las respuestas medidas y para las simuladas, de
modo que las diferencias se deban a la sala, no al procesado.
"""

__version__ = "0.1.0"

BANDAS_OCTAVA = (125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0)
"""Bandas nominales del proyecto. ISO 3382 exige 125 Hz–4 kHz para los métodos
de ingeniería y precisión; 8 kHz se calcula porque VAP-SIM la usa, pero queda
fuera del alcance normativo (el dodecaedro deja de ser omnidireccional)."""

BANDAS_ISO = BANDAS_OCTAVA[:-1]
