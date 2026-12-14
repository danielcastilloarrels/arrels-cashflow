"""
Página: Financiación — Confirming y líneas de crédito
"""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import io
from datetime import date, timedelta

st.set_page_config(page_title="ARRELS · Financiación", page_icon="💼", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, alert, fmt_eur
from utils.data   import (load_conf, save_conf, add_conf_row, _next_id, CONF_ESTADOS, load_bank)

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

page_header("💳", "Financiación — Confirming",
            subtitle="Gestión de pagos diferidos mediante confirming (plazo 150 días)")

conf_df = load_conf()
today   = date.today()

def parse_d(v):
    try:
        ts = pd.to_datetime(v)
        return None if pd.isna(ts) else ts.date()
    except Exception:
        return None

def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())

next_mon = week_start(today) + timedelta(weeks=1)
next_sun = next_mon + timedelta(days=6)

# ── KPI STRIP ─────────────────────────────────────────────────────────────────
total_contratado = conf_df["importe"].sum() if not conf_df.empty else 0.0
total_disp       = conf_df.loc[conf_df["estado"] == "Pendiente", "pendiente"].sum() if not conf_df.empty else 0.0
total_pagado_c   = conf_df.loc[conf_df["estado"] == "Pagado", "importe"].sum() if not conf_df.empty else 0.0

if not conf_df.empty:
    _vto_dt_conf = pd.to_datetime(conf_df["fecha_vto"], errors="coerce")
    vence_30 = conf_df.loc[
        (conf_df["estado"] == "Pendiente") &
        _vto_dt_conf.le(pd.Timestamp(today + timedelta(days=30))),
        "pendiente"
    ].sum()
    saldo_prox = conf_df.loc[
        (conf_df["estado"] == "Pendiente") &
        _vto_dt_conf.ge(pd.Timestamp(next_mon)) &
        _vto_dt_conf.le(pd.Timestamp(next_sun)),
        "pendiente"
    ].sum()
else:
    vence_30   = 0.0
    saldo_prox = 0.0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total contratado", fmt_eur(total_contratado))
c2.metric("Dispuesto (pendiente)", fmt_eur(total_disp))
c3.metric("Disponible (pagado)", fmt_eur(total_pagado_c))
c4.metric("Vence próximos 30 días", fmt_eur(vence_30))

if saldo_prox > 0:
    alert(f"Debes tener {fmt_eur(saldo_prox)} disponibles en cuenta el próximo lunes "
          f"({next_mon.strftime('%d/%m')}) para los cargos de confirming.", "amber")
elif total_disp == 0:
    alert("No hay operaciones de confirming activas.", "green")

st.markdown("<div style='margin-top:1rem'></div>", unsafe_allow_html=True)

# ── UTILIZATION BARS BY PROVIDER ──────────────────────────────────────────────
if not conf_df.empty and total_contratado > 0:
    section_title("Utilización por proveedor")
    proveedores = conf_df.groupby("proveedor").agg(
        total_importe=("importe", "sum"),
        total_pendiente=("pendiente", "sum")
    ).reset_index()

    for _, prow in proveedores.iterrows():
        if prow["total_importe"] > 0:
            pct = min(prow["total_pendiente"] / prow["total_importe"], 1.0)
            col1, col2, col3 = st.columns([3, 6, 1])
            col1.write(prow["proveedor"])
            col2.progress(float(pct))
            col3.write(f"{pct:.0%}")

    st.markdown("<div style='margin-top:1rem'></div>", unsafe_allow_html=True)

# ── NUEVA OPERACIÓN CONFIRMING ────────────────────────────────────────────────
with st.expander("➕  Registrar operación de confirming"):
    with st.form("nueva_conf", clear_on_submit=True):
        r1c1, r1c2, r1c3 = st.columns([3, 2, 2])
        proveedor  = r1c1.text_input("Proveedor *", placeholder="Nombre del proveedor")
        nro_fac    = r1c2.text_input("Nº Factura",  placeholder="FAC-2024-001")
        fecha_pago = r1c3.date_input("Fecha de pago *", value=today,
                                      help="Fecha en que se aprueba el confirming")

        r2c1, r2c2, r2c3 = st.columns([2, 2, 3])
        plazo   = r2c1.number_input("Plazo (días)", value=150, min_value=1, step=1,
                                     help="Días hasta que el banco nos carga el importe.")
        importe = r2c2.number_input("Importe (€) *", min_value=0.0, step=100.0)
        notas   = r2c3.text_input("Notas", placeholder="Descripción, departamento…")

        submitted = st.form_submit_button("Guardar operación", use_container_width=True)

        if submitted:
            if not proveedor.strip():
                st.error("El nombre del proveedor es obligatorio.")
            elif importe <= 0:
                st.error("El importe debe ser mayor que 0.")
            else:
                fecha_vto_c = fecha_pago + timedelta(days=int(plazo))
                add_conf_row({
                    "proveedor":   proveedor.strip(),
                    "nro_factura": nro_fac.strip(),
                    "fecha_pago":  str(fecha_pago),
                    "plazo_dias":  plazo,
                    "fecha_vto":   str(fecha_vto_c),
                    "importe":     importe,
                    "estado":      "Pendiente",
                    "pendiente":   importe,
                    "notas":       notas.strip(),
                })
                st.success(f"Confirming de {proveedor} por {fmt_eur(importe)} registrado. "
                           f"Vencimiento: {fecha_vto_c.strftime('%d/%m/%Y')}")
                st.rerun()

# ── TABLA CONFIRMING ──────────────────────────────────────────────────────────
conf_df = load_conf()
section_title("Operaciones de confirming")

filtro_c = st.multiselect("Estado", CONF_ESTADOS, default=[], key="conf_estado_f")

if conf_df.empty:
    st.info("Sin operaciones de confirming registradas.")
else:
    df_view_c = conf_df[conf_df["estado"].isin(filtro_c)] if filtro_c else conf_df.copy()
    df_view_c = df_view_c.copy()
    df_view_c["dias_rest"] = df_view_c["fecha_vto"].apply(
        lambda x: (parse_d(x) - today).days if parse_d(x) else None
    )

    def _fmt_d(v):
        try:
            ts = pd.to_datetime(v)
            return ts.strftime("%d/%m/%y") if not pd.isna(ts) else ""
        except Exception:
            return ""

    df_show_c = df_view_c[["id", "proveedor", "nro_factura", "fecha_pago", "plazo_dias",
                             "fecha_vto", "importe", "pendiente", "estado", "dias_rest", "notas"]].copy()
    df_show_c["fecha_pago"] = df_show_c["fecha_pago"].apply(_fmt_d)
    df_show_c["fecha_vto"]  = df_show_c["fecha_vto"].apply(_fmt_d)
    df_show_c.columns = ["ID", "Proveedor", "Nº Factura", "Fecha de pago", "Plazo (días)",
                          "Vencimiento", "Importe €", "Pendiente €", "Estado", "Días restantes", "Notas"]

    def row_color_c(row):
        if row["Estado"] == "Pagado": return ["background-color:#F0FFF4"] * len(row)
        dr = row["Días restantes"]
        if isinstance(dr, (int, float)):
            if dr < 0:  return ["background-color:#FFF0F0"] * len(row)
            if dr <= 7: return ["background-color:#FFFDE7"] * len(row)
        return [""] * len(row)

    styled_c = df_show_c.style.apply(row_color_c, axis=1).format({
        "Importe €":   lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        "Pendiente €": lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
    })
    st.dataframe(styled_c, use_container_width=True, height=360, hide_index=True)
    st.caption(f"{len(df_view_c)} operación(es) · Pendiente total: **{fmt_eur(df_view_c['pendiente'].sum())}**")
    st.info("Rojo = vencimiento ya pasado. Amarillo = vence en los próximos 7 días.")

    # Descarga XLS
    buf_xls_c = io.BytesIO()
    with pd.ExcelWriter(buf_xls_c, engine="openpyxl") as w:
        df_show_c.to_excel(w, index=False, sheet_name="Financiacion")
    st.download_button("⬇️  Descargar Excel", data=buf_xls_c.getvalue(),
                       file_name="financiacion.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # Vencimientos por semana
    if not df_view_c.empty:
        section_title("Vencimientos por semana")
        df_venc = df_view_c[df_view_c["Estado"] == "Pendiente"].copy() if "Estado" in df_view_c.columns else \
                  df_view_c[df_view_c["estado"] == "Pendiente"].copy() if "estado" in df_view_c.columns else pd.DataFrame()

        # Re-load from conf_df which still has original column names
        df_venc2 = conf_df[conf_df["estado"] == "Pendiente"].copy()
        if df_venc2.empty:
            st.success("No hay confirming pendiente.")
        else:
            _vto_pending = pd.to_datetime(df_venc2["fecha_vto"], errors="coerce")
            df_venc2["_dt"] = _vto_pending
            df_venc2 = df_venc2.dropna(subset=["_dt"])
            df_venc2["week_lbl"] = df_venc2["_dt"].dt.isocalendar().week.apply(lambda w: f"S{w:02d}")
            by_wk_c = df_venc2.groupby("week_lbl")["pendiente"].sum().reset_index().sort_values("week_lbl")
            current_week_c = f"S{today.isocalendar()[1]:02d}"
            colors_c = ["#C00000" if w <= current_week_c else "#B35900" for w in by_wk_c["week_lbl"]]
            fig_c = go.Figure(go.Bar(
                x=by_wk_c["week_lbl"], y=by_wk_c["pendiente"],
                marker_color=colors_c,
                text=by_wk_c["pendiente"].apply(fmt_eur),
                textposition="outside",
            ))
            fig_c.update_layout(
                plot_bgcolor="white", paper_bgcolor="white",
                margin=dict(l=0, r=0, t=20, b=0), height=240,
                yaxis=dict(tickformat=",.0f", ticksuffix=" €", gridcolor="#F0F0F0"),
                showlegend=False,
            )
            st.plotly_chart(fig_c, use_container_width=True)

    # Marcar como pagado / eliminar
    with st.expander("✏️  Marcar como pagado / eliminar"):
        st.markdown("Selecciona el **ID** (visible en la tabla).")
        ids_c = conf_df["id"].tolist()
        id_labels_c = [f"ID {r['id']} — {r['proveedor']} · {r.get('nro_factura','')}" for _, r in conf_df.iterrows()]
        sel_idx_c = st.selectbox("Operación", range(len(ids_c)), format_func=lambda i: id_labels_c[i], key="conf_edit_id")
        sel_id_c  = ids_c[sel_idx_c]
        bc1, bc2 = st.columns(2)
        if bc1.button("Marcar como Pagado", key="conf_paid"):
            conf_df.loc[conf_df["id"] == sel_id_c, "estado"]    = "Pagado"
            conf_df.loc[conf_df["id"] == sel_id_c, "pendiente"] = 0.0
            save_conf(conf_df)
            st.success("Marcado como pagado.")
            st.rerun()
        if bc2.button("Eliminar", key="conf_del"):
            conf_df = conf_df[conf_df["id"] != sel_id_c]
            save_conf(conf_df)
            st.success("Eliminado.")
            st.rerun()

# ── IMPORTAR DESDE EXCEL ──────────────────────────────────────────────────────
with st.expander("📥  Importar múltiples operaciones de confirming desde Excel"):
    st.markdown("**Paso 1** — Descarga la plantilla.")
    template_c = pd.DataFrame(columns=[
        "Proveedor", "Nº Factura", "Fecha pago (DD/MM/AAAA)",
        "Plazo (días)", "Importe (€)", "Estado (Pendiente/Pagado)", "Notas"
    ])
    template_c.loc[0] = ["Proveedor Ejemplo", "FAC-2026-001", "19/11/2026", "150", "3500", "Pendiente", ""]
    buf_tmpl_c = io.BytesIO()
    with pd.ExcelWriter(buf_tmpl_c, engine="openpyxl") as writer:
        template_c.to_excel(writer, index=False, sheet_name="Confirming")
    st.download_button("⬇️  Descargar plantilla de confirming", data=buf_tmpl_c.getvalue(),
                       file_name="plantilla_confirming.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       key="conf_tmpl_dl")

    st.markdown("**Paso 2** — Sube el archivo relleno.")
    uploaded_c = st.file_uploader("Selecciona el Excel", type=["xlsx", "xls"], key="conf_upload")

    if uploaded_c:
        try:
            df_import_c = pd.read_excel(uploaded_c)
            df_import_c.columns = df_import_c.columns.str.strip()

            col_map_c = {
                "Proveedor":                       "proveedor",
                "Nº Factura":                      "nro_factura",
                "Fecha pago (DD/MM/AAAA)":         "fecha_pago",
                "Plazo (días)":                    "plazo_dias",
                "Importe (€)":                     "importe",
                "Estado (Pendiente/Pagado)":        "estado",
                "Notas":                           "notas",
            }
            df_import_c = df_import_c.rename(columns=col_map_c)
            required_c = ["proveedor", "importe"]
            missing_c  = [c for c in required_c if c not in df_import_c.columns]

            if missing_c:
                st.error(f"Faltan columnas: {missing_c}. Usa la plantilla.")
            else:
                st.markdown(f"**{len(df_import_c)} operaciones encontradas — previsualización:**")
                st.dataframe(df_import_c[["proveedor", "nro_factura", "fecha_pago", "plazo_dias", "importe"]],
                             use_container_width=True)

                if st.button("Confirmar importación", key="conf_import_confirm"):
                    conf_df_imp = load_conf()
                    imported_c, skipped_c = [], []
                    for idx, row in df_import_c.iterrows():
                        try:
                            importe_v = float(row.get("importe", 0))
                            plazo_v   = int(float(str(row.get("plazo_dias", 150)).strip() or 150))
                            fecha_str_c = str(row.get("fecha_pago", ""))
                            try:
                                fecha_obj_c = pd.to_datetime(fecha_str_c, dayfirst=True).date()
                            except Exception:
                                fecha_obj_c = date.today()
                            fecha_vto_v  = fecha_obj_c + timedelta(days=plazo_v)
                            estado_raw_c = str(row.get("estado", "Pendiente") or "Pendiente").strip()
                            estado_v_c   = "Pagado" if estado_raw_c.lower() == "pagado" else "Pendiente"
                            pendiente_v  = 0.0 if estado_v_c == "Pagado" else importe_v
                            new_row_c = {
                                "id":          _next_id(conf_df_imp),
                                "proveedor":   str(row.get("proveedor", "")).strip(),
                                "nro_factura": str(row.get("nro_factura", "") or "").strip(),
                                "fecha_pago":  str(fecha_obj_c),
                                "plazo_dias":  plazo_v,
                                "fecha_vto":   str(fecha_vto_v),
                                "importe":     importe_v,
                                "estado":      estado_v_c,
                                "pendiente":   pendiente_v,
                                "notas":       str(row.get("notas", "") or "").strip(),
                            }
                            conf_df_imp = pd.concat([conf_df_imp, pd.DataFrame([new_row_c])], ignore_index=True)
                            imported_c.append(idx)
                        except Exception as ex:
                            skipped_c.append((idx, str(ex)))
                    if imported_c:
                        save_conf(conf_df_imp)
                        st.session_state["conf_import_msg"] = ("ok", len(imported_c))
                    else:
                        st.session_state["conf_import_msg"] = ("err", skipped_c)
                    st.rerun()

                if "conf_import_msg" in st.session_state:
                    kind_c, payload_c = st.session_state.pop("conf_import_msg")
                    if kind_c == "ok":
                        st.success(f"{payload_c} operación(es) importada(s) correctamente.")
                    else:
                        st.error(f"No se pudo importar ninguna fila. Detalles: {payload_c}")
        except Exception as e:
            st.error(f"Error leyendo el archivo: {e}")

# ── BORRAR TODOS LOS DATOS ────────────────────────────────────────────────────
st.markdown("---")
with st.expander("Borrar TODOS los datos de Financiación"):
    st.warning("Esta acción elimina todas las operaciones de confirming. No se puede deshacer.")
    if st.button("Confirmar borrado completo", key="conf_clear_all"):
        save_conf(pd.DataFrame(columns=load_conf().columns))
        st.success("Datos de Financiación eliminados.")
        st.rerun()
