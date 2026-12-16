# Protocolo de medida del banco VAP-SIM

**TFG:** Caracterización y virtualización de altavoces de dispositivos de consumo y estimación ciega de parámetros acústicos de salas (director: Eduardo Lleida).
**Versión del protocolo:** 1.0 (diciembre de 2026).

**Documentos de referencia**

| Ref. | Documento | Uso en este protocolo |
|---|---|---|
| [3382-1] | UNE-EN ISO 3382-1:2010 (ISO 3382-1:2009), *Recintos para espectáculos* | Integración de la RI, corrección de ruido, EDT, C50/C80, D50, Ts, directividad de la fuente (tabla 1), posiciones (A.4) |
| [3382-2] | UNE-EN ISO 3382-2:2008, *Tiempo de reverberación en recintos ordinarios* | Método principal: grados de precisión, posiciones, T20/T30, incertidumbre, informe |
| [Cor.1] | UNE-EN ISO 3382-2:2008 Erratum V2:2009 (ISO 3382-2:2008/Cor.1:2009) | Corrige el método de control (§4.3.2) y la figura A.2 |
| [VAP] | *Medida de respuestas al impulso de sala para validar VAP-SIM: teoría y procedimiento* (18/11/2026) | Medidas A–D, señal con marcadores, deriva de reloj, procesado |
| [TFG] | Propuesta de TFG (12/11/2026) | Fases 1–6, entregables |
| [OM] | Manual de OmniMic, software v6 (Dayton Audio 390-794) | Captura, exportación de IR/FRD, polares, distorsión |

> Las normas son documentos de AENOR con licencia de la Universidad de Zaragoza y no se incluyen en el repositorio. Aquí se cita el apartado y se resume el requisito. Ante cualquier duda, manda el texto de la norma.

---

## 0. Esquema general

```
           FASE 1 (semianecoica)                 FASES 3-4 (salas reales)                 FASE 6
  ┌─────────────────────────────────┐   ┌──────────────────────────────────────┐   ┌──────────────┐
  │ L1 respuesta + directividad     │   │ A1 sala, posiciones ISO 3382-2       │   │ verdad de    │
  │ L2 distorsión + compresión      │──▶│ A2 sala, geometría de la comparación │──▶│ RT60, DRR,   │
  │    (software OmniMic)           │   │ B  altavoz del dispositivo en sala   │   │ C50 por      │
  │ D  dispositivo sin sala         │   │ C  micrófono MEMS (in situ/sustit.)  │   │ banda        │
  └─────────────────────────────────┘   │ V1 voz reproducida (validación)      │   └──────────────┘
                                        └──────────────────────────────────────┘
```

| Medida | Fuente → receptor | Qué da | Fase del TFG | Norma/guía |
|---|---|---|---|---|
| **L1** | Dispositivo → OmniMic, semianecoica, giratorio | Respuesta en eje y diagramas polares H/V | 1 | [VAP] §6, 10.4; [OM] *Polar Displays* |
| **L2** | Dispositivo → OmniMic, campo cercano | Distorsión armónica de orden 2 a 5 y compresión a varios niveles | 1 | [OM] *Harmonic Distortion*, *Compression Testing* |
| **D** | Dispositivo en un pie, centro de la sala | Respuesta con ventana, empalme con campo cercano, directividad en la sala | 1–2 | [VAP] §6.2–6.3, 10.4 |
| **A1** | Dodecaedro → OmniMic, posiciones normalizadas | RT (T20, T30), EDT, C50, C80, D50, Ts, DRR por octava | 3 | [3382-2], [3382-1] anexo A |
| **A2** | Fuente de referencia → OmniMic, geometría de la comparación | Validación de la sala en el punto comparado | 3–4 | [VAP] §10.1 A2 |
| **B** | Altavoz del dispositivo → OmniMic en la sala | Altavoz + sala | 4 | [VAP] §10.2 |
| **C1/C2** | Fuente → MEMS del dispositivo | Micrófono + sala; directividad del MEMS | 4 | [VAP] §10.3 |
| **V1** | Voz por el dispositivo → OmniMic | Grabación para SI-SDR, LSD, ViSQOL y la prueba de escucha | 4–5 | [TFG] fase 4 |

---

## 1. Instrumentación con OmniMic

### 1.1 Qué hace OmniMic y qué no

OmniMic es un micrófono de medida USB calibrado de fábrica con su propio software. Para este banco, del manual [OM] interesan estos puntos:

- **Dispositivo de grabación USB.** En Windows aparece como «OmniMic». En el **V2** hay que fijar el formato por defecto en *2 canales, 48 kHz (DVD Quality)* para cada puerto USB que se use. El **OmniMic40k** se configura solo y trabaja a **96 kHz**. Por tanto, cualquier programa puede grabarlo en crudo, y así lo hace nuestro script de captura.
- **Calibración** por número de serie, en un archivo `.omm` con la forma de la respuesta y la referencia de SPL (*Config > MICROPHONE serno*). El software la aplica automáticamente. Al grabar en crudo, no.
- **Estímulos propios.** El software solo «engancha» sus señales (*Short Sine Sweep*, *Long Sine Sweep*, *pseudo noise*). Se pueden reproducir desde el propio software por la tarjeta del PC o guardarse con *Save Stimulus to WAV*.
- **Exportación.** Las curvas se guardan como FRD de texto (frecuencia, dB y fase opcional). La **IR se puede guardar en WAV** con clic derecho sobre la gráfica de IR de *Frequency Response*: **≈ 620 ms**, a la frecuencia del micrófono y con «0 ms» en el pico.
- **Reverb/ETC.** Su RT60 lo obtiene el usuario **trazando una recta a mano** sobre la curva de decaimiento, en un rango de frecuencias que elige. **No es** la evaluación de ISO 3382: no usa bandas IEC 61260 ni mínimos cuadrados entre −5 y −25/−35 dB. Solo sirve como comprobación en sala.
- **ETC exportada (`.eto`).** Desde *Reverb/ETC* se puede guardar la ETC como texto (formato comprobado con la prueba del 1/12/2026: suavizado de 1 ms, 70 Hz–5,66 kHz, 0–500 ms). En la página 6 de la interfaz se carga el `.eto` (o una IR en WAV) y se obtiene:
  - EDT, T20, T30, C50, C80 y D50 **de banda ancha y orientativos** (la ETC está suavizada y sin signo; no se puede filtrar por octavas);
  - los picos de los primeros 50 ms y, con las posiciones del plan, las dimensiones de la sala y las mesas, la superficie que produce cada uno (método de las imágenes). Con 1 ms de suavizado no se separan reflexiones a menos de unos 34 cm de diferencia de camino.
  Sirve para revisar el montaje antes de medir (por ejemplo, si la mesa refleja cerca del directo) y para la medida D. No sustituye a la ruta ISO.
- **Distorsión**: niveles del 2.º al 5.º armónico y THD con *Long Sine Sweep*. **Compression Test**: serie de barridos de nivel creciente, siempre generados desde el PC. Ambas encajan con la fase 1 («a varios niveles para ver la compresión»).
- **Polares**: a partir de al menos 3 curvas FRD, aunque el manual recomienda 7 o más, en pasos de 7,5° o menos y hasta ±75° como mínimo. El ángulo se lee del número al final del nombre del archivo (*Save Curve to Text File (auto-increment)*).
- **Límite de nivel:** unos 120 dB SPL en el V2 (145 dB SPL en el 40k con su atenuador de −24 dB).

### 1.2 Dos rutas de captura

| | **Ruta ISO (captura cruda)** | **Ruta software OmniMic** |
|---|---|---|
| Para | A1, A2, B, C, V1 (todo lo que da parámetros ISO o alimenta VAP-SIM) | L1, L2, D, comprobaciones rápidas en sala |
| Señal | Archivo de medida único con marcadores ([VAP] §9.4), generado por el banco | Estímulos de OmniMic |
| Grabación | OmniMic como dispositivo USB, en WASAPI exclusivo, desde la web del laboratorio | Software de OmniMic |
| IR | Completa (1,5 s o más), 4 barridos promediados tras corregir la deriva | ≈ 620 ms, exportada a WAV |
| Calibración | Sensibilidad en dBFS/Pa (§3.3) y, si se puede leer, la respuesta del `.omm` | Automática (`.omm`) |
| Procesado | `banco_medidas` (el mismo código que para las RIR simuladas) | FRD y WAV importados en la web (página 6) |

**Por qué la ruta ISO no usa la IR exportada de OmniMic:**

1. 620 ms no alcanzan para T30 con cola de ruido para Lundeby si T ≳ 0,6 s. La web lo avisa (`omnimic.aviso_longitud_ir`).
2. No se controla cómo se promedia ni cómo se alinea («0 ms» está en el pico).
3. VAP-SIM necesita el mismo procesado para la medida y la simulación ([VAP] §5).

La IR exportada se usa en la primera sesión como **comprobación cruzada**: en la misma posición, T20 y EDT por la ruta cruda y por la exportada deben coincidir dentro del JND (§7).

### 1.3 Dos relojes siempre

Con OmniMic, el A/D es el del micrófono y el D/A es el de la tarjeta (o el del dispositivo bajo prueba). **No hay loopback**: todas las medidas, también la A, tienen dos relojes ([VAP] §7). Consecuencias:

- El archivo de medida lleva **tres marcadores** (inicio, centro y final). Se estima α = N_r/N_p (ec. 25), se comprueba que el marcador central cae donde debe (deriva constante, residuo < 0,5 muestras) y se remuestrea la grabación entera antes de deconvolucionar (§7.7, opción 1).
- La referencia de la deconvolución es el barrido digital del archivo, no un canal de loopback. Por eso **no se mide el tiempo de vuelo absoluto**: la distancia se comprueba con cinta o láser, y las RIR se alinean por el directo.
- Hay que desactivar todo lo que remuestree o procese: Windows con **WASAPI exclusivo** y las «mejoras de audio» apagadas. Las dos frecuencias de muestreo, iguales (48 kHz con el V2).
- El banco verifica en cada toma que la deriva estimada sea < 500 ppm y constante. Si no, suele ser un remuestreo de Windows o de PipeWire, o una frecuencia nominal distinta (44,1 frente a 48 kHz).

### 1.4 Cumplimiento del equipo

| Requisito | Norma | Situación con el banco |
|---|---|---|
| Fuente lo más omnidireccional posible; en precisión, tabla 1 de [3382-1] | [3382-2] §4.2.1 | Dodecaedro B&K 4296. Cumple hasta 4 kHz según [VAP] §8.1. Verificación opcional con `altavoz.verificar_omnidireccionalidad` (arcos de 30°, pasos de 5°, a 1,5 m o más) |
| Tres orientaciones de la fuente si su directividad está cerca del límite | [3382-1] A.4 | 0°, 24° y 48° sobre el eje vertical en A1 |
| Micrófono omnidireccional, diafragma ≤ 14 mm (≤ 27 mm con corrector de incidencia aleatoria) | [3382-2] §4.2.2.1 | OmniMic: cápsula omnidireccional pequeña. **A confirmar** el diámetro en la hoja técnica |
| Cadena de clase 1 (IEC 61672-1) | [3382-1] §4.2.2.2 | **No declarada** para OmniMic. Se anota como desviación en los parámetros del anexo A de [3382-1]; no afecta a [3382-2] |
| Filtros IEC 61260 | [3382-2] §4.2.2.1 | Butterworth de octava en base 10 con bordes a −3 dB, aplicados en fase cero (`filtros.py`) |
| Sin saturación en ninguna etapa | [3382-2] §4.2.2.3 | Comprobación automática del recorte en cada toma |
| Sin control automático de ganancia | [3382-1] §4.2.2.3 | WASAPI exclusivo. Ganancia de Windows fija tras calibrar |

### 1.5 OmniMic V2: comprobación y consecuencias

Se asume el **V2**. Para confirmarlo el primer día:

- El V2 **no tiene** el conmutador de atenuador de −24 dB en el cuerpo; el 40k sí.
- En Windows, el V2 hay que configurarlo a mano (*Grabación > OmniMic > Propiedades > Opciones avanzadas > 2 canales, 48000 Hz, «Calidad DVD»*). El 40k aparece directamente a 96 kHz.
- El número de serie y el `.omm` descargado con *Config > MICROPHONE serno* indican el modelo.

Consecuencias de trabajar con el V2:

1. **48 kHz en toda la cadena:** señal de medida, tarjeta de salida, dispositivos bajo prueba y VAP-SIM. Es el valor por defecto del banco.
2. **Configurar los 2 canales a 48 kHz en cada puerto USB** que se use. Si se cambia de puerto, hay que repetirlo. Si la web avisa de que la entrada no está a 48 kHz, es esto.
3. **Canal:** el V2 entrega 2 canales. El banco procesa el canal 0. En la primera sesión se comprueba que los dos son iguales: la diferencia de nivel debe ser menor de 0,1 dB.
4. **Nivel máximo de unos 120 dB SPL** ([OM] *Compression Testing*), sin atenuador. En las medidas L2 y D en campo cercano (micrófono a 5 mm de la rejilla), hay que vigilar que no se pase. Si la compresión o la distorsión crecen de golpe, se aleja el micrófono: puede estar saturando el propio OmniMic y no el altavoz.
5. **Ancho de banda útil hasta unos 20 kHz:** suficiente para las octavas de 125 Hz a 8 kHz de ISO 3382 y VAP-SIM.

---

## 2. Grado de precisión y posiciones ([3382-2] §4.3 y tabla 1)

### 2.1 Elección del método

| Método | Combinaciones | Fuentes | Micrófonos | Precisión nominal (octava) | Uso en el TFG |
|---|---|---|---|---|---|
| Control | ≥ 2 | ≥ 1 *(Cor.1)* | ≥ 2 | ~10 % | Solo comprobaciones rápidas |
| **Ingeniería** | **≥ 6** | **≥ 2** | **≥ 2** | **~5 %** (~10 % en tercios) | **Método por defecto para A1** |
| Precisión | ≥ 12 | ≥ 2 | ≥ 3 | ~2,5 % | Si la sala lo permite (verdad de la fase 6) |

> **Corrigendum 1:2009.** El texto original de §4.3.2 pedía para el método de control al menos dos posiciones de fuente y seis combinaciones, lo que contradecía la tabla 1. El Cor.1 lo deja en **al menos una posición de fuente y la media de al menos dos combinaciones**. El banco aplica la versión corregida (`planificacion.METODOS`).

Rango de frecuencias: **125 Hz–4 kHz en octavas** en ingeniería y precisión ([3382-2] §5.1). La banda de **8 kHz** se calcula porque VAP-SIM trabaja de 125 Hz a 8 kHz, pero queda fuera de la norma y así se indica en los resultados.

### 2.2 Reglas de colocación

1. **Distancia mínima** entre fuente y micrófono, [3382-2] ec. (1): d_min = 2·√(V/(c·T̂)). La web la calcula con T estimado. Ejemplo `small_office`: 1,2 m.
2. **Micrófonos separados ≥ λ/2 ≈ 2 m** entre sí. Si están más cerca, no son independientes y no cuentan para la tabla 1.
3. **≥ λ/4 ≈ 1 m de cualquier superficie**, suelo incluido.
4. **Sin posiciones simétricas** respecto a los planos medios de la sala.
5. **Fuente:** centro acústico a **1,5 m** del suelo ([3382-1] §4.3). En salas pequeñas, una de las fuentes en una esquina si no hay posición «natural» ([3382-2] §4.3.1).
6. **Micrófono:** a **1,2 m** de altura (oído sentado) y apuntando al techo (incidencia aleatoria). Anotar la orientación.
7. **Personas:** como mucho dos en la sala para que cuente como vacía ([3382-2] §4.1). Se recomienda que solo esté el operador, quieto y siempre en el mismo sitio.
8. **Coordenadas como en VAP-SIM:** origen (0, 0, 0) en una esquina del suelo, x e y a lo largo de las paredes, z hacia arriba.

En despachos pequeños, 2 m entre micrófonos con 1 m a las paredes puede no caber. La página **Plan** sugiere posiciones con una búsqueda voraz y, si tiene que bajar a 1,75 o 1,5 m, marca las posiciones con `*`. Ese caso se documenta como desviación.

### 2.2 bis Distancia del micrófono en cada medida

Solo A1 es una medida ISO 3382. En las demás, la distancia la fija el documento de VAP-SIM o este protocolo. Si en ellas el micrófono queda más cerca que d_min es a propósito, y esa medida no da tiempos de reverberación ISO. La web muestra esta tabla en la página 2 con los valores de la sala, y en la página 5 comprueba las coordenadas de cada toma.

| Medida | Distancia del micrófono | Altura | Regla |
|---|---|---|---|
| **A1** | **≥ d_min** de cada fuente (1,2 m en `small_office`); ≥ 2 m entre micrófonos; ≥ 1 m de paredes, techo y suelo; sin simetrías | micrófono 1,2 m; fuente 1,5 m | [3382-2] §4.3.1 ec. (1) y §5.1; [3382-1] §4.3 |
| A2 | 0,40 m con la fuente pequeña de referencia. Sin ella: dodecaedro y micrófonos a 1,0 y 1,5 m en la misma recta | 1,2 m (fuente a 1,0 m) | [VAP] §10.1 |
| B | En la posición del micrófono de la comparación (la de A2) y en las de A1 | 1,2 m | [VAP] §10.2 |
| C1 | Dispositivo en la posición del micrófono y fuente de referencia en la del altavoz, como en A2 | la del dispositivo | [VAP] §10.3 |
| C2 | 1,00 m en el eje de la fuente pequeña | la de la fuente | [VAP] §10.3 |
| D | 0,30 m en el eje (campo lejano) y unos 5 mm de cada rejilla (campo cercano, f < 500 Hz) | media altura de la sala | [VAP] §10.4 |
| L1 | 1,00 m en el eje | la del eje del altavoz | Protocolo; por confirmar con IEC 60268-21 (no consultada) |
| L2 | Campo cercano, sin pasar de unos 120 dB SPL en el OmniMic V2 | la del eje del altavoz | [OM] *Compression Testing*; por confirmar con IEC 60268-21 |
| V1 | En la posición del micrófono de la comparación (como B) | 1,2 m | [TFG] fase 4 |

Las posiciones de estas medidas (por ejemplo `FC` = dispositivo en la mesa y `MC` = micrófono de la comparación) se dan de alta en la segunda tabla de la página 2 («Posiciones de las otras medidas»). Se guardan en `plan.json` como `fuentes_extra` y `microfonos_extra`, no entran en la verificación ISO y sus coordenadas pasan al JSON de cada toma. A1 solo admite las posiciones del plan ISO.

### 2.3 Incertidumbre prevista

Con la respuesta impulsiva integrada, la incertidumbre equivale a promediar n = 10 decrecimientos de ruido interrumpido por posición ([3382-2] §7.2 y A.3). Por la ec. (A.4):

σ(T)/T = G·√((1 + H/n) / (N·B·T)),  con G = 0,88 y H = 1,90 para T20, G = 0,55 y H = 1,52 para T30, y B = 0,71·f_c.

La página **Plan** muestra σ(T20)/T20 por banda y el N necesario para el 5 %. En 125 Hz casi nunca se llega con 6 combinaciones, y es lo esperable.

**Límite del filtro:** el resultado no es fiable si **B·T ≤ 16** ([3382-2] §7.3). En 125 Hz equivale a T > 0,18 s. El banco lo marca por banda.

---

## 3. Preparación de cada sesión

### 3.1 Sala ([VAP] §9.1; [3382-2] §9.2 b–e)

1. Medir las dimensiones interiores con láser (1 cm) y anotar desviaciones del paralelepípedo (columnas, falsos techos).
2. Dibujar un plano a escala con el origen de VAP-SIM. Marcar puertas, ventanas, radiadores y mobiliario con medidas.
3. Anotar el material de cada superficie y hacer fotos desde las cuatro esquinas.
4. Cerrar puertas y ventanas. Apagar la climatización, los proyectores y los ordenadores que no se usen. **No mover el mobiliario** entre medidas.
5. Temperatura y humedad al principio y al final ([3382-1] §4.1: ±1 °C y ±5 %). En [3382-2] solo son obligatorias en precisión, pero se anotan siempre porque c depende de θ ([VAP] §5.4).

### 3.2 Cadena de medida

1. PC con Windows, **OmniMic** conectado por USB (V2 configurado a 2 canales y 48 kHz), y la interfaz o tarjeta → amplificador → dodecaedro.
2. En las propiedades de ambos dispositivos, **48 kHz** (o 96 kHz con el 40k), «mejoras de audio» desactivadas y modo exclusivo permitido.
3. Cerrar el software de OmniMic antes de grabar en crudo (solo un programa puede abrir el dispositivo en exclusivo).
4. Dispositivo bajo prueba (medidas B y C): desactivar ecualizadores del fabricante (Dolby, Waves, MaxxAudio…), control automático de ganancia, supresión de ruido y cancelación de eco. Conectarlo a la red, en modo de alto rendimiento. Anotar lo que no se pueda desactivar.
5. Protección auditiva: los barridos se emiten a 85–95 dB SPL.

### 3.3 Calibración de nivel (página 4 de la web)

Dos opciones, a elegir y anotar:

- **Calibrador de 94 dB a 1 kHz** con un adaptador al diámetro de OmniMic (**a confirmar** que tenemos uno compatible). Grabar 10 s → sensibilidad en dBFS/Pa.
- **Calibración cruzada** con el software de OmniMic, que ya aplica su `.omm`: emitir un tono estable de 1 kHz, leer el nivel en *SPL Meter*, cerrar el software y grabar el mismo tono en crudo.

Después, **no tocar la ganancia de entrada**. Si hay que cambiarla, se recalibra.

Para la **respuesta en frecuencia** del micrófono en la ruta cruda, se aplica el `.omm` si se puede leer como texto (`omnimic.leer_omm`; el formato no está documentado en el manual). Si no, la corrección se obtiene comparando la IR exportada por el software con la cruda en una misma posición. Por encima de 500 Hz la diferencia de forma es la respuesta del micrófono.

### 3.4 Ruido de fondo

Grabar **30 s** con la sala en condiciones de medida → nivel por octava. Sirve para elegir el nivel de emisión, para Lundeby y para el modelo de ruido de VAP-SIM.

### 3.5 Señal de medida ([VAP] §3.3 y 9.4)

Archivo único, igual para todas las medidas, generado por el banco (página 3):

| Tramo | Duración | Contenido |
|---|---|---|
| Silencio | 1 s | — |
| Marcador 1 | 0,5 s | ESS 500 Hz–10 kHz |
| Silencio | 1 s | — |
| Barridos 1 y 2 | 2 × (10 + 2) s | ESS sincronizado 20 Hz–20 kHz (L múltiplo de 50 ms) |
| Marcador 2 (control) | 0,5 s | — |
| Silencio | 1 s | — |
| Barridos 3 y 4 | 2 × (10 + 2) s | — |
| Marcador 3 | 0,5 s | — |
| Silencio | 1 s | — |

Pico a −3 dBFS. Los 2 s de silencio valen para T ≤ 0,7 s (1,5·T60 más la latencia). **Si T > 1 s, regenerar con más silencio.** L·ln 2 ≈ 1 s separa el 2.º armónico de la respuesta lineal. La señal cumple [3382-2] §5.3.2: el barrido cubre las bandas medidas y, como se promedia en el tiempo, el banco comprueba en cada toma que el promedio no cambia la RI (ver «Procesado»).

### 3.6 Comprobación previa (cada vez que cambie la cadena)

1. Toma de prueba: **pico del micrófono entre −12 y −6 dBFS**, sin recorte.
2. El banco deconvoluciona y muestra un semáforo:
   - recorte: no;
   - deriva < 500 ppm y constante;
   - repetibilidad entre barridos < 0,5 dB por octava;
   - **rango dinámico ≥ 45 dB en 250 Hz–4 kHz** y ≥ 35 dB en 125 Hz y 8 kHz;
   - **2.º armónico ≥ 40 dB por debajo** del lineal (si no, bajar el nivel).
3. [3382-2] §5.3.2 pide que el decaimiento empiece al menos **35 dB** por encima del ruido para T20 y **45 dB** para T30. Si no se alcanza, subir el nivel o alargar el barrido: cada vez que se duplica la duración, la SNR mejora unos 3 dB.

---

## 4. Medida A — la sala ([3382-2] + [VAP] §10.1)

### A1. Posiciones normalizadas

1. Introducir la sala y el plan en la web (páginas 1 y 2). El plan debe dar «cumple» para **ingeniería**: al menos 2 fuentes y 6 combinaciones, por ejemplo 2 × 3 o 2 × 4.
2. Para cada combinación fuente-micrófono y cada **orientación del dodecaedro (0°, 24° y 48°)**:
   - colocar y comprobar las posiciones con láser y plomada, y marcar el suelo con cinta. Objetivo: reproducir cada posición con un error de **±5 cm** o menos. Witew (2022, tabla 9.2) muestra que, para que la variación espacial quede por debajo de la JND con un 95 % de cobertura, la posición debe reproducirse con unos 10–15 cm en EDT y 36–69 cm en D50, mientras que T30 apenas depende de ella. Esto pesa sobre todo en A2, B y V1, que se comparan punto a punto con VAP-SIM;
   - salir de la sala o quedarse quieto en el sitio anotado;
   - pulsar **▶ Medir** (≈ 1 min) y revisar el semáforo;
   - **si algo falla (golpe, alguien entra, recorte…), se repite la toma y no se corrige**. Se marca «descartada» y se graba otra.
3. Mínimo **1 toma válida por orientación**. Se recomiendan 3 en la primera combinación para estimar la repetibilidad ([VAP] §10: «al menos 3 tomas por posición»).
4. La tabla de progreso de la página 5 marca lo que falta.

**Procesado** (automático, idéntico para las RIR simuladas):

1. Deriva → remuestreo → deconvolución regularizada de cada barrido → alineado por el directo → promedio síncrono de los 4 barridos ([VAP] §11.3; con la integración de la respuesta impulsiva, el promedio solo mejora la SNR en 10·log₁₀4 ≈ 6 dB: [3382-2] §7.2).
   - **Verificación del promedio en cada toma ([3382-2] §5.3.2).** Se analiza además cada barrido por separado y, en cada octava de 125 Hz a 4 kHz, se exige: EDT, T20 y T30 de la media a ≤ 1 JND (5 %, [3382-1] tabla A.1) de la media de los barridos, y energía de los primeros 80 ms a ≤ 0,5 dB. Si no se cumple, la toma no es válida y se repite. Los parámetros de cada barrido se guardan con la toma (`parametros_por_barrido`).
2. Por octava, con filtros de fase cero sobre la RIR de banda ancha:
   - curva de Schroeder desde t0 (primer punto a menos de 20 dB del máximo, [3382-1] A.3.4);
   - punto de corte t1 y corrección C de **Lundeby** ([3382-1] §5.3.3: C calculada con la pendiente de los últimos 10 dB antes de t1).
3. **EDT** (0 a −10 dB), **T20** (−5 a −25 dB) y **T30** (−5 a −35 dB) por mínimos cuadrados ([3382-2] §6 y anexo C).
4. Indicadores del **anexo B** de [3382-2]:
   - no linealidad ξ = 1000·(1 − r²): lo normal es 0–5 ‰ y > 10 ‰ se marca como dudoso;
   - curvatura C = 100·(T30/T20 − 1): lo normal es 0–5 % y > 10 % se marca como dudoso.
5. **C50, C80, D50 y Ts** ([3382-1] A.2.3) y **DRR** con una ventana del directo de ±2,5 ms ([VAP] ec. 15, no normalizado).
6. Por combinación: media aritmética de los parámetros de las orientaciones y de las tomas válidas ([3382-2] §5.2.2, primera opción; [3382-1] A.4).
7. **Promedio espacial** ([3382-2] §8 a): media aritmética de T por banda sobre las combinaciones independientes, con su desviación típica y la incertidumbre de la ec. (A.4).
8. EDT, C50, C80, D50, Ts y DRR se dan **solo por posición**, sin promediar en el recinto, porque describen condiciones locales ([3382-1] A.5). La tabla de resultados del recinto lleva solo T20 y T30.

### A2. Geometría de la comparación con VAP-SIM

Se sigue [VAP] §10.1 A2, por ejemplo con la fuente en (0,50; 3,00; 1,00) y el micrófono en (0,85; 3,00; 1,20).

- **Recomendado:** usar la fuente pequeña de referencia, con su centro acústico donde estaría el altavoz del dispositivo, y medir además su directividad (L1) para simularla.
- **Si no se dispone de ella:** dodecaedro centrado en la posición de la fuente y micrófonos a 1,0 y 1,5 m sobre la misma recta. A 0,40 m el micrófono quedaría en el campo cercano del dodecaedro.

Al comparar magnitudes, normalizar las dos respuestas por su directo enventanado o ecualizar la simulada con la respuesta en campo libre del dodecaedro ([VAP] §11).

---

## 5. Medidas del dispositivo

### L1 — Respuesta y directividad en la semianecoica (fase 1, software OmniMic)

1. Dispositivo en el giratorio. Para eliminar la reflexión del suelo, una de dos:
   - una **ventana temporal**: *Frequency Response* → «only to» o «aut», con un retardo de la primera reflexión calculado con la ec. (17) de [VAP]: `altavoz.retardo_primera_reflexion`;
   - el **dispositivo en el plano del suelo** (medida en semiespacio).
2. OmniMic a 1 m del eje del altavoz (o del centro entre los dos, si es estéreo). Estímulo *Short Sine Sweep* desde el PC. Nivel ajustado con la *Soundcard Output Level* y anotado.
3. Plano horizontal y vertical, **cada 10° como mínimo** (la propuesta dice 10–15°; el manual recomienda 7,5° o menos para buenos polares), de −180° a 180°.
4. Guardar cada ángulo con *Save Curve to Text File (auto-increment)*:
   - base del nombre `S0x_L1_<disp>_H_` o `_V_`, de modo que el número final sea el ángulo;
   - **suavizado desactivado**.
5. Exportar también la **IR en WAV** de cada ángulo (clic derecho sobre la gráfica de IR), para obtener los patrones por banda con el mismo código.
6. Importar en la web (página 6): mapa polar y **patrón por bandas en JSON para VAP-SIM**. El formato SOFA para VAP-SIM se generará cuando se confirme qué estructura espera.

### L2 — Distorsión y compresión (fase 1, software OmniMic)

1. OmniMic cerca del altavoz, sin pasar de unos 120 dB SPL en el V2. *Harmonic Distortion* con *Long Sine Sweep*: niveles del 2.º al 5.º armónico y THD.
2. **Tres niveles**: el de uso (66 dB SPL de voz a 1 m, `playback_spl_db` de VAP-SIM), +6 dB y −6 dB.
3. *Compression Test*, con el estímulo generado desde el PC. Para altavoces de dispositivo se usa la escala en SPL, no la de 2,83 V.
4. Como comprobación, las respuestas armónicas de la ruta cruda (`deconv.extraer_armonicos`, `altavoz.distorsion_armonica`) deben coincidir con las de OmniMic.

### D — Dispositivo sin sala ([VAP] §10.4)

Dispositivo sobre un pie en el centro de la sala, a media altura (1,35 m). En un portátil, la tapa con el mismo ángulo que en la grabación. Pasos:

1. **Campo lejano**: OmniMic a 0,30 m en el eje. Con una ventana de unos 6 ms, la medida es válida desde unos 300 Hz.
2. **Directividad**: cada 15° en horizontal (y en vertical si se puede).
3. **Campo cercano**: OmniMic a unos 5 mm de cada rejilla o puerto, para f < 500 Hz. Se empalma con el campo lejano entre 300 y 600 Hz (`altavoz.empalmar`, Keele).
4. **Distorsión** en función del nivel: respuestas armónicas.
5. Repetir con el dispositivo **sobre la mesa** en su posición habitual: la reflexión de la mesa forma parte de la fuente real.

### B — Altavoz del dispositivo en la sala ([VAP] §10.2)

1. Dispositivo en la misma posición y orientación que en la grabación de la comparación: mesa, ángulo de la tapa, distancia al borde. Marcar el contorno con cinta.
2. OmniMic en la posición del micrófono de la comparación.
3. Volumen:
   - el mismo que en la grabación original. Si no se conoce, ajustarlo para obtener `playback_spl_db` (66 dB SPL de voz a 1 m) con la sensibilidad calibrada y anotar la posición del control;
   - además, una toma 6 dB más alta y otra 6 dB más baja.
4. Copiar el WAV de medida al dispositivo y reproducirlo sin remuestreo ni normalización (en Linux, `aplay -D hw:…`). En la web, **Quién reproduce = dispositivo** («solo grabar»): se pulsa ▶ Medir y, en los 5 s siguientes, play en el dispositivo. La web graba la duración del archivo más 12 s y los marcadores localizan el inicio; no sale nada por la interfaz. Lo mismo en D, L1 y L2 cuando reproduce el dispositivo.
5. Repetir en las posiciones extra de micrófono de A1, para ver la directividad en la sala.

### C — Micrófono MEMS ([VAP] §10.3)

- **C1 (in situ):** dispositivo en la posición del micrófono y fuente de referencia en la del altavoz. La interfaz reproduce el WAV de medida y el dispositivo graba en crudo. El WAV del dispositivo se importa como toma (página Captura, sección «Grabación hecha por el dispositivo»): se remuestrea a la fs de la sesión si hace falta (se anota `fs_original`), la posición del micrófono lleva el dispositivo (`MC-portatil-hp`) y el JSON guarda `ruta_captura = dispositivo` y `receptor`.
- **C2 (sustitución):** fuente pequeña sobre un pie, punto de medida a 1 m en su eje.
  1. OmniMic con la cápsula en el punto: 3 tomas.
  2. Dispositivo con el puerto del MEMS **exactamente** en el mismo punto (láser en cruz o plantilla): 3 tomas.
  3. Dispositivo girado 0°, 45°, 90°, 135° y 180°.
  4. OmniMic otra vez al final, para comprobar que la fuente no ha cambiado.

  Respuesta del MEMS: M = (H_DUT/H_ref) · M_ref, con el mismo directo enventanado ([VAP] ec. 18).

### V1 — Voz para la validación (fases 4 y 5)

Con cada altavoz, reproducir en la sala real el corpus de voz (el mismo para todos los dispositivos) y grabarlo con OmniMic en la posición de la comparación. El archivo de voz se crea en la página Señal: 1 s de silencio, marcador, 1 s, voz, 1 s, marcador, 1 s. Al procesar la toma, los dos marcadores dan la deriva de reloj; se corrige y la voz grabada se recorta alineada con la original (`tomas/<nombre>.voz.wav`). Comprobaciones: marcadores, recorte, pico entre −18 y −6 dBFS y deriva < 500 ppm. Estas grabaciones forman el **conjunto de validación**: grabación real emparejada con su simulación (SI-SDR, LSD, ViSQOL y espectro por octavas) y alimentan la prueba de escucha MUSHRA/ABX de la fase 5.

---

## 6. Registro de datos

- **Nombre:** `<sesion>_<medida>_<fuente>_<pos.fuente>_<pos.mic>_<orient>_t<toma>`, por ejemplo `S01_A1_dodeca_F1_M3_024_t2.wav` ([VAP] §10.5). La web lo genera.
- **JSON junto a cada WAV:**
  - coordenadas y orientación de la fuente y del micrófono;
  - equipos con número de serie y ganancias;
  - volumen del dispositivo;
  - sensibilidad en dBFS/Pa;
  - temperatura, humedad, hora y personas en la sala;
  - versión de la señal, ruta de captura e incidencias.
- **Carpeta de la sesión:** `datos/<sesion>/` con `sesion.json`, `plan.json`, `senal/`, `calibracion/`, `tomas/`, `omnimic/` y `resultados/`.
- **Las grabaciones no se suben a git.** Se guardan en el almacenamiento del laboratorio; en git queda solo el código y los resultados resumidos.
- **Tiempo estimado** ([VAP] §10.6): A1 en ingeniería (8 combinaciones × 3 orientaciones × 1–3 tomas) más A2, B, C y D suman unas 150 tomas. Es una jornada con montaje o dos medias jornadas. Conviene hacer A en una sola sesión, porque depende de la sala y no del dispositivo.

### 6 bis. Validación de la señal y calidad de la medida

Cada toma se valida antes de usar sus parámetros (especificación en [`VALIDACION.md`](VALIDACION.md); pestaña 5b de la web):

- **Coherencia** γ² por tercio entre los 4 barridos, usados como realizaciones tras corregir la deriva, y la SNR que se deduce de ella. Detecta ruido y variación temporal de la sala, que el rango dinámico no ve.
- **Sincronización:** deriva, marcador central y desfase residual entre barridos.
- **Recorte, nivel y distorsión armónica.**
- **Repetibilidad** entre barridos y entre tomas de la misma combinación: < 0,5 dB por octava ([VAP] §11.3) y T20 ≤ 1 JND, con al menos 3 tomas por posición ([VAP] §10).

Resultado: **Válida**, **Revisar** (falla un aviso) o **Repetir** (falla una comprobación grave). Los umbrales de coherencia y de desfase son provisionales y se calibrarán con las primeras sesiones reales.

---

## 7. Criterios de aceptación de la simulación ([3382-1] tabla A.1; [VAP] §5.3)

| Parámetro | JND | Criterio propuesto |
|---|---|---|
| EDT, T20, T30 | 5 % relativo | ≤ 5 % por octava en 500 Hz–4 kHz; ≤ 10 % en 125–250 Hz |
| C50, C80 | 1 dB | ≤ 1 dB |
| D50 | 0,05 | ≤ 0,05 |
| Ts | 10 ms | ≤ 10 ms |
| DRR | — | ≤ 1 dB (no normalizado) |

`iso3382.diferencias_en_jnd(medida, simulada)` expresa la diferencia en JND por banda.

**Antes de comparar**, la RIR simulada pasa por el mismo limitado en banda que la medida (`deconv.limitar_como_medida`): el barrido solo excita 20 Hz–20 kHz. Sin ese paso, el DRR difiere en ≈ 1 dB solo por el procesado. Para 125 Hz, por debajo de la frecuencia de Schroeder (~180 Hz en `small_office`), se comparan **promedios de varias posiciones**, no una sola.

---

## 8. Del banco a cada fase del TFG

| Fase | Qué sale del banco | Entregable de [TFG] §7 |
|---|---|---|
| 1 | L1, L2, D: respuesta, polares por banda, THD y compresión a 3 niveles | Biblioteca de altavoces medidos |
| 2 | Patrones por banda (JSON, luego SOFA) y filtro del altavoz → VAP-SIM; comparación con el pistón | — |
| 3 | A1 (+A2): RIR, T20/T30/EDT/C50/DRR por octava, plano y materiales | Base de datos de salas |
| 4 | B, C, V1: grabaciones reales y simulaciones emparejadas | Conjunto de validación |
| 5 | V1 → estímulos de la prueba MUSHRA/ABX | Resultados de la prueba de escucha |
| 6 | Verdad de A1 (RT60 por octava, en tercios y en banda ancha; DRR, C50) para evaluar el estimador ciego en las grabaciones V1 | Estimador ciego |

---

## 9. Informe de ensayo ([3382-2] §9.2)

La página 7 genera `resultados/informe_A1.md` con:

- los apartados a)–o) de la norma;
- la tabla por bandas, indicando si es T20 o T30 ([3382-2] §9.1);
- la gráfica con frecuencia en escala logarítmica y tiempo lineal desde 0;
- los resultados por posición;
- las desviaciones respecto a la norma: OmniMic no es de clase 1, la banda de 8 kHz y cualquier separación entre micrófonos menor de 2 m.

---

## 10. Pendiente de confirmar

- [ ] Distancias de L1 y L2 con la norma de altavoces IEC 60268-21 (no disponible en la carpeta de normas).
- [x] Modelo de OmniMic: **V2** (pendiente de comprobar en el laboratorio, ver §1.5). Anotar el número de serie.
- [ ] Diámetro de la cápsula de OmniMic, frente a los ≤ 14 mm de [3382-2] §4.2.2.1.
- [ ] Si hay calibrador con adaptador para OmniMic o se usa la calibración cruzada.
- [ ] Formato del `.omm`: si se puede leer como texto o hay que derivar la corrección de la IR exportada.
- [ ] Fuente pequeña de referencia para A2 y C2.
- [ ] Formato SOFA o de directividad que espera VAP-SIM.
- [ ] Interfaz de audio para la salida (cualquier tarjeta a 48 kHz sirve: OmniMic graba por USB).

### Nota: T60 de referencia para la estimación ciega (fase 6)

Además de las octavas ISO, cada toma guarda los parámetros de la respuesta **sin filtrar (banda ancha)** y en **tercios de octava de 100 Hz a 8 kHz**, con el mismo método (Lundeby + integral de Schroeder). Así se dan los T60 de referencia en la literatura de estimación ciega: el ACE Challenge (Eaton et al. 2016) evalúa en banda ancha y en tercios, y Gamper y Tashev (2018) y Löllmann et al. (2010) estiman un único T60 de banda ancha. ACE obtiene su referencia con el método de Karjalainen et al. (2002), porque en sus salas T20/T30 sobreestimaban. Por eso cada banda guarda también **T_karj**: ajuste no lineal (mínimos cuadrados en dB) del modelo E(t) = A·exp(−13,82·t/T) + N a la envolvente de energía en tramas de 5 ms, desde 5 dB por debajo del máximo hasta el final de la respuesta, sin cortarla, porque el ruido N es un parámetro del ajuste. Se invalida si el decaimiento queda a menos de 20 dB sobre el ruido. Es una implementación propia a partir de la descripción publicada (el artículo de Karjalainen no está aún en la bibliografía del repositorio): en simulación recupera T con error < 2 % con 40 dB de SNR. Para la fase 6 se comparan los dos: T20/T30 (ISO) y T_karj (referencia de la literatura). El DRR ya coincide con el de ACE (±2,5 ms alrededor del directo). La ec. A.4 de incertidumbre no se aplica a la banda ancha; en tercios se usa B = 0,23·fc.
