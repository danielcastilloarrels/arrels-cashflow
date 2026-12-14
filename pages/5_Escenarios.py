"""
Página: Escenarios — Simulador de proyectos especiales sobre el forecast base.
"""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date, timedelta

st.set_page_config(page_title="ARRELS · Escenarios", page_icon="💼", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, fmt_eur
from utils.data   import (
    load_proj, load_flows, save_proj, save_flows, add_proj_row, add_flow_row,
    compute_forecast, load_bank,
)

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

page_header("🔮", "Escenarios — Simulador de proyectos",
            subtitle="Superpón proyectos especiales sobre el forecast base")

today = date.today()

# ── LOAD DATA ─────────────────────────────────────────────────────────────────
proj_df  = load_proj()
flows_df = load_flows()

# Base forecast (12 weeks)
forecast = compute_forecast(12)

# Current bank position (sum of latest saldo per account)
if not bank_df.empty:
    bank_saldo = bank_df.groupby("cuenta").apply(
        lambda g: float(g.sort_values("fecha").iloc[-1]["saldo"])
    ).sum()
else:
    bank_saldo = 0.0

# ── PROJECT CARDS ─────────────────────────────────────────────────────────────
section_title("Proyectos disponibles")

active_project_ids: list[str] = []

if proj_df.empty:
    st.info("No hay proyectos creados. Añade uno abajo para empezar.")
else:
    card_cols = st.columns(min(3, len(proj_df)))
    for i, (_, prow) in enumerate(proj_df.iterrows()):
        col = card_cols[i % 3]
        with col:
            proj_flows = flows_df[flows_df["proyecto_id"] == prow["id"]] if not flows_df.empty else pd.DataFrame()
            total_in  = proj_flows.loc[proj_flows["tipo"] == "entrada", "importe"].sum() if not proj_flows.empty else 0.0
            total_out = proj_flows.loc[proj_flows["tipo"] == "salida",  "importe"].sum() if not proj_flows.empty else 0.0
            net       = total_in - total_out

            color = prow.get("color", "#0070C0") or "#0070C0"
            include = st.checkbox(
                f"**{prow['nombre']}**",
                value=bool(str(prow.get("activo", "")).lower() in ["true", "sí", "si", "1", "yes"]),
                key=f"proj_active_{prow['id']}"
            )
            if include:
                active_project_ids.append(str(prow["id"]))

            st.markdown(
                f'<div style="border-left:3px solid {color};padding:8px 12px;'
                f'background:#fafafa;border-radius:0 8px 8px 0;margin-bottom:8px;">'
                f'<div style="font-size:11px;color:#888">{prow.get("descripcion","")}</div>'
                f'<div style="font-size:12px;margin-top:4px;">'
                f'Entradas: <b>{fmt_eur(total_in)}</b> · '
                f'Salidas: <b>{fmt_eur(total_out)}</b> · '
                f'Neto: <b style="color:{"#00b894" if net >= 0 else "#e24b4a"}">{fmt_eur(net)}</b>'
                f'</div></div>',
                unsafe_allow_html=True
            )

st.markdown("<div style='margin-top:1rem'></div>", unsafe_allow_html=True)

# ── COMBINED FORECAST CHART ───────────────────────────────────────────────────
section_title("Comparativa: Base vs Escenario")

if forecast.empty:
    st.info("Sin datos de forecast. Añade facturas en Tesorería para ver la previsión.")
else:
    # Base case cumulative
    base_positions = [bank_saldo + row["acumulado"] for _, row in forecast.iterrows()]
    labels         = forecast["label"].tolist()

    # Compute active-project overlay
    proj_weekly: dict[str, list[float]] = {}
    combined_delta = [0.0] * len(forecast)

    for pid in active_project_ids:
        pf = flows_df[flows_df["proyecto_id"] == pid].copy() if not flows_df.empty else pd.DataFrame()
        if pf.empty:
            proj_weekly[pid] = [0.0] * len(forecast)
            continue

        pf["_dt"] = pd.to_datetime(pf["fecha"], errors="coerce")
        weekly = []
        for _, fc_row in forecast.iterrows():
            wstart = fc_row["semana"]
            wend   = wstart + timedelta(days=6)
            wstart_ts = pd.Timestamp(wstart)
            wend_ts   = pd.Timestamp(wend)
            in_wk = pf[pf["_dt"].between(wstart_ts, wend_ts)]
            w_in  = in_wk.loc[in_wk["tipo"] == "entrada", "importe"].sum()
            w_out = in_wk.loc[in_wk["tipo"] == "salida",  "importe"].sum()
            weekly.append(w_in - w_out)

        # Cumulative
        cum = 0.0
        cum_weekly = []
        for w in weekly:
            cum += w
            cum_weekly.append(cum)

        proj_weekly[pid] = cum_weekly
        combined_delta = [combined_delta[i] + cum_weekly[i] for i in range(len(forecast))]

    combined_positions = [bank_saldo + forecast.iloc[i]["acumulado"] + combined_delta[i]
                          for i in range(len(forecast))]

    fig_sc = go.Figure()

    # Base case line (gray)
    fig_sc.add_trace(go.Scatter(
        x=labels,
        y=base_positions,
        name="Base (sin proyectos)",
        mode="lines+markers",
        line=dict(color="#aaa", width=2, dash="dash"),
        marker=dict(size=5),
    ))

    # Individual project overlays
    if not proj_df.empty:
        for pid in active_project_ids:
            prow2 = proj_df[proj_df["id"] == pid]
            if prow2.empty:
                continue
            prow2 = prow2.iloc[0]
            proj_abs = [bank_saldo + forecast.iloc[i]["acumulado"] + proj_weekly[pid][i]
                        for i in range(len(forecast))]
            color_p = prow2.get("color", "#0070C0") or "#0070C0"
            fig_sc.add_trace(go.Scatter(
                x=labels,
                y=proj_abs,
                name=prow2["nombre"],
                mode="lines",
                line=dict(color=color_p, width=1.5),
                opacity=0.7,
            ))

    # Combined scenario (orange)
    if active_project_ids:
        fig_sc.add_trace(go.Scatter(
            x=labels,
            y=combined_positions,
            name="Escenario combinado",
            mode="lines+markers",
            line=dict(color="#f2a600", width=2.5),
            marker=dict(size=6),
        ))

    # Zero line
    fig_sc.add_hline(y=0, line_color="#e24b4a", line_dash="dot", line_width=1)

    fig_sc.update_layout(
        height=320,
        margin=dict(l=0, r=0, t=10, b=0),
        plot_bgcolor="white",
        paper_bgcolor="white",
        legend=dict(orientation="h", y=1.08, x=0),
        xaxis=dict(showgrid=False),
        yaxis=dict(showgrid=True, gridcolor="#f0f0f0", tickformat=",.0f", ticksuffix=" €"),
        hovermode="x unified",
    )
    st.plotly_chart(fig_sc, use_container_width=True)

    # Weekly comparison table
    if active_project_ids:
        section_title("Posición semanal: Base vs Escenario")
        compare_data = {
            "Semana":   labels,
            "Base €":   [fmt_eur(p) for p in base_positions],
            "Escenario €": [fmt_eur(p) for p in combined_positions],
            "Diferencia €": [fmt_eur(combined_positions[i] - base_positions[i]) for i in range(len(labels))],
        }
        st.dataframe(pd.DataFrame(compare_data), use_container_width=True, hide_index=True)

# ── ADD NEW PROJECT ────────────────────────────────────────────────────────────
st.markdown("<div style='margin-top:1.5rem'></div>", unsafe_allow_html=True)
with st.expander("➕ Añadir nuevo proyecto"):
    with st.form("nuevo_proyecto", clear_on_submit=True):
        pc1, pc2, pc3 = st.columns([3, 4, 1])
        nombre_p      = pc1.text_input("Nombre del proyecto *", placeholder="Ej: Pop-up Barcelona")
        descripcion_p = pc2.text_input("Descripción", placeholder="Breve descripción del proyecto")
        color_p       = pc3.color_picker("Color", value="#0070C0")

        submitted_p = st.form_submit_button("Crear proyecto", use_container_width=True)

        if submitted_p:
            if not nombre_p.strip():
                st.error("El nombre del proyecto es obligatorio.")
            else:
                add_proj_row({
                    "nombre":      nombre_p.strip(),
                    "descripcion": descripcion_p.strip(),
                    "color":       color_p,
                    "activo":      "Sí",
                })
                st.success(f"Proyecto '{nombre_p}' creado.")
                st.rerun()

# ── ADD CASH FLOW TO A PROJECT ────────────────────────────────────────────────
if not proj_df.empty:
    with st.expander("➕ Añadir flujo de caja a un proyecto"):
        with st.form("nuevo_flujo", clear_on_submit=True):
            proj_names = {str(r["id"]): r["nombre"] for _, r in proj_df.iterrows()}
            fl1, fl2, fl3 = st.columns([3, 2, 2])
            sel_proj   = fl1.selectbox("Proyecto *", list(proj_names.keys()),
                                        format_func=lambda k: proj_names[k])
            fecha_fl   = fl2.date_input("Fecha *", value=today)
            tipo_fl    = fl3.selectbox("Tipo", ["entrada", "salida"])

            fl4, fl5 = st.columns([4, 2])
            concepto_fl = fl4.text_input("Concepto *", placeholder="Descripción del flujo")
            importe_fl  = fl5.number_input("Importe (€) *", min_value=0.0, step=100.0)

            submitted_fl = st.form_submit_button("Añadir flujo", use_container_width=True)

            if submitted_fl:
                if not concepto_fl.strip():
                    st.error("El concepto es obligatorio.")
                elif importe_fl <= 0:
                    st.error("El importe debe ser mayor que 0.")
                else:
                    add_flow_row({
                        "proyecto_id": sel_proj,
                        "fecha":       str(fecha_fl),
                        "concepto":    concepto_fl.strip(),
                        "importe":     importe_fl,
                        "tipo":        tipo_fl,
                    })
                    proj_name_sel = proj_names.get(sel_proj, sel_proj)
                    st.success(f"Flujo '{concepto_fl}' añadido a '{proj_name_sel}'.")
                    st.rerun()

# ── MANAGE PROJECTS ────────────────────────────────────────────────────────────
if not proj_df.empty:
    with st.expander("Gestionar proyectos existentes"):
        section_title("Eliminar proyecto")
        ids_p = proj_df["id"].tolist()
        id_labels_p = [f"ID {r['id']} — {r['nombre']}" for _, r in proj_df.iterrows()]
        sel_idx_p = st.selectbox("Proyecto", range(len(ids_p)), format_func=lambda i: id_labels_p[i], key="proj_del_sel")
        sel_id_p  = ids_p[sel_idx_p]

        col_del1, col_del2 = st.columns(2)
        if col_del1.button("Eliminar proyecto y sus flujos", key="proj_del_btn", type="secondary"):
            proj_df_edit  = load_proj()
            flows_df_edit = load_flows()
            proj_df_edit  = proj_df_edit[proj_df_edit["id"] != sel_id_p]
            if not flows_df_edit.empty:
                flows_df_edit = flows_df_edit[flows_df_edit["proyecto_id"] != sel_id_p]
            save_proj(proj_df_edit)
            save_flows(flows_df_edit)
            st.success("Proyecto eliminado.")
            st.rerun()

        if not flows_df.empty:
            section_title("Flujos registrados")
            proj_names2 = {str(r["id"]): r["nombre"] for _, r in proj_df.iterrows()}
            flows_show = flows_df.copy()
            flows_show["proyecto"] = flows_show["proyecto_id"].map(proj_names2).fillna(flows_show["proyecto_id"])
            flows_show = flows_show[["proyecto", "fecha", "concepto", "tipo", "importe"]].rename(columns={
                "proyecto": "Proyecto", "fecha": "Fecha", "concepto": "Concepto",
                "tipo": "Tipo", "importe": "Importe €"
            })
            st.dataframe(flows_show, use_container_width=True, height=300, hide_index=True)
