# Hoja 0 · Sesión de prueba (antes de las medidas reales)

Sesión: S90  Fecha: ______  Operador/a: ______  Versión (`git log -1 --oneline`): ______

Objetivo: comprobar que toda la cadena funciona en el laboratorio, medir cuánto tarda cada toma y
recoger datos reales para fijar el umbral de coherencia (provisional: γ² ≥ 0,999). **Nada de esta
sesión entra en los resultados del TFG.** Todo lo raro se apunta en *Incidencias* de la toma.

## 1. Antes de ir (en casa o en el PC del laboratorio)
- [ ] `git pull` en la carpeta `BANCO_MEDIDAS_V2`, rama `main`
- [ ] `pip install -r requirements.txt`
- [ ] `python -m pytest -q` → 62 passed, 1 skipped (si falla algo, no seguir: pasar el error)
- [ ] `streamlit run app/laboratorio.py` arranca y aparecen 9 pasos (incluida la 5b)
- [ ] Ensayo completo en **modo simulado** con la sesión `S99` («Práctica»): plan, señal, calibración, 3 tomas A1, pestaña 5b, resultados
- [ ] Hojas 1, 2 y 3 impresas (pestaña Protocolo) y esta hoja 0

## 2. Material
- [ ] OmniMic V2 + cable USB (y alargador USB si hace falta)
- [ ] Calibrador 94 dB/1 kHz con adaptador, **o** sonómetro / SPL Meter de OmniMic para la calibración cruzada
- [ ] Medidor láser, cinta métrica, cinta de carrocero, plomada
- [ ] Termohigrómetro
- [ ] Trípodes (micrófono y fuente pequeña)
- [ ] Dodecaedro + amplificador + cables; interfaz de audio de salida
- [ ] Dispositivo(s) bajo prueba (móvil/portátil/altavoz) con cargador y cable
- [ ] Portátil auxiliar para las pruebas de «solo grabar» y C1
- [ ] Protectores auditivos
- [ ] Pendrive / disco para la copia de `datos/`

## 3. Windows y cadena
- [ ] OmniMic V2: 2 canales, 48000 Hz («Calidad DVD») en el puerto USB que se usa
- [ ] Salida (interfaz) también a 48000 Hz; «mejoras de audio» desactivadas en entrada y salida
- [ ] Modo exclusivo permitido en los dos dispositivos (Sonido › Propiedades › Opciones avanzadas)
- [ ] Privacidad › Micrófono: permitido para aplicaciones de escritorio
- [ ] Software de OmniMic **cerrado** antes de grabar desde el programa
- [ ] Suspensión selectiva de USB desactivada; cerrados Teams, navegador con vídeo, etc.

## 4. Programa: sesión de prueba
- [ ] Pestaña 1: crear `S90`, descripción «Prueba de funcionamiento»; dimensiones medidas, T estimado, temperatura y humedad iniciales, equipos
- [ ] Pestaña 2: plan (método de control basta para la prueba); **Guardar plan** cuando diga «cumple»; marcar en el suelo con cinta una posición de fuente y una de micrófono (±5 cm)
- [ ] Pestaña 3: señal de medida generada; comprobar duración (≈ 54 s)
- [ ] Pestaña 4: selector de dispositivos → OmniMic en *Entrada* (versión [Windows WASAPI]) y la interfaz en *Salida*; **Modo simulado desactivado**

## 5. Calibración y nivel
- [ ] Sensibilidad: **Grabar 10 s de referencia** (calibrador o calibración cruzada) → anotar dBFS/Pa: ______
- [ ] **Grabar ruido de fondo** (30 s, sala en silencio) → anotar nivel global: ______
- [ ] Toma de ajuste: pico entre −12 y −6 dBFS sin recorte → ganancia del amplificador anotada: ______
- [ ] **Desde aquí no se toca la ganancia de entrada ni la del amplificador**

## 6. Verificación de la cadena (1 toma A1 buena)
- [ ] La toma termina sin error y sale en verde (Válida) o ámbar (Revisar, ver por qué)
- [ ] Deriva (ppm) plausible y constante → ppm: ______ (tarjeta+OmniMic suele ser < 100 ppm)
- [ ] Pestaña 5b: error del marcador central < 0,5 muestras; desfases tras alinear ≈ 0
- [ ] Pestaña 5b: γ² y SNR coherente por banda → γ² mínima: ______  SNR coherente / SNR ruido parecidas
- [ ] Diagnóstico de la 5b sin avisos; RIR limpia (sonido directo claro, sin ecos raros antes de él)
- [ ] Armónicos 2.º–5.º ≤ −40 dB
- [ ] T20 por bandas coherente con el T estimado de la pestaña 1
- [ ] Tiempo real por toma (de colocar a resultado): ______ s

## 7. Repetibilidad
- [ ] 3 tomas seguidas en la **misma** posición (t1, t2, t3) sin mover nada
- [ ] Pestaña 5b › repetibilidad entre tomas: diferencias < 0,5 dB y < 1 JND → máx. ΔT20: ______
- [ ] Recolocar el micrófono (quitar y volver a poner en la marca) y 1 toma más → ΔT20 / ΔEDT / ΔD50: ______

## 8. Perturbaciones controladas (para calibrar el umbral de coherencia)
Una toma por fila, misma posición, apuntando en *Incidencias* lo que se hizo. Anotar γ² mínima,
estado y diagnóstico de la 5b.

| # | Condición | γ² mín. | Estado | Diagnóstico 5b |
|---|-----------|---------|--------|----------------|
| 1–5 | Silencio, nadie se mueve (5 tomas de referencia) | | | |
| 6 | Una persona camina por la sala durante la toma | | | |
| 7 | Puerta abierta / climatización encendida | | | |
| 8 | Alguien habla en voz normal durante un barrido | | | |
| 9 | Amplificador +6 dB (vigilar recorte y armónicos) — **volver al nivel anotado después** | | | |
| 10 | Sin modo exclusivo (o versión MME del dispositivo) | | | |

- [ ] Las tomas 1–5 salen Válidas; las perturbadas bajan γ² o salen en Revisar/Repetir
- [ ] Umbral propuesto a la vista de los datos: γ² ≥ ______

## 9. Otras rutas del programa
- [ ] **Solo grabar** (medida B o D, *Quién reproduce* = dispositivo): copiar `medida_v1.wav` al portátil/móvil, pulsar ▶ Medir y play en < 5 s → la toma se procesa; ppm del dispositivo: ______
- [ ] **C1** (importar): grabar la señal con el micrófono del portátil/móvil, pasar el WAV al PC e importarlo en la pestaña 5 → se procesa (remuestreo si no es 48 kHz)
- [ ] **V1** (voz): crear el archivo de voz en la pestaña 3, reproducirlo y comprobar que se guarda el `.voz.wav`
- [ ] **Software de OmniMic**: una medida de IR, exportar WAV y ETC, importar en la pestaña 6; comparar T20 con el del programa → diferencia: ______
- [ ] Pestaña 7: **Procesar todas las tomas**, tabla, gráfica e informe se generan sin error

## 10. Al terminar
- [ ] Temperatura y humedad finales en la pestaña 1
- [ ] Copia de `datos/S90` al pendrive (no se sube a git)
- [ ] Apuntar problemas de la interfaz (botones confusos, errores, tiempos) para corregir antes de las medidas reales
- [ ] Si hubo un traceback: texto completo + `git log -1`

## Listo para las medidas reales si…
- [ ] Las tomas en silencio salen Válidas de forma repetible (≥ 3 de 3)
- [ ] Deriva constante y marcador central < 0,5 muestras en todas
- [ ] Repetibilidad entre tomas < 0,5 dB / < 1 JND
- [ ] Rango dinámico ≥ 45 dB de 250 Hz a 4 kHz con el nivel elegido
- [ ] Umbral de coherencia fijado con los datos de la tabla del apartado 8
- [ ] Solo grabar, C1 e importación de OmniMic funcionan
- [ ] Tiempo por toma conocido → plan de la sesión real ajustado (n.º de tomas que caben)
