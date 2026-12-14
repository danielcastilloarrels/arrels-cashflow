"""
ARRELS Barcelona — Cash Flow
Dashboard principal.
"""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date, timedelta

st.set_page_config(
    page_title="ARRELS · Dashboard",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)

from utils.styles import inject_css, sidebar_logo, fmt_eur, alert_card, section_title, alert
from utils.data   import load_ar, load_ap, load_conf, load_bank, compute_forecast

inject_css()

# ── SIDEBAR ───────────────────────────────────────────────────────────────────
sidebar_logo()

bank_df = load_bank()
st.sidebar.markdown("### Cuentas")
if not bank_df.empty:
    for cuenta in bank_df["cuenta"].unique():
        sub = bank_df[bank_df["cuenta"] == cuenta]
        last = sub.sort_values("fecha").iloc[-1]
        st.sidebar.metric(cuenta, fmt_eur(float(last["saldo"])))
else:
    st.sidebar.caption("Sin datos bancarios")

st.sidebar.markdown("---")
st.sidebar.markdown("### Navegación")
st.sidebar.page_link("app.py",                      label="📊  Dashboard")
st.sidebar.page_link("pages/1_Tesoreria.py",        label="💰  Tesorería")
st.sidebar.page_link("pages/2_Financiacion.py",     label="💳  Financiación")
st.sidebar.page_link("pages/3_Bancos.py",           label="🏦  Bancos")
st.sidebar.page_link("pages/4_IVA.py",              label="🧾  IVA")
st.sidebar.page_link("pages/5_Escenarios.py",       label="🔮  Escenarios")
st.sidebar.markdown("---")
st.sidebar.markdown(
    f"<div style='font-size:0.7rem;color:#8FB0CC;'>Actualizado: {date.today().strftime('%d/%m/%Y')}</div>",
    unsafe_allow_html=True,
)

# ── MAIN ─────────────────────────────────────────────────────────────────────
st.title("Dashboard")
st.caption(f"Semana {date.today().isocalendar()[1]}  ·  {date.today().strftime('%d %b %Y')}")

ar_df   = load_ar()
ap_df   = load_ap()
conf_df = load_conf()
today   = date.today()

# ── POSICIÓN NETA ─────────────────────────────────────────────────────────────
posicion_neta = float(bank_df["saldo"].sum()) if not bank_df.empty else 0.0

pendiente_cobro = ar_df.loc[
    ar_df["estado"].isin(["Pendiente", "Parcialmente cobrado"]), "pendiente"
].sum() if not ar_df.empty else 0.0

pendiente_pago = ap_df.loc[
    ap_df["estado"] == "Pendiente", "pendiente"
].sum() if not ap_df.empty else 0.0

conf_pendiente = conf_df.loc[
    conf_df["estado"] == "Pendiente", "pendiente"
].sum() if not conf_df.empty else 0.0

neto_previsto = pendiente_cobro - pendiente_pago - conf_pendiente

m1, m2, m3, m4 = st.columns(4)
m1.metric("Posición bancaria actual", fmt_eur(posicion_neta))
m2.metric("Pendiente de cobro (AR)", fmt_eur(pendiente_cobro))
m3.metric("Pendiente de pago (AP)", fmt_eur(pendiente_pago))
m4.metric("Posición neta prevista", fmt_eur(neto_previsto),
          delta=fmt_eur(neto_previsto - posicion_neta) if posicion_neta != 0 else None)

st.markdown("<div style='margin-top:1rem'></div>", unsafe_allow_html=True)

# ── ALERT CARDS ───────────────────────────────────────────────────────────────
today_ts = pd.Timestamp(today)
week_ts  = pd.Timestamp(today + timedelta(days=7))

# Cobros vencidos
if not ar_df.empty:
    _ar_vto = pd.to_datetime(ar_df["fecha_vto"], errors="coerce")
    cobros_venc_mask = (
        ar_df["estado"].isin(["Pendiente", "Parcialmente cobrado"]) &
        _ar_vto.lt(today_ts)
    )
    cobros_venc_n   = int(cobros_venc_mask.sum())
    cobros_venc_amt = ar_df.loc[cobros_venc_mask, "pendiente"].sum()
else:
    cobros_venc_n, cobros_venc_amt = 0, 0.0

# Pagos vencidos
if not ap_df.empty:
    _ap_vto = pd.to_datetime(ap_df["fecha_vto"], errors="coerce")
    pagos_venc_mask = (ap_df["estado"] == "Pendiente") & _ap_vto.lt(today_ts)
    pagos_venc_n    = int(pagos_venc_mask.sum())
    pagos_venc_amt  = ap_df.loc[pagos_venc_mask, "pendiente"].sum()
else:
    pagos_venc_n, pagos_venc_amt = 0, 0.0

# Confirming esta semana
if not conf_df.empty:
    _conf_vto = pd.to_datetime(conf_df["fecha_vto"], errors="coerce")
    conf_sem_mask = (
        (conf_df["estado"] == "Pendiente") &
        _conf_vto.ge(today_ts) &
        _conf_vto.le(week_ts)
    )
    conf_sem_n   = int(conf_sem_mask.sum())
    conf_sem_amt = conf_df.loc[conf_sem_mask, "pendiente"].sum()
else:
    conf_sem_n, conf_sem_amt = 0, 0.0

a1, a2, a3 = st.columns(3)
with a1:
    st.markdown(alert_card(
        "Cobros vencidos sin cobrar",
        str(cobros_venc_n),
        fmt_eur(cobros_venc_amt),
        "danger" if cobros_venc_n > 0 else "info"
    ), unsafe_allow_html=True)
with a2:
    st.markdown(alert_card(
        "Pagos vencidos sin pagar",
        str(pagos_venc_n),
        fmt_eur(pagos_venc_amt),
        "danger" if pagos_venc_n > 0 else "info"
    ), unsafe_allow_html=True)
with a3:
    st.markdown(alert_card(
        "Confirming vence esta semana",
        str(conf_sem_n),
        fmt_eur(conf_sem_amt),
        "warning" if conf_sem_n > 0 else "info"
    ), unsafe_allow_html=True)

st.markdown("<div style='margin-top:1.5rem'></div>", unsafe_allow_html=True)

# ── PREVISIÓN DE CAJA ─────────────────────────────────────────────────────────
section_title("Previsión de caja — próximas 8 semanas")

fc = compute_forecast(8)

if fc["neto"].abs().sum() == 0:
    st.info("Sin datos suficientes. Añade facturas en Tesorería.")
else:
    fig = go.Figure()
    for _, row in fc.iterrows():
        color = "#00b894" if row["neto"] >= 0 else "#e24b4a"
        fig.add_trace(go.Bar(
            x=[row["label"]],
            y=[row["neto"]],
            marker_color=color,
            showlegend=False,
            hovertemplate=f"<b>{row['label']}</b><br>Neto: {fmt_eur(row['neto'])}<extra></extra>",
        ))
    fig.update_layout(
        height=200,
        margin=dict(l=0, r=0, t=10, b=0),
        plot_bgcolor="white",
        paper_bgcolor="white",
        xaxis=dict(showgrid=False),
        yaxis=dict(showgrid=True, gridcolor="#f0f0f0", tickformat=",.0f", ticksuffix=" €"),
        barmode="relative",
    )
    st.plotly_chart(fig, use_container_width=True)

    # Weekly cumulative position row
    acum = posicion_neta
    cols_w = st.columns(len(fc) + 1)
    with cols_w[0]:
        st.markdown(
            f"<div style='text-align:center;font-size:11px;color:#888'>Hoy</div>"
            f"<div style='text-align:center;font-size:14px;font-weight:600'>{fmt_eur(posicion_neta)}</div>",
            unsafe_allow_html=True
        )
    for i, (_, row) in enumerate(fc.iterrows()):
        acum_row = posicion_neta + row["acumulado"]
        color_txt = "#00b894" if acum_row >= 0 else "#e24b4a"
        with cols_w[i + 1]:
            st.markdown(
                f"<div style='text-align:center;font-size:11px;color:#888'>{row['label']}</div>"
                f"<div style='text-align:center;font-size:13px;font-weight:600;color:{color_txt}'>{fmt_eur(acum_row)}</div>",
                unsafe_allow_html=True
            )

st.markdown("<div style='margin-top:1.5rem'></div>", unsafe_allow_html=True)

# ── BOTTOM ROW ────────────────────────────────────────────────────────────────
col_l, col_r = st.columns(2)

with col_l:
    section_title("AR — Próximos cobros por semana")
    if ar_df.empty:
        st.info("Sin datos de cobros.")
    else:
        pending_ar = ar_df[ar_df["estado"].isin(["Pendiente", "Parcialmente cobrado"])].copy()
        if pending_ar.empty:
            st.success("No hay facturas pendientes de cobro.")
        else:
            _ar_vto2 = pd.to_datetime(pending_ar["fecha_vto"], errors="coerce")
            pending_ar["_dt"] = _ar_vto2
            pending_ar = pending_ar.dropna(subset=["_dt"])
            pending_ar["week_lbl"] = pending_ar["_dt"].dt.isocalendar().week.apply(lambda w: f"S{w:02d}")
            by_wk = pending_ar.groupby("week_lbl")["pendiente"].sum().reset_index()
            by_wk = by_wk.sort_values("week_lbl").head(8)
            current_week = f"S{today.isocalendar()[1]:02d}"
            colors = ["#e24b4a" if w < current_week else "#00b894" for w in by_wk["week_lbl"]]
            fig2 = go.Figure(go.Bar(
                x=by_wk["week_lbl"], y=by_wk["pendiente"],
                marker_color=colors,
                text=by_wk["pendiente"].apply(fmt_eur),
                textposition="outside",
            ))
            fig2.update_layout(
                plot_bgcolor="white", paper_bgcolor="white",
                margin=dict(l=0, r=0, t=20, b=0), height=250,
                yaxis=dict(tickformat=",.0f", ticksuffix=" €", gridcolor="#f0f0f0"),
                showlegend=False,
            )
            st.plotly_chart(fig2, use_container_width=True)

with col_r:
    section_title("AP — Próximos pagos por semana")
    if ap_df.empty:
        st.info("Sin datos de pagos.")
    else:
        pending_ap = ap_df[ap_df["estado"] == "Pendiente"].copy()
        if pending_ap.empty:
            st.success("No hay pagos pendientes.")
        else:
            _ap_vto2 = pd.to_datetime(pending_ap["fecha_vto"], errors="coerce")
            pending_ap["_dt"] = _ap_vto2
            pending_ap = pending_ap.dropna(subset=["_dt"])
            pending_ap["week_lbl"] = pending_ap["_dt"].dt.isocalendar().week.apply(lambda w: f"S{w:02d}")
            by_wk2 = pending_ap.groupby("week_lbl")["pendiente"].sum().reset_index()
            by_wk2 = by_wk2.sort_values("week_lbl").head(8)
            current_week = f"S{today.isocalendar()[1]:02d}"
            colors2 = ["#e24b4a" if w <= current_week else "#0070C0" for w in by_wk2["week_lbl"]]
            fig3 = go.Figure(go.Bar(
                x=by_wk2["week_lbl"], y=by_wk2["pendiente"],
                marker_color=colors2,
                text=by_wk2["pendiente"].apply(fmt_eur),
                textposition="outside",
            ))
            fig3.update_layout(
                plot_bgcolor="white", paper_bgcolor="white",
                margin=dict(l=0, r=0, t=20, b=0), height=250,
                yaxis=dict(tickformat=",.0f", ticksuffix=" €", gridcolor="#f0f0f0"),
                showlegend=False,
            )
            st.plotly_chart(fig3, use_container_width=True)
