# Registro de cambios

Lo más reciente arriba. Cada entrada dice qué cambió en el código y en la documentación, y por qué.

## Guía, sesión de prueba y guion (commit fea37d4)

**Documentación**
- `docs/guia/guia_uso.tex` / `.pdf` (28 págs.): nueve pestañas (con la 5b), validación y estados
  Válida / Revisar / Repetir en «Qué hace ▶ Medir», archivos nuevos de la sesión (`.rirs.npy`,
  voz), tomas en Revisar incluidas en los resultados y sección nueva «Sesión de prueba».
- `docs/hojas_campo/00_sesion_prueba.md`: lista para la primera sesión con el equipo real
  (material, Windows, calibración, verificación de la cadena, repetibilidad, tabla de
  perturbaciones para fijar el umbral de coherencia, solo grabar, C1, V1, OmniMic, criterios de
  «listo para medir»).
- `docs/hojas_campo/01_preparacion_sesion.md`: armónicos 2.º a 5.º y revisión en la pestaña 5b.
- `docs/GUION_TUTOR.md`: guion de exposición, preguntas probables y chuleta de cifras.

## Validación: pruebas de aceptación, diagnóstico y gráficas (22c0a2c)

**Código**
- `calidad.py`: la comprobación de armónicos pasa del 2.º a los armónicos 2.º–5.º (una saturación
  simétrica solo da impares y pasaba como válida).
- `validacion.py`: diagnóstico reordenado (sin señal → sincronización → ruido o cambio en la sala);
  desfases medidos y tras alinear; errores de los marcadores; SNR de ruido por trozos de la cola
  (antes salía ≈ 5 dB alta por truncar en la FFT).
- `deconv.py`: `desfases()` y `alinear()` separados del promedio.
- `proyecto.py`: guarda las RIR de cada barrido (`.rirs.npy`) y compara tomas repetidas.
- `app/laboratorio.py`, pestaña 5b: coherencia con y sin alinear, SNR coherente y de ruido,
  marcadores, tabla de desfases, RIR y EDC por barrido, armónicos, repetibilidad entre tomas.
- `tests/test_aceptacion.py`: 10 escenarios sintéticos (buena, ruido, recorte, saturación, xrun,
  deriva, solo ruido, cambio de sala…) y una prueba de que la coherencia detecta lo que el nivel no.

**Documentación**
- `docs/VALIDACION.md`: tabla de pruebas de aceptación y fallos encontrados.

## Validación de la señal y calidad de la medida (92d10fd)

- `validacion.py` (nuevo): coherencia entre los 4 barridos (γ²), SNR coherente, SNR de ruido,
  recorte, sincronización y tres estados Válida / Revisar / Repetir.
- Pestaña 5b nueva y `docs/VALIDACION.md` con la especificación y los umbrales (γ² ≥ 0,999
  provisional).

## Anteriores

- `ca62555`, `d5ab9c4`: T60 en banda ancha, tercios de octava 100 Hz–8 kHz y método de
  Karjalainen (referencia para el estimador ciego de la fase 6).
- `faf9b26`: revisión con la bibliografía; imágenes de 2.º orden sin duplicados (Allen–Berkley) y
  nota de reproducibilidad de posiciones ±5 cm (Witew 2022).
- `ac36a9f`: posiciones extra, modo solo grabar, importación C1/C2 y medida de voz V1.
