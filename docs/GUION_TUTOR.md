# Guion para explicar el banco de medidas al tutor

Duración prevista: 20–25 min de exposición y luego preguntas. Cada bloque tiene la **idea clave**
(lo que tiene que quedarle al tutor), lo que hay que **decir** y, si da tiempo, lo que hay que
**enseñar** en el programa. Al final hay una chuleta de cifras y una lista de preguntas probables
con su respuesta.

Consejo general: abre el programa en **modo simulado** con una sesión de práctica (`S99`) y ve
enseñando las pestañas mientras hablas. Todo funciona sin micrófono.

---

## 0. Frase de arranque (30 s)

> «He hecho un banco de medidas: una biblioteca en Python y una interfaz web para el laboratorio
> que mide respuestas al impulso de salas con el OmniMic siguiendo la ISO 3382 y el documento de
> medida de VAP-SIM, comprueba en el momento si cada medida es válida y saca los parámetros y el
> informe de ensayo. Además deja los datos listos para compararlos con el simulador.»

---

## 1. El problema: por qué hace falta (2 min)

**Idea clave:** para validar VAP-SIM hacen falta medidas reales *fiables y trazables*; medir
«a mano» con el software de OmniMic no garantiza ni la norma ni la calidad de cada toma.

Decir:
- VAP-SIM simula cómo suena una sala y un dispositivo. Para validarlo hay que comparar con RIR
  medidas en la misma geometría (medida A2) y conocer la sala con los parámetros normalizados (A1).
- Las medidas tienen que cumplir la UNE-EN ISO 3382-1 (parámetros) y 3382-2 (tiempo de
  reverberación en recintos ordinarios: número de posiciones, distancias, promedios, informe).
- El TFG tiene varias fases que necesitan medidas: altavoces (L1, L2), dispositivo en la sala
  (B, C1, C2, D), voz para validar (V1) y un estimador ciego de T60 (fase 6) que necesita una
  referencia.
- Con la versión anterior medí poco y sin criterio claro de cuándo una toma valía. La v2 está
  acotada a lo que pide el proyecto y cada decisión tiene detrás un apartado de la norma o de VAP-SIM.

---

## 2. Cómo está hecho (2 min)

**Idea clave:** separé el *cálculo* (biblioteca probada con tests) de la *interfaz* (Streamlit).

| Parte | Qué es |
|---|---|
| `banco_medidas/` | Biblioteca: señal, captura, deriva, deconvolución, ISO 3382, validación, calibración, planificación, reflexiones, altavoces, OmniMic, voz, informe |
| `app/laboratorio.py` | Interfaz web con 9 pestañas (1–7, 5b de validación y Protocolo) |
| `tests/` | 62 pruebas automáticas, entre ellas 10 «pruebas de aceptación» con medidas sintéticas buenas y malas |
| `docs/` | `PROTOCOLO.md` (el porqué de cada paso con su apartado de norma), `VALIDACION.md`, guía de uso en LaTeX y hojas de campo |
| `datos/S##/` | Cada sesión: grabaciones crudas que no se tocan nunca + JSON con todos los metadatos |

Decir:
- Las grabaciones crudas se guardan siempre; los resultados se recalculan. Si mañana cambio el
  procesado, puedo reprocesar todo sin volver a medir.
- Cada toma tiene un nombre normalizado (`S01_A1_dodeca_F1_M2_o0_t1`): sesión, medida, fuente,
  posición de fuente, de micrófono, orientación y número de toma. Trazabilidad completa.
- Tiene **modo simulado**: genera salas sintéticas para practicar y para probar el código.

---

## 3. Recorrido por el programa (6–8 min, enseñando)

**1 · Sesión y sala.** Código de sesión, dimensiones, T estimado, temperatura, humedad y equipos.
Calcula estimaciones previas: Sabine/Eyring, distancia crítica, frecuencia de Schroeder y la
**distancia mínima fuente–micrófono** d_min = 2·√(V/(c·T̂)) (ISO 3382-2 ec. 1).

**2 · Plan de posiciones.** Se elige el método de la ISO 3382-2 tabla 1:
control (≥ 2 combinaciones, 1 fuente, con el Corrigendum 2009), ingeniería (6 combinaciones,
2 fuentes) o precisión (12). Las posiciones se meten en una tabla y el programa comprueba las
reglas: d_min, micrófonos separados ≥ 2 m (λ/2), a ≥ 1 m de superficies (λ/4), sin simetrías;
fuente a 1,5 m y micrófono a 1,2 m. Dibuja la planta y da la incertidumbre prevista de T20
(ec. A.4). También admite posiciones extra para las otras medidas.
→ *«El programa te dice dónde va el micrófono en cada medida y de qué apartado sale.»*

**3 · Señal de medida.** Un único archivo de ≈ 54 s:
marcador | 2 barridos | marcador | 2 barridos | marcador.
- 4 barridos exponenciales sincronizados de 10 s, 20 Hz–20 kHz, con 2 s de silencio detrás.
- 3 marcadores cortos (0,5 s, 500 Hz–10 kHz) al principio, en medio y al final.
- Es el mismo WAV para todo: si reproduce otro dispositivo (un móvil), se le copia el archivo.
- Para V1 se genera un archivo de voz con marcadores alrededor.

**4 · Calibración.** Sensibilidad del OmniMic en dBFS/Pa (calibrador de 94 dB o calibración
cruzada con el SPL Meter) y 30 s de ruido de fondo por octavas. Desde aquí no se toca la ganancia.

**5 · Captura.** Se elige medida, fuente, posiciones, orientación y quién reproduce:
- *tarjeta*: el programa reproduce y graba a la vez;
- *dispositivo* («solo grabar»): el programa graba y alguien pulsa play en el móvil;
- *C1/C2*: el dispositivo graba y se importa su archivo.

Al pulsar ▶ Medir graba, procesa y en unos segundos dice **Válida / Revisar / Repetir** con la
lista de comprobaciones.

**5b · Validación.** El «laboratorio de diagnóstico» de cada toma: coherencia por banda, SNR,
marcadores, desfases entre barridos, RIR y EDC de cada barrido superpuestas, armónicos y
repetibilidad entre tomas. (Detalle en el bloque 5.)

**6 · Importar OmniMic.** Lee lo que exporta el software de OmniMic: IR en WAV (y calcula los
mismos parámetros), ETC para primeras reflexiones (compara con las previstas por fuentes imagen) y
series polares FRD para directividad.

**7 · Resultados e informe.** Junta las tomas válidas y promedia como pide la norma; genera
tablas, gráfica de T20 e informe en Markdown. Desplegable con banda ancha y tercios de octava y
T60 por Karjalainen.

**Protocolo.** Muestra el protocolo y las hojas de campo para imprimir.

---

## 4. La cadena de procesado: lo que hay que dominar (5 min)

Explicarlo como un camino: **grabación → deriva → deconvolución → alineado y promedio →
parámetros**.

### 4.1 ¿Por qué barridos exponenciales?
- Método de Farina: el barrido exponencial (ESS) tiene más energía en graves y, al deconvolucionar,
  **la distorsión armónica aparece separada en el tiempo**, *antes* de la respuesta lineal.
  Con L = 1,45 s el 2.º armónico cae 1,005 s antes (L·ln 2), así que no contamina la RIR.
- Uso la versión **sincronizada** (Novák): las respuestas armónicas salen en fase y se pueden
  medir los armónicos 2.º a 5.º.

### 4.2 ¿Por qué marcadores? (la deriva de reloj)
- El OmniMic es un micrófono USB con su propio conversor y su propio reloj; la salida es otro
  dispositivo con otro reloj. Dos relojes nunca van exactamente a 48 000 Hz: difieren en decenas de
  ppm. En 54 s, 50 ppm son ≈ 130 muestras de desfase acumulado: destroza el promedio.
- **Con OmniMic no se puede hacer loopback** (no hay entrada de referencia en la misma tarjeta),
  así que VAP-SIM propone marcadores. Los localizo por correlación con precisión de fracción de
  muestra, calculo la deriva con los extremos y uso el **marcador central** para comprobar que es
  constante (error < 0,5 muestras). Si no lo es, hubo un salto (xrun) o remuestreo adaptativo, y la
  toma se repite. Luego se corrige remuestreando.

### 4.3 Deconvolución regularizada
- H = Y·X* / (|X|² + β): inversión de Kirkeby. β es muy pequeño dentro de la banda del barrido
  y grande fuera, para no amplificar ruido donde el barrido no tiene energía.
- Se obtiene una RIR por barrido (4) y las respuestas armónicas.

### 4.4 Alineado y promedio
- Las 4 RIR se alinean por el sonido directo con desplazamiento fraccional y se promedian:
  +6 dB de relación señal-ruido.
- La ISO 3382-2 (§5.3.2) permite promediar siempre que se compruebe que el promedio no altera la
  respuesta. El programa lo **verifica**: compara T de cada barrido con el del promedio (en JND) y
  la energía del directo.
- Farina prefiere un solo barrido largo a promediar varios cortos; yo promedio porque así puedo
  **medir la calidad** (coherencia y repetibilidad entre barridos), y lo justifico con esa
  verificación.

### 4.5 Parámetros (ISO 3382-1 anexo A)
- Filtro de octava (IEC 61260), 125 Hz–8 kHz, energía al cuadrado.
- **Lundeby**: encuentra iterativamente dónde la RIR se hunde en el ruido (punto de corte) y el
  nivel de ruido, y compensa la cola.
- **Integral de Schroeder** (EDC) desde el corte → ajustes lineales:
  EDT (0 a −10 dB), T20 (−5 a −25), T30 (−5 a −35).
- Energéticos: C50, C80, D50, Ts; DRR con ventana de ±2,5 ms alrededor del directo (como en el
  ACE Challenge). Rango dinámico por banda: ≥ 45 dB para T30, ≥ 35 dB para T20.
- **Banda ancha y tercios** (100 Hz–8 kHz) y **T60 de Karjalainen** (2002): ajuste no lineal de
  A·e^(−13,8·t/T) + ruido a la envolvente, sin cortar. Es la referencia para el estimador ciego de
  la fase 6, porque así lo da la literatura (ACE). No sustituye a T20/T30 ISO.

### 4.6 Promedios en los resultados (lo que pide la norma)
1. En la toma: los 4 barridos.
2. En la combinación fuente–micrófono: tomas y orientaciones.
3. En la sala: **solo T20 y T30** se promedian (media ± σ, ISO 3382-2 §8).
4. EDT, C50, C80, D50, Ts y DRR **no se promedian en la sala**: describen cada posición
   (ISO 3382-1 A.5) y van en tablas por combinación.

---

## 5. Validación de la medida: la parte original (4 min)

**Idea clave:** no me fío solo del nivel; uso los 4 barridos como 4 realizaciones de la misma
medida y miro si *son la misma respuesta*.

### 5.1 Coherencia entre barridos
- γ²(f) = |Σ H_k|² / (K · Σ |H_k|²), con K = 4. Vale 1 si los 4 son idénticos.
- De ella sale una **SNR coherente**: r = (Kγ² − 1) / (K(1 − γ²)).
- Además calculo una **SNR de ruido** independiente, con el ruido de la cola de cada RIR tras el
  corte de Lundeby.
- **Si las dos SNR coinciden**, lo que baja la coherencia es ruido de fondo. **Si la coherente es
  mucho peor (> 6 dB)**, lo que la baja no es ruido: algo cambió entre barridos (alguien se movió,
  una puerta, la temperatura).
- Se calcula con y sin alinear: si sin alinear es mala y alineada buena, el problema es de
  sincronización, no de la sala.

### 5.2 Diagnóstico automático (en este orden)
1. ¿Hay señal? → si no, no se grabó la señal (dispositivo equivocado, volumen a cero).
2. ¿Sincronización? → deriva absurda, marcador central fuera, desfases que no se corrigen.
3. ¿Ruido o cambio en la sala? → comparación de las dos SNR.

El orden lo descubrí con las pruebas: al principio echaba la culpa a la sala en casos que eran
un xrun o una grabación sin señal.

### 5.3 Tres estados
- **Válida**: pasa todo.
- **Revisar**: falla un aviso (coherencia, desfase, nivel de pico…). Entra en los resultados pero
  hay que mirarla en la 5b.
- **Repetir**: falla algo grave (recorte, deriva no constante, rango dinámico en 250 Hz–4 kHz,
  armónicos, promedio que altera la respuesta). No entra.

### 5.4 Armónicos 2.º a 5.º
- VAP-SIM pide el 2.º armónico ≥ 40 dB por debajo. Lo extendí al 5.º porque una **saturación
  simétrica** (recorte suave del amplificador) solo genera armónicos impares: la prueba de
  aceptación con saturación tanh pasaba como válida mirando solo el 2.º.
- Es distorsión de toda la cadena, no solo del altavoz.

### 5.5 Repetibilidad entre tomas
- Tomas repetidas en la misma combinación: diferencia de parámetros en dB y en JND
  (ISO 3382-1 tabla A.1). Objetivo < 0,5 dB y < 1 JND; VAP-SIM pide ≥ 3 tomas.
- La recolocación del micrófono importa: Witew (2022) mide que mover 10–15 cm ya cambia el EDT de
  forma perceptible (D50, 36–69 cm). Por eso el protocolo pide ±5 cm y marcas en el suelo.

### 5.6 Cómo sé que la validación funciona: pruebas de aceptación
10 escenarios sintéticos: buena, ruido alto, recorte, saturación simétrica, xrun, deriva enorme,
solo ruido, cambio de sala del 0,1 %, etc. Cada uno tiene que dar el estado y el diagnóstico
correctos. Encontraron tres fallos reales que corregí (armónicos impares, orden del diagnóstico,
artefacto de mi propia simulación). Y hay una prueba que demuestra que **la coherencia ve un cambio
de sala que el nivel no ve**.

---

## 6. Qué dice la bibliografía (1–2 min)

| Fuente | Qué uso de ella |
|---|---|
| ISO 3382-1 / 3382-2 (+ Cor. 2009) | Posiciones, distancias, métodos, parámetros, JND, promedios, incertidumbre, informe |
| Documento de medida VAP-SIM | Medidas A–D, archivo de medida con marcadores, deriva, Kirkeby, criterios de calidad |
| Farina | Barrido exponencial y separación de armónicos |
| Novák | Barrido sincronizado |
| Allen y Berkley | Fuentes imagen para prever las primeras reflexiones |
| Witew 2022 | Reproducibilidad de la posición → ±5 cm |
| ACE Challenge / Gamper / Löllmann | DRR ±2,5 ms, T60 de referencia para el estimador ciego |
| Manual OmniMic | Formatos de exportación, configuración, calibración |

Revisé el código contra los 7 PDF de la bibliografía y el planteamiento es coherente con ellos.

---

## 7. Limitaciones y siguiente paso (1 min) — decirlo antes de que lo pregunte

- **Aún no se ha medido con el equipo real.** Todo está probado con simulaciones y tests; mañana
  hago una sesión de prueba (`docs/hojas_campo/00_sesion_prueba.md`).
- El **umbral de coherencia (0,999) es provisional**: lo calibraré con tomas buenas y perturbadas
  en el laboratorio.
- Con ruido muy bajo la SNR coherente se queda en ≈ 48 dB a 4 kHz por el error residual del
  remuestreo y alineado (≈ 0,01 muestras): es un límite del procesado, documentado.
- Las distancias de L1/L2 dependen de la IEC 60268-21, que no he podido consultar: están marcadas
  «por confirmar».
- El artículo de Karjalainen 2002 no está en la bibliografía: la implementación es mía a partir de
  la descripción del método; hay que añadirlo.
- Pendiente: una pestaña que compare medida y simulación de VAP-SIM en JND (las funciones
  `limitar_como_medida` y `diferencias_en_jnd` ya existen).

---

## 8. Preguntas probables y cómo responder

**¿Por qué no usas directamente el software de OmniMic?**
Porque no permite controlar la señal (marcadores para la deriva), no da los criterios de calidad
de la ISO ni de VAP-SIM y no guarda la grabación cruda. Lo uso como contraste: importo sus IR en la
pestaña 6 y comparo T20.

**¿Qué es la deriva de reloj y cuánto vale?**
La diferencia entre las frecuencias de muestreo reales del que reproduce y del que graba. Con
tarjeta y OmniMic suele ser de decenas de ppm; con un móvil puede ser más. Por encima de 500 ppm
el programa avisa de que algo está mal configurado (44,1 frente a 48 kHz son ≈ 88 000 ppm).

**¿Por qué 4 barridos y no 1?**
SNR +6 dB y, sobre todo, poder medir coherencia y repetibilidad. La ISO lo permite si se verifica
que el promedio no altera la respuesta, y el programa lo verifica en cada toma.

**¿Qué diferencia hay entre T20 y T30? ¿Cuál das?**
El tramo de la EDC que se ajusta (−5 a −25 dB o −5 a −35 dB). T30 necesita más rango dinámico
(45 dB). Se dan los dos; la tabla del recinto los promedia.

**¿Por qué EDT o C80 no se promedian en la sala?**
Porque describen la escucha en cada posición; la ISO 3382-1 los da por posición. T20/T30 son
propiedad de la sala.

**¿Qué es un JND?**
La diferencia mínima perceptible de cada parámetro (ISO 3382-1 tabla A.1): 5 % en EDT, 1 dB en
C80, 0,05 en D50, 10 ms en Ts. Lo uso para decidir si dos medidas son «iguales» en la práctica.

**¿Cómo eliges las posiciones?**
Método de la tabla 1, d_min de la ec. 1, separaciones λ/2 y λ/4, alturas normalizadas, sin
simetrías. El programa propone y comprueba.

**¿Cómo sabes que una toma es buena?**
Tres niveles: comprobaciones de nivel y cadena (recorte, pico, deriva, rango dinámico, armónicos),
coherencia entre barridos con diagnóstico, y repetibilidad entre tomas. Y lo he comprobado con
pruebas de aceptación sintéticas.

**¿Qué pasa si alguien se mueve durante la toma?**
La coherencia baja sin que suba el ruido: la SNR coherente queda > 6 dB por debajo de la SNR de
ruido y el diagnóstico dice «cambio en la sala»; la toma sale en Revisar.

**¿Por qué Karjalainen además de T20/T30?**
Porque la fase 6 (estimador ciego) se compara con la literatura, que usa un T60 de banda ancha
ajustado con ruido. No entra en los resultados ISO.

**¿Qué es Lundeby?**
Un método iterativo para encontrar el nivel de ruido y el instante en que la RIR se hunde en él,
para integrar Schroeder solo hasta ahí y compensar la parte perdida. Sin él, el ruido aplana la
EDC y alarga T.

**¿Cómo se relaciona con VAP-SIM?**
A2 reproduce la geometría de la simulación; la pestaña 6 compara reflexiones con las previstas por
fuentes imagen; los resultados se pueden comparar en JND con la simulación limitada a la misma
banda que la medida.

---

## 9. Chuleta de cifras

| Concepto | Valor |
|---|---|
| Frecuencia de muestreo | 48 kHz |
| Archivo de medida | ≈ 54 s: 3 marcadores + 4 barridos |
| Barrido | exponencial sincronizado, 10 s, 20 Hz–20 kHz, L = 1,45 s, 2 s de silencio detrás |
| 2.º armónico | llega 1,005 s antes que la respuesta lineal |
| Marcador | 0,5 s, 500 Hz–10 kHz |
| Deriva | avisa si > 500 ppm; marcador central < 0,5 muestras |
| Nivel de pico | −12 a −6 dBFS, recorte si > −0,5 dBFS |
| Rango dinámico | ≥ 45 dB (250 Hz–4 kHz, grave), ≥ 35 dB en el resto |
| Armónicos | 2.º a 5.º ≤ −40 dB |
| Repetibilidad | < 0,5 dB y < 1 JND |
| Coherencia | γ² ≥ 0,999 (provisional) |
| Desfase entre barridos tras alinear | ≤ 0,5 muestras |
| Diagnóstico «cambio en la sala» | SNR coherente > 6 dB por debajo de la SNR de ruido |
| DRR | ventana ±2,5 ms |
| Alturas | fuente 1,5 m, micrófono 1,2 m |
| Separaciones | mic–mic ≥ 2 m, a superficies ≥ 1 m, fuente–mic ≥ d_min |
| Métodos ISO 3382-2 | control ≥ 2 comb., ingeniería 6, precisión 12 |
| Bandas | octavas 125 Hz–8 kHz; tercios 100 Hz–8 kHz; banda ancha |
| Posición | reproducibilidad ±5 cm (Witew) |
| Pruebas | 62 tests, 10 escenarios de aceptación |

---

## 10. Cierre (20 s)

> «En resumen: el banco mide siguiendo la norma, sabe decir en el momento si una toma vale y por
> qué, guarda todo de forma trazable y deja los datos preparados para validar VAP-SIM. Lo siguiente
> es la sesión de prueba en el laboratorio para calibrar el umbral de coherencia y empezar las
> medidas reales.»
