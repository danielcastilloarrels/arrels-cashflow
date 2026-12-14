"""
Página: Tesorería — Cobros (AR) y Pagos (AP) unificados en tabs.
"""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import io
from datetime import date, timedelta

st.set_page_config(page_title="ARRELS · Tesorería", page_icon="💼", layout="wide")

from utils.styles import inject_css, sidebar_logo, fmt_eur, alert, section_title, page_header
from utils.data   import (
    load_ar, save_ar, add_ar_row, calc_fecha_vto, _next_id,
    AR_CATEGORIAS, AR_DIAS_VTO, AR_IVA, AR_ESTADOS,
    load_ap, save_ap, add_ap_row,
    AP_CATEGORIAS, AP_DIAS_VTO, AP_IVA, AP_ESTADOS, AP_AUTORIZACION,
    load_bank,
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

page_header("💰", "Tesorería", subtitle="Cobros y Pagos")

today = date.today()

def parse_d(v):
    try:
        ts = pd.to_datetime(v)
        return None if pd.isna(ts) else ts.date()
    except Exception:
        return None

def fmt_date(v):
    d = parse_d(v)
    return d.strftime("%d/%m/%y") if d else ""


# ══════════════════════════════════════════════════════════════════════════════
# TABS
# ══════════════════════════════════════════════════════════════════════════════
tab_cobros, tab_pagos = st.tabs(["📥  Cobros (AR)", "📤  Pagos (AP)"])


# ─────────────────────────────────────────────────────────────────────────────
# TAB: COBROS
# ─────────────────────────────────────────────────────────────────────────────
with tab_cobros:
    ar_df = load_ar()

    # KPI strip
    pend_ar   = ar_df.loc[ar_df["estado"].isin(["Pendiente", "Parcialmente cobrado"]), "pendiente"].sum() if not ar_df.empty else 0.0
    cobrado_t = ar_df.loc[ar_df["estado"] == "Cobrado", "cobrado"].sum() if not ar_df.empty else 0.0
    facturado = ar_df["total"].sum() if not ar_df.empty else 0.0
    if not ar_df.empty:
        _ar_vto_dt = pd.to_datetime(ar_df["fecha_vto"], errors="coerce")
        venc_ar = ar_df.loc[
            ar_df["estado"].isin(["Pendiente", "Parcialmente cobrado"]) &
            _ar_vto_dt.lt(pd.Timestamp(today)),
            "pendiente"
        ].sum()
    else:
        venc_ar = 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total facturado", fmt_eur(facturado))
    k2.metric("Cobrado (histórico)", fmt_eur(cobrado_t))
    k3.metric("Pendiente de cobro", fmt_eur(pend_ar))
    k4.metric("Vencido sin cobrar", fmt_eur(venc_ar))

    if venc_ar > 0:
        alert(f"Hay {fmt_eur(venc_ar)} vencidos sin cobrar. Revisar con el cliente.", "red")

    # Filters
    with st.expander("Filtros", expanded=False):
        fc1, fc2, fc3 = st.columns([2, 2, 2])
        filtro_estado_ar = fc1.multiselect("Estado", AR_ESTADOS, default=[], key="ar_estado_f")
        filtro_cat_ar    = fc2.multiselect("Categoría", AR_CATEGORIAS, default=[], key="ar_cat_f")
        filtro_txt_ar    = fc3.text_input("Buscar cliente", placeholder="Escribe para filtrar…", key="ar_txt_f")

    # Table
    if ar_df.empty:
        st.info("Aún no hay facturas registradas. Usa el formulario de abajo para añadir la primera.")
    else:
        df_view_ar = ar_df.copy()
        if filtro_estado_ar:
            df_view_ar = df_view_ar[df_view_ar["estado"].isin(filtro_estado_ar)]
        if filtro_cat_ar:
            df_view_ar = df_view_ar[df_view_ar["categoria"].isin(filtro_cat_ar)]
        if filtro_txt_ar.strip():
            df_view_ar = df_view_ar[df_view_ar["cliente"].str.contains(filtro_txt_ar.strip(), case=False, na=False)]

        df_show_ar = df_view_ar[["id", "cliente", "nro_factura", "categoria",
                                   "fecha_factura", "fecha_vto",
                                   "base_imponible", "pct_iva", "iva",
                                   "total", "cobrado", "pendiente", "estado", "notas"]].copy()
        df_show_ar["fecha_factura"] = df_show_ar["fecha_factura"].apply(fmt_date)
        df_show_ar["fecha_vto"]     = df_show_ar["fecha_vto"].apply(fmt_date)
        df_show_ar.columns = ["ID", "Cliente", "Nº Factura", "Categoría", "Fecha Fact.", "Fecha Vto.",
                               "Base €", "IVA %", "IVA €", "Total €", "Cobrado €", "Pendiente €", "Estado", "Notas"]

        def row_color_ar(row):
            if row["Estado"] == "Cobrado":              return ["background-color:#F0FFF4"] * len(row)
            if row["Estado"] == "Parcialmente cobrado": return ["background-color:#FFFDE7"] * len(row)
            fvto = parse_d(row["Fecha Vto."])
            if fvto is not None and fvto < today:       return ["background-color:#FFF0F0"] * len(row)
            return [""] * len(row)

        styled_ar = df_show_ar.style.apply(row_color_ar, axis=1).format({
            "Base €":      lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "IVA €":       lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "Total €":     lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "Cobrado €":   lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "Pendiente €": lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        })
        st.dataframe(styled_ar, use_container_width=True, height=380, hide_index=True)
        st.caption(f"{len(df_view_ar)} factura(s) · Pendiente total: **{fmt_eur(df_view_ar['pendiente'].sum())}**")

        buf_xls_ar = io.BytesIO()
        with pd.ExcelWriter(buf_xls_ar, engine="openpyxl") as writer:
            df_show_ar.to_excel(writer, index=False, sheet_name="Cobros")
        st.download_button("⬇️  Descargar Excel", data=buf_xls_ar.getvalue(),
                           file_name="cobros.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key="ar_download")

    # Nueva factura
    with st.expander("➕ Nueva factura de cobro"):
        with st.form("nueva_factura_ar", clear_on_submit=True):
            r1c1, r1c2, r1c3, r1c4 = st.columns([3, 2, 2, 2])
            cliente   = r1c1.text_input("Cliente *", placeholder="Nombre del cliente o tienda")
            nro_fac   = r1c2.text_input("Nº Factura", placeholder="FAC-2026-001")
            fecha_fac = r1c3.date_input("Fecha factura *", value=today)
            categoria = r1c4.selectbox("Categoría *", AR_CATEGORIAS)

            r2c1, r2c2, r2c3, r2c4 = st.columns([2, 2, 2, 2])
            dias_vto  = r2c1.selectbox("Días de vencimiento *", AR_DIAS_VTO)
            base      = r2c2.number_input("Base imponible (€) *", min_value=0.0, step=100.0)
            pct_iva   = r2c3.selectbox("% IVA", AR_IVA)
            cobrado_v = r2c4.number_input("Ya cobrado (€)", min_value=0.0, step=100.0, value=0.0)

            notas = st.text_input("Notas", placeholder="Opcional — condiciones especiales, referencia interna…")

            submitted_ar = st.form_submit_button("Guardar factura", use_container_width=True)

            if submitted_ar:
                if not cliente.strip():
                    st.error("El nombre del cliente es obligatorio.")
                elif base <= 0:
                    st.error("La base imponible debe ser mayor que 0.")
                else:
                    pct_num = float(pct_iva.replace("%", "")) / 100
                    iva_v   = round(base * pct_num, 2)
                    total_v = round(base + iva_v, 2)
                    pend_v  = round(total_v - cobrado_v, 2)
                    estado_v = "Cobrado" if pend_v <= 0 else ("Parcialmente cobrado" if cobrado_v > 0 else "Pendiente")
                    fvto     = calc_fecha_vto(fecha_fac, dias_vto)

                    add_ar_row({
                        "cliente":        cliente.strip(),
                        "nro_factura":    nro_fac.strip(),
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
                    st.success(f"Factura de {cliente} por {fmt_eur(total_v)} guardada.")
                    st.rerun()

    # Importar desde Excel
    with st.expander("📥 Importar desde Excel"):
        st.markdown("**Paso 1** — Descarga la plantilla, rellénala y guárdala.")
        template_ar = pd.DataFrame(columns=[
            "Cliente", "Nº Factura", "Categoría", "Fecha Factura (DD/MM/AAAA)",
            "Días Vencimiento", "Base Imponible (€)", "% IVA", "Ya Cobrado (€)", "Notas"
        ])
        template_ar.loc[0] = [
            "Tienda Ejemplo", "FAC-2026-001", "Wholesale cash-in", "01/12/2026",
            "30", "5000", "21%", "0", "Pago confirmado"
        ]
        buf_tmpl_ar = io.BytesIO()
        with pd.ExcelWriter(buf_tmpl_ar, engine="openpyxl") as writer:
            template_ar.to_excel(writer, index=False, sheet_name="Cobros")
        st.download_button("⬇️  Descargar plantilla de cobros", data=buf_tmpl_ar.getvalue(),
                           file_name="plantilla_cobros.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key="ar_tmpl_dl")

        st.markdown("**Paso 2** — Sube el archivo relleno.")
        uploaded_ar = st.file_uploader("Selecciona el Excel", type=["xlsx", "xls"], key="ar_upload")

        if uploaded_ar:
            try:
                df_import_ar = pd.read_excel(uploaded_ar)
                df_import_ar.columns = df_import_ar.columns.str.strip()

                col_map_ar = {
                    "Cliente":                    "cliente",
                    "Nº Factura":                 "nro_factura",
                    "Categoría":                  "categoria",
                    "Fecha Factura (DD/MM/AAAA)": "fecha_factura",
                    "Días Vencimiento":            "dias_vto",
                    "Base Imponible (€)":          "base_imponible",
                    "% IVA":                       "pct_iva",
                    "Ya Cobrado (€)":              "cobrado",
                    "Notas":                       "notas",
                }
                df_import_ar = df_import_ar.rename(columns=col_map_ar)
                required_ar = ["cliente", "base_imponible"]
                missing_ar  = [c for c in required_ar if c not in df_import_ar.columns]
                if missing_ar:
                    st.error(f"Faltan columnas: {missing_ar}. Usa la plantilla.")
                else:
                    show_cols_ar = [c for c in ["cliente", "nro_factura", "categoria", "fecha_factura", "base_imponible", "pct_iva"] if c in df_import_ar.columns]
                    st.markdown(f"**{len(df_import_ar)} facturas encontradas — previsualización:**")
                    st.dataframe(df_import_ar[show_cols_ar], use_container_width=True)

                    if st.button("Confirmar importación de cobros", key="ar_import_confirm"):
                        ar_df_imp  = load_ar()
                        imported_ar, skipped_ar = [], []
                        for idx, row in df_import_ar.iterrows():
                            try:
                                pct_raw = row.get("pct_iva", "21%")
                                try:
                                    pct_num_raw = float(str(pct_raw).replace("%", "").strip())
                                except (ValueError, TypeError):
                                    pct_num_raw = 21.0
                                if pct_num_raw < 1:
                                    pct_pct = round(pct_num_raw * 100, 2)
                                    pct_num = pct_num_raw
                                else:
                                    pct_pct = pct_num_raw
                                    pct_num = pct_num_raw / 100

                                base_i = float(row.get("base_imponible", 0) or 0)
                                try:
                                    cobrado_i = float(row.get("cobrado", 0) or 0)
                                except (ValueError, TypeError):
                                    cobrado_i = 0.0
                                iva_i   = round(base_i * pct_num, 2)
                                total_i = round(base_i + iva_i, 2)
                                pend_i  = max(0.0, round(total_i - cobrado_i, 2))
                                estado_i = "Cobrado" if pend_i <= 0 else ("Parcialmente cobrado" if cobrado_i > 0 else "Pendiente")

                                fecha_str = str(row.get("fecha_factura", "") or "").strip()
                                fecha_obj = None
                                if fecha_str and fecha_str.lower() not in ["x emitir", "nan", "nat", ""]:
                                    try:
                                        ts = pd.to_datetime(fecha_str, dayfirst=True)
                                        if not pd.isna(ts):
                                            fecha_obj = ts.date()
                                    except Exception:
                                        pass

                                dias_vto_v = str(row.get("dias_vto", "30") or "30").strip()
                                fvto_i = calc_fecha_vto(fecha_obj, dias_vto_v) if fecha_obj else None

                                new_row_ar = {
                                    "id":             _next_id(ar_df_imp),
                                    "cliente":        str(row.get("cliente", "") or "").strip(),
                                    "nro_factura":    str(row.get("nro_factura", "") or "").strip(),
                                    "categoria":      str(row.get("categoria", "Otros") or "Otros").strip(),
                                    "fecha_factura":  str(fecha_obj) if fecha_obj else "",
                                    "dias_vto":       dias_vto_v,
                                    "fecha_vto":      str(fvto_i) if fvto_i else "",
                                    "base_imponible": base_i,
                                    "pct_iva":        f"{int(pct_pct)}%",
                                    "iva":            iva_i,
                                    "total":          total_i,
                                    "cobrado":        cobrado_i,
                                    "pendiente":      pend_i,
                                    "estado":         estado_i,
                                    "notas":          str(row.get("notas", "") or "").strip(),
                                }
                                ar_df_imp = pd.concat([ar_df_imp, pd.DataFrame([new_row_ar])], ignore_index=True)
                                imported_ar.append(idx)
                            except Exception as ex:
                                skipped_ar.append((idx, str(ex)))
                        if imported_ar:
                            save_ar(ar_df_imp)
                            msg = f"{len(imported_ar)} factura(s) importada(s)."
                            if skipped_ar:
                                msg += f" {len(skipped_ar)} omitida(s)."
                            st.session_state["ar_import_msg"] = ("ok", msg)
                        else:
                            st.session_state["ar_import_msg"] = ("err", skipped_ar)
                        st.rerun()

                    if "ar_import_msg" in st.session_state:
                        kind_ar, payload_ar = st.session_state.pop("ar_import_msg")
                        if kind_ar == "ok":
                            st.success(payload_ar)
                        else:
                            st.error(f"No se pudo importar ninguna fila. Detalles: {payload_ar}")
            except Exception as e:
                st.error(f"Error leyendo el archivo: {e}")

    # Editar factura existente
    if not ar_df.empty:
        with st.expander("✏️ Editar factura existente"):
            st.markdown("Selecciona el **ID** de la factura.")
            ar_df_edit = load_ar()
            ids_ar = ar_df_edit["id"].tolist()
            id_labels_ar = [f"ID {r['id']} — {r['cliente']} · {r.get('nro_factura','')}" for _, r in ar_df_edit.iterrows()]
            sel_idx_ar = st.selectbox("Factura", range(len(ids_ar)), format_func=lambda i: id_labels_ar[i], key="ar_edit_id")
            sel_id_ar  = ids_ar[sel_idx_ar]
            row_ar     = ar_df_edit[ar_df_edit["id"] == sel_id_ar].iloc[0]

            ec1, ec2, ec3, ec4 = st.columns(4)
            new_cobrado_ar = ec1.number_input("Cobrado (€)", value=float(row_ar["cobrado"]),
                                               min_value=0.0, key="ar_cobrado_edit")
            new_estado_ar  = ec2.selectbox("Estado", AR_ESTADOS,
                                            index=AR_ESTADOS.index(row_ar["estado"]) if row_ar["estado"] in AR_ESTADOS else 0,
                                            key="ar_estado_edit")
            new_notas_ar   = ec3.text_input("Notas", value=str(row_ar["notas"] or ""), key="ar_notas_edit")
            col_btn1_ar, col_btn2_ar = ec4.columns(2)

            if col_btn1_ar.button("Guardar", key="ar_save"):
                ar_df_edit.loc[ar_df_edit["id"] == sel_id_ar, "cobrado"]  = new_cobrado_ar
                ar_df_edit.loc[ar_df_edit["id"] == sel_id_ar, "pendiente"] = round(float(row_ar["total"]) - new_cobrado_ar, 2)
                ar_df_edit.loc[ar_df_edit["id"] == sel_id_ar, "estado"]   = new_estado_ar
                ar_df_edit.loc[ar_df_edit["id"] == sel_id_ar, "notas"]    = new_notas_ar
                save_ar(ar_df_edit)
                st.success("Actualizado.")
                st.rerun()

            if col_btn2_ar.button("Eliminar", key="ar_del"):
                ar_df_edit = ar_df_edit[ar_df_edit["id"] != sel_id_ar]
                save_ar(ar_df_edit)
                st.success("Factura eliminada.")
                st.rerun()

    # Borrar todos
    with st.expander("Borrar TODOS los datos de Cobros"):
        st.warning("Esta acción elimina todas las facturas de cobro. No se puede deshacer.")
        if st.button("Confirmar borrado completo de Cobros", key="ar_clear_all"):
            save_ar(pd.DataFrame(columns=load_ar().columns))
            st.success("Datos de Cobros eliminados.")
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# TAB: PAGOS
# ─────────────────────────────────────────────────────────────────────────────
with tab_pagos:
    ap_df = load_ap()

    # KPI strip
    pend_ap    = ap_df["pendiente"].sum() if not ap_df.empty else 0.0
    pagado_t   = ap_df.loc[ap_df["estado"] == "Pagado", "pagado"].sum() if not ap_df.empty else 0.0
    facturado_ap = ap_df["total"].sum() if not ap_df.empty else 0.0

    if not ap_df.empty:
        _ap_vto_dt = pd.to_datetime(ap_df["fecha_vto"], errors="coerce")
        semana_end = today + timedelta(days=6 - today.weekday())
        esta_sem_ap = ap_df.loc[
            (ap_df["estado"] == "Pendiente") &
            _ap_vto_dt.ge(pd.Timestamp(today)) &
            _ap_vto_dt.le(pd.Timestamp(semana_end)),
            "pendiente"
        ].sum()
        venc_ap = ap_df.loc[
            (ap_df["estado"] == "Pendiente") &
            _ap_vto_dt.lt(pd.Timestamp(today)),
            "pendiente"
        ].sum()
    else:
        esta_sem_ap = 0.0
        venc_ap     = 0.0

    k1p, k2p, k3p, k4p = st.columns(4)
    k1p.metric("Total facturado (proveedores)", fmt_eur(facturado_ap))
    k2p.metric("Pagado (histórico)", fmt_eur(pagado_t))
    k3p.metric("Pendiente de pago", fmt_eur(pend_ap))
    k4p.metric("Vencido sin pagar", fmt_eur(venc_ap))

    if venc_ap > 0:
        alert(f"{fmt_eur(venc_ap)} en facturas vencidas sin pagar. Gestionar urgente.", "red")
    if esta_sem_ap > 0:
        alert(f"Vencen {fmt_eur(esta_sem_ap)} esta semana. Verificar liquidez.", "amber")

    # Filters
    with st.expander("Filtros", expanded=False):
        fp1, fp2, fp3 = st.columns([2, 2, 2])
        filtro_estado_ap = fp1.multiselect("Estado", AP_ESTADOS, default=[], key="ap_estado_f")
        filtro_cat_ap    = fp2.multiselect("Categoría", AP_CATEGORIAS, default=[], key="ap_cat_f")
        filtro_txt_ap    = fp3.text_input("Buscar proveedor", placeholder="Escribe para filtrar…", key="ap_txt_f")

    # Table
    if ap_df.empty:
        st.info("Aún no hay facturas registradas.")
    else:
        df_view_ap = ap_df.copy()
        if filtro_estado_ap:
            df_view_ap = df_view_ap[df_view_ap["estado"].isin(filtro_estado_ap)]
        if filtro_cat_ap:
            df_view_ap = df_view_ap[df_view_ap["categoria"].isin(filtro_cat_ap)]
        if filtro_txt_ap.strip():
            df_view_ap = df_view_ap[df_view_ap["proveedor"].str.contains(filtro_txt_ap.strip(), case=False, na=False)]

        df_show_ap = df_view_ap[["id", "proveedor", "nro_factura", "categoria",
                                   "fecha_factura", "fecha_vto",
                                   "base_imponible", "iva", "aranceles",
                                   "total", "pagado", "pendiente",
                                   "autorizacion", "estado", "notas"]].copy()
        df_show_ap["fecha_factura"] = df_show_ap["fecha_factura"].apply(fmt_date)
        df_show_ap["fecha_vto"]     = df_show_ap["fecha_vto"].apply(fmt_date)
        df_show_ap.columns = ["ID", "Proveedor", "Nº Factura", "Categoría", "Fecha Fact.",
                               "Fecha Vto.", "Base €", "IVA €", "Aranceles €", "Total €",
                               "Pagado €", "Pendiente €", "Autorizado", "Estado", "Notas"]

        def row_color_ap(row):
            if row["Estado"] == "Pagado":    return ["background-color:#F0FFF4"] * len(row)
            if row["Estado"] == "Cancelado": return ["background-color:#F5F5F5"] * len(row)
            fvto = parse_d(row["Fecha Vto."])
            if fvto is not None and fvto < today: return ["background-color:#FFF0F0"] * len(row)
            return [""] * len(row)

        styled_ap = df_show_ap.style.apply(row_color_ap, axis=1).format({
            "Base €":      lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "IVA €":       lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "Aranceles €": lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "Total €":     lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "Pagado €":    lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
            "Pendiente €": lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        })
        st.dataframe(styled_ap, use_container_width=True, height=380, hide_index=True)
        st.caption(f"{len(df_view_ap)} factura(s) · Pendiente total: **{fmt_eur(df_view_ap['pendiente'].sum())}**")

        buf_xls_ap = io.BytesIO()
        with pd.ExcelWriter(buf_xls_ap, engine="openpyxl") as writer:
            df_show_ap.to_excel(writer, index=False, sheet_name="Pagos")
        st.download_button("⬇️  Descargar Excel", data=buf_xls_ap.getvalue(),
                           file_name="pagos.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key="ap_download")

    # Nueva factura AP
    with st.expander("➕ Nueva factura de proveedor"):
        with st.form("nueva_factura_ap", clear_on_submit=True):
            r1c1p, r1c2p, r1c3p, r1c4p = st.columns([3, 2, 2, 2])
            proveedor  = r1c1p.text_input("Proveedor *", placeholder="Nombre del proveedor")
            nro_fac_p  = r1c2p.text_input("Nº Factura",  placeholder="FAC-2024-001")
            fecha_fac_p = r1c3p.date_input("Fecha factura *", value=today)
            categoria_p = r1c4p.selectbox("Categoría *", AP_CATEGORIAS)

            r2c1p, r2c2p, r2c3p, r2c4p = st.columns([2, 2, 2, 2])
            dias_vto_p  = r2c1p.selectbox("Días de vencimiento *", AP_DIAS_VTO)
            base_p      = r2c2p.number_input("Base imponible (€) *", min_value=0.0, step=100.0, key="ap_base")
            pct_iva_p   = r2c3p.selectbox("% IVA", AP_IVA)
            autorizac_p = r2c4p.selectbox("Autorización", AP_AUTORIZACION)

            r3c1p, r3c2p, r3c3p = st.columns([2, 2, 4])
            aranceles_p = r3c1p.number_input("Aranceles (€)", min_value=0.0, step=10.0, value=0.0,
                                              help="Gastos de aduana / Fedex — se suman al total después del IVA")
            pagado_p    = r3c2p.number_input("Ya pagado (€)", min_value=0.0, step=100.0, value=0.0)
            notas_p     = r3c3p.text_input("Notas", placeholder="Opcional — condición de pago, departamento…")

            submitted_ap = st.form_submit_button("Guardar factura", use_container_width=True)

            if submitted_ap:
                if not proveedor.strip():
                    st.error("El nombre del proveedor es obligatorio.")
                elif base_p <= 0:
                    st.error("La base imponible debe ser mayor que 0.")
                else:
                    pct_num_p = float(pct_iva_p.replace("%", "")) / 100
                    iva_vp    = round(base_p * pct_num_p, 2)
                    total_vp  = round(base_p + iva_vp + aranceles_p, 2)
                    pend_vp   = round(total_vp - pagado_p, 2)
                    estado_vp = "Pagado" if pend_vp <= 0 else "Pendiente"
                    fvto_p    = calc_fecha_vto(fecha_fac_p, dias_vto_p)

                    add_ap_row({
                        "proveedor":       proveedor.strip(),
                        "nro_factura":     nro_fac_p.strip(),
                        "categoria":       categoria_p,
                        "fecha_factura":   str(fecha_fac_p),
                        "dias_vto":        dias_vto_p,
                        "fecha_vto":       str(fvto_p) if fvto_p else "",
                        "fecha_pago_real": "",
                        "base_imponible":  base_p,
                        "pct_iva":         pct_iva_p,
                        "iva":             iva_vp,
                        "aranceles":       aranceles_p,
                        "total":           total_vp,
                        "pagado":          pagado_p,
                        "pendiente":       pend_vp,
                        "autorizacion":    autorizac_p,
                        "estado":          estado_vp,
                        "notas":           notas_p.strip(),
                    })
                    st.success(f"Factura de {proveedor} por {fmt_eur(total_vp)} guardada.")
                    st.rerun()

    # Importar AP desde Excel
    with st.expander("📥 Importar desde Excel"):
        st.markdown("**Paso 1** — Descarga la plantilla.")
        st.info("Columnas clave:\n"
                "- **% IVA**: escribe `21%` o el decimal `0.21` — ambos funcionan\n"
                "- **Fecha Vencimiento (opcional)**: si conoces la fecha exacta, ponla aquí\n"
                "- **Ya Pagado (€)**: importe ya abonado (0 si está pendiente)\n"
                "- **Estado**: `Pendiente` o `Pagado`")

        template_ap = pd.DataFrame(columns=[
            "Proveedor", "Nº Factura", "Categoría", "Fecha Factura (DD/MM/AAAA)",
            "Fecha Vencimiento (DD/MM/AAAA)", "Base Imponible (€)", "% IVA",
            "Aranceles (€)", "Ya Pagado (€)", "Estado (Pendiente/Pagado)", "Autorización (Sí/No)", "Notas"
        ])
        template_ap.loc[0] = [
            "Proveedor Ejemplo", "FAC-2026-001", "Producción Textil", "01/12/2026",
            "31/01/2027", "3000", "21%", "0", "0", "Pendiente", "Sí", "Pago 60 días"
        ]
        buf_tmpl_ap = io.BytesIO()
        with pd.ExcelWriter(buf_tmpl_ap, engine="openpyxl") as writer:
            template_ap.to_excel(writer, index=False, sheet_name="Pagos")
        st.download_button("⬇️  Descargar plantilla de pagos", data=buf_tmpl_ap.getvalue(),
                           file_name="plantilla_pagos.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key="ap_tmpl_dl")

        st.markdown("**Paso 2** — Sube el archivo relleno.")
        uploaded_ap = st.file_uploader("Selecciona el Excel", type=["xlsx", "xls"], key="ap_upload")

        if uploaded_ap:
            try:
                df_import_ap = pd.read_excel(uploaded_ap)
                df_import_ap.columns = df_import_ap.columns.str.strip()

                col_map_ap = {
                    "Proveedor":                        "proveedor",
                    "Nº Factura":                       "nro_factura",
                    "Categoría":                        "categoria",
                    "Fecha Factura (DD/MM/AAAA)":       "fecha_factura",
                    "Días Vencimiento":                 "dias_vto_col",
                    "Fecha Vencimiento (DD/MM/AAAA)":   "fecha_vto_col",
                    "Base Imponible (€)":               "base_imponible",
                    "% IVA":                            "pct_iva",
                    "Aranceles (€)":                    "aranceles_col",
                    "Ya Pagado (€)":                    "pagado",
                    "Estado (Pendiente/Pagado)":        "estado_col",
                    "Autorización (Sí/No)":             "autorizacion",
                    "Notas":                            "notas",
                }
                df_import_ap = df_import_ap.rename(columns=col_map_ap)
                required_ap = ["proveedor", "base_imponible"]
                missing_ap  = [c for c in required_ap if c not in df_import_ap.columns]
                if missing_ap:
                    st.error(f"Faltan columnas: {missing_ap}. Usa la plantilla.")
                else:
                    st.markdown(f"**{len(df_import_ap)} facturas encontradas — previsualización:**")
                    show_cols_ap = [c for c in ["proveedor", "nro_factura", "categoria", "fecha_factura", "base_imponible", "pct_iva", "estado_col"] if c in df_import_ap.columns]
                    st.dataframe(df_import_ap[show_cols_ap], use_container_width=True)

                    if st.button("Confirmar importación de pagos", key="ap_import_confirm"):
                        ap_df_imp  = load_ap()
                        imported_ap, skipped_ap = [], []
                        for idx, row in df_import_ap.iterrows():
                            try:
                                pct_raw_ap = row.get("pct_iva", "21%")
                                try:
                                    pct_num_raw_ap = float(str(pct_raw_ap).replace("%", "").strip())
                                except (ValueError, TypeError):
                                    pct_num_raw_ap = 21.0
                                if pct_num_raw_ap < 1:
                                    pct_pct_ap = round(pct_num_raw_ap * 100, 2)
                                    pct_num_ap = pct_num_raw_ap
                                else:
                                    pct_pct_ap = pct_num_raw_ap
                                    pct_num_ap = pct_num_raw_ap / 100

                                base_i_ap = float(row.get("base_imponible", 0) or 0)
                                try:
                                    pagado_i  = float(row.get("pagado", 0) or 0)
                                except (ValueError, TypeError):
                                    pagado_i  = 0.0
                                try:
                                    aranceles_i = float(row.get("aranceles_col", 0) or 0)
                                except (ValueError, TypeError):
                                    aranceles_i = 0.0
                                iva_i_ap   = round(base_i_ap * pct_num_ap, 2)
                                total_i_ap = round(base_i_ap + iva_i_ap + aranceles_i, 2)
                                pend_i_ap  = max(0.0, round(total_i_ap - pagado_i, 2))

                                estado_raw_ap = str(row.get("estado_col", "") or "").strip().lower()
                                if estado_raw_ap == "pagado":
                                    estado_i_ap = "Pagado"
                                    pend_i_ap   = 0.0
                                elif pend_i_ap <= 0:
                                    estado_i_ap = "Pagado"
                                else:
                                    estado_i_ap = "Pendiente"

                                fecha_str_ap = str(row.get("fecha_factura", "") or "").strip()
                                fecha_obj_ap = None
                                if fecha_str_ap and fecha_str_ap.lower() not in ["x emitir", "nan", "nat", ""]:
                                    try:
                                        ts_ap = pd.to_datetime(fecha_str_ap, dayfirst=True)
                                        if not pd.isna(ts_ap):
                                            fecha_obj_ap = ts_ap.date()
                                    except Exception:
                                        pass

                                fvto_i_ap = None
                                fvto_raw_ap = row.get("fecha_vto_col", None)
                                if fvto_raw_ap is not None:
                                    try:
                                        ts_v_ap = pd.to_datetime(str(fvto_raw_ap), dayfirst=True)
                                        if not pd.isna(ts_v_ap):
                                            fvto_i_ap = ts_v_ap.date()
                                    except Exception:
                                        pass
                                if fvto_i_ap is None:
                                    dias_raw_ap = row.get("dias_vto_col", None)
                                    if dias_raw_ap is not None and str(dias_raw_ap).strip() not in ["", "nan", "NaT"]:
                                        try:
                                            ts_d_ap = pd.to_datetime(str(dias_raw_ap), dayfirst=True)
                                            if not pd.isna(ts_d_ap):
                                                fvto_i_ap = ts_d_ap.date()
                                        except Exception:
                                            pass
                                        if fvto_i_ap is None and fecha_obj_ap:
                                            try:
                                                dias_int_ap = int(float(str(dias_raw_ap).strip()))
                                                fvto_i_ap = fecha_obj_ap + timedelta(days=dias_int_ap)
                                            except Exception:
                                                pass

                                autorizac_i = str(row.get("autorizacion", "No") or "No").strip()
                                autorizac_i = "Sí" if autorizac_i.lower() in ["sí", "si", "yes", "s", "1", "true"] else "No"

                                new_row_ap = {
                                    "id":             _next_id(ap_df_imp),
                                    "proveedor":      str(row.get("proveedor", "") or "").strip(),
                                    "nro_factura":    str(row.get("nro_factura", "") or "").strip(),
                                    "categoria":      str(row.get("categoria", "Otros") or "Otros").strip(),
                                    "fecha_factura":  str(fecha_obj_ap) if fecha_obj_ap else "",
                                    "dias_vto":       str(fvto_i_ap) if fvto_i_ap else "",
                                    "fecha_vto":      str(fvto_i_ap) if fvto_i_ap else "",
                                    "fecha_pago_real": "",
                                    "base_imponible": base_i_ap,
                                    "pct_iva":        f"{int(pct_pct_ap)}%",
                                    "iva":            iva_i_ap,
                                    "aranceles":      aranceles_i,
                                    "total":          total_i_ap,
                                    "pagado":         pagado_i,
                                    "pendiente":      pend_i_ap,
                                    "autorizacion":   autorizac_i,
                                    "estado":         estado_i_ap,
                                    "notas":          str(row.get("notas", "") or "").strip(),
                                }
                                ap_df_imp = pd.concat([ap_df_imp, pd.DataFrame([new_row_ap])], ignore_index=True)
                                imported_ap.append(idx)
                            except Exception as ex:
                                skipped_ap.append((idx, str(ex)))
                        if imported_ap:
                            save_ap(ap_df_imp)
                            msg_ap = f"{len(imported_ap)} factura(s) importada(s)."
                            if skipped_ap:
                                msg_ap += f" {len(skipped_ap)} fila(s) omitida(s)."
                            st.session_state["ap_import_msg"] = ("ok", msg_ap)
                        else:
                            st.session_state["ap_import_msg"] = ("err", skipped_ap)
                        st.rerun()

                    if "ap_import_msg" in st.session_state:
                        kind_ap, payload_ap = st.session_state.pop("ap_import_msg")
                        if kind_ap == "ok":
                            st.success(payload_ap)
                        else:
                            st.error(f"No se pudo importar ninguna fila. Detalles: {payload_ap}")
            except Exception as e:
                st.error(f"Error leyendo el archivo: {e}")

    # Editar factura AP
    if not ap_df.empty:
        with st.expander("✏️ Editar factura existente"):
            ap_df_edit = load_ap()
            ids_ap = ap_df_edit["id"].tolist()
            id_labels_ap = [f"ID {r['id']} — {r['proveedor']} · {r.get('nro_factura','')}" for _, r in ap_df_edit.iterrows()]
            sel_idx_ap = st.selectbox("Factura", range(len(ids_ap)), format_func=lambda i: id_labels_ap[i], key="ap_edit_id")
            sel_id_ap  = ids_ap[sel_idx_ap]
            row_ap     = ap_df_edit[ap_df_edit["id"] == sel_id_ap].iloc[0]
            ec1p, ec2p, ec3p, ec4p = st.columns(4)
            new_pagado_ap  = ec1p.number_input("Pagado (€)", value=float(row_ap["pagado"]),
                                                min_value=0.0, key="ap_pagado_edit")
            new_estado_ap  = ec2p.selectbox("Estado", AP_ESTADOS,
                                             index=AP_ESTADOS.index(row_ap["estado"]) if row_ap["estado"] in AP_ESTADOS else 0,
                                             key="ap_estado_edit")
            new_fecha_p_ap = ec3p.date_input("Fecha pago real", value=today, key="ap_fecha_pago")
            new_notas_ap   = ec4p.text_input("Notas", value=str(row_ap["notas"] or ""), key="ap_notas_edit")
            cb1p, cb2p = st.columns(2)
            if cb1p.button("Guardar", key="ap_save"):
                ap_df_edit.loc[ap_df_edit["id"] == sel_id_ap, "pagado"]          = new_pagado_ap
                ap_df_edit.loc[ap_df_edit["id"] == sel_id_ap, "pendiente"]       = round(float(row_ap["total"]) - new_pagado_ap, 2)
                ap_df_edit.loc[ap_df_edit["id"] == sel_id_ap, "estado"]          = new_estado_ap
                ap_df_edit.loc[ap_df_edit["id"] == sel_id_ap, "fecha_pago_real"] = str(new_fecha_p_ap)
                ap_df_edit.loc[ap_df_edit["id"] == sel_id_ap, "notas"]           = new_notas_ap
                save_ap(ap_df_edit)
                st.success("Actualizado.")
                st.rerun()
            if cb2p.button("Eliminar", key="ap_del"):
                ap_df_edit = ap_df_edit[ap_df_edit["id"] != sel_id_ap]
                save_ap(ap_df_edit)
                st.success("Eliminado.")
                st.rerun()

    # Borrar todos AP
    with st.expander("Borrar TODOS los datos de Pagos"):
        st.warning("Esta acción elimina todas las facturas de proveedores. No se puede deshacer.")
        if st.button("Confirmar borrado completo de Pagos", key="ap_clear_all"):
            save_ap(pd.DataFrame(columns=load_ap().columns))
            st.success("Datos de Pagos eliminados.")
            st.rerun()
