"""
Página: IVA — Seguimiento trimestral (modelo 303)
Calcula automáticamente el IVA repercutido (AR) e IVA soportado (AP)
desde los datos ya registrados en la app.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date

st.set_page_config(page_title="IVA · ARRELS", page_icon="🧾", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, fmt_eur, alert
from utils.data   import load_ar, load_ap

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

page_header("🧾", "IVA — Resumen trimestral",
            subtitle="IVA repercutido (ventas) vs IVA soportado (compras) · Preparación modelo 303")

# ── HELPERS ───────────────────────────────────────────────────────────────────
def _quarter_label(dt: date) -> str:
    q = (dt.month - 1) // 3 + 1
    return f"{dt.year} T{q}"

def _parse_date(val):
    try:   return pd.to_datetime(val).date()
    except: return None

# ── CARGA DE DATOS ────────────────────────────────────────────────────────────
ar_df   = load_ar()
ap_df   = load_ap()
today   = date.today()

# ── SELECTOR DE AÑO ──────────────────────────────────────────────────────────
años_ar = []
años_ap = []
if not ar_df.empty:
    ar_df["_fecha"] = ar_df["fecha_factura"].apply(_parse_date)
    ar_df = ar_df.dropna(subset=["_fecha"])
    años_ar = sorted(ar_df["_fecha"].apply(lambda d: d.year).unique(), reverse=True)
if not ap_df.empty:
    ap_df["_fecha"] = ap_df["fecha_factura"].apply(_parse_date)
    ap_df = ap_df.dropna(subset=["_fecha"])
    años_ap = sorted(ap_df["_fecha"].apply(lambda d: d.year).unique(), reverse=True)

años_todos = sorted(set(años_ar + años_ap), reverse=True) or [today.year]
año_sel = st.selectbox("Año fiscal", años_todos, index=0)

ar_year = ar_df[ar_df["_fecha"].apply(lambda d: d.year) == año_sel] if not ar_df.empty else pd.DataFrame()
ap_year = ap_df[ap_df["_fecha"].apply(lambda d: d.year) == año_sel] if not ap_df.empty else pd.DataFrame()

# ── CÁLCULO POR TRIMESTRE ─────────────────────────────────────────────────────
quarters = [f"{año_sel} T1", f"{año_sel} T2", f"{año_sel} T3", f"{año_sel} T4"]

def agg_iva(df, fecha_col, iva_col, base_col):
    if df.empty: return {}
    df = df.copy()
    df["_q"] = df[fecha_col].apply(lambda d: _quarter_label(d) if d else None)
    df = df.dropna(subset=["_q"])
    return df.groupby("_q").agg(
        iva   = (iva_col,  "sum"),
        base  = (base_col, "sum"),
    ).to_dict("index")

rep_dict = agg_iva(ar_year, "_fecha", "iva", "base_imponible")
sop_dict = agg_iva(ap_year, "_fecha", "iva", "base_imponible")

rows = []
for q in quarters:
    rep_iva  = rep_dict.get(q, {}).get("iva", 0.0)
    rep_base = rep_dict.get(q, {}).get("base", 0.0)
    sop_iva  = sop_dict.get(q, {}).get("iva", 0.0)
    sop_base = sop_dict.get(q, {}).get("base", 0.0)
    neto     = rep_iva - sop_iva
    rows.append({
        "Trimestre":         q,
        "Base ventas (€)":   rep_base,
        "IVA repercutido (€)":rep_iva,
        "Base compras (€)":  sop_base,
        "IVA soportado (€)": sop_iva,
        "IVA neto a pagar (€)": neto,
    })

df_q = pd.DataFrame(rows)

# ── KPIs ANUALES ──────────────────────────────────────────────────────────────
st.markdown("---")
k1, k2, k3, k4 = st.columns(4)
total_rep  = df_q["IVA repercutido (€)"].sum()
total_sop  = df_q["IVA soportado (€)"].sum()
total_neto = total_rep - total_sop
base_v     = df_q["Base ventas (€)"].sum()

k1.metric("IVA repercutido (ventas)",    fmt_eur(total_rep),  help="IVA cobrado a clientes")
k2.metric("IVA soportado (compras)",     fmt_eur(total_sop),  help="IVA pagado a proveedores")
k3.metric("IVA neto a ingresar",         fmt_eur(total_neto),
          delta=f"{'A pagar' if total_neto > 0 else 'A devolver'}",
          delta_color="inverse" if total_neto > 0 else "normal")
k4.metric("Base imponible ventas",       fmt_eur(base_v))

if total_neto > 0:
    alert(f"IVA pendiente de liquidar: {fmt_eur(total_neto)}. Verifica con la gestoría.", "amber")
elif total_neto < 0:
    alert(f"Resultado negativo: Hacienda os debe {fmt_eur(abs(total_neto))}.", "green" if hasattr(alert, '__code__') else "amber")

# ── TABLA TRIMESTRAL ──────────────────────────────────────────────────────────
st.markdown("---")
section_title(f"📊  Desglose trimestral {año_sel}")

def color_neto(val):
    try:
        v = float(val)
        if v > 0:  return "color: #C00000; font-weight:bold"
        if v < 0:  return "color: #1A7244; font-weight:bold"
    except: pass
    return ""

styled_q = df_q.style.applymap(color_neto, subset=["IVA neto a pagar (€)"]).format({
    "Base ventas (€)":        fmt_eur,
    "IVA repercutido (€)":    fmt_eur,
    "Base compras (€)":       fmt_eur,
    "IVA soportado (€)":      fmt_eur,
    "IVA neto a pagar (€)":   fmt_eur,
})
st.dataframe(styled_q, use_container_width=True, hide_index=True)

# ── GRÁFICO ───────────────────────────────────────────────────────────────────
st.markdown("---")
section_title("📈  Comparativa trimestral")

df_chart = df_q[["Trimestre","IVA repercutido (€)","IVA soportado (€)","IVA neto a pagar (€)"]].copy()
df_melt  = df_chart.melt(id_vars="Trimestre", var_name="Tipo", value_name="Importe")

fig = px.bar(
    df_melt, x="Trimestre", y="Importe", color="Tipo", barmode="group",
    color_discrete_map={
        "IVA repercutido (€)":  "#0070C0",
        "IVA soportado (€)":    "#1F3864",
        "IVA neto a pagar (€)": "#B35900",
    },
    text=df_melt["Importe"].apply(fmt_eur),
)
fig.update_layout(
    plot_bgcolor="white", paper_bgcolor="white",
    margin=dict(l=0, r=0, t=10, b=0), height=320,
    yaxis=dict(tickformat=",.0f", ticksuffix=" €"),
    xaxis_title="", yaxis_title="",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)
fig.update_traces(textposition="outside")
st.plotly_chart(fig, use_container_width=True)

# ── DETALLE POR TRIMESTRE ─────────────────────────────────────────────────────
st.markdown("---")
section_title("🔍  Detalle de facturas por trimestre")

q_sel = st.selectbox("Trimestre", quarters, key="iva_q_detail")

tab_ventas, tab_compras = st.tabs(["Ventas (IVA repercutido)", "Compras (IVA soportado)"])

with tab_ventas:
    if ar_year.empty:
        st.info("No hay facturas de cobros registradas para este año.")
    else:
        df_v = ar_year[ar_year["_fecha"].apply(_quarter_label) == q_sel].copy()
        if df_v.empty:
            st.info(f"No hay facturas de ventas en {q_sel}.")
        else:
            df_v_show = df_v[["cliente","fecha_factura","base_imponible","pct_iva","iva","total","estado"]].copy()
            df_v_show.columns = ["Cliente","Fecha","Base","IVA %","IVA €","Total","Estado"]
            st.dataframe(df_v_show.style.format({
                "Base": fmt_eur, "IVA €": fmt_eur, "Total": fmt_eur,
            }), use_container_width=True, hide_index=True)
            st.caption(f"IVA repercutido {q_sel}: **{fmt_eur(df_v['iva'].sum())}**")

with tab_compras:
    if ap_year.empty:
        st.info("No hay facturas de pagos registradas para este año.")
    else:
        df_c = ap_year[ap_year["_fecha"].apply(_quarter_label) == q_sel].copy()
        if df_c.empty:
            st.info(f"No hay facturas de compras en {q_sel}.")
        else:
            df_c_show = df_c[["proveedor","fecha_factura","base_imponible","pct_iva","iva","total","estado"]].copy()
            df_c_show.columns = ["Proveedor","Fecha","Base","IVA %","IVA €","Total","Estado"]
            st.dataframe(df_c_show.style.format({
                "Base": fmt_eur, "IVA €": fmt_eur, "Total": fmt_eur,
            }), use_container_width=True, hide_index=True)
            st.caption(f"IVA soportado {q_sel}: **{fmt_eur(df_c['iva'].sum())}**")
