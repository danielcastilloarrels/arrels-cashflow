"""
Página: Cobros (AR — Accounts Receivable)
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
from datetime import date

st.set_page_config(page_title="Cobros · ARRELS", page_icon="📥", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, alert, fmt_eur
from utils.data   import (load_ar, save_ar, add_ar_row, calc_fecha_vto,
                           AR_CATEGORIAS, AR_DIAS_VTO, AR_IVA, AR_ESTADOS)

inject_css()
sidebar_logo()

st.sidebar.markdown("### Navegación")
st.sidebar.page_link("app.py",                  label="📊  Dashboard")
st.sidebar.page_link("pages/1_Cobros.py",       label="📥  Cobros (AR)")
st.sidebar.page_link("pages/2_Pagos.py",        label="📤  Pagos (AP)")
st.sidebar.page_link("pages/3_Prevision.py",    label="💹  Previsión 24S")
st.sidebar.page_link("pages/4_Financiacion.py", label="💳  Financiación")

page_header("📥", "Cobros — Cuentas por Cobrar (AR)",
            subtitle="Registra aquí las facturas emitidas a clientes")

# ── SUMMARY METRICS ───────────────────────────────────────────────────────────
ar_df = load_ar()
today = date.today()

def parse_d(v):
    try: return pd.to_datetime(v).date()
    except: return None

col1, col2, col3, col4 = st.columns(4)
pend  = ar_df.loc[ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"]),"pendiente"].sum() if not ar_df.empty else 0
venc  = ar_df.loc[
    ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"]) &
    ar_df["fecha_vto"].apply(lambda x: (parse_d(x) or today) < today),
    "pendiente"].sum() if not ar_df.empty else 0
cobrado = ar_df.loc[ar_df["estado"]=="Cobrado","cobrado"].sum() if not ar_df.empty else 0
n_fact  = len(ar_df[ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"])]) if not ar_df.empty else 0

col1.metric("Total pendiente de cobro", fmt_eur(pend))
col2.metric("Vencido sin cobrar",       fmt_eur(venc),  delta_color="inverse")
col3.metric("Cobrado (histórico)",      fmt_eur(cobrado))
col4.metric("Facturas activas",         str(n_fact))

if venc > 0:
    alert(f"Hay {fmt_eur(venc)} vencidos sin cobrar. Revisar con el cliente.", "red")

st.markdown("---")

# ── NUEVA FACTURA ─────────────────────────────────────────────────────────────
section_title("➕  Registrar nueva factura de cobro")

with st.form("nueva_factura_ar", clear_on_submit=True):
    st.markdown('<div class="form-panel">', unsafe_allow_html=True)

    r1c1, r1c2, r1c3 = st.columns([3, 2, 2])
    cliente    = r1c1.text_input("Cliente *", placeholder="Nombre del cliente o tienda")
    fecha_fac  = r1c2.date_input("Fecha factura *", value=today)
    categoria  = r1c3.selectbox("Categoría *", AR_CATEGORIAS)

    r2c1, r2c2, r2c3, r2c4 = st.columns([2, 2, 2, 2])
    dias_vto   = r2c1.selectbox("Días de vencimiento *", AR_DIAS_VTO)
    base       = r2c2.number_input("Base imponible (€) *", min_value=0.0, step=100.0)
    pct_iva    = r2c3.selectbox("% IVA", AR_IVA)
    cobrado_v  = r2c4.number_input("Ya cobrado (€)", min_value=0.0, step=100.0, value=0.0)

    notas      = st.text_input("Notas", placeholder="Opcional — condiciones especiales, referencia interna…")

    submitted = st.form_submit_button("✅  Guardar factura", use_container_width=True)
    st.markdown('</div>', unsafe_allow_html=True)

    if submitted:
        if not cliente.strip():
            st.error("El nombre del cliente es obligatorio.")
        elif base <= 0:
            st.error("La base imponible debe ser mayor que 0.")
        else:
            pct_num  = float(pct_iva.replace("%","")) / 100
            iva_v    = round(base * pct_num, 2)
            total_v  = round(base + iva_v, 2)
            pend_v   = round(total_v - cobrado_v, 2)
            estado_v = "Cobrado" if pend_v <= 0 else ("Parcialmente cobrado" if cobrado_v > 0 else "Pendiente")
            fvto     = calc_fecha_vto(fecha_fac, dias_vto)

            add_ar_row({
                "cliente":        cliente.strip(),
                "categoria":      categoria,
                "fecha_factura":  str(fecha_fac),
                "dias_vto":       dias_vto,
                "fecha_vto":      str(fvto) if fvto else "",
                "base_imponible": base,
                "pct_iva":        pct_iva,
                "iva":            iva_v,
                "total":          total_v,
                "cobrado":        cobrado_v,
                "pendiente":      pend_v,
                "estado":         estado_v,
                "notas":          notas.strip(),
            })
            st.success(f"Factura de {cliente} por {fmt_eur(total_v)} guardada correctamente.")
            st.rerun()

# ── TABLA DE FACTURAS ─────────────────────────────────────────────────────────
ar_df = load_ar()

section_title("📋  Facturas registradas")

# Filtros
fc1, fc2, fc3 = st.columns([2, 2, 2])
filtro_estado = fc1.multiselect("Estado", AR_ESTADOS, default=["Pendiente","Parcialmente cobrado"])
filtro_cat    = fc2.multiselect("Categoría", AR_CATEGORIAS, default=AR_CATEGORIAS)
filtro_txt    = fc3.text_input("Buscar cliente", placeholder="Escribe para filtrar…")

if ar_df.empty:
    st.info("Aún no hay facturas registradas. Usa el formulario de arriba para añadir la primera.")
else:
    df_view = ar_df.copy()
    if filtro_estado:
        df_view = df_view[df_view["estado"].isin(filtro_estado)]
    if filtro_cat:
        df_view = df_view[df_view["categoria"].isin(filtro_cat)]
    if filtro_txt.strip():
        df_view = df_view[df_view["cliente"].str.contains(filtro_txt.strip(), case=False, na=False)]

    # Format display
    df_show = df_view[["cliente","categoria","fecha_factura","fecha_vto",
                         "dias_vto","total","cobrado","pendiente","estado","notas"]].copy()
    df_show.columns = ["Cliente","Categoría","Fecha Fact.","Fecha Vto.",
                        "Plazo","Total €","Cobrado €","Pendiente €","Estado","Notas"]

    # Colour-code estado
    def row_color(row):
        if row["Estado"] == "Cobrado":          return ["background-color:#F0FFF4"]*len(row)
        if row["Estado"] == "Parcialmente cobrado": return ["background-color:#FFFDE7"]*len(row)
        fvto = parse_d(row["Fecha Vto."])
        if fvto and fvto < today:               return ["background-color:#FFF0F0"]*len(row)
        return [""]*len(row)

    styled = df_show.style.apply(row_color, axis=1).format({
        "Total €":     lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        "Cobrado €":   lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        "Pendiente €": lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
    })
    st.dataframe(styled, use_container_width=True, height=400)
    st.caption(f"{len(df_view)} factura(s) · Pendiente total: **{fmt_eur(df_view['pendiente'].sum())}**")

    # ── EDIT / DELETE ──────────────────────────────────────────────────────────
    with st.expander("✏️  Editar o eliminar una factura"):
        st.markdown("Selecciona el ID de la factura que quieres modificar.")
        ids = ar_df["id"].tolist()
        sel_id = st.selectbox("ID de factura", ids, key="ar_edit_id")
        row = ar_df[ar_df["id"] == sel_id].iloc[0]

        ec1, ec2, ec3, ec4 = st.columns(4)
        new_cobrado = ec1.number_input("Cobrado (€)", value=float(row["cobrado"]),
                                        min_value=0.0, key="ar_cobrado_edit")
        new_estado  = ec2.selectbox("Estado", AR_ESTADOS,
                                     index=AR_ESTADOS.index(row["estado"]) if row["estado"] in AR_ESTADOS else 0,
                                     key="ar_estado_edit")
        new_notas   = ec3.text_input("Notas", value=str(row["notas"] or ""), key="ar_notas_edit")
        col_btn1, col_btn2 = ec4.columns(2)

        if col_btn1.button("💾 Guardar", key="ar_save"):
            ar_df.loc[ar_df["id"]==sel_id, "cobrado"]   = new_cobrado
            ar_df.loc[ar_df["id"]==sel_id, "pendiente"]  = round(float(row["total"]) - new_cobrado, 2)
            ar_df.loc[ar_df["id"]==sel_id, "estado"]     = new_estado
            ar_df.loc[ar_df["id"]==sel_id, "notas"]      = new_notas
            save_ar(ar_df)
            st.success("Actualizado."); st.rerun()

        if col_btn2.button("🗑️ Eliminar", key="ar_del"):
            ar_df = ar_df[ar_df["id"] != sel_id]
            save_ar(ar_df)
            st.success("Factura eliminada."); st.rerun()
