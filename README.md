# Banco de medidas VAP-SIM (TFG)

Banco de medida y protocolo para el TFG *Caracterización y virtualización de altavoces de dispositivos de consumo y estimación ciega de parámetros acústicos de salas*. Sigue UNE-EN ISO 3382-1:2010 y UNE-EN ISO 3382-2:2008 (con su Erratum/Cor.1:2009) y el procedimiento VAP-SIM de medida de respuestas al impulso. Las medidas se toman con **OmniMic**.

- **Protocolo:** [`docs/PROTOCOLO.md`](docs/PROTOCOLO.md)
- **Hojas de campo:** [`docs/hojas_campo/`](docs/hojas_campo/)
- **Interfaz web del laboratorio:** [`app/laboratorio.py`](app/laboratorio.py)
- **Biblioteca de procesado:** [`banco_medidas/`](banco_medidas/)
- **Guía de uso de la interfaz (PDF):** [`docs/guia/guia_uso.pdf`](docs/guia/guia_uso.pdf) (fuente LaTeX en [`docs/guia/guia_uso.tex`](docs/guia/guia_uso.tex); se compila con `pdflatex guia_uso.tex` dos veces)

## Instalación (PC del laboratorio, Windows)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Uso

```bash
streamlit run app/laboratorio.py
```

Se abre en el navegador en http://localhost:8501. Los pasos son:

1. **Sesión y sala:** dimensiones, condiciones, modelo de OmniMic.
2. **Plan de posiciones:** fuentes y micrófonos en tablas editables (se pueden pegar desde Excel). Método de control, ingeniería o precisión. Comprueba d_min, separaciones y simetrías, sugiere posiciones de micrófono y da la incertidumbre prevista.
3. **Señal de medida:** archivo único con 4 barridos y 3 marcadores.
4. **Calibración:** sensibilidad en dBFS/Pa y ruido de fondo.
5. **Captura:** reproduce y graba OmniMic en crudo y muestra un semáforo de calidad al momento.
6. **Importar OmniMic:** IR en WAV, ETC en `.eto` (valores de banda ancha orientativos y qué superficie produce cada reflexión temprana) y series polares en FRD exportadas por su software.
7. **Resultados e informe:** promedio espacial e informe según ISO 3382-2 §9.2.

Sin hardware, el **modo simulado** genera grabaciones sintéticas para practicar el flujo completo. Los datos se guardan en `datos/<sesión>/`, o en la carpeta que indique la variable `BANCO_DATOS`, y no se suben a git.

## Pruebas

```bash
python -m pytest -q
```

Las pruebas comprueban con señales sintéticas que:

- la deriva de reloj se estima con un error < 0,1 ppm;
- T30 y EDT salen dentro del 2 % y del 5 % por toda la cadena, con deriva entre −250 y +150 ppm;
- T20 y T30 no tienen sesgo;
- las reflexiones previstas por el método de las imágenes se detectan y se asignan bien, y el `.eto` se lee con su cabecera;
- d_min, la incertidumbre de la tabla A.1 y el plan cumplen la norma, incluido el Cor.1:2009 para el método de control.

Las normas ISO/UNE tienen licencia de AENOR para la Universidad de Zaragoza y no se incluyen en el repositorio.
