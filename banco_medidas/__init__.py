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

BANDAS_TERCIO = (100.0, 125.0, 160.0, 200.0, 250.0, 315.0, 400.0, 500.0, 630.0, 800.0, 1000.0,
                 1250.0, 1600.0, 2000.0, 2500.0, 3150.0, 4000.0, 5000.0, 6300.0, 8000.0)
"""Tercios de octava 100 Hz–8 kHz. ISO 3382-2 los admite (100 Hz–5 kHz en ingeniería
y precisión); la estimación ciega de T60 suele evaluarse en tercios (ACE Challenge)."""

BANDA_ANCHA = 0.0
"""fc = 0 indica la respuesta sin filtrar (banda ancha, «fullband» en la literatura de
estimación ciega: Eaton et al. 2016; Gamper y Tashev 2018; Löllmann et al. 2010)."""
