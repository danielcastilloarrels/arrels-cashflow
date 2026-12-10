"""
Página: Financiación — Confirming y líneas de crédito
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import io
from datetime import date, timedelta

st.set_page_config(page_title="Financiación · ARRELS", page_icon="💳", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, alert, fmt_eur
from utils.data   import (load_conf, save_conf, add_conf_row, _next_id, CONF_ESTADOS)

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

page_header("💳", "Financiación — Confirming",
            subtitle="Gestión de pagos diferidos mediante confirming (plazo 150 días)")

conf_df = load_conf()
today   = date.today()

def parse_d(v):
    try:
        ts = pd.to_datetime(v)
        return None if pd.isna(ts) else ts.date()
    except: return None

def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())

next_mon = week_start(today) + timedelta(weeks=1)
next_sun = next_mon + timedelta(days=6)

# ── KPI STRIP ─────────────────────────────────────────────────────────────────
c1, c2, c3, c4 = st.columns(4)
total_disp  = conf_df.loc[conf_df["estado"]=="Pendiente","pendiente"].sum() if not conf_df.empty else 0
_vto_dt_conf = pd.to_datetime(conf_df["fecha_vto"], errors="coerce") if not conf_df.empty else pd.Series([], dtype="datetime64[ns]")
vence_30    = conf_df.loc[
    (conf_df["estado"]=="Pendiente") &
    _vto_dt_conf.le(pd.Timestamp(today + timedelta(days=30))),
    "pendiente"].sum() if not conf_df.empty else 0
saldo_prox  = conf_df.loc[
    (conf_df["estado"]=="Pendiente") &
    _vto_dt_conf.ge(pd.Timestamp(next_mon)) &
    _vto_dt_conf.le(pd.Timestamp(next_sun)),
    "pendiente"].sum() if not conf_df.empty else 0
n_ops       = len(conf_df[conf_df["estado"]=="Pendiente"]) if not conf_df.empty else 0

c1.metric("Total en confirming (pendiente)", fmt_eur(total_disp))
c2.metric("Vence próximos 30 días",          fmt_eur(vence_30))
c3.metric("Saldo necesario semana próxima",  fmt_eur(saldo_prox))
c4.metric("Operaciones activas",             str(n_ops))

if saldo_prox > 0:
    alert(f"Debes tener {fmt_eur(saldo_prox)} disponibles en cuenta el próximo lunes "
          f"({next_mon.strftime('%d/%m')}) para los cargos de confirming.", "amber")
elif total_disp == 0:
    alert("No hay operaciones de confirming activas.", "green")

st.markdown("---")

# ── NUEVA OPERACIÓN CONFIRMING ────────────────────────────────────────────────
section_title("➕  Registrar operación de confirming")

with st.form("nueva_conf", clear_on_submit=True):
    r1c1, r1c2, r1c3 = st.columns([3, 2, 2])
    proveedor  = r1c1.text_input("Proveedor *", placeholder="Nombre del proveedor")
    nro_fac    = r1c2.text_input("Nº Factura",  placeholder="FAC-2024-001")
    fecha_pago = r1c3.date_input("Fecha de pago *", value=today,
                                  help="Fecha en que se aprueba el confirming / fecha de la factura original")

    r2c1, r2c2, r2c3 = st.columns([2, 2, 3])
    plazo      = r2c1.number_input("Plazo (días)", value=150, min_value=1, step=1,
                                    help="Días hasta que el banco nos carga el importe. Por defecto: 150.")
    importe    = r2c2.number_input("Importe (€) *", min_value=0.0, step=100.0)
    notas      = r2c3.text_input("Notas", placeholder="Descripción, departamento…")

    submitted = st.form_submit_button("✅  Guardar operación", use_container_width=True)

    if submitted:
        if not proveedor.strip():
            st.error("El nombre del proveedor es obligatorio.")
        elif importe <= 0:
            st.error("El importe debe ser mayor que 0.")
        else:
            fecha_vto = fecha_pago + timedelta(days=int(plazo))
            add_conf_row({
                "proveedor":   proveedor.strip(),
                "nro_factura": nro_fac.strip(),
                "fecha_pago":  str(fecha_pago),
                "plazo_dias":  plazo,
                "fecha_vto":   str(fecha_vto),
                "importe":     importe,
                "estado":      "Pendiente",
                "pendiente":   importe,
                "notas":       notas.strip(),
            })
            st.success(f"Confirming de {proveedor} por {fmt_eur(importe)} registrado. "
                       f"Vencimiento: {fecha_vto.strftime('%d/%m/%Y')}")
            st.rerun()

# ── TABLA CONFIRMING ──────────────────────────────────────────────────────────
conf_df = load_conf()
section_title("📋  Operaciones de confirming")

filtro = st.multiselect("Estado", CONF_ESTADOS, default=[])

if conf_df.empty:
    st.info("Sin operaciones de confirming registradas.")
else:
    df_view = conf_df[conf_df["estado"].isin(filtro)] if filtro else conf_df.copy()
    df_view = df_view.copy()
    df_view["dias_rest"] = df_view["fecha_vto"].apply(
        lambda x: (parse_d(x) - today).days if parse_d(x) else None
    )

    def _fmt_d(v):
        try:
            ts = pd.to_datetime(v)
            return ts.strftime("%d/%m/%y") if not pd.isna(ts) else ""
        except: return ""

    df_show = df_view[["id","proveedor","nro_factura","fecha_pago","plazo_dias",
                         "fecha_vto","importe","pendiente","estado","dias_rest","notas"]].copy()
    df_show["fecha_pago"] = df_show["fecha_pago"].apply(_fmt_d)
    df_show["fecha_vto"]  = df_show["fecha_vto"].apply(_fmt_d)
    df_show.columns = ["ID","Proveedor","Nº Factura","Fecha de pago","Plazo (días)",
                        "Vencimiento","Importe €","Pendiente €","Estado","Días restantes","Notas"]

    def row_color(row):
        if row["Estado"] == "Pagado": return ["background-color:#F0FFF4"]*len(row)
        dr = row["Días restantes"]
        if isinstance(dr, (int,float)):
            if dr < 0:  return ["background-color:#FFF0F0"]*len(row)
            if dr <= 7: return ["background-color:#FFFDE7"]*len(row)
        return [""]*len(row)

    styled = df_show.style.apply(row_color, axis=1).format({
        "Importe €":   lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
        "Pendiente €": lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
    })
    st.dataframe(styled, use_container_width=True, height=360, hide_index=True)
    st.caption(f"{len(df_view)} operación(es) · Pendiente total: **{fmt_eur(df_view['pendiente'].sum())}**")
    st.info("🔴 Rojo = vencimiento ya pasado (el banco ya ha cargado el importe). "
            "🟡 Amarillo = vence en los próximos 7 días (preparar liquidez).")

    # ── Descarga XLS ──────────────────────────────────────────────────────────
    _buf_xls = io.BytesIO()
    with pd.ExcelWriter(_buf_xls, engine="openpyxl") as _w:
        df_show.to_excel(_w, index=False, sheet_name="Financiacion")
    st.download_button("⬇️  Descargar Excel", data=_buf_xls.getvalue(),
                       file_name="financiacion.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # ── Vencimientos por semana ────────────────────────────────────────────────
    if not df_view.empty:
        section_title("Vencimientos por semana")
        df_venc = df_view[df_view["estado"]=="Pendiente"].copy()
        if df_venc.empty:
            st.success("No hay confirming pendiente.")
        else:
            df_venc["week_lbl"] = df_venc["fecha_vto"].apply(
                lambda x: f"S{parse_d(x).isocalendar()[1]:02d}" if parse_d(x) else "?"
            )
            by_wk = df_venc.groupby("week_lbl")["pendiente"].sum().reset_index().sort_values("week_lbl")
            colors = ["#C00000" if w <= f"S{today.isocalendar()[1]:02d}" else "#B35900"
                      for w in by_wk["week_lbl"]]
            fig = go.Figure(go.Bar(
                x=by_wk["week_lbl"], y=by_wk["pendiente"],
                marker_color=colors,
                text=by_wk["pendiente"].apply(fmt_eur),
                textposition="outside",
            ))
            fig.update_layout(
                plot_bgcolor="white", paper_bgcolor="white",
                margin=dict(l=0,r=0,t=20,b=0), height=240,
                yaxis=dict(tickformat=",.0f", ticksuffix=" €", gridcolor="#F0F0F0"),
                showlegend=False,
            )
            st.plotly_chart(fig, use_container_width=True)

    # ── Mark as paid ──────────────────────────────────────────────────────────
    with st.expander("✏️  Marcar como pagado / eliminar"):
        st.markdown("Selecciona el **ID** (visible en la tabla).")
        ids = conf_df["id"].tolist()
        id_labels = [f"ID {r['id']} — {r['proveedor']} · {r.get('nro_factura','')}" for _, r in conf_df.iterrows()]
        sel_idx = st.selectbox("Operación", range(len(ids)), format_func=lambda i: id_labels[i], key="conf_edit_id")
        sel_id  = ids[sel_idx]
        row    = conf_df[conf_df["id"]==sel_id].iloc[0]
        bc1, bc2 = st.columns(2)
        if bc1.button("✅ Marcar como Pagado", key="conf_paid"):
            conf_df.loc[conf_df["id"]==sel_id, "estado"]    = "Pagado"
            conf_df.loc[conf_df["id"]==sel_id, "pendiente"] = 0.0
            save_conf(conf_df); st.success("Marcado como pagado."); st.rerun()
        if bc2.button("🗑️ Eliminar", key="conf_del"):
            conf_df = conf_df[conf_df["id"]!=sel_id]
            save_conf(conf_df); st.success("Eliminado."); st.rerun()

# ── BORRAR TODOS LOS DATOS ────────────────────────────────────────────────────
st.markdown("---")
with st.expander("🗑️  Borrar TODOS los datos de Financiación"):
    st.warning("⚠️ Esta acción elimina **todas** las operaciones de confirming. No se puede deshacer.")
    if st.button("Confirmar borrado completo", key="conf_clear_all"):
        save_conf(pd.DataFrame(columns=load_conf().columns))
        st.success("Datos de Financiación eliminados correctamente.")
        st.rerun()

# ── IMPORTAR DESDE EXCEL ──────────────────────────────────────────────────────
st.markdown("---")
with st.expander("📂  Importar múltiples operaciones de confirming desde Excel"):
    st.markdown("**Paso 1** — Descarga la plantilla, rellénala y guárdala.")

    template = pd.DataFrame(columns=[
        "Proveedor", "Nº Factura", "Fecha pago (DD/MM/AAAA)",
        "Plazo (días)", "Importe (€)", "Estado (Pendiente/Pagado)", "Notas"
    ])
    template.loc[0] = ["Proveedor Ejemplo", "FAC-2026-001", "19/11/2026", "150", "3500", "Pendiente", ""]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        template.to_excel(writer, index=False, sheet_name="Confirming")
    st.download_button(
        label="⬇️  Descargar plantilla de confirming",
        data=buf.getvalue(),
        file_name="plantilla_confirming.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    st.markdown("**Paso 2** — Sube el archivo relleno.")
    uploaded = st.file_uploader("Selecciona el Excel", type=["xlsx","xls"], key="conf_upload")

    if uploaded:
        try:
            df_import = pd.read_excel(uploaded)
            df_import.columns = df_import.columns.str.strip()

            col_map = {
                "Proveedor":                       "proveedor",
                "Nº Factura":                      "nro_factura",
                "Fecha pago (DD/MM/AAAA)":         "fecha_pago",
                "Plazo (días)":                    "plazo_dias",
                "Importe (€)":                     "importe",
                "Estado (Pendiente/Pagado)":        "estado",
                "Notas":                           "notas",
            }
            df_import = df_import.rename(columns=col_map)
            required = ["proveedor","importe"]
            missing  = [c for c in required if c not in df_import.columns]

            if missing:
                st.error(f"Faltan columnas: {missing}. Usa la plantilla.")
            else:
                st.markdown(f"**{len(df_import)} operaciones encontradas — previsualización:**")
                st.dataframe(df_import[["proveedor","nro_factura","fecha_pago","plazo_dias","importe"]],
                             use_container_width=True)

                if st.button("✅  Confirmar importación", key="conf_import_confirm"):
                    conf_df = load_conf()
                    imported, skipped_rows = [], []
                    for idx, row in df_import.iterrows():
                        try:
                            importe_v = float(row.get("importe", 0))
                            plazo_v   = int(float(str(row.get("plazo_dias", 150)).strip() or 150))
                            fecha_str = str(row.get("fecha_pago",""))
                            try:
                                fecha_obj = pd.to_datetime(fecha_str, dayfirst=True).date()
                            except Exception:
                                fecha_obj = date.today()
                            fecha_vto_v = fecha_obj + timedelta(days=plazo_v)
                            estado_raw = str(row.get("estado","Pendiente") or "Pendiente").strip()
                            estado_v   = "Pagado" if estado_raw.lower() == "pagado" else "Pendiente"
                            pendiente_v = 0.0 if estado_v == "Pagado" else importe_v
                            new_row = {
                                "id":          _next_id(conf_df),
                                "proveedor":   str(row.get("proveedor","")).strip(),
                                "nro_factura": str(row.get("nro_factura","") or "").strip(),
                                "fecha_pago":  str(fecha_obj),
                                "plazo_dias":  plazo_v,
                                "fecha_vto":   str(fecha_vto_v),
                                "importe":     importe_v,
                                "estado":      estado_v,
                                "pendiente":   pendiente_v,
                                "notas":       str(row.get("notas","") or "").strip(),
                            }
                            conf_df = pd.concat([conf_df, pd.DataFrame([new_row])], ignore_index=True)
                            imported.append(idx)
                        except Exception as ex:
                            skipped_rows.append((idx, str(ex)))
                    if imported:
                        save_conf(conf_df)
                        st.session_state["conf_import_msg"] = ("ok", len(imported))
                    else:
                        st.session_state["conf_import_msg"] = ("err", skipped_rows)
                    st.rerun()

                if "conf_import_msg" in st.session_state:
                    kind, payload = st.session_state.pop("conf_import_msg")
                    if kind == "ok":
                        st.success(f"✅ {payload} operación(es) importada(s) correctamente.")
                    else:
                        st.error(f"No se pudo importar ninguna fila. Detalles: {payload}")
        except Exception as e:
            st.error(f"Error leyendo el archivo: {e}")
