import streamlit as st
import pandas as pd
import random
import time
from datetime import datetime

# ==========================================
# 1. CONFIGURACIÓN DE PÁGINA Y ESTILOS
# ==========================================
st.set_page_config(page_title="HMI PTAR | Entrenamiento Integral", page_icon="🏭", layout="wide")

st.markdown("""
    <style>
        .stApp { background-color: #F4F6F9; font-family: 'Segoe UI', sans-serif; }
        .hmi-header { color: #00324D; border-bottom: 4px solid #D35400; padding-bottom: 10px; text-align: center; }
        .metric-box { background-color: #FFFFFF; padding: 15px; border-radius: 8px; border-left: 5px solid #2980B9; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
        .alert-box { background-color: #FDEDEC; border-left: 5px solid #E74C3C; padding: 15px; margin-bottom: 15px; border-radius: 5px; color: #C0392B; font-weight: bold;}
        .info-box { background-color: #E8F8F5; border-left: 5px solid #1ABC9C; padding: 15px; margin-bottom: 15px; border-radius: 5px; color: #16A085; font-weight: bold;}
        
        /* ALERTAS DINÁMICAS */
        .critico-box { background-color: #FFC1C1; border: 3px solid #FF0000; padding: 10px; border-radius: 8px; color: #900; font-weight: bold; text-align: center; animation: blinker 1s linear infinite; }
        .normal-box { background-color: #E8F8F5; border: 2px solid #27AE60; padding: 10px; border-radius: 8px; color: #145A32; font-weight: bold; text-align: center; }
        @keyframes blinker { 50% { opacity: 0.4; } }

        /* SIDEBAR BLANCA LETRAS OSCURAS */
        section[data-testid="stSidebar"] { background-color: #FFFFFF !important; border-right: 3px solid #D35400; }
        section[data-testid="stSidebar"] * { color: #00324D !important; font-weight: 600; }
        .stSlider { margin-bottom: -15px; }
    </style>
""", unsafe_allow_html=True)

# ==========================================
# 2. BASE DE DATOS: ÓRDENES Y MANTENIMIENTO
# ==========================================
OTS_DATA = {
    1: {"id": "OT-COL-01", "cliente": "Textiles Antioquia", "ph_in": 3.2, "turb_in": 180, "meta": 100.0},
    2: {"id": "OT-COL-02", "cliente": "Cervecería del Norte", "ph_in": 11.2, "turb_in": 90, "meta": 100.0},
    3: {"id": "OT-COL-03", "cliente": "Frigoríficos de la Sabana", "ph_in": 6.8, "turb_in": 600, "meta": 100.0}
}

MANTENIMIENTO_DATA = {
    1: {"falla": "P-01 presenta ruido y vibración (Cavitación).", "opcs": ["A) Aumentar RPM al 100%.", "B) Limpiar filtro succión tipo Y.", "C) Cerrar válvula descarga al 10%."], "corr": "B"},
    2: {"falla": "Disparo relé térmico agitador M-02.", "opcs": ["A) Buscar bloqueos mecánicos.", "B) Subir amperaje del relé al máximo.", "C) Puentear contacto térmico."], "corr": "A"},
    3: {"falla": "Transmisor de pH oscila erráticamente.", "opcs": ["A) Dosificar soda y ácido a la vez.", "B) Limpiar sonda y calibrar.", "C) Apagar planta inmediatamente."], "corr": "B"},
    4: {"falla": "Fuga de polímero. Piso resbaloso.", "opcs": ["A) Material absorbente y reparar.", "B) Lavar con agua hacia alcantarilla.", "C) Ignorar la fuga."], "corr": "A"},
    5: {"falla": "Nivel lodos clarificador >90%.", "opcs": ["A) Aumentar RPM para disolver.", "B) Activar purga de lodos de fondo.", "C) Adicionar más polímero."], "corr": "B"},
    6: {"falla": "Fuerte olor a huevo podrido (H2S).", "opcs": ["A) Prender fósforo para quemar gas.", "B) Evacuar y usar detector de gases.", "C) Aplicar cloro masivo."], "corr": "B"}
}

# Costos unitarios en COP
COSTO_SODA = 45.0
COSTO_ACIDO = 52.0
COSTO_POLIMERO = 85.0
MULTA_AMBIENTAL = 250000.0

# ==========================================
# 3. INICIALIZACIÓN DE MEMORIA (STATE)
# ==========================================
if 'estado_sim_v54' not in st.session_state:
    st.session_state.user = ""
    st.session_state.ot_actual = 1
    st.session_state.estado_sim_v54 = "LOGIN" 
    
    st.session_state.ph_actual = 7.0
    st.session_state.turbidez_actual = 0.0
    st.session_state.hz_actual = 0.0
    st.session_state.psi_actual = 0.0
    st.session_state.volumen_ot = 0.0
    
    st.session_state.perturbacion_ph = 0.0
    st.session_state.costo_opex_total = 0.0
    st.session_state.segundos_en_falla = 0
    st.session_state.multas_acumuladas = 0
    st.session_state.bloqueos_conteo = 0
    
    st.session_state.eventos_disparados = []
    st.session_state.mant_activo = False
    st.session_state.id_mant_actual = 0
    st.session_state.respuestas_mant = {}
    st.session_state.informes_tecnicos = {}
    st.session_state.err_floculacion = 0

# ==========================================
# 4. MOTOR GRÁFICO (SCADA SVG COMPACTADO)
# ==========================================
def render_ptar_scada(ph, hz, psi, pwr_on, agua_in):
    if ph < 6.0 or ph > 9.0: c_ph = "#E74C3C" 
    elif 7.0 <= ph <= 8.0: c_ph = "#27AE60"
    else: c_ph = "#F39C12"

    c_floc = "#27AE60" if 15 <= hz <= 35 else ("#E74C3C" if hz > 35 else "#95A5A6")
    anim_agitador = f"spin {max(0.1, 3.0 - (hz/20))}s linear infinite" if (hz > 0 and pwr_on) else "none"
    anim_agua = "flow 1s linear infinite" if agua_in else "none"
    
    svg = f"""<div style="width:100%; text-align:center;">
    <svg viewBox="0 0 900 350" width="100%" height="350" style="background: #FFFFFF; border-radius: 8px; border: 2px solid #BDC3C7;">
        <defs>
            <style>
                @keyframes spin {{ 100% {{ transform: rotate(360deg); }} }}
                @keyframes flow {{ 100% {{ stroke-dashoffset: -20; }} }}
                .txt-es {{ font-family: Arial; font-size: 12px; font-weight: bold; fill: #2C3E50; }}
                .val {{ font-family: 'Courier New', monospace; font-size: 18px; font-weight: bold; fill: #2C3E50; }}
                .pipe {{ stroke: {'#3498DB' if psi > 0 else '#BDC3C7'}; stroke-width: 8; fill: none; }}
                .pipe-in {{ stroke: {'#3498DB' if agua_in else '#BDC3C7'}; stroke-width: 8; fill: none; stroke-dasharray: 10,5; animation: {anim_agua}; }}
            </style>
        </defs>
        <circle cx="30" cy="30" r="10" fill="{'#27AE60' if pwr_on else '#E74C3C'}"/>
        <text x="50" y="35" class="txt-es">MAIN POWER</text>
        <path d="M 0,200 L 80,200" class="pipe-in"/>
        <text x="5" y="185" class="txt-es">AFLUENTE</text>
        <rect x="90" y="100" width="200" height="200" fill="#E8F8F5" stroke="#34495E" stroke-width="3" rx="5"/>
        <text x="100" y="130" class="txt-es">TK-01: NEUTRALIZACIÓN</text>
        <rect x="130" y="180" width="120" height="50" fill="#FFF" stroke="#333"/>
        <text x="140" y="195" class="txt-es" style="font-size: 10px;">AIT-01 (pH)</text>
        <text x="140" y="220" class="val" fill="{c_ph}">{ph:.2f}</text>
        <path d="M 290,250 L 370,250" class="pipe"/>
        <rect x="370" y="100" width="220" height="200" fill="#EAF2F8" stroke="#34495E" stroke-width="3" rx="5"/>
        <text x="380" y="130" class="txt-es">TK-02: COAG/FLOC</text>
        <rect x="465" y="50" width="30" height="40" fill="{c_floc}" stroke="#333"/>
        <line x1="480" y1="90" x2="480" y2="250" stroke="#333" stroke-width="4"/>
        <g style="transform-box: fill-box; transform-origin: center; animation: {anim_agitador};">
            <ellipse cx="480" cy="250" rx="60" ry="10" fill="#7F8C8D" stroke="#333"/>
        </g>
        <rect x="410" y="230" width="140" height="45" fill="#FFF" stroke="#333"/>
        <text x="420" y="245" class="txt-es" style="font-size: 10px;">M-02 (VFD)</text>
        <text x="420" y="265" class="val">{hz:.1f} Hz</text>
        <path d="M 590,250 L 730,250 L 730,170 L 900,170" class="pipe"/>
        <circle cx="730" cy="170" r="35" fill="{'#27AE60' if psi > 0 else '#95A5A6'}" stroke="#34495E" stroke-width="3"/>
        <polygon points="710,155 710,185 750,170" fill="#FFF"/>
        <text x="690" y="110" class="txt-es">BOMBA P-01</text>
    </svg></div>"""
    return svg

# ==========================================
# 5. PANTALLAS DE SIMULACIÓN
# ==========================================
if st.session_state.estado_sim_v54 == "LOGIN":
    st.markdown("<h2 style='text-align: center; color: #00324D;'>🏭 SCADA PTAR - GESTIÓN COP</h2>", unsafe_allow_html=True)
    st.info("⚠️ **Paso Obligatorio:** Visualice la inducción de procesos antes de operar la planta.")
    col1, col2, col3 = st.columns([1,2,1])
    with col2: st.video("https://www.youtube.com/watch?v=FG5LR1HXUAQ")
    
    st.markdown("---")
    temp_user = st.text_input("Ingresa tu Nombre Completo / Ficha:")
    video_visto = st.checkbox("Confirmo que entiendo el proceso y asumo la responsabilidad operativa y financiera (OPEX).")
    
    if st.button("INICIAR TURNO", type="primary", use_container_width=True):
        if temp_user and video_visto:
            st.session_state.user = temp_user
            st.session_state.estado_sim_v54 = "ESPERANDO_OT"
            st.rerun()
        else:
            st.error("Debes ingresar tu nombre y confirmar la inducción.")
    st.stop()

# --- SIDEBAR OPERATIVO ---
st.sidebar.markdown(f"### 👷 Operador: {st.session_state.user}")
st.sidebar.markdown(f"### 💰 COSTOS (COP)\n**OPEX:** :orange[${st.session_state.costo_opex_total:,.0f}]\n**Multas:** :red[${st.session_state.multas_acumuladas:,.0f}]")
st.sidebar.divider()

if st.session_state.estado_sim_v54 == "OPERANDO":
    st.sidebar.markdown("### 🎛️ TABLERO DE CONTROL")
    breaker = st.sidebar.toggle("⚡ Breaker Principal (Main)", value=True)
    valvula_in = st.sidebar.toggle("💧 VA-IN Alimentación", value=True)
    
    dosif_soda = st.sidebar.slider("Soda Cáustica (%)", 0, 100, 0, 5)
    dosif_acido = st.sidebar.slider("Ácido Sulfúrico (%)", 0, 100, 0, 5)
    dosif_polimero = st.sidebar.slider("Polímero (ppm)", 0, 50, 0, 1)
    
    hz_set = st.sidebar.slider("Agitador M-02 (Hz)", 0, 60, 0, 1)
    vel_bomba = st.sidebar.slider("Bomba Descarga P-01 (%)", 0, 100, 0, 5)
else:
    breaker, valvula_in = False, False
    dosif_soda, dosif_acido, dosif_polimero, hz_set, vel_bomba = 0, 0, 0, 0, 0

# --- ESPERANDO ORDEN DE TRABAJO ---
if st.session_state.estado_sim_v54 == "ESPERANDO_OT":
    ot_info = OTS_DATA[st.session_state.ot_actual]
    st.markdown(f"<div class='info-box'>📩 <b>RECEPCIÓN DE AFLUENTE - {ot_info['id']}</b></div>", unsafe_allow_html=True)
    st.markdown(f"**Cliente Remitente:** {ot_info['cliente']}")
    st.code(f"CARACTERIZACIÓN:\n- pH Entrada: {ot_info['ph_in']}\n- Turbidez: {ot_info['turb_in']} NTU\n- Volumen a Tratar: {ot_info['meta']} m³", language="yaml")
    
    if st.button("🚀 INICIAR TRATAMIENTO LOTE", type="primary"):
        st.session_state.ph_actual = ot_info['ph_in']
        st.session_state.turbidez_actual = ot_info['turb_in']
        st.session_state.volumen_ot = 0.0
        st.session_state.perturbacion_ph = 0.0
        st.session_state.segundos_en_falla = 0
        st.session_state.estado_sim_v54 = "OPERANDO"
        st.rerun()

# --- BLOQUEO AMBIENTAL ---
elif st.session_state.estado_sim_v54 == "BLOQUEO":
    st.markdown("<div class='critico-box' style='font-size:24px;'>🚫 PLANTA BLOQUEADA POR AUTORIDAD AMBIENTAL</div>", unsafe_allow_html=True)
    st.error(f"Vertimiento ilegal detectado. Se ha generado una multa de $250,000 COP a la compañía.")
    st.write("Para reiniciar la planta, el operador debe diligenciar el acta de incidente.")
    
    acta = st.text_area("ACTA DE INCIDENTE AMBIENTAL (Justifique el error operativo):")
    if st.button("FIRMACIÓN DE ACTA Y REINICIO DE PLANTA", type="primary"):
        if len(acta) > 20:
            st.session_state.segundos_en_falla = 0
            st.session_state.estado_sim_v54 = "OPERANDO"
            st.rerun()
        else:
            st.error("El acta debe contener una justificación detallada.")

# --- OPERACIÓN CONTINUA ---
elif st.session_state.estado_sim_v54 == "OPERANDO":
    st.markdown("<h1 class='hmi-header'>🖥️ CENTRO DE CONTROL HMI</h1>", unsafe_allow_html=True)
    ot_info = OTS_DATA[st.session_state.ot_actual]
    
    if breaker and valvula_in:
        # Sumar OPEX
        st.session_state.costo_opex_total += (dosif_soda * COSTO_SODA) + (dosif_acido * COSTO_ACIDO) + (dosif_polimero * COSTO_POLIMERO)

        # Perturbación
        st.session_state.perturbacion_ph += random.uniform(-0.1, 0.1)
        st.session_state.perturbacion_ph = max(-2.0, min(2.0, st.session_state.perturbacion_ph))
        
        # Dinámica pH
        impacto_soda = dosif_soda * 0.08
        impacto_acido = dosif_acido * 0.08
        target_ph = ot_info['ph_in'] + st.session_state.perturbacion_ph + impacto_soda - impacto_acido
        st.session_state.ph_actual += (target_ph - st.session_state.ph_actual) * 0.3
        
        # Dinámica Turbidez
        st.session_state.hz_actual = hz_set
        if dosif_polimero > 10 and 15 <= hz_set <= 35:
            target_turb = max(5.0, ot_info['turb_in'] - (dosif_polimero * 10))
        elif hz_set > 35:
            target_turb = ot_info['turb_in']
            if vel_bomba > 0: st.session_state.err_floculacion += 1
        else:
            target_turb = ot_info['turb_in']
        st.session_state.turbidez_actual += (target_turb - st.session_state.turbidez_actual) * 0.2
        
        # Descarga
        st.session_state.psi_actual = vel_bomba * 0.8
        if vel_bomba > 0:
            st.session_state.volumen_ot += (vel_bomba * 0.0025)
            
            if st.session_state.ph_actual < 6.0 or st.session_state.ph_actual > 9.0:
                st.session_state.segundos_en_falla += 1
                if st.session_state.segundos_en_falla >= 4:
                    st.session_state.multas_acumuladas += MULTA_AMBIENTAL
                    st.session_state.bloqueos_conteo += 1
                    st.session_state.estado_sim_v54 = "BLOQUEO"
                    st.rerun()
            else:
                st.session_state.segundos_en_falla = 0
    else:
        st.session_state.hz_actual = 0.0
        st.session_state.psi_actual = 0.0

    # DISPARO MANTENIMIENTO
    u1, u2 = ot_info['meta'] * 0.3, ot_info['meta'] * 0.7
    id_ev1, id_ev2 = (st.session_state.ot_actual * 2) - 1, (st.session_state.ot_actual * 2)
    
    if st.session_state.volumen_ot >= u1 and id_ev1 not in st.session_state.eventos_disparados:
        st.session_state.mant_activo, st.session_state.id_mant_actual = True, id_ev1
    if st.session_state.volumen_ot >= u2 and id_ev2 not in st.session_state.eventos_disparados:
        st.session_state.mant_activo, st.session_state.id_mant_actual = True, id_ev2

    # 1. ALERTAS VISUALES ARRIBA
    col_a1, col_a2 = st.columns(2)
    with col_a1:
        if st.session_state.ph_actual < 6.0 or st.session_state.ph_actual > 9.0:
            st.markdown(f"<div class='critico-box'>⚠️ PH FUERA DE RANGO: {st.session_state.ph_actual:.2f}<br>Bloqueo Inminente en {4 - st.session_state.segundos_en_falla}s</div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='normal-box'>✅ PH ESTABLE: {st.session_state.ph_actual:.2f}</div>", unsafe_allow_html=True)
    with col_a2:
        if st.session_state.turbidez_actual > 50:
            st.markdown(f"<div class='critico-box'>⚠️ ALTA TURBIDEZ: {st.session_state.turbidez_actual:.1f} NTU<br>Ajuste Polímero y Agitación</div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='normal-box'>✅ AGUA CLARA: {st.session_state.turbidez_actual:.1f} NTU</div>", unsafe_allow_html=True)

    # 2. SCADA FIJO AL MEDIO
    st.progress(min(1.0, st.session_state.volumen_ot / ot_info['meta']), text=f"Volumen OT: {st.session_state.volumen_ot:.1f} / {ot_info['meta']} m³")
    scada_placeholder = st.empty()
    scada_placeholder.markdown(render_ptar_scada(st.session_state.ph_actual, st.session_state.hz_actual, st.session_state.psi_actual, breaker, valvula_in), unsafe_allow_html=True)

    # 3. PREGUNTAS ABAJO (Con parche de memoria y botones únicos)
    if st.session_state.mant_activo:
        mant_data = MANTENIMIENTO_DATA[st.session_state.id_mant_actual]
        st.markdown(f"<div class='alert-box'>🚨 <b>REPORTE DE CAMPO:</b> {mant_data['falla']}<br><i>El proceso sigue operando, elija una acción rápida:</i></div>", unsafe_allow_html=True)
        cA, cB, cC = st.columns(3)
        
        def resolver_mantenimiento(idx):
            opcion = mant_data['opcs'][idx]
            st.session_state.respuestas_mant[st.session_state.id_mant_actual] = opcion.startswith(mant_data['corr'])
            st.session_state.eventos_disparados = st.session_state.eventos_disparados + [st.session_state.id_mant_actual]
            st.session_state.mant_activo = False

        if cA.button(mant_data['opcs'][0], key=f"btnA_{st.session_state.id_mant_actual}"):
            resolver_mantenimiento(0)
            st.rerun()
        if cB.button(mant_data['opcs'][1], key=f"btnB_{st.session_state.id_mant_actual}"):
            resolver_mantenimiento(1)
            st.rerun()
        if cC.button(mant_data['opcs'][2], key=f"btnC_{st.session_state.id_mant_actual}"):
            resolver_mantenimiento(2)
            st.rerun()

    if st.session_state.volumen_ot >= ot_info['meta']:
        st.session_state.estado_sim_v54 = "FIN_OT"
        st.rerun()
        
    time.sleep(1.0)
    st.rerun()

# --- REPORTE INDIVIDUAL POR OT ---
elif st.session_state.estado_sim_v54 == "FIN_OT":
    ot_info = OTS_DATA[st.session_state.ot_actual]
    st.success(f"✅ Tratamiento del Lote {ot_info['id']} finalizado.")
    st.markdown("### 📋 INFORME TÉCNICO DE LOTE")
    
    with st.form(f"form_informe_{st.session_state.ot_actual}"):
        st.write("Registre las eventualidades y acciones tomadas:")
        causa = st.selectbox("Categoría de eventualidad:", ["Operación Normal", "Desajuste Químico", "Falla Electromecánica", "Emergencia Ambiental"])
        obs = st.text_area("Análisis y justificación técnica:")
        
        if st.form_submit_button("Firmar Informe y Continuar", type="primary"):
            if len(obs) < 20: st.error("El análisis debe tener al menos 20 caracteres.")
            else:
                st.session_state.informes_tecnicos[ot_info['id']] = {"Causa": causa, "Analisis": obs}
                if st.session_state.ot_actual < 3:
                    st.session_state.ot_actual += 1
                    st.session_state.estado_sim_v54 = "ESPERANDO_OT"
                else:
                    st.session_state.estado_sim_v54 = "FIN_TURNO"
                st.rerun()

# --- FIN DEL TURNO (EXPORTACIÓN) ---
elif st.session_state.estado_sim_v54 == "FIN_TURNO":
    st.markdown("<h2 style='text-align:center; color:#27AE60;'>✅ FIN DEL TURNO - REPORTE DE GESTIÓN</h2>", unsafe_allow_html=True)
    
    mant_correctos = sum(st.session_state.respuestas_mant.values())
    cumple_turno = "APROBADO" if st.session_state.bloqueos_conteo < 2 else "REPROBADO"
    
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Estado de Turno", cumple_turno)
    k2.metric("Mantenimientos OK", f"{mant_correctos} / 6")
    k3.metric("Gasto OPEX", f"$ {st.session_state.costo_opex_total:,.0f} COP")
    k4.metric("Multas Pagadas", f"$ {st.session_state.multas_acumuladas:,.0f} COP")

    datos_bi = []
    for i in range(1, 4):
        ot_id = OTS_DATA[i]['id']
        informe = st.session_state.informes_tecnicos.get(ot_id, {})
        datos_bi.append({
            "Fecha": datetime.now().strftime("%Y-%m-%d"),
            "Aprendiz": st.session_state.user,
            "OT_ID": ot_id,
            "Analisis_Operador": informe.get("Analisis", ""),
            "Mantenimientos_Acertados": mant_correctos,
            "Bloqueos_Ambientales": st.session_state.bloqueos_conteo,
            "OPEX_COP": round(st.session_state.costo_opex_total, 0),
            "Multas_COP": st.session_state.multas_acumuladas,
            "Resultado_Final": cumple_turno
        })
        
    df = pd.DataFrame(datos_bi)
    st.dataframe(df, use_container_width=True)
    st.download_button("📥 Descargar Reporte Power BI", data=df.to_csv(index=False).encode('utf-8'), file_name=f"Reporte_PTAR_{st.session_state.user}.csv", mime="text/csv", type="primary")