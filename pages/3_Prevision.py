"""
Página: Previsión de caja — 24 semanas
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date

st.set_page_config(page_title="Previsión · ARRELS", page_icon="💹", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, fmt_eur
from utils.data   import compute_forecast

inject_css()
sidebar_logo()

st.sidebar.markdown("### Navegación")
st.sidebar.page_link("app.py",                  label="📊  Dashboard")
st.sidebar.page_link("pages/1_Cobros.py",       label="📥  Cobros (AR)")
st.sidebar.page_link("pages/2_Pagos.py",        label="📤  Pagos (AP)")
st.sidebar.page_link("pages/3_Prevision.py",    label="💹  Previsión 24S")
st.sidebar.page_link("pages/4_Financiacion.py", label="💳  Financiación")
st.sidebar.page_link("pages/5_Bancos.py",       label="🏦  Bancos")
st.sidebar.page_link("pages/6_IVA.py",          label="🧾  IVA")

page_header("💹", "Previsión de Caja — 24 Semanas",
            subtitle=f"A partir de semana {date.today().isocalendar()[1]}")

# ── CONTROLS ──────────────────────────────────────────────────────────────────
sc1, sc2 = st.columns([2, 4])
n_semanas = sc1.slider("Semanas a visualizar", min_value=4, max_value=24, value=12, step=4)

fc = compute_forecast(n_semanas)

# ── KPI STRIP ─────────────────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
col1.metric("Cobros esperados (total)", fmt_eur(fc["ingresos"].sum()))
col2.metric("Pagos AP (total)",         fmt_eur(abs(fc["pagos"].sum())))
col3.metric("Confirming (total)",       fmt_eur(abs(fc["confirming"].sum())))
delta_acum = fc["acumulado"].iloc[-1]
col4.metric("Posición acumulada (fin)", fmt_eur(delta_acum),
            delta=fmt_eur(delta_acum), delta_color="normal")

st.markdown("---")

if fc["neto"].abs().sum() == 0:
    st.info("Aún no hay datos suficientes. Añade facturas en Cobros y Pagos para ver la previsión.")
    st.stop()

# ── MAIN CHART ────────────────────────────────────────────────────────────────
section_title("Flujo semanal neto y posición acumulada")

fig = go.Figure()

fig.add_trace(go.Bar(
    name="Cobros esperados",
    x=fc["label"], y=fc["ingresos"],
    marker_color="#1A7244", opacity=0.85,
    hovertemplate="<b>%{x}</b><br>Cobros: %{y:,.0f} €<extra></extra>",
))
fig.add_trace(go.Bar(
    name="Pagos AP",
    x=fc["label"], y=fc["pagos"],
    marker_color="#C00000", opacity=0.85,
    hovertemplate="<b>%{x}</b><br>Pagos: %{y:,.0f} €<extra></extra>",
))
fig.add_trace(go.Bar(
    name="Confirming",
    x=fc["label"], y=fc["confirming"],
    marker_color="#B35900", opacity=0.80,
    hovertemplate="<b>%{x}</b><br>Confirming: %{y:,.0f} €<extra></extra>",
))
# Zero line
fig.add_hline(y=0, line_dash="dot", line_color="#888888", line_width=1)
# Acumulado
fig.add_trace(go.Scatter(
    name="Posición acumulada",
    x=fc["label"], y=fc["acumulado"],
    mode="lines+markers+text",
    line=dict(color="#0070C0", width=2.5),
    marker=dict(size=6, color="#0070C0"),
    text=[fmt_eur(v) for v in fc["acumulado"]],
    textposition="top center",
    textfont=dict(size=9, color="#0070C0"),
    hovertemplate="<b>%{x}</b><br>Acumulado: %{y:,.0f} €<extra></extra>",
))

fig.update_layout(
    barmode="relative",
    plot_bgcolor="white",
    paper_bgcolor="white",
    legend=dict(orientation="h", y=1.1, x=0, font=dict(size=11)),
    margin=dict(l=0, r=0, t=50, b=0),
    height=430,
    yaxis=dict(tickformat=",.0f", ticksuffix=" €", gridcolor="#F0F0F0", zeroline=False),
    xaxis=dict(tickangle=-30),
    hovermode="x unified",
)
st.plotly_chart(fig, use_container_width=True)

# ── WEEKLY TABLE ──────────────────────────────────────────────────────────────
section_title("Detalle semanal")

tbl = fc[["label","semana","ingresos","pagos","confirming","neto","acumulado"]].copy()
tbl["semana"] = tbl["semana"].apply(lambda d: d.strftime("%d/%m/%Y"))
tbl.columns   = ["Semana","Inicio semana","Cobros","Pagos AP","Confirming","Neto","Acumulado"]

# Highlight negative neto rows
def highlight_neto(row):
    base = [""] * len(row)
    if row["Neto"] < 0:
        base[5] = "color: #C00000; font-weight:600"
    else:
        base[5] = "color: #1A7244; font-weight:600"
    if row["Acumulado"] < 0:
        base[6] = "background-color:#FFF0F0; font-weight:600"
    return base

money_cols = ["Cobros","Pagos AP","Confirming","Neto","Acumulado"]
styled_tbl = tbl.style.apply(highlight_neto, axis=1).format(
    {c: lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x for c in money_cols}
)
st.dataframe(styled_tbl, use_container_width=True, height=420)

# ── EXPORT ────────────────────────────────────────────────────────────────────
st.markdown("---")
csv = tbl.to_csv(index=False).encode("utf-8")
st.download_button(
    label="⬇️  Descargar previsión como CSV",
    data=csv,
    file_name=f"prevision_caja_S{date.today().isocalendar()[1]}.csv",
    mime="text/csv",
)
