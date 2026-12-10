"""
Página: Cobros (AR — Accounts Receivable)
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import io
from datetime import date

st.set_page_config(page_title="Cobros · ARRELS", page_icon="📥", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, alert, fmt_eur
from utils.data   import (load_ar, save_ar, add_ar_row, calc_fecha_vto,
                           _next_id, AR_CATEGORIAS, AR_DIAS_VTO, AR_IVA, AR_ESTADOS)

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

page_header("📥", "Cobros — Cuentas por Cobrar (AR)",
            subtitle="Registra aquí las facturas emitidas a clientes")

# ── HELPERS ───────────────────────────────────────────────────────────────────
ar_df = load_ar()
today = date.today()

def parse_d(v):
    try:
        ts = pd.to_datetime(v)
        return None if pd.isna(ts) else ts.date()
    except: return None

def fmt_date(v):
    d = parse_d(v)
    return d.strftime("%d/%m/%y") if d else ""

# ── SUMMARY METRICS ───────────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
pend  = ar_df.loc[ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"]),"pendiente"].sum() if not ar_df.empty else 0
venc  = ar_df.loc[
    ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"]) &
    pd.to_datetime(ar_df["fecha_vto"], errors="coerce").lt(pd.Timestamp(today)),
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

    r1c1, r1c2, r1c3, r1c4 = st.columns([3, 2, 2, 2])
    cliente    = r1c1.text_input("Cliente *", placeholder="Nombre del cliente o tienda")
    nro_fac    = r1c2.text_input("Nº Factura", placeholder="FAC-2026-001")
    fecha_fac  = r1c3.date_input("Fecha factura *", value=today)
    categoria  = r1c4.selectbox("Categoría *", AR_CATEGORIAS)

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
            st.success(f"Factura de {cliente} por {fmt_eur(total_v)} guardada correctamente.")
            st.rerun()

# ── TABLA DE FACTURAS ─────────────────────────────────────────────────────────
ar_df = load_ar()

section_title("📋  Facturas registradas")

# Filtros — sin selección por defecto (muestra todo)
fc1, fc2, fc3 = st.columns([2, 2, 2])
filtro_estado = fc1.multiselect("Estado", AR_ESTADOS, default=[])
filtro_cat    = fc2.multiselect("Categoría", AR_CATEGORIAS, default=[])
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

    # Format display — fechas DD/MM/AA, ID visible
    df_show = df_view[["id","cliente","nro_factura","categoria","fecha_factura","fecha_vto",
                         "base_imponible","pct_iva","iva","total","cobrado","pendiente","estado","notas"]].copy()
    df_show["fecha_factura"] = df_show["fecha_factura"].apply(fmt_date)
    df_show["fecha_vto"]     = df_show["fecha_vto"].apply(fmt_date)
    df_show.columns = ["ID","Cliente","Nº Factura","Categoría","Fecha Fact.","Fecha Vto.",
                        "Base €","IVA %","IVA €","Total €","Cobrado €","Pendiente €","Estado","Notas"]

    def row_color(row):
        if row["Estado"] == "Cobrado":              return ["background-color:#F0FFF4"]*len(row)
        if row["Estado"] == "Parcialmente cobrado": return ["background-color:#FFFDE7"]*len(row)
        fvto = parse_d(row["Fecha Vto."])
        if fvto is not None and fvto < today:       return ["background-color:#FFF0F0"]*len(row)
        return [""]*len(row)

    styled = df_show.style.apply(row_color, axis=1).format({
        "Base €":      lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        "IVA €":       lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        "Total €":     lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        "Cobrado €":   lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
        "Pendiente €": lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
    })
    st.dataframe(styled, use_container_width=True, height=400, hide_index=True)
    st.caption(f"{len(df_view)} factura(s) · Pendiente total: **{fmt_eur(df_view['pendiente'].sum())}**")

    # ── Descarga XLS ──────────────────────────────────────────────────────────
    buf_xls = io.BytesIO()
    with pd.ExcelWriter(buf_xls, engine="openpyxl") as writer:
        df_show.to_excel(writer, index=False, sheet_name="Cobros")
    st.download_button("⬇️  Descargar Excel", data=buf_xls.getvalue(),
                       file_name="cobros.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # ── EDIT / DELETE ──────────────────────────────────────────────────────────
    with st.expander("✏️  Editar o eliminar una factura"):
        st.markdown("Selecciona el **ID** de la factura (visible en la columna ID de la tabla).")
        ids = ar_df["id"].tolist()
        id_labels = [f"ID {r['id']} — {r['cliente']} · {r.get('nro_factura','')}" for _, r in ar_df.iterrows()]
        sel_idx = st.selectbox("Factura", range(len(ids)), format_func=lambda i: id_labels[i], key="ar_edit_id")
        sel_id  = ids[sel_idx]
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

# ── BORRAR TODOS LOS DATOS ────────────────────────────────────────────────────
st.markdown("---")
with st.expander("🗑️  Borrar TODOS los datos de Cobros"):
    st.warning("⚠️ Esta acción elimina **todas** las facturas de cobro. No se puede deshacer.")
    if st.button("Confirmar borrado completo", key="ar_clear_all"):
        save_ar(pd.DataFrame(columns=load_ar().columns))
        st.success("Datos de Cobros eliminados correctamente.")
        st.rerun()

# ── IMPORTAR DESDE EXCEL ──────────────────────────────────────────────────────
st.markdown("---")
with st.expander("📂  Importar múltiples facturas desde Excel"):
    st.markdown("**Paso 1** — Descarga la plantilla, rellénala y guárdala.")

    template = pd.DataFrame(columns=[
        "Cliente", "Nº Factura", "Categoría", "Fecha Factura (DD/MM/AAAA)",
        "Días Vencimiento", "Base Imponible (€)", "% IVA", "Ya Cobrado (€)", "Notas"
    ])
    template.loc[0] = [
        "Tienda Ejemplo", "FAC-2026-001", "Wholesale cash-in", "01/12/2026",
        "30", "5000", "21%", "0", "Pago confirmado"
    ]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        template.to_excel(writer, index=False, sheet_name="Cobros")
    st.download_button(
        label="⬇️  Descargar plantilla de cobros",
        data=buf.getvalue(),
        file_name="plantilla_cobros.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    st.markdown("**Paso 2** — Sube el archivo relleno.")
    uploaded = st.file_uploader("Selecciona el Excel", type=["xlsx","xls"], key="ar_upload")

    if uploaded:
        try:
            df_import = pd.read_excel(uploaded)
            df_import.columns = df_import.columns.str.strip()

            col_map = {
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
            df_import = df_import.rename(columns=col_map)
            required = ["cliente","base_imponible"]
            missing  = [c for c in required if c not in df_import.columns]
            if missing:
                st.error(f"Faltan columnas: {missing}. Usa la plantilla.")
            else:
                show_cols = [c for c in ["cliente","nro_factura","categoria","fecha_factura","base_imponible","pct_iva"] if c in df_import.columns]
                st.markdown(f"**{len(df_import)} facturas encontradas — previsualización:**")
                st.dataframe(df_import[show_cols], use_container_width=True)

                if st.button("✅  Confirmar importación", key="ar_import_confirm"):
                    ar_df  = load_ar()
                    imported, skipped_rows = [], []
                    for idx, row in df_import.iterrows():
                        try:
                            pct_raw = row.get("pct_iva", "21%")
                            try:
                                pct_num_raw = float(str(pct_raw).replace("%","").strip())
                            except (ValueError, TypeError):
                                pct_num_raw = 21.0
                            if pct_num_raw < 1:
                                pct_pct = round(pct_num_raw * 100, 2)
                                pct_num = pct_num_raw
                            else:
                                pct_pct = pct_num_raw
                                pct_num = pct_num_raw / 100

                            base = float(row.get("base_imponible", 0) or 0)
                            try:
                                cobrado = float(row.get("cobrado", 0) or 0)
                            except (ValueError, TypeError):
                                cobrado = 0.0
                            iva_v   = round(base * pct_num, 2)
                            total_v = round(base + iva_v, 2)
                            pend_v  = max(0.0, round(total_v - cobrado, 2))
                            estado_v = "Cobrado" if pend_v <= 0 else ("Parcialmente cobrado" if cobrado > 0 else "Pendiente")

                            fecha_str = str(row.get("fecha_factura","") or "").strip()
                            fecha_obj = None
                            if fecha_str and fecha_str.lower() not in ["x emitir","nan","nat",""]:
                                try:
                                    ts = pd.to_datetime(fecha_str, dayfirst=True)
                                    if not pd.isna(ts): fecha_obj = ts.date()
                                except: pass

                            dias_vto_v = str(row.get("dias_vto","30") or "30").strip()
                            fvto = calc_fecha_vto(fecha_obj, dias_vto_v) if fecha_obj else None

                            new_row = {
                                "id":             _next_id(ar_df),
                                "cliente":        str(row.get("cliente","") or "").strip(),
                                "nro_factura":    str(row.get("nro_factura","") or "").strip(),
                                "categoria":      str(row.get("categoria","Otros") or "Otros").strip(),
                                "fecha_factura":  str(fecha_obj) if fecha_obj else "",
                                "dias_vto":       dias_vto_v,
                                "fecha_vto":      str(fvto) if fvto else "",
                                "base_imponible": base,
                                "pct_iva":        f"{int(pct_pct)}%",
                                "iva":            iva_v,
                                "total":          total_v,
                                "cobrado":        cobrado,
                                "pendiente":      pend_v,
                                "estado":         estado_v,
                                "notas":          str(row.get("notas","") or "").strip(),
                            }
                            ar_df = pd.concat([ar_df, pd.DataFrame([new_row])], ignore_index=True)
                            imported.append(idx)
                        except Exception as ex:
                            skipped_rows.append((idx, str(ex)))
                    if imported:
                        save_ar(ar_df)
                        msg = f"✅ {len(imported)} factura(s) importada(s)."
                        if skipped_rows: msg += f" ⚠️ {len(skipped_rows)} omitida(s)."
                        st.session_state["ar_import_msg"] = ("ok", msg)
                    else:
                        st.session_state["ar_import_msg"] = ("err", skipped_rows)
                    st.rerun()

                if "ar_import_msg" in st.session_state:
                    kind, payload = st.session_state.pop("ar_import_msg")
                    if kind == "ok":
                        st.success(payload)
                    else:
                        st.error(f"No se pudo importar ninguna fila. Detalles: {payload}")
        except Exception as e:
            st.error(f"Error leyendo el archivo: {e}")
