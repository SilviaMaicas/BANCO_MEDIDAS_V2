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
from banco_medidas.informe import grafica_T, informe_markdown, tabla_markdown, tabla_por_posicion  # noqa: E402
from banco_medidas.iso3382 import (analizar, curva_decaimiento, inicio_directo,  # noqa: E402
                                   lundeby)
from banco_medidas.metadatos import CAMPO, MEDIDAS, Toma, error_codigo_sesion, nombre_toma  # noqa: E402
from banco_medidas.omnimic import (FS_OMNIMIC, aviso_longitud_ir, leer_ir_omnimic,  # noqa: E402
                                   serie_polar_frd)
from banco_medidas.planificacion import (METODOS, Plan, Sala, combinaciones_necesarias,  # noqa: E402
                                         d_min, distancia_critica, frecuencia_schroeder,
                                         incertidumbre_relativa, sugerir_microfonos,
                                         verificar_plan)
from banco_medidas.proyecto import Sesion  # noqa: E402
from banco_medidas import distancias  # noqa: E402
from banco_medidas.omnimic import leer_eto  # noqa: E402
from banco_medidas.reflexiones import (analizar_etc, asignar, detectar, etc_desde_rir,  # noqa: E402
                                       indice_directo, mesa, predecir, superficies_sala,
                                       velocidad_sonido)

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
            sid = st.text_input("Código (S01, S02…)", d.get("id", f"S{len(existentes) + 1:02d}"),
                                help="Una S y dos cifras. Va al principio del nombre de cada archivo.")
            desc = st.text_input("Descripción", d.get("descripcion", ""),
                                 placeholder="Prueba de funcionamiento, despacho 1, …")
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
                sid = sid.strip().upper()
                if (err := error_codigo_sesion(sid)):
                    st.error(err)
                    st.stop()
                ses = Sesion(RAIZ, sid)
                datos = {"id": sid, "descripcion": desc, "sala": {"nombre": nombre, "ubicacion": ubic, "largo": largo,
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
    if s and (err := error_codigo_sesion(s.id)):
        st.error(err)
        cc = st.columns([1, 2])
        nuevo = cc[0].text_input("Nuevo código", f"S{len(existentes) + 1:02d}", key="nuevo_codigo").strip().upper()
        if cc[0].button("Cambiar el código"):
            if (e2 := error_codigo_sesion(nuevo)):
                st.error(e2)
            else:
                try:
                    antiguo = s.id
                    s.renombrar(nuevo)
                    d0 = s.cargar("sesion.json")
                    if not d0.get("descripcion"):
                        d0["descripcion"] = antiguo  # se conserva el nombre que se había escrito
                        s.guardar("sesion.json", d0)
                    st.session_state["sesion"] = nuevo
                    st.rerun()
                except (ValueError, OSError) as e:
                    st.error(f"No se ha podido cambiar: {e}")
    if s and (d := s.cargar("sesion.json")):
        sala = d["sala"]
        V = sala["volumen_m3"]
        st.subheader("Estimaciones previas")
        m = st.columns(4)
        m[0].metric("Volumen", f"{V:.1f} m³")
        m[1].metric("d_min (ISO 3382-2 ec. 1)", f"{d_min(V, sala['T_est'], d['temperatura_c']):.2f} m")
        m[2].metric("Distancia crítica (omni)", f"{distancia_critica(V, sala['T_est']):.2f} m")
        m[3].metric("Frecuencia de Schroeder", f"{frecuencia_schroeder(V, sala['T_est']):.0f} Hz")


def editor_posiciones(posiciones: dict, prefijo: str, z_def: float, sala: Sala, clave: str) -> dict:
    """Tabla editable de posiciones (nombre, x, y, z). Devuelve {nombre: (x, y, z)}."""
    import pandas as pd

    filas = [{"Nombre": k.rstrip("*"), "x (m)": float(v[0]), "y (m)": float(v[1]), "z (m)": float(v[2]),
              "Nota": "relajada la separación" if k.endswith("*") else ""}
             for k, v in posiciones.items()]
    df = pd.DataFrame(filas, columns=["Nombre", "x (m)", "y (m)", "z (m)", "Nota"])
    ed = st.data_editor(
        df, key=clave, num_rows="dynamic", hide_index=True, use_container_width=True,
        column_config={
            "Nombre": st.column_config.TextColumn(help=f"Por ejemplo {prefijo}1. Si lo dejas vacío se numera solo."),
            "x (m)": st.column_config.NumberColumn(min_value=0.0, max_value=float(sala.largo), step=0.01, format="%.2f"),
            "y (m)": st.column_config.NumberColumn(min_value=0.0, max_value=float(sala.ancho), step=0.01, format="%.2f"),
            "z (m)": st.column_config.NumberColumn(min_value=0.0, max_value=float(sala.alto), step=0.01, format="%.2f",
                                                   default=z_def),
            "Nota": st.column_config.TextColumn(help="Solo para ti; no se guarda en el plan."),
        })
    out, incompletas = {}, 0
    for _, r in ed.iterrows():
        xyz = [r["x (m)"], r["y (m)"], r["z (m)"]]
        if any(pd.isna(v) for v in xyz):
            if any(not pd.isna(v) for v in xyz) or (isinstance(r["Nombre"], str) and r["Nombre"].strip()):
                incompletas += 1
            continue
        nombre = str(r["Nombre"]).strip() if isinstance(r["Nombre"], str) and r["Nombre"].strip() else ""
        if not nombre:
            i = 1
            while f"{prefijo}{i}" in out or f"{prefijo}{i}" in set(ed["Nombre"].dropna()):
                i += 1
            nombre = f"{prefijo}{i}"
        if not CAMPO.match(nombre):
            st.warning(f"El nombre «{nombre}» solo puede llevar letras sin tilde, números y guiones "
                       "(sin espacios ni «_»): esa fila no se tiene en cuenta.")
            continue
        if nombre in out:
            st.warning(f"El nombre {nombre} está repetido: solo cuenta la primera fila.")
            continue
        out[nombre] = tuple(round(float(v), 3) for v in xyz)
    if incompletas:
        st.warning(f"{incompletas} fila(s) sin x, y o z: no se tienen en cuenta.")
    return out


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
    st.caption("Coordenadas en metros con el origen en una esquina del suelo (x = largo, y = ancho, z = alto). "
               "Añade filas con la última línea de la tabla, bórralas seleccionándolas y pulsando la papelera, "
               "o pega varias filas copiadas de Excel.")
    st.subheader("Fuentes (centro acústico a 1,5 m)")
    fuentes = editor_posiciones(plan.get("fuentes") or {
        "F1": [1.2, 1.3, 1.5], "F2": [round(sala.largo - 1.1, 2), round(sala.ancho - 1.2, 2), 1.5]},
        "F", 1.5, sala, "ed_fuentes")
    c1, c2 = st.columns([1, 1])
    with c1:
        st.subheader("Micrófonos (a 1,2 m)")
        n_mic = st.number_input("Número de posiciones de micrófono", 2, 12,
                                max(len(plan.get("microfonos", {})), METODOS[metodo]["microfonos"], 3))
        if st.button("Sugerir posiciones de micrófono",
                     help="Sustituye la tabla por posiciones que cumplen d_min, 2 m entre micrófonos y 1 m a "
                          "las superficies. Un «*» en el nombre indica que se ha relajado la separación."):
            st.session_state["mics_sugeridos"] = sugerir_microfonos(sala, fuentes, int(n_mic))
            st.session_state["ver_mics"] = st.session_state.get("ver_mics", 0) + 1
        mics = editor_posiciones(st.session_state.get("mics_sugeridos", plan.get("microfonos", {})),
                                 "M", 1.2, sala, f"ed_mics_{st.session_state.get('ver_mics', 0)}")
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
    st.subheader("Posiciones de las otras medidas (A2, B, C, D, L, V1)")
    st.caption("Estas posiciones no entran en la comprobación ISO 3382-2 de arriba: sirven para que las tomas "
               "de las demás medidas guarden sus coordenadas. Usa nombres distintos de los ISO, por ejemplo "
               "FC (dispositivo en la mesa) y MC (micrófono a 1 m del dispositivo) del documento de VAP-SIM.")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Fuentes / dispositivos**")
        fuentes_extra = editor_posiciones(plan.get("fuentes_extra") or {"FC": [0.50, 3.00, 1.00]},
                                          "FC", 1.0, sala, "ed_fuentes_extra")
    with c2:
        st.markdown("**Micrófonos**")
        mics_extra = editor_posiciones(plan.get("microfonos_extra") or {"MC": [0.85, 3.00, 1.20]},
                                       "MC", 1.2, sala, "ed_mics_extra")
    choques = sorted((set(fuentes_extra) | set(mics_extra)) & (set(fuentes) | set(mics)))
    if choques:
        st.error(f"Estos nombres ya se usan en el plan ISO: {', '.join(choques)}. Cámbialos antes de guardar.")
    st.subheader("Dónde va el micrófono en cada medida")
    st.caption("Solo A1 sigue ISO 3382. Las demás distancias vienen del documento de VAP-SIM o del protocolo "
               "y se indica en «Regla». Los valores dependen del volumen y del T estimado de esta sala.")
    st.dataframe(distancias.tabla(sala), hide_index=True, use_container_width=True)
    if st.button("Guardar plan", type="primary", disabled=bool(choques)):
        s.guardar("plan.json", {"metodo": metodo, "fuentes": fuentes, "microfonos": mics,
                                "fuentes_extra": fuentes_extra, "microfonos_extra": mics_extra,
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
    st.subheader("Archivo de voz (medida V1)")
    st.caption("Sube el corpus de voz (WAV o FLAC). El programa lo pasa a la fs de la sesión y le añade un "
               "marcador antes y otro después (1 s de silencio entre cada parte). Con los dos marcadores se "
               "corrige la deriva de reloj del dispositivo y se recorta la voz grabada, alineada con la original.")
    c = st.columns([2, 1])
    sub = c[0].file_uploader("Corpus de voz", type=["wav", "flac"], key="corpus_voz")
    nom = c[1].text_input("Nombre del corpus", "corpus1",
                          help="Letras sin tilde, números y guiones. Se guarda como senal/voz_<nombre>.wav")
    if sub is not None and st.button("Crear archivo de voz"):
        import soundfile as sf

        try:
            x, fs_v = sf.read(io.BytesIO(sub.getvalue()))
            av = s.crear_voz(nom.strip(), x, fs_v)
            st.success(f"Creado voz_{nom.strip()}: {len(av.senal) / av.fs:.1f} s, pico {av.nivel_pico_dbfs} dBFS.")
        except Exception as e:  # noqa: BLE001
            st.error(f"No se ha podido crear: {e}")
    for v in s.voces():
        with st.expander(f"voz_{v}"):
            st.audio(s.ruta("senal", f"voz_{v}.wav"))
            with open(s.ruta("senal", f"voz_{v}.wav"), "rb") as f:
                st.download_button("Descargar (para reproducir desde el dispositivo)", f,
                                   file_name=f"{s.id}_voz_{v}.wav", key=f"dl_voz_{v}")


def _selector_dispositivos(fs):
    if st.button("🔄 Buscar dispositivos de nuevo",
                 help="Úsalo si has conectado o reconectado el OmniMic con el programa abierto: "
                      "vuelve a leer la lista de dispositivos de audio (recargar la página no basta)."):
        captura.refrescar()
    devs = captura.dispositivos()
    om = captura.buscar_omnimic()
    if devs and not om:
        st.warning("No se encuentra el **OmniMic** entre los dispositivos de grabación. Conéctalo por USB, "
                   "espera a que Windows lo reconozca y pulsa «Buscar dispositivos de nuevo». Mientras tanto, usa el modo "
                   "simulado.")
    simulado = st.toggle("Modo simulado (sin hardware)", value=not devs or not om)
    if simulado or not devs:
        return None, None, True
    entradas = [d for d in devs if d["entradas"] > 0]
    salidas = [d for d in devs if d["salidas"] > 0]
    # entre las entradas del OmniMic, preferir WASAPI (sin remuestreo del sistema)
    om.sort(key=lambda d: "WASAPI" not in d["api"].upper())
    i_def = entradas.index(om[0]) if om else 0
    c = st.columns([2, 2, 1])
    ent = c[0].selectbox("Entrada (OmniMic)", entradas, index=i_def,
                         format_func=lambda d: f"{d['id']}: {d['nombre']} [{d['api']}]")
    sal = c[1].selectbox("Salida (interfaz → amplificador)", salidas,
                         format_func=lambda d: f"{d['id']}: {d['nombre']} [{d['api']}]")
    excl = c[2].toggle("Modo exclusivo", value=True, key="exclusivo",
                       help="Solo actúa con WASAPI: Windows no remuestrea ni aplica efectos. Desactívalo solo "
                            "si el dispositivo no se deja abrir así, y anótalo en Incidencias.")
    if "omnimic" not in ent["nombre"].lower():
        st.error(f"La entrada elegida («{ent['nombre']}») no es el OmniMic.")
    if int(ent["fs"]) != fs:
        st.warning(f"El dispositivo de entrada informa {ent['fs']:.0f} Hz; la sesión usa {fs} Hz. "
                   "Configura OmniMic en Windows (V2: 2 canales, 48 kHz).")
    if "WASAPI" not in ent["api"].upper():
        st.caption("Recomendado en Windows: la versión [Windows WASAPI] del dispositivo, en modo exclusivo.")
    problemas = captura.comprobar_dispositivos(fs, ent["id"], sal["id"], 2, excl)
    for pr in problemas:
        if pr.startswith("AVISO: "):
            st.warning(pr[7:])
        else:
            st.error(pr)
    if not [p for p in problemas if not p.startswith("AVISO: ")]:
        st.caption("✅ Entrada y salida se pueden abrir a esta frecuencia de muestreo.")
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
        st.markdown("1. Descarga el tono de 1 kHz (botón de abajo) y reprodúcelo en bucle con un reproductor "
                    "(VLC, Windows Media…) por la misma cadena de medida, sin tocar el volumen.  \n"
                    "2. Con el tono sonando, abre el software de OmniMic y lee el nivel en **SPL Meter** "
                    "(ponderación Z o «flat»; espera a que se estabilice).  \n"
                    "3. Cierra el software de OmniMic (el tono sigue sonando) y pulsa «Grabar 10 s de referencia».")
        buf = io.BytesIO()
        import soundfile as sf
        sf.write(buf, tono(fs, dur=60.0, dbfs=-12.0).astype(np.float32), fs, format="WAV", subtype="FLOAT")
        st.download_button("Descargar tono de 1 kHz (60 s, WAV)", buf.getvalue(),
                           file_name=f"tono_1kHz_{fs}Hz.wav")
        spl = st.number_input("Nivel leído en OmniMic (dB SPL)", 40.0, 130.0, 85.0, 0.1)
    if st.button("Grabar 10 s de referencia"):
        if simulado:
            x = tono(fs, dbfs=-20) + 1e-5 * np.random.default_rng().standard_normal(10 * fs)
            x = x[:, None]
        else:
            try:
                x = captura.grabar(10, fs, ent, exclusivo=st.session_state.get("exclusivo", True))
            except captura.ErrorCaptura as e:
                st.error(str(e))
                return
            if captura.aviso:
                st.warning(captura.aviso)
        sens = sensibilidad(x[:, 0], fs, spl)
        cal = {"sensibilidad_dbfs_pa": sens, "referencia_db_spl": spl, "modo": modo}
        s.guardar(os.path.join("calibracion", "sensibilidad.json"), cal)
        st.success(f"Sensibilidad: {sens:.2f} dBFS/Pa. No toques la ganancia de entrada a partir de ahora.")
    if cal:
        st.metric("Sensibilidad guardada", f"{cal['sensibilidad_dbfs_pa']:.2f} dBFS/Pa")
    st.subheader("Ruido de fondo (30 s, sala en condiciones de medida)")
    if st.button("Grabar ruido de fondo"):
        try:
            x = ((np.random.default_rng().standard_normal((30 * fs, 1)) * 1e-4) if simulado
                 else captura.grabar(30, fs, ent, exclusivo=st.session_state.get("exclusivo", True)))
        except captura.ErrorCaptura as e:
            st.error(str(e))
            return
        if not simulado and captura.aviso:
            st.warning(captura.aviso)
        r = ruido_por_octava(x[:, 0], fs, cal.get("sensibilidad_dbfs_pa"))
        s.guardar(os.path.join("calibracion", "ruido_fondo.json"), r)
        st.bar_chart({f"{k} Hz": v for k, v in r.items()})
        st.caption("dB SPL si hay sensibilidad; si no, dBFS. Sirve para Lundeby y para el modelo de ruido de VAP-SIM.")


REPRODUCE_DISPOSITIVO = ("B", "D", "L1", "L2", "V1")   # medidas en que emite el dispositivo bajo prueba
GRABA_DISPOSITIVO = ("C1", "C2")                        # medidas en que graba el dispositivo


def _posiciones(plan: dict, medida: str) -> tuple[dict, dict]:
    """Fuentes y micrófonos elegibles: A1 solo el plan ISO; el resto, también los extra."""
    f, m = dict(plan.get("fuentes", {})), dict(plan.get("microfonos", {}))
    if medida != "A1":
        f = {**plan.get("fuentes_extra", {}), **f}
        m = {**plan.get("microfonos_extra", {}), **m}
    return f, m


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
    fuente = c[1].text_input("Fuente", {"A": "dodeca", "C": "refpeq"}.get(medida[0], "disp"),
                             help="Nombre de la fuente que emite (guía, tabla de fuentes): dodeca, "
                                  "portatil-<modelo>, movil-<modelo>…")
    fuentes_pos, mics_pos = _posiciones(plan, medida)
    pf = c[2].selectbox("Pos. fuente", (list(fuentes_pos) or ["F1"]) + ["Fx"],
                        help="A1: solo las fuentes del plan ISO. Otras medidas: también las del plan extra.")
    pm = c[3].selectbox("Pos. micrófono", (list(mics_pos) or ["M1"]) + ["Mx"])
    c = st.columns(4)
    orient = c[0].selectbox("Orientación (°)", [0, 24, 48] if medida == "A1" else list(range(0, 360, 15)))
    pers = c[2].number_input("Personas en la sala", 0, 5, int(d.get("personas_en_sala", 1)))
    vol = c[3].text_input("Volumen del dispositivo", "")
    incid = st.text_input("Incidencias", "")
    sd_ = d["sala"]
    sala = Sala(sd_["nombre"], sd_["largo"], sd_["ancho"], sd_["alto"], sd_["T_est"], d["temperatura_c"])
    rg = distancias.regla(medida, sala)
    cf, cm = fuentes_pos.get(pf), mics_pos.get(pm)
    with st.container(border=True):
        st.markdown(f"**Micrófono para {medida}:** {rg.distancia}. Altura: {rg.altura_mic}.  \n"
                    f"{rg.otras}.  \n*Regla: {rg.referencia}"
                    f"{'' if rg.es_iso else ' (no es ISO 3382)'}*")
        if cf and cm:
            otros = {k: v for k, v in plan.get("microfonos", {}).items() if k != pm}
            for ok, msg in distancias.comprobar(medida, cf, cm, sala, otros if medida == "A1" else None):
                st.markdown(("✅ " if ok else "❌ ") + msg)
        else:
            st.caption("Fx/Mx no tienen coordenadas: añade la posición en la página 2 (tabla de posiciones "
                       "de las otras medidas) para que se guarde y se compruebe la distancia.")
    cal = s.cargar(os.path.join("calibracion", "sensibilidad.json"), {})

    # ---- qué se reproduce
    if medida == "V1":
        voces = s.voces()
        if not voces:
            st.warning("V1 necesita un archivo de voz: créalo en la página 3 (Señal de medida).")
            return
        voz = st.selectbox("Archivo de voz", voces, format_func=lambda v: f"voz_{v}")
        av = s.archivo_voz(voz)
        senal, desc_senal = av.senal, {"archivo": f"voz_{voz}", **av.descripcion()}
    else:
        senal = am.senal
        desc_senal = {"archivo": "medida_v1", **{k: am.descripcion()[k] for k in ("version", "fs", "Np")}}

    # ---- C1/C2: graba el dispositivo; la toma se importa
    if medida in GRABA_DISPOSITIVO:
        seccion_importar(s, d, plan, medida, fuente, pf, pm, int(orient), cf, cm, vol, cal, pers, incid,
                         senal, desc_senal, sal, simulado)
        _resultado(s)
        return

    pred = "dispositivo" if medida in REPRODUCE_DISPOSITIVO else "tarjeta"
    reproduce = c[1].radio("Quién reproduce", ["tarjeta", "dispositivo"],
                           index=["tarjeta", "dispositivo"].index(pred), key=f"reproduce_{medida}",
                           help="tarjeta: el programa reproduce y graba a la vez. dispositivo: el programa "
                                "solo graba con OmniMic y tú pulsas play en el dispositivo bajo prueba.")
    toma_n = s.siguiente_toma(medida, fuente, pf, pm, orient)
    st.caption(f"Toma número {toma_n}.")
    try:
        nombre = nombre_toma(s.id, medida, fuente, pf, pm, orient, toma_n)
    except ValueError as e:
        st.error(f"{e} Corrígelo (página 1 para el código de sesión, página 2 para los nombres de las "
                 "posiciones) y vuelve aquí.")
        return
    st.caption(f"Se guardará como `tomas/{nombre}.wav` + `.json`")
    dur = len(senal) / fs + 12.0
    if reproduce == "dispositivo":
        st.info(f"**Solo grabar.** Copia `{desc_senal['archivo']}.wav` al dispositivo (página 3). Pulsa "
                f"▶ Medir y, en los 5 s siguientes, pulsa play en el dispositivo. Se graban {dur:.0f} s "
                "(la señal más 12 s de margen); no toques nada hasta que termine. Desactiva mejoras de "
                "audio y no uses Bluetooth.")
    if st.button("▶ Medir", type="primary"):
        with st.spinner(f"Grabando ~{dur:.0f} s. Silencio en la sala…"):
            # simulado: la sala depende de la posición; el ruido, de la toma
            import zlib
            sem = zlib.crc32(f"{medida}|{fuente}|{pf}|{pm}|{orient}".encode())
            if simulado and reproduce == "dispositivo":
                g = captura.simular_solo_grabar(senal, fs, dur, T60=sala.T_est, semilla=sem,
                                                semilla_ruido=toma_n)
            elif simulado:
                g = captura.simular(senal, fs, T60=sala.T_est, semilla=sem, semilla_ruido=toma_n)
            else:
                try:
                    if reproduce == "dispositivo":
                        g = captura.grabar(dur, fs, ent, exclusivo=st.session_state.get("exclusivo", True))
                    else:
                        g = captura.reproducir_y_grabar(senal, fs, sal, ent,
                                                        exclusivo=st.session_state.get("exclusivo", True))
                except captura.ErrorCaptura as e:
                    st.error(str(e))
                    return
                if captura.aviso:
                    st.warning(captura.aviso)
                    motivo = ("remuestreo de Windows (automático)" if "convierta la frecuencia" in captura.aviso
                              else "sin modo exclusivo (automático)")
                    incid = (f"{incid}; " if incid else "") + motivo
        meta = Toma(s.id, medida, fuente, pf, pm, int(orient), toma_n,
                    list(cf or []), list(cm or []),
                    equipos={"omnimic": f"{d['omnimic']} {d.get('omnimic_serie', '')}", "resto": d["equipos"]},
                    volumen_dispositivo=vol or None, sensibilidad_dbfs_pa=cal.get("sensibilidad_dbfs_pa"),
                    temperatura_c=d["temperatura_c"], humedad_pct=d["humedad_pct"], personas_en_sala=pers,
                    senal=desc_senal, ruta_captura="simulado" if simulado else "omnimic_crudo",
                    reproduce=reproduce, receptor="omnimic", incidencias=incid)
        s.guardar_toma(nombre, g, fs, meta.__dict__)
        st.session_state["ultima"] = nombre
    _resultado(s)
    st.subheader("Progreso del plan (medida A1)")
    hechas = {(t["pos_fuente"], t["pos_mic"], int(t["orientacion"])) for t in s.tomas("A1")}
    filas = []
    for f, m in plan.get("combinaciones", []):
        filas.append({"Combinación": f"{f}-{m}",
                      **{f"{o}°": "✅" if (f, m, o) in hechas else "·" for o in (0, 24, 48)}})
    if filas:
        st.dataframe(filas, hide_index=True)


def seccion_importar(s, d, plan, medida, fuente, pf, pm, orient, cf, cm, vol, cal, pers, incid,
                     senal, desc_senal, sal, simulado):
    """C1/C2: el micrófono MEMS del dispositivo graba el archivo de medida."""
    st.subheader("Grabación hecha por el dispositivo (C1/C2)")
    st.markdown(
        "1. En el dispositivo, abre una grabadora que no procese el audio (sin cancelación de ruido, sin "
        "control automático de ganancia, WAV si se puede) y empieza a grabar.\n"
        "2. Reproduce `medida_v1.wav` por la fuente de referencia: con el botón de abajo (tarjeta) o desde "
        "otro reproductor.\n"
        "3. Para la grabación unos segundos después, pásala al PC y súbela aquí. La deriva entre relojes se "
        "corrige con los marcadores, como en el resto de tomas.")
    if st.button("Reproducir medida_v1 por la tarjeta (sin grabar)", disabled=simulado):
        with st.spinner("Reproduciendo (~54 s)…"):
            try:
                captura.reproducir(senal, d["fs"], sal, exclusivo=st.session_state.get("exclusivo", True))
                if captura.aviso:
                    st.warning(captura.aviso)
            except captura.ErrorCaptura as e:
                st.error(str(e))
    c = st.columns([2, 1])
    sub = c[0].file_uploader("Grabación del dispositivo (WAV/FLAC)", type=["wav", "flac"], key="imp_disp")
    disp = c[1].text_input("Dispositivo que grabó", "", help="Por ejemplo portatil-hp840 o movil-a52 "
                           "(letras sin tilde, números y guiones). Va en el nombre de la toma.")
    if simulado:
        st.caption("Modo simulado: «Importar» sin archivo genera una grabación sintética.")
    if not disp:
        st.caption("Escribe el dispositivo que grabó para continuar.")
        return
    if not CAMPO.match(disp):
        st.error("El nombre del dispositivo solo puede llevar letras sin tilde, números y guiones.")
        return
    pos_mic = f"{pm}-{disp}"
    toma_n = s.siguiente_toma(medida, fuente, pf, pos_mic, orient)
    try:
        nombre = nombre_toma(s.id, medida, fuente, pf, pos_mic, orient, toma_n)
    except ValueError as e:
        st.error(str(e))
        return
    st.caption(f"Se guardará como `tomas/{nombre}.wav` + `.json` (remuestreada a {d['fs']} Hz si hace falta)")
    if st.button("Importar como toma", type="primary", disabled=sub is None and not simulado):
        import soundfile as sf

        if sub is not None:
            try:
                x, fs_x = sf.read(io.BytesIO(sub.getvalue()), always_2d=True)
            except Exception as e:  # noqa: BLE001
                st.error(f"No se puede leer el archivo: {e}")
                return
        else:
            x, fs_x = captura.simular_solo_grabar(senal, d["fs"], len(senal) / d["fs"] + 6,
                                                  T60=d["sala"]["T_est"], semilla=toma_n), d["fs"]
        meta = Toma(s.id, medida, fuente, pf, pos_mic, orient, toma_n, list(cf or []), list(cm or []),
                    orientacion_mic="la del dispositivo",
                    equipos={"receptor": disp, "resto": d["equipos"]},
                    volumen_dispositivo=vol or None, temperatura_c=d["temperatura_c"],
                    humedad_pct=d["humedad_pct"], personas_en_sala=pers, senal=desc_senal,
                    ruta_captura="dispositivo", reproduce="tarjeta", receptor=disp,
                    incidencias=incid + (" [simulada]" if sub is None else ""))
        s.importar_toma(nombre, x, fs_x, meta.__dict__)
        st.session_state["ultima"] = nombre


def _resultado(s):
    ultima = st.session_state.get("ultima")
    if not ultima or not os.path.exists(s.ruta("tomas", ultima + ".wav")):
        return
    try:
        r = s.procesar_toma(ultima)
    except ValueError as e:
        st.error(f"No se ha podido procesar {ultima}: {e}")
        return
    st.subheader(f"Resultado de {ultima}")
    mostrar_estado(r)
    mostrar_comprobaciones(r["comprobaciones"])
    if r.get("tipo") != "voz":
        st.caption("Coherencia, SNR por banda, sincronización y repetibilidad entre tomas: pestaña "
                   "«5b · Validación de la medida».")
    if r.get("tipo") == "voz":
        if os.path.exists(s.ruta("tomas", ultima + ".voz.wav")):
            st.markdown("**Voz grabada, con la deriva corregida y alineada con la original:**")
            st.audio(s.ruta("tomas", ultima + ".voz.wav"))
    else:
        st.pyplot(figura_rir(s.rir(ultima), r["fs"], ultima))
        st.dataframe([{"Banda": k, **{p: (round(v, 3) if isinstance(v, float) else v)
                                      for p, v in b.items() if p in ("T20", "T30", "T_karj", "EDT", "C50", "D50", "DRR",
                                                                      "rango_dinamico_db")}}
                      for k, b in r["parametros"].items()], hide_index=True)
    if st.button("Marcar como descartada"):
        ruta = s.ruta("tomas", ultima + ".json")
        m = json.load(open(ruta, encoding="utf-8"))
        m["descartada"] = True
        json.dump(m, open(ruta, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        st.info("Descartada; graba otra toma.")


def mostrar_estado(r: dict):
    """Válida / Revisar / Repetir (ver banco_medidas.validacion.estado)."""
    e = r.get("estado") or ("valida" if r["valida"] else "repetir")
    if e == "valida":
        st.success("✅ Válida: cumple todas las comprobaciones.")
    elif e == "revisar":
        st.warning("⚠️ Revisar: la toma vale, pero hay avisos que pueden afectar a algunos resultados "
                   "(mira la pestaña «Validación de la medida»).")
    else:
        st.error("❌ Repetir: falla una comprobación grave. Una toma mala se repite, no se corrige.")


def _fig_coherencia(val: dict, bandas_lundeby: dict):
    import matplotlib.pyplot as plt

    from banco_medidas.validacion import UMBRALES

    coh = {int(k): v for k, v in val["coherencia"]["bandas"].items()}
    snr = {int(k): v for k, v in val["coherencia"]["snr_db"].items()}
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.4))
    f = sorted(coh)
    ax[0].semilogx(f, [coh[k] for k in f], "o-", ms=4, label="alineados")
    sin = {int(k): v for k, v in val["coherencia"].get("bandas_sin_alinear", {}).items()}
    if sin:
        ax[0].semilogx(sorted(sin), [sin[k] for k in sorted(sin)], "x:", ms=4, color="0.4", label="sin alinear")
    ax[0].axhline(UMBRALES["coherencia_min"], color="tab:orange", ls="--", lw=1,
                  label=f"umbral provisional {UMBRALES['coherencia_min']}")
    ax[0].axvspan(125 / 2 ** (1 / 6), 4000 * 2 ** (1 / 6), color="0.92", zorder=-1, label="alcance ISO")
    ax[0].set_ylim(max(0.0, min(min(coh.values()) - 0.02, 0.98)), 1.001)
    ax[0].set_xlabel("Frecuencia (Hz, tercios)")
    ax[0].set_ylabel("γ²")
    ax[0].set_title(f"Coherencia entre los {val['coherencia']['K']} barridos")
    ax[0].legend(fontsize=8, loc="lower left")
    ax[1].semilogx(f, [min(snr[k], 120) for k in f], "o-", ms=4, label="SNR coherente (por barrido)")
    sr = {int(k): v for k, v in val["coherencia"].get("snr_ruido_db", {}).items()}
    if sr:
        ax[1].semilogx(sorted(sr), [min(sr[k], 120) for k in sorted(sr)], "^-", ms=4,
                       label="SNR por ruido de fondo (cola, por barrido)")
    fo = sorted(bandas_lundeby)
    ax[1].semilogx(fo, [bandas_lundeby[k] for k in fo], "s--", ms=5, label="rango dinámico (Lundeby, media)")
    ax[1].axhline(45, color="tab:red", ls=":", lw=1, label="45 dB (T30)")
    ax[1].set_xlabel("Frecuencia (Hz)")
    ax[1].set_ylabel("dB")
    ax[1].set_title("Relación señal-ruido")
    ax[1].legend(fontsize=8)
    for a in ax:
        a.grid(alpha=0.3, which="both")
    fig.tight_layout()
    return fig


def _edc_banda(h, fs, fc):
    """EDC (dB) de una RIR en una banda, con Lundeby, desde el directo de la banda ancha."""
    from banco_medidas.filtros import filtrar_octava
    pad = int(0.1 * fs)
    hp = np.concatenate([np.zeros(pad), h, np.zeros(pad)])
    t0 = inicio_directo(hp)
    e = filtrar_octava(hp, fs, fc)[t0:-pad] ** 2
    lb = lundeby(e, fs)
    edc = curva_decaimiento(e, lb.t1, lb.C)
    return np.arange(len(edc)) / fs, edc


def _fig_marcadores(mk: dict):
    import matplotlib.pyplot as plt

    t = np.array(mk["tiempo_s"])
    err = np.array(mk["error_teorica"])
    aj = np.array(mk["ajuste"]) - np.array(mk["teorica"])
    res = np.array(mk["residuo"])
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.0))
    tt = np.linspace(0, t[-1], 50)
    ax[0].plot(tt, np.interp(tt, t, aj), "-", color="tab:blue", label="recta de deriva (ajuste)")
    ax[0].plot(t, err, "o", color="tab:red", ms=7, label="marcador detectado")
    ax[0].axhline(0, color="0.5", lw=0.8, label="posición teórica (relojes iguales)")
    ax[0].set_xlabel("Tiempo en el archivo de medida (s)")
    ax[0].set_ylabel("Desviación (muestras)")
    ax[0].set_title("Marcadores: detectado frente a teórico")
    ax[0].legend(fontsize=8)
    ax[1].bar([f"M{i + 1}" for i in range(len(res))], res, color=["tab:green" if abs(x) < 0.5 else "tab:red"
                                                                  for x in res])
    ax[1].axhline(0.5, color="tab:orange", ls="--", lw=1)
    ax[1].axhline(-0.5, color="tab:orange", ls="--", lw=1)
    ax[1].set_ylabel("Residuo respecto a la recta (muestras)")
    ax[1].set_title("Residuo (M1 y M3 definen la recta; M2 es el control)")
    lim = max(0.6, 1.2 * np.max(np.abs(res)))
    ax[1].set_ylim(-lim, lim)
    for a in ax:
        a.grid(alpha=0.3)
    fig.tight_layout()
    return fig


def _fig_rirs(rirs, fs, titulo_media="media"):
    """RIR superpuestas sin alinear y alineadas: zoom en el directo y envolvente en dB."""
    import matplotlib.pyplot as plt

    from banco_medidas.deconv import alinear
    al = alinear(list(rirs), fs)
    ipk = int(np.argmax(np.abs(rirs[0])))
    fig, ax = plt.subplots(1, 3, figsize=(12, 3.2))
    z = slice(max(ipk - int(0.0005 * fs), 0), ipk + int(0.0015 * fs))
    tz = (np.arange(z.start, z.stop) - ipk) / fs * 1000
    for i, (r, a) in enumerate(zip(rirs, al)):
        ax[0].plot(tz, r[z], lw=1, label=f"barrido {i + 1}")
        ax[1].plot(tz, a[z], lw=1)
    ax[0].set_title("Directo, sin alinear")
    ax[1].set_title("Directo, alineado")
    for a in ax[:2]:
        a.set_xlabel("ms desde el directo")
        a.grid(alpha=0.3)
    ax[0].legend(fontsize=7)
    n = min(len(al[0]), ipk + int(0.6 * fs))
    t = (np.arange(n) - ipk) / fs
    win = max(1, int(0.002 * fs))
    for i, a in enumerate(al):
        env = 10 * np.log10(np.convolve(a[:n] ** 2, np.ones(win) / win, "same") + 1e-30)
        ax[2].plot(t, env - 10 * np.log10(np.max(a ** 2) + 1e-30), lw=0.7)
    ax[2].set_ylim(-90, 3)
    ax[2].set_xlabel("s desde el directo")
    ax[2].set_ylabel("dB")
    ax[2].set_title("Envolvente (alineadas)")
    ax[2].grid(alpha=0.3)
    fig.tight_layout()
    return fig


def _fig_edc(curvas: dict, fs, fc, titulo):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    for nombre, h in curvas.items():
        t, edc = _edc_banda(h, fs, fc)
        ax.plot(t, edc, lw=2.2 if nombre == "media" else 1, color="k" if nombre == "media" else None,
                label=nombre)
    ax.set_ylim(-65, 2)
    ax.set_xlabel("s")
    ax.set_ylabel("dB")
    ax.set_title(f"{titulo} · {int(fc)} Hz")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7)
    fig.tight_layout()
    return fig


def pagina_validacion():
    st.header("Validación de la señal y calidad de la medida")
    st.caption("Antes de dar por buenos los parámetros acústicos: ¿la grabación es una respuesta razonable al "
               "barrido que se envió, y es reproducible? Una coherencia alta dice que la medida guarda una "
               "relación lineal y estable con su excitación; no dice nada de si la sala está bien simulada.")
    s = sesion_activa()
    if not s:
        st.warning("Abre o crea una sesión primero.")
        return
    tomas = [t for t in s.tomas(incluir_descartadas=True)]
    if not tomas:
        st.info("Todavía no hay tomas en esta sesión.")
        return
    nombres = [os.path.basename(t["_ruta_json"])[:-5] for t in tomas]
    with st.expander("Resumen de todas las tomas", expanded=False):
        filas = []
        for n, t in zip(nombres, tomas):
            r = s.procesar_toma(n)
            e = r.get("estado") or ("valida" if r["valida"] else "repetir")
            filas.append({"Toma": n, "Estado": {"valida": "✅ Válida", "revisar": "⚠️ Revisar",
                                                 "repetir": "❌ Repetir"}[e],
                          "Descartada": "sí" if t.get("descartada") else ""})
        st.dataframe(filas, hide_index=True, use_container_width=True)
    ultima = st.session_state.get("ultima")
    nombre = st.selectbox("Toma", nombres, index=nombres.index(ultima) if ultima in nombres else len(nombres) - 1)
    r = s.procesar_toma(nombre)
    if r.get("tipo") != "voz" and ("diagnostico" not in r.get("validacion", {})
                                   or s.rirs_barridos(nombre) is None):
        r = s.procesar_toma(nombre, forzar=True)   # caché de una versión anterior
    mostrar_estado(r)
    if r.get("tipo") == "voz":
        mostrar_comprobaciones(r["comprobaciones"])
        st.caption("Las tomas V1 (voz) no tienen respuesta al impulso: solo se comprueban marcadores, recorte, "
                   "nivel y deriva.")
        return
    val = r["validacion"]
    rep = s.repetibilidad(nombre)
    coh_iso = {int(k): v for k, v in val["coherencia"]["bandas"].items() if 125 <= int(k) <= 4000}
    snr_iso = {int(k): v for k, v in val["coherencia"]["snr_db"].items() if 125 <= int(k) <= 4000}
    rc = val["recorte"]
    m = st.columns(4)
    m[0].metric("Coherencia mínima (125 Hz–4 kHz)", f"{min(coh_iso.values()):.4f}" if coh_iso else "—")
    m[1].metric("SNR coherente mínima", f"{min(snr_iso.values()):.0f} dB" if snr_iso else "—")
    m[2].metric("Recorte", "No detectado" if rc["muestras"] == 0 else f"{rc['muestras']} muestras")
    if rep["n"] < 2:
        m[3].metric("Repetibilidad entre tomas", "Pendiente", help="Hacen falta al menos 2 tomas "
                    "(VAP-SIM §10 pide 3) de la misma combinación.")
    else:
        d = max(b["dif_nivel_db"] for fc, b in rep["bandas"].items() if 125 <= int(fc) <= 4000)
        m[3].metric("Repetibilidad entre tomas", f"{d:.2f} dB", help=f"{rep['n']} tomas")

    if val.get("diagnostico"):
        st.info("**Diagnóstico.** " + " ".join(val["diagnostico"]))
    lund = {int(k): b["rango_dinamico_db"] for k, b in r["parametros"].items()
            if b.get("rango_dinamico_db") is not None}
    st.subheader("1 · Coherencia y relación señal-ruido")
    st.pyplot(_fig_coherencia(val, lund))
    st.caption(f"Coherencia calculada con los {val['coherencia']['K']} barridos como realizaciones, tras "
               "corregir la deriva y alinear por el directo, sobre la RIR desde el directo hasta el corte de "
               f"Lundeby ({val['coherencia']['ventana_s']:.2f} s). La SNR coherente sale de la coherencia; el "
               "rango dinámico, del ruido de fondo de Lundeby. Son indicadores independientes: la SNR por ruido mide "
               "el ruido en la cola de cada barrido; si la coherente queda muy por debajo, la falta de coherencia "
               "no la explica el ruido, sino un cambio entre barridos. Los umbrales de coherencia son "
               "provisionales: hay que calibrarlos con medidas reales.")
    st.subheader("2 · Sincronización")
    sy = val["sincronizacion"]
    c = st.columns(3)
    c[0].metric("Deriva de reloj", f"{sy['ppm']:+.2f} ppm" if sy["ppm"] is not None else "—")
    c[1].metric("Marcador central", f"{sy['residuo_central']:.3f} muestras"
                if sy["residuo_central"] is not None else "—", help="< 0,5 muestras: deriva constante")
    c[2].metric("Desfase máx. entre barridos", f"{max(abs(x) for x in sy['desfases_muestras']):.3f} muestras"
                if sy["desfases_muestras"] else "—")
    st.caption("Los tres marcadores dan la deriva entre el reloj del reproductor y el del OmniMic; con OmniMic no "
               "hay loopback, así que la sincronización se comprueba con ellos y con el desfase residual entre "
               "barridos (que debería ser ~0 si la deriva es constante).")
    if sy.get("marcadores"):
        st.pyplot(_fig_marcadores(sy["marcadores"]))
        st.caption("Izquierda: cuánto se separa cada marcador de donde estaría con relojes idénticos. Una deriva "
                   "constante da puntos sobre una recta. Derecha: residuo respecto a esa recta; un marcador "
                   "central fuera de ±0,5 muestras indica muestras perdidas o remuestreo irregular.")
    if sy["desfases_muestras"]:
        st.dataframe([{"Barrido": i + 1, "Desfase medido (muestras)": round(d0, 3),
                       "Tras alinear (muestras)": round(d1, 3) if i < len(sy.get("desfases_tras_alinear", []))
                       else None}
                      for i, (d0, d1) in enumerate(zip(sy["desfases_muestras"],
                                                       sy.get("desfases_tras_alinear") or [None] * 4))],
                     hide_index=True)
    rb_rirs = s.rirs_barridos(nombre)
    if rb_rirs is not None:
        st.markdown("**Respuestas de cada barrido**")
        st.pyplot(_fig_rirs(rb_rirs, r["fs"]))
        fc_edc = st.select_slider("Banda para las curvas de decaimiento (Hz)",
                                  [125, 250, 500, 1000, 2000, 4000], value=1000, key="fc_edc")
        curvas = {f"barrido {i + 1}": h for i, h in enumerate(rb_rirs)}
        curvas["media"] = s.rir(nombre)
        st.pyplot(_fig_edc(curvas, r["fs"], fc_edc, "Decaimiento de cada barrido y de la media"))
    st.subheader("3 · Recorte y distorsión")
    c = st.columns(3)
    c[0].metric("Pico", f"{rc['pico_dbfs']:.1f} dBFS")
    c[1].metric("Muestras a fondo de escala", f"{rc['muestras']} ({rc['porcentaje']:.4f} %)")
    c[2].metric("Racha más larga", f"{rc['racha_max']} muestras")
    if val.get("armonicos_db"):
        st.dataframe([{"Armónico": f"{k}.º", "Nivel respecto al lineal (dB)": round(v, 1)}
                      for k, v in sorted(val["armonicos_db"].items(), key=lambda kv: int(kv[0]))],
                     hide_index=True)
        st.caption("Criterio: todos los armónicos del 2.º al 5.º ≥ 40 dB por debajo del lineal. VAP-SIM 9.5 lo pide "
                   "para el 2.º; se extiende al 5.º porque una saturación simétrica solo produce armónicos impares. "
                   "Es la distorsión de toda la cadena (tarjeta, amplificador, altavoz y micrófono), no solo del "
                   "altavoz. El barrido exponencial la separa antes del directo, así que no contamina la RIR, pero "
                   "indica que el nivel es demasiado alto.")
    st.subheader("4 · Repetibilidad")
    rb = val.get("repetibilidad_barridos_db")
    if rb:
        from banco_medidas import BANDAS_OCTAVA
        st.markdown("**Entre los barridos de esta toma** (criterio < 0,5 dB por octava, VAP-SIM 11.3)")
        st.dataframe([{f"{int(fc)} Hz": round(v, 2) for fc, v in zip(BANDAS_OCTAVA, rb)}], hide_index=True)
    st.markdown(f"**Entre tomas de la misma combinación** ({rep['n']} toma(s) válidas)")
    if rep["n"] >= 2:
        curvas = {n: s.rir(n) for n in rep["tomas"]}
        c1, c2 = st.columns(2)
        c1.pyplot(_fig_edc(curvas, r["fs"], st.session_state.get("fc_edc", 1000), "Decaimiento de cada toma"))
        with c2:
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(6.5, 3.2))
            for n_, h in curvas.items():
                ipk = int(np.argmax(np.abs(h)))
                seg = h[ipk: ipk + int(0.3 * r["fs"])]
                win = max(1, int(0.002 * r["fs"]))
                env = 10 * np.log10(np.convolve(seg ** 2, np.ones(win) / win, "same") + 1e-30)
                ax.plot(np.arange(len(seg)) / r["fs"], env - 10 * np.log10(np.max(h ** 2)), lw=0.8,
                        label=n_.split("_")[-1])
            ax.set_ylim(-80, 3)
            ax.set_xlabel("s desde el directo")
            ax.set_ylabel("dB")
            ax.set_title("Envolvente de cada toma")
            ax.grid(alpha=0.3)
            ax.legend(fontsize=7)
            fig.tight_layout()
            st.pyplot(fig)
        st.caption("Dos tomas pueden diferir poco en nivel y, aun así, tener colas distintas: compara las curvas.")
        st.dataframe([{"Banda (Hz)": int(fc), "Dif. de nivel (dB)": round(b["dif_nivel_db"], 2),
                       "Dispersión T20 (JND)": None if b["dif_T20_jnd"] is None else round(b["dif_T20_jnd"], 2)}
                      for fc, b in rep["bandas"].items()], hide_index=True)
    from banco_medidas.validacion import comprobaciones_repetibilidad
    st.subheader("5 · Todas las comprobaciones")
    mostrar_comprobaciones(r["comprobaciones"] + [c.__dict__ for c in comprobaciones_repetibilidad(rep)])


def seccion_etc(s, d):
    """ETC (.eto de OmniMic o calculada desde una IR) y primeras reflexiones."""
    import pandas as pd
    import matplotlib.pyplot as plt

    st.markdown("**ETC y primeras reflexiones** (*Reverb/ETC* → guardar como texto, `.eto`; o una IR en WAV). "
                "Los T20/T30/C50 de aquí son de banda ancha y orientativos: la ETC está suavizada y no se puede "
                "filtrar por octavas.")
    up = st.file_uploader("ETC de OmniMic (.eto) o IR (.wav)", type=["eto", "txt", "wav"], key="up_etc")
    if not up:
        return
    ruta = s.ruta("omnimic", up.name)
    with open(ruta, "wb") as fh:
        fh.write(up.getbuffer())
    try:
        if up.name.lower().endswith(".wav"):
            h, fs = leer_ir_omnimic(ruta)
            etc = etc_desde_rir(h, fs, 0.001)
        else:
            etc = leer_eto(ruta)
    except ValueError as e:
        st.error(f"{up.name}: {e}")
        return
    banda = (f"{etc.f_baja:.0f} Hz–{etc.f_alta / 1000:.2f} kHz" if etc.f_baja and etc.f_alta else "banda completa")
    st.caption(f"{len(etc.t)} puntos, {etc.t[-1] * 1000:.0f} ms, suavizado "
               f"{(etc.suavizado or 0) * 1000:.1f} ms, {banda}.")
    r = analizar_etc(etc)
    st.dataframe([{k: (None if not np.isfinite(r[k]) else round(r[k], 3 if k in ("EDT", "T20", "T30", "D50") else 1))
                   for k in ("EDT", "T20", "T30", "C50", "C80", "D50", "rango_dinamico_db")}], hide_index=True)

    sd = d["sala"]
    plan = s.cargar("plan.json") or {}
    fuentes, mics = plan.get("fuentes", {}), plan.get("microfonos", {})
    c = st.columns(3)
    nf = c[0].selectbox("Fuente", list(fuentes) or ["(manual)"], key="etc_f")
    nm = c[1].selectbox("Micrófono", list(mics) or ["(manual)"], key="etc_m")
    orden = c[2].radio("Orden", [1, 2], horizontal=True, key="etc_orden")
    pos = pd.DataFrame([{"Punto": "fuente", **dict(zip(("x (m)", "y (m)", "z (m)"), fuentes.get(nf, [1.0, 1.0, 1.5])))},
                        {"Punto": "micrófono", **dict(zip(("x (m)", "y (m)", "z (m)"), mics.get(nm, [3.0, 2.0, 1.2])))}])
    pos = st.data_editor(pos, key=f"etc_pos_{nf}_{nm}", hide_index=True, disabled=["Punto"], use_container_width=True)
    st.caption("Objetos horizontales (mesas): un rectángulo por fila.")
    num = {k: st.column_config.NumberColumn(k, min_value=0.0, step=0.01, format="%.2f")
           for k in ("x1", "x2", "y1", "y2", "altura")}
    objs = st.data_editor(pd.DataFrame([{"Nombre": "mesa", "x1": np.nan, "x2": np.nan, "y1": np.nan, "y2": np.nan,
                                         "altura": 0.75}]),
                          key="etc_objs", num_rows="dynamic", hide_index=True, use_container_width=True,
                          column_config=num)
    sup = superficies_sala(sd["largo"], sd["ancho"], sd["alto"])
    for _, o in objs.iterrows():
        vals = [o["x1"], o["x2"], o["y1"], o["y2"], o["altura"]]
        if all(pd.notna(v) for v in vals):
            sup.append(mesa(str(o["Nombre"] or "objeto"), (o["x1"], o["x2"]), (o["y1"], o["y2"]), o["altura"]))
    src = pos.iloc[0][["x (m)", "y (m)", "z (m)"]].astype(float).values
    mic = pos.iloc[1][["x (m)", "y (m)", "z (m)"]].astype(float).values
    c_son = velocidad_sonido(d.get("temperatura_c", 20.0))
    det = detectar(etc)
    try:
        prev = predecir(src, mic, sup, c=c_son, orden_max=int(orden), retardo_max=0.05)
    except ValueError as e:
        st.error(str(e))
        return
    filas = asignar(det, prev, tol=max(etc.suavizado or 0.0005, 0.0005))
    fig, ax = plt.subplots(figsize=(10, 3.2))
    i0 = indice_directo(etc)
    ax.plot((etc.t - etc.t[i0]) * 1000, etc.db - etc.db[i0], lw=0.8)
    for p in prev:
        ax.axvline(p.retardo * 1000, color="tab:red" if p.orden == 1 else "tab:gray", lw=0.6, ls="--")
    for f in filas:
        ax.plot(f["reflexion"].retardo * 1000, f["reflexion"].nivel_db, "o", color="tab:green", ms=4)
    ax.set_xlim(-2, 50)
    ax.set_ylim(-40, 2)
    ax.set_xlabel("t desde el directo (ms)")
    ax.set_ylabel("dB")
    ax.set_title("ETC: picos detectados (verde) y reflexiones previstas (rojo: 1.er orden; gris: 2.º)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    st.pyplot(fig)
    st.dataframe([{"Retardo (ms)": round(f["reflexion"].retardo * 1000, 2),
                   "Camino extra (m)": round(f["reflexion"].camino_extra(c_son), 2),
                   "Nivel (dB)": round(f["reflexion"].nivel_db, 1),
                   "Superficie": f["superficie"] or "—",
                   "Error (ms)": None if f["error_s"] is None else round(f["error_s"] * 1000, 2),
                   "Otras candidatas": ", ".join(f["otras"])} for f in filas], hide_index=True)
    if not det:
        st.info("No se ha detectado ningún pico claro en los primeros 50 ms.")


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
    seccion_etc(s, d)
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
    st.subheader("Tiempo de reverberación del recinto (media espacial ± σ, ISO 3382-2 §8 a)")
    st.markdown(tabla_markdown(r["espacial"]))
    png = s.ruta("resultados", f"{medida}_T20.png")
    grafica_T(r["espacial"], png)
    st.image(png)
    st.subheader("Parámetros por posición (ISO 3382-1 A.5: no se promedian en la sala)")
    st.markdown(tabla_por_posicion(r["por_combinacion"]))
    if r.get("banda_ancha"):
        with st.expander("Banda ancha y tercios de octava (referencia para la estimación ciega, fase 6)"):
            st.caption("Mismo método (Lundeby + Schroeder) sobre la respuesta sin filtrar y en tercios de "
                       "octava, que es como se dan los T60 de referencia en la literatura de estimación ciega "
                       "(ACE Challenge, Gamper y Tashev 2018, Löllmann et al. 2010). No forma parte de la "
                       "tabla ISO del recinto. La u(T20) de la ec. A.4 no se aplica a la banda ancha.")
            st.markdown("**Banda ancha** (media espacial ± σ)")
            st.markdown(tabla_markdown(r["banda_ancha"], params=("EDT", "T20", "T30", "T_karj")))
            st.caption("T_karj: T60 por ajuste no lineal de decaimiento exponencial + ruido "
                       "(Karjalainen et al. 2002), el método de la referencia del ACE Challenge. No necesita "
                       "cortar la respuesta: el ruido de fondo es un parámetro del ajuste.")
            st.markdown("**Tercios de octava**")
            st.dataframe([{"Banda (Hz)": int(fc),
                           **{p: (None if v[p]["media"] is None else round(v[p]["media"], 3))
                              for p in ("T20", "T30", "T_karj")},
                           "σ T20": None if v["T20"]["sigma"] is None else round(v["T20"]["sigma"], 3)}
                          for fc, v in r["tercios"].items()], hide_index=True)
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
    "5b · Validación de la medida": pagina_validacion,
    "6 · Importar OmniMic": pagina_omnimic,
    "7 · Resultados e informe": pagina_resultados,
    "Protocolo": pagina_protocolo,
}

with st.sidebar:
    st.title("Banco de medidas")
    st.caption("TFG · VAP-SIM · ISO 3382 · OmniMic")
    s = sesion_activa()
    st.write(f"Sesión activa: **{s.id if s else '—'}**")
    if s:
        _desc = (s.cargar("sesion.json") or {}).get("descripcion")
        if _desc:
            st.caption(_desc)
    pagina = st.radio("Paso", list(PAGINAS))
    st.caption(f"Datos en `{RAIZ}`")

PAGINAS[pagina]()
