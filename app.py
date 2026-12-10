"""
ARRELS Barcelona — Cash Flow Semanal
Punto de entrada principal. Redirige al Dashboard.
"""

import streamlit as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

st.set_page_config(
    page_title="ARRELS · Cash Flow",
    page_icon="💶",
    layout="wide",
    initial_sidebar_state="expanded",
)

from utils.styles import inject_css, sidebar_logo, page_header, section_title, fmt_eur, alert, kpi_card
from utils.data  import load_ar, load_ap, load_conf, compute_forecast

import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
from datetime import date, timedelta

inject_css()
sidebar_logo()

st.sidebar.markdown("### Navegación")
st.sidebar.page_link("app.py",                          label="📊  Dashboard",    )
st.sidebar.page_link("pages/1_Cobros.py",               label="📥  Cobros (AR)",  )
st.sidebar.page_link("pages/2_Pagos.py",                label="📤  Pagos (AP)",   )
st.sidebar.page_link("pages/3_Prevision.py",            label="💹  Previsión 24S",)
st.sidebar.page_link("pages/4_Financiacion.py",         label="💳  Financiación", )
st.sidebar.page_link("pages/5_Bancos.py",               label="🏦  Bancos",        )
st.sidebar.page_link("pages/6_IVA.py",                  label="🧾  IVA",           )

st.sidebar.markdown("---")
st.sidebar.markdown(
    f"<div style='font-size:0.7rem;color:#8FB0CC;'>Actualizado: {date.today().strftime('%d/%m/%Y')}</div>",
    unsafe_allow_html=True,
)

# ── DASHBOARD ─────────────────────────────────────────────────────────────────
page_header("📊", "Dashboard  —  Resumen Semanal",
            subtitle=f"Semana {date.today().isocalendar()[1]}  ·  {date.today().strftime('%d %b %Y')}")

ar_df   = load_ar()
ap_df   = load_ap()
conf_df = load_conf()

today = date.today()
week_end = today + timedelta(days=(6 - today.weekday()))

def parse_date(val):
    try:
        ts = pd.to_datetime(val)
        return None if pd.isna(ts) else ts.date()
    except Exception:
        return None

# ── KPI computations ──────────────────────────────────────────────────────────
pendiente_cobro = ar_df.loc[ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"]),
                             "pendiente"].sum() if not ar_df.empty else 0.0

pendiente_pago  = ap_df.loc[ap_df["estado"] == "Pendiente",
                              "pendiente"].sum() if not ap_df.empty else 0.0

conf_pendiente  = conf_df.loc[conf_df["estado"] == "Pendiente",
                               "pendiente"].sum() if not conf_df.empty else 0.0

# Payments due this week
pago_semana = 0.0
if not ap_df.empty:
    _ap_vto = pd.to_datetime(ap_df["fecha_vto"], errors="coerce")
    _today_ts = pd.Timestamp(today)
    _week_ts  = pd.Timestamp(week_end)
    mask = (_ap_vto.ge(_today_ts) & _ap_vto.le(_week_ts)) & (ap_df["estado"] == "Pendiente")
    pago_semana = ap_df.loc[mask, "pendiente"].sum()

cobro_semana = 0.0
if not ar_df.empty:
    _ar_vto  = pd.to_datetime(ar_df["fecha_vto"], errors="coerce")
    _today_ts = pd.Timestamp(today)
    _week_ts  = pd.Timestamp(week_end)
    mask = (_ar_vto.ge(_today_ts) & _ar_vto.le(_week_ts)) & ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"])
    cobro_semana = ar_df.loc[mask, "pendiente"].sum()

# ── KPI CARDS ─────────────────────────────────────────────────────────────────
c1, c2, c3, c4 = st.columns(4)
with c1:
    kpi_card("Pendiente de cobro", fmt_eur(pendiente_cobro),
             sub=f"Esta semana: {fmt_eur(cobro_semana)}", color="green")
with c2:
    color = "red" if pendiente_pago > pendiente_cobro else "amber"
    kpi_card("Pendiente de pago", fmt_eur(pendiente_pago),
             sub=f"Esta semana: {fmt_eur(pago_semana)}", color=color)
with c3:
    kpi_card("Confirming en curso", fmt_eur(conf_pendiente),
             sub="Total dispuesto no vencido", color="navy")
with c4:
    neto = pendiente_cobro - pendiente_pago - conf_pendiente
    color_neto = "green" if neto >= 0 else "red"
    kpi_card("Posición neta", fmt_eur(neto),
             sub="Cobros − Pagos − Confirming", color=color_neto)

st.markdown("<div style='margin-top:0.5rem'></div>", unsafe_allow_html=True)

# ── ALERTS ────────────────────────────────────────────────────────────────────
if pago_semana > 0:
    alert(f"Vencen pagos esta semana por {fmt_eur(pago_semana)} — verificar liquidez disponible.", "red")
elif cobro_semana > 0:
    alert(f"Se esperan cobros esta semana por {fmt_eur(cobro_semana)}.", "green")
else:
    alert("Sin vencimientos esta semana.", "green")

# Overdue AP
if not ap_df.empty:
    _ap_vto2 = pd.to_datetime(ap_df["fecha_vto"], errors="coerce")
    overdue = ap_df[
        (ap_df["estado"] == "Pendiente") &
        _ap_vto2.lt(pd.Timestamp(today))
    ]
    if not overdue.empty:
        alert(f"{len(overdue)} factura(s) de proveedores vencida(s) sin pagar — {fmt_eur(overdue['pendiente'].sum())} en total.", "amber")

# ── PREVISIÓN DE CAJA (WATERFALL) ─────────────────────────────────────────────
section_title("Previsión de caja — próximas 24 semanas")
fc = compute_forecast(24)

if fc["neto"].abs().sum() == 0:
    st.info("Aún no hay datos suficientes para mostrar la previsión. "
            "Añade facturas en las secciones Cobros y Pagos.")
else:
    fig = go.Figure()

    # Bar: ingresos
    fig.add_trace(go.Bar(
        x=fc["label"], y=fc["ingresos"],
        name="Cobros esperados",
        marker_color="#1A7244",
        opacity=0.85,
    ))
    # Bar: pagos
    fig.add_trace(go.Bar(
        x=fc["label"], y=fc["pagos"],
        name="Pagos AP",
        marker_color="#C00000",
        opacity=0.85,
    ))
    # Bar: confirming
    fig.add_trace(go.Bar(
        x=fc["label"], y=fc["confirming"],
        name="Confirming",
        marker_color="#B35900",
        opacity=0.75,
    ))
    # Line: saldo acumulado
    fig.add_trace(go.Scatter(
        x=fc["label"], y=fc["acumulado"],
        name="Posición acumulada",
        mode="lines+markers",
        line=dict(color="#0070C0", width=2.5),
        marker=dict(size=5),
    ))

    fig.update_layout(
        barmode="relative",
        plot_bgcolor="white",
        paper_bgcolor="white",
        legend=dict(orientation="h", y=1.08, x=0),
        margin=dict(l=0, r=0, t=40, b=0),
        height=360,
        yaxis=dict(tickformat=",.0f", ticksuffix=" €", gridcolor="#F0F0F0"),
        xaxis=dict(tickangle=-45),
        hovermode="x unified",
    )
    st.plotly_chart(fig, use_container_width=True)

# ── BOTTOM ROW: AR Aging + AP Upcoming ───────────────────────────────────────
col_l, col_r = st.columns(2)

with col_l:
    section_title("AR — Antigüedad de facturas pendientes")
    if ar_df.empty:
        st.info("Sin datos de cobros.")
    else:
        pending = ar_df[ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"])].copy()
        if pending.empty:
            st.success("No hay facturas pendientes de cobro.")
        else:
            pending["dias_antiguedad"] = pending["fecha_vto"].apply(
                lambda x: (today - parse_date(x)).days if parse_date(x) else 0
            )
            bins   = [-9999, 0, 30, 60, 90, 9999]
            labels = ["En plazo", "0-30 días", "31-60 días", "61-90 días", "+90 días"]
            pending["bucket"] = pd.cut(pending["dias_antiguedad"], bins=bins, labels=labels)
            aging = pending.groupby("bucket", observed=True)["pendiente"].sum().reset_index()
            colors_map = {
                "En plazo": "#1A7244", "0-30 días": "#0070C0",
                "31-60 días": "#B35900", "61-90 días": "#C00000", "+90 días": "#6C0000",
            }
            aging["color"] = aging["bucket"].map(colors_map)
            fig2 = go.Figure(go.Bar(
                x=aging["bucket"].astype(str),
                y=aging["pendiente"],
                marker_color=aging["color"],
                text=aging["pendiente"].apply(fmt_eur),
                textposition="outside",
            ))
            fig2.update_layout(
                plot_bgcolor="white", paper_bgcolor="white",
                margin=dict(l=0, r=0, t=20, b=0), height=260,
                yaxis=dict(tickformat=",.0f", ticksuffix=" €", gridcolor="#F0F0F0"),
                showlegend=False,
            )
            st.plotly_chart(fig2, use_container_width=True)

with col_r:
    section_title("AP — Próximos pagos por semana")
    if ap_df.empty:
        st.info("Sin datos de pagos.")
    else:
        upcoming = ap_df[ap_df["estado"] == "Pendiente"].copy()
        if upcoming.empty:
            st.success("No hay pagos pendientes.")
        else:
            upcoming["week_lbl"] = upcoming["fecha_vto"].apply(
                lambda x: f"S{parse_date(x).isocalendar()[1]:02d}" if parse_date(x) else "?"
            )
            by_week = upcoming.groupby("week_lbl")["pendiente"].sum().reset_index()
            by_week = by_week.sort_values("week_lbl").head(8)
            colors  = ["#C00000" if w <= f"S{today.isocalendar()[1]:02d}" else "#0070C0"
                       for w in by_week["week_lbl"]]
            fig3 = go.Figure(go.Bar(
                x=by_week["week_lbl"],
                y=by_week["pendiente"],
                marker_color=colors,
                text=by_week["pendiente"].apply(fmt_eur),
                textposition="outside",
            ))
            fig3.update_layout(
                plot_bgcolor="white", paper_bgcolor="white",
                margin=dict(l=0, r=0, t=20, b=0), height=260,
                yaxis=dict(tickformat=",.0f", ticksuffix=" €", gridcolor="#F0F0F0"),
                showlegend=False,
            )
            st.plotly_chart(fig3, use_container_width=True)
