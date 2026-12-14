"""
Página: IVA — Liquidación mensual autocalculada desde Cobros y Pagos.
"""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date

st.set_page_config(page_title="ARRELS · IVA", page_icon="💼", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, fmt_eur
from utils.data   import load_ar, load_ap, load_bank

inject_css()
sidebar_logo()

# ── SIDEBAR ───────────────────────────────────────────────────────────────────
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

page_header("🧾", "IVA — Liquidación mensual",
            subtitle="Autocalculado desde los datos de Cobros y Pagos")

today = date.today()

# ── LOAD DATA ─────────────────────────────────────────────────────────────────
ar_df = load_ar()
ap_df = load_ap()


def compute_iva_monthly(ar_data: pd.DataFrame, ap_data: pd.DataFrame) -> pd.DataFrame:
    """Compute monthly IVA positions from AR (repercutido) and AP (soportado)."""
    rows = []

    if not ar_data.empty:
        ar_data = ar_data.copy()
        ar_data["mes"] = pd.to_datetime(ar_data["fecha_factura"], errors="coerce").dt.to_period("M")
    else:
        ar_data = pd.DataFrame({"mes": pd.Series(dtype="object"), "iva": pd.Series(dtype="float64")})

    if not ap_data.empty:
        ap_data = ap_data.copy()
        ap_data["mes"] = pd.to_datetime(ap_data["fecha_factura"], errors="coerce").dt.to_period("M")
    else:
        ap_data = pd.DataFrame({"mes": pd.Series(dtype="object"), "iva": pd.Series(dtype="float64")})

    all_months_ar = set(ar_data["mes"].dropna().tolist()) if not ar_data.empty else set()
    all_months_ap = set(ap_data["mes"].dropna().tolist()) if not ap_data.empty else set()
    all_months = sorted(all_months_ar | all_months_ap, reverse=True)

    today_local = date.today()
    current_period = pd.Period(today_local, "M")

    for mes in all_months[:12]:
        iva_rep = ar_data.loc[ar_data["mes"] == mes, "iva"].sum() if not ar_data.empty else 0.0
        iva_sop = ap_data.loc[ap_data["mes"] == mes, "iva"].sum() if not ap_data.empty else 0.0
        saldo   = iva_rep - iva_sop

        # Liquidation date: 20th of following month
        try:
            liq_ts   = (mes + 1).to_timestamp().replace(day=20)
            liq_date = liq_ts.strftime("%d/%m/%y")
        except Exception:
            liq_date = ""

        resultado = "A ingresar" if saldo > 0 else ("A devolver" if saldo < 0 else "Neutro")

        if mes < current_period:
            estado = "Presentado"
        elif mes == current_period:
            estado = "En curso"
        else:
            estado = "Pendiente"

        rows.append({
            "mes":             str(mes),
            "fecha_liq":       liq_date,
            "iva_repercutido": iva_rep,
            "iva_soportado":   iva_sop,
            "saldo":           saldo,
            "resultado":       resultado,
            "estado":          estado,
        })

    return pd.DataFrame(rows)


iva_df = compute_iva_monthly(ar_df, ap_df)

if iva_df.empty:
    st.info("No hay datos de Cobros o Pagos para calcular el IVA. Añade facturas en Tesorería.")
    st.stop()

# ── HERO — CURRENT MONTH ──────────────────────────────────────────────────────
current_row = iva_df[iva_df["estado"].isin(["En curso", "Pendiente"])].head(1)
if current_row.empty:
    current_row = iva_df.head(1)

cr = current_row.iloc[0]
section_title(f"Mes en curso: {cr['mes']}")

h1, h2, h3, h4 = st.columns(4)
h1.metric("IVA Repercutido (ventas)", fmt_eur(cr["iva_repercutido"]))
h2.metric("IVA Soportado (compras)", fmt_eur(cr["iva_soportado"]))
saldo_color = "normal" if cr["saldo"] <= 0 else "inverse"
h3.metric("Saldo neto", fmt_eur(cr["saldo"]))
h4.metric("Resultado", cr["resultado"], help="A ingresar = pagas a Hacienda · A devolver = Hacienda te paga")

st.info("Autocalculado desde los datos de Cobros y Pagos. No requiere entrada manual.")
st.markdown("<div style='margin-top:1rem'></div>", unsafe_allow_html=True)

# ── PLOTLY CHART: NET IVA PER MONTH ──────────────────────────────────────────
section_title("IVA neto mensual (últimos 12 meses)")

fig_iva = go.Figure()
for _, row in iva_df.iterrows():
    color = "#e24b4a" if row["saldo"] > 0 else "#00b894"  # red = a ingresar, green = a devolver
    fig_iva.add_trace(go.Bar(
        x=[row["mes"]],
        y=[row["saldo"]],
        marker_color=color,
        showlegend=False,
        hovertemplate=(
            f"<b>{row['mes']}</b><br>"
            f"Repercutido: {fmt_eur(row['iva_repercutido'])}<br>"
            f"Soportado: {fmt_eur(row['iva_soportado'])}<br>"
            f"Saldo: {fmt_eur(row['saldo'])}<br>"
            f"Resultado: {row['resultado']}<extra></extra>"
        ),
    ))

fig_iva.update_layout(
    height=280,
    margin=dict(l=0, r=0, t=10, b=0),
    plot_bgcolor="white",
    paper_bgcolor="white",
    xaxis=dict(showgrid=False),
    yaxis=dict(showgrid=True, gridcolor="#f0f0f0", tickformat=",.0f", ticksuffix=" €"),
)
st.plotly_chart(fig_iva, use_container_width=True)
st.caption("Rojo = a ingresar en Hacienda · Verde = a devolver por Hacienda")

# ── HISTORICAL TABLE ──────────────────────────────────────────────────────────
section_title("Histórico mensual")

df_show_iva = iva_df.copy()
df_show_iva.columns = ["Mes", "Fecha liquidación", "IVA Repercutido €",
                        "IVA Soportado €", "Saldo €", "Resultado", "Estado"]

def row_color_iva(row):
    if row["Estado"] == "Presentado": return ["background-color:#F0FFF4"] * len(row)
    if row["Estado"] == "En curso":   return ["background-color:#FFFDE7"] * len(row)
    return [""] * len(row)

styled_iva = df_show_iva.style.apply(row_color_iva, axis=1).format({
    "IVA Repercutido €": lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
    "IVA Soportado €":   lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
    "Saldo €":           lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
})
st.dataframe(styled_iva, use_container_width=True, height=400, hide_index=True)

# ── SUMMARY TOTALS ────────────────────────────────────────────────────────────
st.markdown("---")
t1, t2, t3 = st.columns(3)
t1.metric("Total IVA repercutido (12m)", fmt_eur(iva_df["iva_repercutido"].sum()))
t2.metric("Total IVA soportado (12m)",   fmt_eur(iva_df["iva_soportado"].sum()))
t3.metric("Saldo acumulado neto",         fmt_eur(iva_df["saldo"].sum()))
