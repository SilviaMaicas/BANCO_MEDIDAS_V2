# Validación de la señal y calidad de la medida

Especificación del módulo `banco_medidas/validacion.py` y de la pestaña **5b · Validación de la medida**.

## Objetivo

Antes de calcular parámetros acústicos, comprobar dos cosas:

1. **Que la grabación es una respuesta razonable al estímulo enviado.** La sala, el altavoz y el micrófono modifican el barrido, así que referencia y grabación no son idénticas. Lo que se comprueba es que la grabación guarda una relación lineal y estable con el barrido.
2. **Que la medida es fiable y reproducible:** hay rango dinámico suficiente, no hay recorte y las repeticiones coinciden.

La calidad de la señal no es la calidad acústica. Una coherencia alta significa que la medida es consistente con su excitación; no significa que la sala esté bien simulada. La comparación con VAP-SIM es un paso posterior.

## Elementos que se comparan

| Elemento | En el banco |
|---|---|
| Señal de referencia | `senal/medida_v1.wav`: 4 barridos ESS sincronizados de 20 Hz a 20 kHz y 3 marcadores |
| Señal registrada | `tomas/<nombre>.wav`, grabación cruda del OmniMic (o del dispositivo en C1/C2) |
| Respuesta al impulso | Una por barrido, tras corregir la deriva, más la media alineada (`.rir.npy`) |

Con OmniMic **no hay loopback**: el reproductor y el micrófono tienen relojes distintos. La sincronización se comprueba con los tres marcadores y con el desfase residual entre barridos.

## Módulos

| Módulo | Entrada | Salida | Criterio | Fuente del criterio | Si falla |
|---|---|---|---|---|---|
| Coherencia | 4 RIR (una por barrido), alineadas | γ²(f) y γ² por tercio, 100 Hz–8 kHz | γ² ≥ 0,999 por tercio en 125 Hz–4 kHz | **Provisional**: hay que calibrarlo con medidas reales | Revisar |
| SNR coherente | γ² y K | SNR por barrido y tercio: (K·γ² − 1)/(K·(1 − γ²)) | Se muestra; entra en el criterio anterior (0,999 ≈ 29 dB) | — | — |
| SNR por ruido de fondo | Cola de cada RIR, tras el corte de Lundeby | SNR por barrido y tercio, independiente de la coherencia | Se muestra; sirve para el diagnóstico | — | — |
| Diagnóstico | Todo lo anterior | Causa probable, en palabras | 1) ¿hay señal?; 2) ¿sincronización correcta?; 3) ¿lo explica el ruido o cambió la sala? (déficit > 6 dB) | Propio | — |
| Rango dinámico | RIR media por octava | Pico frente a ruido de Lundeby | ≥ 45 dB en 250 Hz–4 kHz; ≥ 35 dB en 125 Hz y 8 kHz | ISO 3382-2 §5.3.2; VAP-SIM 9.5 | Repetir (250 Hz–4 kHz) |
| Sincronización: deriva | 3 marcadores | ε (ppm) y residuo del marcador central | \|ε\| < 500 ppm; residuo < 0,5 muestras | VAP-SIM §7 y §11.1 | Repetir |
| Sincronización: marcadores | 3 marcadores | Posición teórica, detectada y ajustada; residuo de cada uno (gráfica) | — | VAP-SIM §7 | — |
| Sincronización: desfase | 4 RIR | Retardo fraccionario de cada barrido respecto al primero, medido y tras alinear | ≤ 0,5 muestras (pérdida < 0,6 dB a 8 kHz al promediar) | Propio | Revisar |
| Recorte | Grabación | Muestras a fondo de escala, porcentaje, racha más larga y pico | 0 muestras; pico < −0,5 dBFS | ISO 3382 §4.2.2.3 | Repetir |
| Nivel | Grabación | Pico (dBFS) | Entre −12 y −6 dBFS | VAP-SIM 9.5 | Revisar |
| Distorsión | Respuestas armónicas del barrido 1 | Nivel del 2.º al 5.º armónico respecto al lineal | Todos ≤ −40 dB | VAP-SIM 9.5 (para el 2.º); extendido al 5.º | Repetir (salvo D y L2) |
| Repetibilidad entre barridos | 4 RIR | Diferencia máxima de nivel por octava | < 0,5 dB | VAP-SIM §11.3 | Repetir |
| Promedio sin alterar | Media y RIR de cada barrido | EDT, T20 y T30 en JND; energía de 0 a 80 ms | ≤ 1 JND; ≤ 0,5 dB | ISO 3382-2 §5.3.2 | Repetir |
| Repetibilidad entre tomas | RIR de las tomas válidas de la misma combinación | Diferencia de nivel por octava; dispersión de T20 en JND | < 0,5 dB; ≤ 1 JND; al menos 3 tomas | VAP-SIM §10 y §11.3; ISO 3382-1 tabla A.1 | Revisar |
| Validación global | Todas las anteriores | Válida / Revisar / Repetir | — | — | — |

## Estados

- **Válida:** cumple todas las comprobaciones.
- **Revisar:** falla un aviso. La toma se puede usar, pero puede afectar a algunos resultados: por ejemplo, poca coherencia en agudos hace sospechar de C50 y D50 en esas bandas.
- **Repetir:** falla una comprobación grave. La toma se repite; no se corrige (VAP-SIM 9.5).

Los resultados de sala (pestaña 7) usan las tomas Válidas y las de Revisar. Las de Repetir no entran.

## Coherencia con barridos

La coherencia de Welch promedia segmentos de una señal estacionaria. Un barrido no lo es: en cada instante excita una sola frecuencia. Por eso se usan **las repeticiones del barrido como realizaciones**. Cada barrido k da H_k(f) = Y_k(f)/X(f) y, como X es la misma en todos,

γ²(f) = |Σ_k H_k(f)|² / (K · Σ_k |H_k(f)|²).

γ² vale 1 si las K respuestas son idénticas, y tiende a 1/K (0,25 con K = 4) si solo hay ruido. Con señal S y ruido incorrelado N en cada realización, E[γ²] = (K·S + N)/(K·(S + N)). De ahí sale la SNR por barrido.

- **Requisitos:**
  - la deriva tiene que estar corregida y los barridos alineados por el directo; si no, la coherencia mide el error de sincronización;
  - la ventana va desde el directo hasta el corte de Lundeby, con un fundido final.
- **Qué la hace bajar:**
  - el ruido de fondo;
  - la **variación temporal de la sala** entre barridos: corrientes de aire, cambios de temperatura, personas que se mueven. Es la misma parte variable que, según Farina (2000), el promediado rechaza junto con el ruido.
- **Lo que detecta y los demás controles no:** en simulación, si la sala se estira un 0,1 % en los barridos 2 y 4 (como un pequeño cambio de temperatura), γ² a 4 kHz cae de 1,000 a 0,81. Mientras tanto, el rango dinámico y la repetibilidad de nivel entre barridos (< 0,5 dB) siguen pasando (`tests/test_aceptacion.py`).
- **Límite:** la deconvolución concentra la energía del barrido y la SNR de la RIR es muy alta. En medidas buenas γ² queda muy cerca de 1, y la SNR coherente es más fácil de leer.

## Diagnóstico: ruido, sincronización o sala

Una coherencia baja puede tener tres causas. El diagnóstico las separa en este orden:

1. **No hay señal de medida:** γ² < 0,5 y SNR < 10 dB en la mayoría de las bandas. No sonó la fuente o se grabó la entrada equivocada.
2. **Sincronización:** marcador central a ≥ 0,5 muestras de la recta, deriva ≥ 500 ppm o desfase entre barridos > 0,5 muestras. Mientras haya un problema de sincronización, la coherencia no se atribuye a la sala.
3. **Ruido frente a cambio de la sala:** se compara la SNR coherente con la SNR medida con el ruido de la cola de cada barrido. Si la coherente queda más de 6 dB por debajo, el ruido no explica la falta de coherencia: la sala (o la cadena) ha cambiado entre barridos.

**Alineamiento.** Se guardan los desfases medidos y los que quedan tras alinear, y la coherencia con y sin alineamiento. El alineamiento solo desplaza cada RIR entera un retardo fraccionario (±2,5 ms alrededor del directo). Por eso no puede ocultar cambios en la cola.

**Límite del procesado.** Con poco ruido, la SNR coherente se queda por debajo de la medida con el ruido en agudos (≈ 48 dB a 4 kHz con 50 dB de SNR de grabación). Es el error residual del remuestreo y del alineamiento, equivalente a ~0,01 muestras. Está muy por encima del umbral, así que no produce avisos.

## Pruebas de aceptación

`tests/test_aceptacion.py` genera medidas sintéticas buenas y defectuosas y comprueba el estado, la comprobación que salta y el diagnóstico:

| Escenario | Estado | Lo detecta | Diagnóstico |
|---|---|---|---|
| Medida buena | Válida | — | coherentes |
| Ruido de fondo alto (SNR −5 dB) | Repetir | Rango dinámico | ruido |
| Recorte (×4 y saturación) | Repetir | Muestras recortadas | — |
| Nivel bajo (−34 dBFS) | Revisar | Nivel de pico | coherentes |
| Saturación simétrica (tanh) | Repetir | Armónicos (3.º a −28 dB) | — |
| Distorsión de 2.º orden | Repetir | Armónicos (2.º) | — |
| 50 muestras perdidas a mitad de toma | Repetir | Deriva constante | sincronización |
| Deriva de 900 ppm | Repetir | Deriva de reloj | sincronización |
| La sala cambia un 0,1 % entre barridos | Revisar | Coherencia | cambio en la sala |
| La sala cambia un 0,02 % (≈ 0,1 °C) | Revisar | Coherencia (la repetibilidad de nivel no lo ve) | cambio en la sala |
| Solo ruido (no sonó la fuente) | Repetir | Rango dinámico | sin relación con la señal |

**Errores que encontraron estas pruebas y ya están corregidos:**

- La saturación simétrica pasaba por buena, porque solo se miraba el 2.º armónico.
- El diagnóstico culpaba a la sala de problemas de sincronización y de grabaciones sin señal.
- La SNR por ruido se sobreestimaba unos 5 dB: la cola era más larga que la FFT y se truncaba.

## Pendiente

- **Calibrar los umbrales provisionales** (coherencia y desfase) con las primeras sesiones reales. Por ejemplo: la distribución de γ² en tomas que pasan todas las demás comprobaciones, y su caída al abrir una puerta o encender la climatización.
- Comparación medida/simulación en la interfaz. Las funciones `iso3382.diferencias_en_jnd` y `deconv.limitar_como_medida` existen, pero no tienen pantalla.
