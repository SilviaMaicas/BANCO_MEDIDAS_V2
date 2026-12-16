"""Interfaz web del banco de medidas (laboratorio).

Arranque, en el PC del laboratorio donde está conectado OmniMic:

    streamlit run app/laboratorio.py

y abrir http://localhost:8501. Sin tarjeta ni OmniMic (o con «modo
simulado» activado) la captura genera grabaciones sintéticas para ensayar
el flujo completo.
"""

from __future__ import annotations

import io
import json
import os
import sys

import numpy as np
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from banco_medidas import BANDAS_OCTAVA, captura  # noqa: E402
from banco_medidas.calibracion import ruido_por_octava, sensibilidad, tono  # noqa: E402
from banco_medidas.informe import grafica_T, informe_markdown, tabla_markdown  # noqa: E402
from banco_medidas.iso3382 import (analizar, curva_decaimiento, inicio_directo,  # noqa: E402
                                   lundeby)
from banco_medidas.metadatos import MEDIDAS, Toma, nombre_toma  # noqa: E402
from banco_medidas.omnimic import (FS_OMNIMIC, aviso_longitud_ir, leer_ir_omnimic,  # noqa: E402
                                   serie_polar_frd)
from banco_medidas.planificacion import (METODOS, Plan, Sala, combinaciones_necesarias,  # noqa: E402
                                         d_min, distancia_critica, frecuencia_schroeder,
                                         incertidumbre_relativa, sugerir_microfonos,
                                         verificar_plan)
from banco_medidas.proyecto import Sesion  # noqa: E402

RAIZ = os.environ.get("BANCO_DATOS", os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "datos"))

st.set_page_config(page_title="Banco de medidas VAP-SIM", page_icon="🎙️", layout="wide")


# ======================================================================= utilidades
def sesion_activa() -> Sesion | None:
    sid = st.session_state.get("sesion")
    return Sesion(RAIZ, sid) if sid else None


def figura_rir(h: np.ndarray, fs: int, titulo: str = ""):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(1, 2, figsize=(11, 3.2))
    t = np.arange(len(h)) / fs * 1000
    ax[0].plot(t, 20 * np.log10(np.abs(h) / (np.max(np.abs(h)) + 1e-30) + 1e-12), lw=0.5)
    ax[0].set_ylim(-90, 3)
    ax[0].set_xlabel("t (ms)")
    ax[0].set_ylabel("|h| (dB)")
    ax[0].set_title(titulo or "Respuesta al impulso")
    ax[0].grid(alpha=0.3)
    t0 = inicio_directo(h)
    from banco_medidas.filtros import filtrar_octava

    for fc in (125, 500, 2000, 8000):
        e = filtrar_octava(h, fs, fc)[t0:] ** 2
        lb = lundeby(e, fs)
        edc = curva_decaimiento(e, lb.t1, lb.C)
        ax[1].plot(np.arange(len(edc)) / fs * 1000, edc, label=f"{fc} Hz")
    ax[1].set_ylim(-60, 1)
    ax[1].set_xlabel("t desde el directo (ms)")
    ax[1].set_ylabel("EDC (dB)")
    ax[1].set_title("Curvas de Schroeder (con Lundeby)")
    ax[1].legend(fontsize=8)
    ax[1].grid(alpha=0.3)
    fig.tight_layout()
    return fig


def figura_plan(sala: Sala, fuentes: dict, mics: dict):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle

    fig, ax = plt.subplots(figsize=(5, 5 * sala.ancho / max(sala.largo, 1e-3)))
    ax.add_patch(Rectangle((0, 0), sala.largo, sala.ancho, fill=False, lw=2))
    ax.add_patch(Rectangle((1, 1), sala.largo - 2, sala.ancho - 2, fill=False, ls=":", color="gray"))
    dm = d_min(sala.V, sala.T_est, sala.temp_c)
    for n, p in fuentes.items():
        ax.plot(p[0], p[1], "rs", ms=10)
        ax.annotate(n, p[:2], xytext=(4, 4), textcoords="offset points", color="r")
        ax.add_patch(Circle(p[:2], dm, fill=False, color="r", ls="--", alpha=0.5))
    for n, p in mics.items():
        ax.plot(p[0], p[1], "bo", ms=8)
        ax.annotate(n, p[:2], xytext=(4, 4), textcoords="offset points", color="b")
    ax.set_xlim(-0.2, sala.largo + 0.2)
    ax.set_ylim(-0.2, sala.ancho + 0.2)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.set_title("Planta: origen (0,0,0) en la esquina como en VAP-SIM\n"
                 "-- d_min alrededor de cada fuente · ··· 1 m a paredes", fontsize=9)
    fig.tight_layout()
    return fig


def mostrar_comprobaciones(comp: list[dict]):
    filas = [{"": "✅" if c["ok"] else ("❌" if c["grave"] else "⚠️"), "Comprobación": c["nombre"],
              "Valor": c["valor"], "Criterio": c["criterio"]} for c in comp]
    st.dataframe(filas, hide_index=True, use_container_width=True)


# ======================================================================= páginas
def pagina_sesion():
    st.header("1 · Sesión y sala")
    existentes = Sesion.listar(RAIZ)
    c1, c2 = st.columns([2, 1])
    with c2:
        st.subheader("Abrir sesión")
        if existentes:
            sel = st.selectbox("Sesiones", existentes)
            if st.button("Abrir"):
                st.session_state["sesion"] = sel
                st.rerun()
        else:
            st.info("Aún no hay sesiones.")
    with c1:
        st.subheader("Nueva sesión / editar")
        s = sesion_activa()
        d = (s.cargar("sesion.json") if s else None) or {}
        with st.form("form_sesion"):
            sid = st.text_input("Código (S01, S02…)", d.get("id", f"S{len(existentes) + 1:02d}"))
            nombre = st.text_input("Sala", d.get("sala", {}).get("nombre", "Despacho"))
            ubic = st.text_input("Ubicación", d.get("sala", {}).get("ubicacion", "EINA, Universidad de Zaragoza"))
            cc = st.columns(4)
            largo = cc[0].number_input("Largo x (m)", 1.0, 100.0, float(d.get("sala", {}).get("largo", 6.0)), 0.01)
            ancho = cc[1].number_input("Ancho y (m)", 1.0, 100.0, float(d.get("sala", {}).get("ancho", 5.0)), 0.01)
            alto = cc[2].number_input("Alto z (m)", 1.0, 30.0, float(d.get("sala", {}).get("alto", 2.8)), 0.01)
            T_est = cc[3].number_input("T estimado (s)", 0.1, 5.0, float(d.get("sala", {}).get("T_est", 0.5)), 0.05)
            estado = st.text_area("Estado de la sala (mobiliario, puertas, climatización)",
                                  d.get("sala", {}).get("estado", "Amueblada, puertas y ventanas cerradas, climatización apagada"))
            cc = st.columns(3)
            temp = cc[0].number_input("Temperatura (°C)", -10.0, 45.0, float(d.get("temperatura_c", 21.0)), 0.1)
            hum = cc[1].number_input("Humedad relativa (%)", 0.0, 100.0, float(d.get("humedad_pct", 45.0)), 1.0)
            pers = cc[2].number_input("Personas en la sala", 0, 10, int(d.get("personas_en_sala", 1)))
            modelo = st.radio("Modelo de OmniMic", list(FS_OMNIMIC), horizontal=True,
                              index=list(FS_OMNIMIC).index(d.get("omnimic", "V2")))
            serie = st.text_input("N.º de serie de OmniMic", d.get("omnimic_serie", ""))
            equipos = st.text_area("Resto de equipos (modelo y n.º de serie)",
                                   d.get("equipos", "Fuente dodecaédrica B&K 4296 + amplificador; interfaz de audio …"))
            operador = st.text_input("Operador/a", d.get("operador", ""))
            if st.form_submit_button("Guardar sesión"):
                ses = Sesion(RAIZ, sid)
                datos = {"id": sid, "sala": {"nombre": nombre, "ubicacion": ubic, "largo": largo,
                                             "ancho": ancho, "alto": alto, "T_est": T_est,
                                             "volumen_m3": round(largo * ancho * alto, 2), "estado": estado},
                         "temperatura_c": temp, "humedad_pct": hum, "personas_en_sala": pers,
                         "omnimic": modelo, "omnimic_serie": serie, "fs": FS_OMNIMIC[modelo],
                         "equipos": equipos, "operador": operador}
                if ses.cargar("sesion.json"):
                    ses.guardar("sesion.json", datos)
                else:
                    ses.crear(datos)
                st.session_state["sesion"] = sid
                st.success(f"Sesión {sid} guardada en {ses.dir}")
    s = sesion_activa()
    if s and (d := s.cargar("sesion.json")):
        sala = d["sala"]
        V = sala["volumen_m3"]
        st.subheader("Estimaciones previas")
        m = st.columns(4)
        m[0].metric("Volumen", f"{V:.1f} m³")
        m[1].metric("d_min (ISO 3382-2 ec. 1)", f"{d_min(V, sala['T_est'], d['temperatura_c']):.2f} m")
        m[2].metric("Distancia crítica (omni)", f"{distancia_critica(V, sala['T_est']):.2f} m")
        m[3].metric("Frecuencia de Schroeder", f"{frecuencia_schroeder(V, sala['T_est']):.0f} Hz")


def pagina_plan():
    st.header("2 · Plan de posiciones (ISO 3382-2 §4.3)")
    s = sesion_activa()
    if not s:
        st.warning("Abre o crea una sesión primero.")
        return
    d = s.cargar("sesion.json")
    sd = d["sala"]
    sala = Sala(sd["nombre"], sd["largo"], sd["ancho"], sd["alto"], sd["T_est"], d["temperatura_c"])
    plan = s.cargar("plan.json") or {}
    metodo = st.radio("Método", list(METODOS), horizontal=True,
                      index=list(METODOS).index(plan.get("metodo", "ingenieria")),
                      help="Control: ≥1 fuente, ≥2 combinaciones (Cor.1:2009). Ingeniería: ≥2 fuentes, "
                           "≥6 combinaciones. Precisión: ≥2 fuentes, ≥12 combinaciones.")
    st.caption(f"Precisión nominal en octavas: {METODOS[metodo]['precision_octava'] * 100:.1f} %; "
               f"mínimo {METODOS[metodo]['combinaciones']} combinaciones, "
               f"{METODOS[metodo]['fuentes']} fuentes, {METODOS[metodo]['microfonos']} micrófonos.")
    st.subheader("Fuentes (centro acústico a 1,5 m)")
    fuentes_txt = st.text_area("Una por línea: nombre x y z", "\n".join(
        f"{k} {v[0]} {v[1]} {v[2]}" for k, v in plan.get("fuentes", {
            "F1": [1.2, 1.3, 1.5], "F2": [round(sala.largo - 1.1, 2), round(sala.ancho - 1.2, 2), 1.5]}).items()))
    fuentes = {}
    for linea in fuentes_txt.splitlines():
        p = linea.split()
        if len(p) == 4:
            fuentes[p[0]] = tuple(float(x) for x in p[1:])
    c1, c2 = st.columns([1, 1])
    with c1:
        n_mic = st.number_input("Número de posiciones de micrófono", 2, 12,
                                max(len(plan.get("microfonos", {})), METODOS[metodo]["microfonos"], 3))
        if st.button("Sugerir posiciones de micrófono"):
            st.session_state["mics_txt"] = "\n".join(
                f"{k} {v[0]} {v[1]} {v[2]}" for k, v in sugerir_microfonos(sala, fuentes, int(n_mic)).items())
        mics_txt = st.text_area("Micrófonos (nombre x y z, altura 1,2 m)", st.session_state.get(
            "mics_txt", "\n".join(f"{k} {v[0]} {v[1]} {v[2]}" for k, v in plan.get("microfonos", {}).items())),
            height=180)
    mics = {}
    for linea in mics_txt.splitlines():
        p = linea.split()
        if len(p) == 4:
            mics[p[0].rstrip("*")] = tuple(float(x) for x in p[1:])
    pl = Plan(sala, fuentes, mics, metodo)
    v = verificar_plan(pl)
    with c2:
        st.pyplot(figura_plan(sala, fuentes, mics))
    if v["cumple"]:
        st.success(f"El plan cumple el método de {metodo}: {len(v['combinaciones'])} combinaciones.")
    for e in v["errores"]:
        st.error(e)
    for a in v["avisos"]:
        st.warning(a)
    st.subheader("Incertidumbre prevista de T20 (ISO 3382-2 ec. A.4, n = 10)")
    N = max(len(v["combinaciones"]), 1)
    st.dataframe([{"Banda (Hz)": int(fc),
                   "σ(T20)/T20 (%)": round(100 * incertidumbre_relativa(sala.T_est, fc, N, 20), 1),
                   "N para 5 %": combinaciones_necesarias(sala.T_est, fc, 0.05)}
                  for fc in BANDAS_OCTAVA[:-1]], hide_index=True)
    if st.button("Guardar plan", type="primary"):
        s.guardar("plan.json", {"metodo": metodo, "fuentes": fuentes, "microfonos": mics,
                                "combinaciones": v["combinaciones"], "d_min": v["d_min"],
                                "avisos": v["avisos"], "errores": v["errores"]})
        st.success("Plan guardado.")


def pagina_senal():
    st.header("3 · Señal de medida")
    s = sesion_activa()
    if not s:
        st.warning("Abre o crea una sesión primero.")
        return
    am = s.archivo_medida()
    desc = am.descripcion()
    st.write(f"Archivo único para todas las medidas (VAP-SIM 9.4): {desc['duracion_s']:.1f} s a {am.fs} Hz, "
             f"pico {desc['nivel_pico_dbfs']} dBFS, 4 barridos {desc['barrido']['f1']:.0f} Hz–"
             f"{desc['barrido']['f2'] / 1000:.0f} kHz de {desc['barrido']['T']:.2f} s "
             f"(L = {desc['barrido']['L']:.2f} s, sincronizado) y 3 marcadores 500 Hz–10 kHz.")
    st.audio(s.ruta("senal", "medida_v1.wav"))
    with open(s.ruta("senal", "medida_v1.wav"), "rb") as f:
        st.download_button("Descargar WAV (para reproducir desde el dispositivo bajo prueba)", f,
                           file_name=f"{s.id}_medida_v1.wav")
    st.json(desc, expanded=False)
    st.info("Para las medidas B (altavoz del dispositivo) copia el WAV al dispositivo y reprodúcelo con un "
            "reproductor que no remuestree ni normalice; desactiva mejoras de audio. Bluetooth queda excluido "
            "para RIR (códec y latencia variable).")


def _selector_dispositivos(fs):
    devs = captura.dispositivos()
    simulado = st.toggle("Modo simulado (sin hardware)", value=not devs)
    if simulado or not devs:
        return None, None, True
    entradas = [d for d in devs if d["entradas"] > 0]
    salidas = [d for d in devs if d["salidas"] > 0]
    om = captura.buscar_omnimic()
    i_def = entradas.index(om[0]) if om else 0
    c = st.columns(2)
    ent = c[0].selectbox("Entrada (OmniMic)", entradas, index=i_def,
                         format_func=lambda d: f"{d['id']}: {d['nombre']} [{d['api']}]")
    sal = c[1].selectbox("Salida (interfaz → amplificador)", salidas,
                         format_func=lambda d: f"{d['id']}: {d['nombre']} [{d['api']}]")
    if int(ent["fs"]) != fs:
        st.warning(f"El dispositivo de entrada informa {ent['fs']:.0f} Hz; la sesión usa {fs} Hz. "
                   "Configura OmniMic en Windows (V2: 2 canales, 48 kHz).")
    if "WASAPI" not in ent["api"].upper():
        st.caption("Recomendado en Windows: API WASAPI en modo exclusivo (sin remuestreo del sistema).")
    return ent["id"], sal["id"], False


def pagina_calibracion():
    st.header("4 · Calibración de nivel y ruido de fondo")
    s = sesion_activa()
    if not s:
        st.warning("Abre o crea una sesión primero.")
        return
    d = s.cargar("sesion.json")
    fs = d["fs"]
    ent, sal, simulado = _selector_dispositivos(fs)
    cal = s.cargar(os.path.join("calibracion", "sensibilidad.json"), {})
    st.subheader("Sensibilidad (dBFS/Pa)")
    modo = st.radio("Referencia", ["Calibrador 94 dB a 1 kHz (con adaptador)",
                                   "Cruzada con el medidor SPL de OmniMic"], horizontal=True)
    spl = 94.0
    if modo.startswith("Cruzada"):
        st.markdown("1. Reproduce el tono de 1 kHz (botón abajo o *Signal Generator* de OmniMic).  \n"
                    "2. Lee el nivel en la pestaña **SPL Meter** del software de OmniMic.  \n"
                    "3. Cierra el software de OmniMic y graba aquí el mismo tono.")
        spl = st.number_input("Nivel leído en OmniMic (dB SPL)", 40.0, 130.0, 85.0, 0.1)
    if st.button("Grabar 10 s de referencia"):
        if simulado:
            x = tono(fs, dbfs=-20) + 1e-5 * np.random.default_rng().standard_normal(10 * fs)
            x = x[:, None]
        else:
            x = captura.grabar(10, fs, ent)
        sens = sensibilidad(x[:, 0], fs, spl)
        cal = {"sensibilidad_dbfs_pa": sens, "referencia_db_spl": spl, "modo": modo}
        s.guardar(os.path.join("calibracion", "sensibilidad.json"), cal)
        st.success(f"Sensibilidad: {sens:.2f} dBFS/Pa. No toques la ganancia de entrada a partir de ahora.")
    if cal:
        st.metric("Sensibilidad guardada", f"{cal['sensibilidad_dbfs_pa']:.2f} dBFS/Pa")
    st.subheader("Ruido de fondo (30 s, sala en condiciones de medida)")
    if st.button("Grabar ruido de fondo"):
        x = (np.random.default_rng().standard_normal((30 * fs, 1)) * 1e-4) if simulado else captura.grabar(30, fs, ent)
        r = ruido_por_octava(x[:, 0], fs, cal.get("sensibilidad_dbfs_pa"))
        s.guardar(os.path.join("calibracion", "ruido_fondo.json"), r)
        st.bar_chart({f"{k} Hz": v for k, v in r.items()})
        st.caption("dB SPL si hay sensibilidad; si no, dBFS. Sirve para Lundeby y para el modelo de ruido de VAP-SIM.")


def pagina_captura():
    st.header("5 · Captura de tomas")
    s = sesion_activa()
    if not s:
        st.warning("Abre o crea una sesión primero.")
        return
    d = s.cargar("sesion.json")
    plan = s.cargar("plan.json") or {}
    fs = d["fs"]
    am = s.archivo_medida()
    ent, sal, simulado = _selector_dispositivos(fs)
    c = st.columns(4)
    medida = c[0].selectbox("Medida", list(MEDIDAS), format_func=lambda k: f"{k} · {MEDIDAS[k]}")
    fuente = c[1].text_input("Fuente", "dodeca" if medida.startswith("A") else "disp")
    pf = c[2].selectbox("Pos. fuente", list(plan.get("fuentes", {"F1": 0})) + ["Fx"])
    pm = c[3].selectbox("Pos. micrófono", list(plan.get("microfonos", {"M1": 0})) + ["Mx"])
    c = st.columns(4)
    orient = c[0].selectbox("Orientación (°)", [0, 24, 48] if medida == "A1" else list(range(0, 360, 15)))
    toma_n = s.siguiente_toma(medida, fuente, pf, pm, orient)
    c[1].metric("Toma", toma_n)
    pers = c[2].number_input("Personas en la sala", 0, 5, int(d.get("personas_en_sala", 1)))
    vol = c[3].text_input("Volumen del dispositivo", "")
    incid = st.text_input("Incidencias", "")
    cal = s.cargar(os.path.join("calibracion", "sensibilidad.json"), {})
    nombre = nombre_toma(s.id, medida, fuente, pf, pm, orient, toma_n)
    st.caption(f"Se guardará como `tomas/{nombre}.wav` + `.json`")
    if st.button("▶ Medir", type="primary"):
        with st.spinner("Reproduciendo y grabando (~1 min). Silencio en la sala…"):
            if simulado:
                g = captura.simular(am.senal, fs, T60=d["sala"]["T_est"], semilla=toma_n)
            else:
                g = captura.reproducir_y_grabar(am.senal, fs, sal, ent)
        meta = Toma(s.id, medida, fuente, pf, pm, int(orient), toma_n,
                    list(plan.get("fuentes", {}).get(pf, [])), list(plan.get("microfonos", {}).get(pm, [])),
                    equipos={"omnimic": f"{d['omnimic']} {d.get('omnimic_serie', '')}", "resto": d["equipos"]},
                    volumen_dispositivo=vol or None, sensibilidad_dbfs_pa=cal.get("sensibilidad_dbfs_pa"),
                    temperatura_c=d["temperatura_c"], humedad_pct=d["humedad_pct"], personas_en_sala=pers,
                    senal={"archivo": "medida_v1", **{k: am.descripcion()[k] for k in ("version", "fs", "Np")}},
                    ruta_captura="simulado" if simulado else "omnimic_crudo", incidencias=incid)
        s.guardar_toma(nombre, g, fs, meta.__dict__)
        st.session_state["ultima"] = nombre
    ultima = st.session_state.get("ultima")
    if ultima:
        r = s.procesar_toma(ultima)
        st.subheader(f"Resultado de {ultima}")
        (st.success if r["valida"] else st.error)(
            "Toma válida" if r["valida"] else "Toma NO válida: repetir (no se corrige)")
        mostrar_comprobaciones(r["comprobaciones"])
        st.pyplot(figura_rir(s.rir(ultima), r["fs"], ultima))
        st.dataframe([{"Banda": k, **{p: (round(v, 3) if isinstance(v, float) else v)
                                      for p, v in b.items() if p in ("T20", "T30", "EDT", "C50", "D50", "DRR",
                                                                      "rango_dinamico_db")}}
                      for k, b in r["parametros"].items()], hide_index=True)
        if st.button("Marcar como descartada"):
            ruta = s.ruta("tomas", ultima + ".json")
            m = json.load(open(ruta, encoding="utf-8"))
            m["descartada"] = True
            json.dump(m, open(ruta, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
            st.info("Descartada; graba otra toma.")
    st.subheader("Progreso del plan (medida A1)")
    hechas = {(t["pos_fuente"], t["pos_mic"], int(t["orientacion"])) for t in s.tomas("A1")}
    filas = []
    for f, m in plan.get("combinaciones", []):
        filas.append({"Combinación": f"{f}-{m}",
                      **{f"{o}°": "✅" if (f, m, o) in hechas else "·" for o in (0, 24, 48)}})
    if filas:
        st.dataframe(filas, hide_index=True)


def pagina_omnimic():
    st.header("6 · Importar del software de OmniMic")
    s = sesion_activa()
    if not s:
        st.warning("Abre o crea una sesión primero.")
        return
    d = s.cargar("sesion.json")
    st.markdown("**IR exportada** (clic derecho sobre la gráfica de IR en *Frequency Response* → WAV, "
                "≈ 620 ms, 0 ms en el pico). Se procesa con el mismo código ISO.")
    f = st.file_uploader("IR de OmniMic (.wav)", type=["wav"], accept_multiple_files=True)
    for up in f or []:
        ruta = s.ruta("omnimic", up.name)
        with open(ruta, "wb") as fh:
            fh.write(up.getbuffer())
        h, fs = leer_ir_omnimic(ruta)
        av = aviso_longitud_ir(d["sala"]["T_est"], fs, len(h))
        if av:
            st.warning(f"{up.name}: {av}")
        bandas = analizar(h, fs)
        st.pyplot(figura_rir(h, fs, up.name))
        st.dataframe([{"Banda": int(b.fc), "EDT": round(b.EDT, 3), "T20": round(b.T20, 3), "T30": round(b.T30, 3),
                       "C50": round(b.C50, 2), "avisos": "; ".join(b.avisos)} for b in bandas], hide_index=True)
    st.markdown("**Serie polar en FRD** (*Save Curve to Text File (auto-increment)*; el número final del "
                "nombre es el ángulo, como hace OmniMic).")
    frds = st.file_uploader("Curvas .frd", type=["frd", "txt"], accept_multiple_files=True)
    if frds and len(frds) >= 3:
        rutas = []
        for up in frds:
            ruta = s.ruta("omnimic", up.name)
            with open(ruta, "wb") as fh:
                fh.write(up.getbuffer())
            rutas.append(ruta)
        sp = serie_polar_frd(rutas)
        import matplotlib.pyplot as plt

        ref = int(np.argmin(np.abs(sp["angulos"])))
        fig, ax = plt.subplots(figsize=(9, 3.5))
        im = ax.pcolormesh(sp["f"], sp["angulos"], sp["db"] - sp["db"][ref], vmin=-15, vmax=3, shading="auto")
        ax.set_xscale("log")
        ax.set_xlabel("Frecuencia (Hz)")
        ax.set_ylabel("Ángulo (°)")
        fig.colorbar(im, label="dB respecto a 0°")
        st.pyplot(fig)
        bandas = []
        for fc in BANDAS_OCTAVA:
            sel = (sp["f"] >= fc / np.sqrt(2)) & (sp["f"] < fc * np.sqrt(2))
            bandas.append(10 * np.log10(np.mean(10 ** (sp["db"][:, sel] / 10), axis=1)))
        patron = np.array(bandas).T
        patron -= patron[ref]
        st.dataframe([{"Ángulo": a, **{f"{int(fc)} Hz": round(patron[i, j], 1)
                                        for j, fc in enumerate(BANDAS_OCTAVA)}}
                      for i, a in enumerate(sp["angulos"])], hide_index=True)
        buf = io.StringIO()
        json.dump({"angulos": sp["angulos"].tolist(), "bandas": list(BANDAS_OCTAVA),
                   "patron_db": patron.round(2).tolist()}, buf, indent=1)
        st.download_button("Descargar patrón por bandas (JSON para VAP-SIM)", buf.getvalue(),
                           file_name="directividad_bandas.json")


def pagina_resultados():
    st.header("7 · Resultados de la sala e informe")
    s = sesion_activa()
    if not s:
        st.warning("Abre o crea una sesión primero.")
        return
    medida = st.selectbox("Medida", ["A1", "A2", "B", "C1"])
    if st.button("Procesar todas las tomas"):
        st.session_state["res_sala"] = s.resultados_sala(medida)
    r = st.session_state.get("res_sala")
    if not r or not r["espacial"]:
        st.info("Sin resultados todavía (o ninguna toma válida).")
        return
    st.write(f"Combinaciones válidas: {len(r['por_combinacion'])} — tomas por combinación: {r['n_tomas']}")
    st.markdown(tabla_markdown(r["espacial"]))
    png = s.ruta("resultados", f"{medida}_T20.png")
    grafica_T(r["espacial"], png)
    st.image(png)
    if st.button("Generar informe ISO 3382-2 §9.2"):
        d = s.cargar("sesion.json")
        plan = s.cargar("plan.json") or {}
        sesion = {**d, "fuente": "dodecaedro B&K 4296 + amplificador",
                  "senal": "20 Hz–20 kHz, 4 barridos de 10 s con marcadores", "fecha": None}
        sesion.pop("fecha")
        md = informe_markdown(d["sala"], sesion, plan, r["espacial"], r["por_combinacion"],
                              os.path.basename(png))
        ruta = s.ruta("resultados", f"informe_{medida}.md")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(md)
        s.guardar(os.path.join("resultados", f"{medida}_resultados.json"), r)
        st.success(f"Informe guardado en {ruta}")
        st.download_button("Descargar informe (Markdown)", md, file_name=f"informe_{s.id}_{medida}.md")
        st.markdown(md)


def pagina_protocolo():
    st.header("Protocolo y hojas de campo")
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
    docs = ["PROTOCOLO.md"] + [os.path.join("hojas_campo", n) for n in
                               sorted(os.listdir(os.path.join(base, "hojas_campo")))]
    sel = st.selectbox("Documento", docs)
    with open(os.path.join(base, sel), encoding="utf-8") as f:
        texto = f.read()
    if sel.startswith("hojas_campo"):
        st.caption("Marca los pasos según los completas (se guardan en la sesión del navegador).")
        for i, linea in enumerate(texto.splitlines()):
            if linea.strip().startswith("- [ ]"):
                st.checkbox(linea.strip()[5:].strip(), key=f"{sel}-{i}")
            elif linea.strip():
                st.markdown(linea)
    else:
        st.markdown(texto)


PAGINAS = {
    "1 · Sesión y sala": pagina_sesion,
    "2 · Plan de posiciones": pagina_plan,
    "3 · Señal de medida": pagina_senal,
    "4 · Calibración": pagina_calibracion,
    "5 · Captura": pagina_captura,
    "6 · Importar OmniMic": pagina_omnimic,
    "7 · Resultados e informe": pagina_resultados,
    "Protocolo": pagina_protocolo,
}

with st.sidebar:
    st.title("Banco de medidas")
    st.caption("TFG · VAP-SIM · ISO 3382 · OmniMic")
    s = sesion_activa()
    st.write(f"Sesión activa: **{s.id if s else '—'}**")
    pagina = st.radio("Paso", list(PAGINAS))
    st.caption(f"Datos en `{RAIZ}`")

PAGINAS[pagina]()
