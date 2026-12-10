"""
Página: Pagos (AP — Accounts Payable)
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import io
from datetime import date, timedelta

st.set_page_config(page_title="Pagos · ARRELS", page_icon="📤", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, alert, fmt_eur
from utils.data   import (load_ap, save_ap, add_ap_row, calc_fecha_vto,
                           _next_id, AP_CATEGORIAS, AP_DIAS_VTO, AP_IVA, AP_ESTADOS, AP_AUTORIZACION)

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

page_header("📤", "Pagos — Cuentas por Pagar (AP)",
            subtitle="Registra aquí las facturas recibidas de proveedores")

ap_df = load_ap()
today = date.today()

def parse_d(v):
    try:
        ts = pd.to_datetime(v)
        return None if pd.isna(ts) else ts.date()
    except: return None

# ── SUMMARY METRICS ───────────────────────────────────────────────────────────
c1, c2, c3, c4 = st.columns(4)
pend      = ap_df["pendiente"].sum() if not ap_df.empty else 0
autorizado = ap_df.loc[
    (ap_df["autorizacion"]=="Sí") & (ap_df["estado"]=="Pendiente"),
    "pendiente"].sum() if not ap_df.empty else 0
semana_end = today + timedelta(days=6-today.weekday())

if not ap_df.empty:
    _vto_dt     = pd.to_datetime(ap_df["fecha_vto"], errors="coerce")
    _today_ts   = pd.Timestamp(today)
    _semana_ts  = pd.Timestamp(semana_end)
    _pend       = ap_df["estado"] == "Pendiente"
    esta_sem    = ap_df.loc[
        _pend & _vto_dt.ge(_today_ts) & _vto_dt.le(_semana_ts),
        "pendiente"].sum()
    vencidos    = ap_df.loc[
        _pend & _vto_dt.lt(_today_ts),
        "pendiente"].sum()
else:
    esta_sem = 0
    vencidos = 0

c1.metric("Total pendiente de pago", fmt_eur(pend))
c2.metric("Autorizado pendiente",    fmt_eur(autorizado))
c3.metric("Vence esta semana",       fmt_eur(esta_sem))
c4.metric("Vencido sin pagar",       fmt_eur(vencidos))

if vencidos > 0:
    alert(f"{fmt_eur(vencidos)} en facturas vencidas sin pagar. Gestionar urgente.", "red")
if esta_sem > 0:
    alert(f"Vencen {fmt_eur(esta_sem)} esta semana. Verificar liquidez.", "amber")

st.markdown("---")

# ── NUEVA FACTURA ─────────────────────────────────────────────────────────────
section_title("➕  Registrar nueva factura de proveedor")

with st.form("nueva_factura_ap", clear_on_submit=True):
    r1c1, r1c2, r1c3, r1c4 = st.columns([3, 2, 2, 2])
    proveedor  = r1c1.text_input("Proveedor *", placeholder="Nombre del proveedor")
    nro_fac    = r1c2.text_input("Nº Factura",  placeholder="FAC-2024-001")
    fecha_fac  = r1c3.date_input("Fecha factura *", value=today)
    categoria  = r1c4.selectbox("Categoría *", AP_CATEGORIAS)

    r2c1, r2c2, r2c3, r2c4, r2c5 = st.columns([2, 2, 2, 2, 2])
    dias_vto   = r2c1.selectbox("Días de vencimiento *", AP_DIAS_VTO)
    base       = r2c2.number_input("Base imponible (€) *", min_value=0.0, step=100.0)
    pct_iva    = r2c3.selectbox("% IVA", AP_IVA)
    autorizac  = r2c4.selectbox("Autorización", AP_AUTORIZACION)
    pagado_v   = r2c5.number_input("Ya pagado (€)", min_value=0.0, step=100.0, value=0.0)

    notas      = st.text_input("Notas", placeholder="Opcional — condición de pago, departamento…")

    submitted = st.form_submit_button("✅  Guardar factura", use_container_width=True)

    if submitted:
        if not proveedor.strip():
            st.error("El nombre del proveedor es obligatorio.")
        elif base <= 0:
            st.error("La base imponible debe ser mayor que 0.")
        else:
            pct_num  = float(pct_iva.replace("%","")) / 100
            iva_v    = round(base * pct_num, 2)
            total_v  = round(base + iva_v, 2)
            pend_v   = round(total_v - pagado_v, 2)
            estado_v = "Pagado" if pend_v <= 0 else "Pendiente"
            fvto     = calc_fecha_vto(fecha_fac, dias_vto)

            add_ap_row({
                "proveedor":      proveedor.strip(),
                "nro_factura":    nro_fac.strip(),
                "categoria":      categoria,
                "fecha_factura":  str(fecha_fac),
                "dias_vto":       dias_vto,
                "fecha_vto":      str(fvto) if fvto else "",
                "fecha_pago_real":"",
                "base_imponible": base,
                "pct_iva":        pct_iva,
                "iva":            iva_v,
                "total":          total_v,
                "pagado":         pagado_v,
                "pendiente":      pend_v,
                "autorizacion":   autorizac,
                "estado":         estado_v,
                "notas":          notas.strip(),
            })
            st.success(f"Factura de {proveedor} por {fmt_eur(total_v)} guardada.")
            st.rerun()

# ── TABLA ─────────────────────────────────────────────────────────────────────
ap_df = load_ap()
section_title("📋  Facturas de proveedores")

fc1, fc2, fc3 = st.columns([2, 2, 2])
filtro_estado = fc1.multiselect("Estado", AP_ESTADOS, default=["Pendiente"])
filtro_cat    = fc2.multiselect("Categoría", AP_CATEGORIAS, default=AP_CATEGORIAS)
filtro_txt    = fc3.text_input("Buscar proveedor", placeholder="Escribe para filtrar…")

if ap_df.empty:
    st.info("Aún no hay facturas registradas.")
else:
    df_view = ap_df.copy()
    if filtro_estado: df_view = df_view[df_view["estado"].isin(filtro_estado)]
    if filtro_cat:    df_view = df_view[df_view["categoria"].isin(filtro_cat)]
    if filtro_txt.strip():
        df_view = df_view[df_view["proveedor"].str.contains(filtro_txt.strip(), case=False, na=False)]

    df_show = df_view[["proveedor","nro_factura","categoria","fecha_factura",
                         "fecha_vto","total","pagado","pendiente","autorizacion","estado","notas"]].copy()
    df_show.columns = ["Proveedor","Nº Factura","Categoría","Fecha Fact.",
                        "Fecha Vto.","Total €","Pagado €","Pendiente €","Autorizado","Estado","Notas"]

    def row_color(row):
        if row["Estado"] == "Pagado":    return ["background-color:#F0FFF4"]*len(row)
        if row["Estado"] == "Cancelado": return ["background-color:#F5F5F5"]*len(row)
        fvto = parse_d(row["Fecha Vto."])
        if fvto is not None and fvto < today: return ["background-color:#FFF0F0"]*len(row)
        return [""]*len(row)

    styled = df_show.style.apply(row_color, axis=1).format({
        "Total €":     lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
        "Pagado €":    lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
        "Pendiente €": lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
    })
    st.dataframe(styled, use_container_width=True, height=380)
    st.caption(f"{len(df_view)} factura(s) · Pendiente total: **{fmt_eur(df_view['pendiente'].sum())}**")

    # ── Categoría breakdown ────────────────────────────────────────────────────
    if len(df_view) > 1:
        section_title("Distribución por categoría")
        by_cat = df_view.groupby("categoria")["pendiente"].sum().reset_index()
        by_cat = by_cat[by_cat["pendiente"] > 0].sort_values("pendiente", ascending=True)
        import plotly.express as px
        fig = px.bar(by_cat, x="pendiente", y="categoria", orientation="h",
                     color_discrete_sequence=["#0070C0"],
                     text=by_cat["pendiente"].apply(fmt_eur))
        fig.update_layout(plot_bgcolor="white", paper_bgcolor="white",
                          margin=dict(l=0, r=0, t=10, b=0), height=250,
                          xaxis=dict(tickformat=",.0f", ticksuffix=" €"),
                          yaxis_title="", xaxis_title="", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)

    # ── Edit/Delete ────────────────────────────────────────────────────────────
    with st.expander("✏️  Marcar como pagado / eliminar"):
        ids    = ap_df["id"].tolist()
        sel_id = st.selectbox("ID de factura", ids, key="ap_edit_id")
        row    = ap_df[ap_df["id"] == sel_id].iloc[0]
        ec1, ec2, ec3, ec4 = st.columns(4)
        new_pagado  = ec1.number_input("Pagado (€)", value=float(row["pagado"]),
                                        min_value=0.0, key="ap_pagado_edit")
        new_estado  = ec2.selectbox("Estado", AP_ESTADOS,
                                     index=AP_ESTADOS.index(row["estado"]) if row["estado"] in AP_ESTADOS else 0,
                                     key="ap_estado_edit")
        new_fecha_p = ec3.date_input("Fecha pago real", value=today, key="ap_fecha_pago")
        new_notas   = ec4.text_input("Notas", value=str(row["notas"] or ""), key="ap_notas_edit")
        cb1, cb2 = st.columns(2)
        if cb1.button("💾 Guardar", key="ap_save"):
            ap_df.loc[ap_df["id"]==sel_id, "pagado"]         = new_pagado
            ap_df.loc[ap_df["id"]==sel_id, "pendiente"]      = round(float(row["total"]) - new_pagado, 2)
            ap_df.loc[ap_df["id"]==sel_id, "estado"]         = new_estado
            ap_df.loc[ap_df["id"]==sel_id, "fecha_pago_real"]= str(new_fecha_p)
            ap_df.loc[ap_df["id"]==sel_id, "notas"]          = new_notas
            save_ap(ap_df); st.success("Actualizado."); st.rerun()
        if cb2.button("🗑️ Eliminar", key="ap_del"):
            ap_df = ap_df[ap_df["id"] != sel_id]
            save_ap(ap_df); st.success("Eliminado."); st.rerun()

# ── IMPORTAR DESDE EXCEL ──────────────────────────────────────────────────────
st.markdown("---")
with st.expander("📂  Importar múltiples facturas desde Excel"):
    st.markdown("**Paso 1** — Descarga la plantilla, rellénala y guárdala.")

    template = pd.DataFrame(columns=[
        "Proveedor", "Nº Factura", "Categoría", "Fecha Factura (DD/MM/AAAA)",
        "Días Vencimiento", "Base Imponible (€)", "% IVA", "Ya Pagado (€)", "Autorización (Sí/No)", "Notas"
    ])
    template.loc[0] = [
        "Proveedor Ejemplo", "FAC-2026-001", "Producción Textil", "01/12/2026",
        "60", "3000", "21%", "0", "Sí", "Pago 60 días"
    ]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        template.to_excel(writer, index=False, sheet_name="Pagos")
    st.download_button(
        label="⬇️  Descargar plantilla de pagos",
        data=buf.getvalue(),
        file_name="plantilla_pagos.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    st.markdown("**Paso 2** — Sube el archivo relleno.")
    uploaded = st.file_uploader("Selecciona el Excel", type=["xlsx","xls"], key="ap_upload")

    if uploaded:
        try:
            df_import = pd.read_excel(uploaded)
            df_import.columns = df_import.columns.str.strip()

            col_map = {
                "Proveedor":                   "proveedor",
                "Nº Factura":                  "nro_factura",
                "Categoría":                   "categoria",
                "Fecha Factura (DD/MM/AAAA)":  "fecha_factura",
                "Días Vencimiento":             "dias_vto",
                "Base Imponible (€)":           "base_imponible",
                "% IVA":                        "pct_iva",
                "Ya Pagado (€)":                "pagado",
                "Autorización (Sí/No)":         "autorizacion",
                "Notas":                        "notas",
            }
            df_import = df_import.rename(columns=col_map)
            required = ["proveedor","base_imponible"]
            missing  = [c for c in required if c not in df_import.columns]
            if missing:
                st.error(f"Faltan columnas: {missing}. Usa la plantilla.")
            else:
                st.markdown(f"**{len(df_import)} facturas encontradas — previsualización:**")
                st.dataframe(df_import[["proveedor","nro_factura","categoria","fecha_factura","base_imponible","pct_iva"]],
                             use_container_width=True)

                if st.button("✅  Confirmar importación", key="ap_import_confirm"):
                    ap_df  = load_ap()
                    imported, skipped_rows = [], []
                    for idx, row in df_import.iterrows():
                        try:
                            pct_str  = str(row.get("pct_iva","21%")).replace("%","").strip()
                            pct_num  = float(pct_str) / 100
                            base     = float(row.get("base_imponible", 0))
                            pagado_raw = row.get("pagado", 0)
                            try:
                                pagado = float(pagado_raw)
                            except (ValueError, TypeError):
                                pagado = 0.0
                            iva_v    = round(base * pct_num, 2)
                            total_v  = round(base + iva_v, 2)
                            pend_v   = round(total_v - pagado, 2)
                            estado_v = "Pagado" if pend_v <= 0 else "Pendiente"
                            fecha_str = str(row.get("fecha_factura",""))
                            try:
                                fecha_obj = pd.to_datetime(fecha_str, dayfirst=True).date()
                            except Exception:
                                fecha_obj = date.today()
                            dias_vto_v = str(row.get("dias_vto","30")).strip()
                            fvto = calc_fecha_vto(fecha_obj, dias_vto_v)
                            autorizac = str(row.get("autorizacion","No")).strip()
                            autorizac = "Sí" if autorizac.lower() in ["sí","si","yes","s"] else "No"
                            new_row = {
                                "id":             _next_id(ap_df),
                                "proveedor":      str(row.get("proveedor","")).strip(),
                                "nro_factura":    str(row.get("nro_factura","")).strip(),
                                "categoria":      str(row.get("categoria","Otros")).strip(),
                                "fecha_factura":  str(fecha_obj),
                                "dias_vto":       dias_vto_v,
                                "fecha_vto":      str(fvto) if fvto else "",
                                "fecha_pago_real":"",
                                "base_imponible": base,
                                "pct_iva":        f"{int(float(pct_str))}%",
                                "iva":            iva_v,
                                "total":          total_v,
                                "pagado":         pagado,
                                "pendiente":      pend_v,
                                "autorizacion":   autorizac,
                                "estado":         estado_v,
                                "notas":          str(row.get("notas","") or "").strip(),
                            }
                            ap_df = pd.concat([ap_df, pd.DataFrame([new_row])], ignore_index=True)
                            imported.append(idx)
                        except Exception as ex:
                            skipped_rows.append((idx, str(ex)))
                    if imported:
                        save_ap(ap_df)
                        st.session_state["ap_import_msg"] = ("ok", len(imported))
                    else:
                        st.session_state["ap_import_msg"] = ("err", skipped_rows)
                    st.rerun()

                if "ap_import_msg" in st.session_state:
                    kind, payload = st.session_state.pop("ap_import_msg")
                    if kind == "ok":
                        st.success(f"✅ {payload} factura(s) importada(s) correctamente.")
                    else:
                        st.error(f"No se pudo importar ninguna fila. Detalles: {payload}")
        except Exception as e:
            st.error(f"Error leyendo el archivo: {e}")
