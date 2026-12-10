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

    r2c1, r2c2, r2c3, r2c4 = st.columns([2, 2, 2, 2])
    dias_vto   = r2c1.selectbox("Días de vencimiento *", AP_DIAS_VTO)
    base       = r2c2.number_input("Base imponible (€) *", min_value=0.0, step=100.0)
    pct_iva    = r2c3.selectbox("% IVA", AP_IVA)
    autorizac  = r2c4.selectbox("Autorización", AP_AUTORIZACION)

    r3c1, r3c2, r3c3 = st.columns([2, 2, 4])
    aranceles_v = r3c1.number_input("Aranceles (€)", min_value=0.0, step=10.0, value=0.0,
                                     help="Gastos de aduana / Fedex — se suman al total después del IVA")
    pagado_v   = r3c2.number_input("Ya pagado (€)", min_value=0.0, step=100.0, value=0.0)
    notas      = r3c3.text_input("Notas", placeholder="Opcional — condición de pago, departamento…")

    submitted = st.form_submit_button("✅  Guardar factura", use_container_width=True)

    if submitted:
        if not proveedor.strip():
            st.error("El nombre del proveedor es obligatorio.")
        elif base <= 0:
            st.error("La base imponible debe ser mayor que 0.")
        else:
            pct_num  = float(pct_iva.replace("%","")) / 100
            iva_v    = round(base * pct_num, 2)
            total_v  = round(base + iva_v + aranceles_v, 2)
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
                "aranceles":      aranceles_v,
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
filtro_estado = fc1.multiselect("Estado", AP_ESTADOS, default=[])
filtro_cat    = fc2.multiselect("Categoría", AP_CATEGORIAS, default=[])
filtro_txt    = fc3.text_input("Buscar proveedor", placeholder="Escribe para filtrar…")

if ap_df.empty:
    st.info("Aún no hay facturas registradas.")
else:
    df_view = ap_df.copy()
    if filtro_estado: df_view = df_view[df_view["estado"].isin(filtro_estado)]
    if filtro_cat:    df_view = df_view[df_view["categoria"].isin(filtro_cat)]
    if filtro_txt.strip():
        df_view = df_view[df_view["proveedor"].str.contains(filtro_txt.strip(), case=False, na=False)]

    def fmt_date(v):
        try:
            ts = pd.to_datetime(v)
            return ts.strftime("%d/%m/%y") if not pd.isna(ts) else ""
        except: return ""

    df_show = df_view[["id","proveedor","nro_factura","categoria","fecha_factura",
                         "fecha_vto","base_imponible","iva","aranceles","total","pagado","pendiente","autorizacion","estado","notas"]].copy()
    df_show["fecha_factura"] = df_show["fecha_factura"].apply(fmt_date)
    df_show["fecha_vto"]     = df_show["fecha_vto"].apply(fmt_date)
    df_show.columns = ["ID","Proveedor","Nº Factura","Categoría","Fecha Fact.",
                        "Fecha Vto.","Base €","IVA €","Aranceles €","Total €","Pagado €","Pendiente €","Autorizado","Estado","Notas"]

    def row_color(row):
        if row["Estado"] == "Pagado":    return ["background-color:#F0FFF4"]*len(row)
        if row["Estado"] == "Cancelado": return ["background-color:#F5F5F5"]*len(row)
        fvto = parse_d(row["Fecha Vto."])
        if fvto is not None and fvto < today: return ["background-color:#FFF0F0"]*len(row)
        return [""]*len(row)

    styled = df_show.style.apply(row_color, axis=1).format({
        "Base €":      lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
        "IVA €":       lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
        "Aranceles €": lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
        "Total €":     lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
        "Pagado €":    lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
        "Pendiente €": lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
    })
    st.dataframe(styled, use_container_width=True, height=380, hide_index=True)
    st.caption(f"{len(df_view)} factura(s) · Pendiente total: **{fmt_eur(df_view['pendiente'].sum())}**")

    # ── Descarga XLS ──────────────────────────────────────────────────────────
    buf_xls = io.BytesIO()
    with pd.ExcelWriter(buf_xls, engine="openpyxl") as writer:
        df_show.to_excel(writer, index=False, sheet_name="Pagos")
    st.download_button("⬇️  Descargar Excel", data=buf_xls.getvalue(),
                       file_name="pagos.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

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
        st.markdown("Selecciona el **ID** de la factura (visible en la columna ID de la tabla).")
        ids    = ap_df["id"].tolist()
        id_labels = [f"ID {r['id']} — {r['proveedor']} · {r.get('nro_factura','')}" for _, r in ap_df.iterrows()]
        sel_idx = st.selectbox("Factura", range(len(ids)), format_func=lambda i: id_labels[i], key="ap_edit_id")
        sel_id  = ids[sel_idx]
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

# ── BORRAR TODOS LOS DATOS ────────────────────────────────────────────────────
st.markdown("---")
with st.expander("🗑️  Borrar TODOS los datos de Pagos"):
    st.warning("⚠️ Esta acción elimina **todas** las facturas de proveedores. No se puede deshacer.")
    if st.button("Confirmar borrado completo", key="ap_clear_all"):
        save_ap(pd.DataFrame(columns=load_ap().columns))
        st.success("Datos de Pagos eliminados correctamente.")
        st.rerun()

# ── IMPORTAR DESDE EXCEL ──────────────────────────────────────────────────────
st.markdown("---")
with st.expander("📂  Importar múltiples facturas desde Excel"):
    st.markdown("**Paso 1** — Descarga la plantilla, rellénala y guárdala.")
    st.info("💡 **Columnas clave:**\n"
            "- **% IVA**: escribe `21%` o el decimal `0.21` — ambos funcionan\n"
            "- **Fecha Vencimiento (opcional)**: si conoces la fecha exacta de vencimiento, ponla aquí; si no, deja vacío\n"
            "- **Ya Pagado (€)**: importe ya abonado (0 si está pendiente)\n"
            "- **Estado**: `Pendiente` o `Pagado`")

    template = pd.DataFrame(columns=[
        "Proveedor", "Nº Factura", "Categoría", "Fecha Factura (DD/MM/AAAA)",
        "Fecha Vencimiento (DD/MM/AAAA)", "Base Imponible (€)", "% IVA",
        "Aranceles (€)", "Ya Pagado (€)", "Estado (Pendiente/Pagado)", "Autorización (Sí/No)", "Notas"
    ])
    template.loc[0] = [
        "Proveedor Ejemplo", "FAC-2026-001", "Producción Textil", "01/12/2026",
        "31/01/2027", "3000", "21%", "0", "0", "Pendiente", "Sí", "Pago 60 días"
    ]
    template.loc[1] = [
        "FedEx", "FAC-2026-002", "Logística", "15/11/2026",
        "15/12/2026", "500", "21%", "120", "0", "Pendiente", "Sí", "Incluye aranceles aduana"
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
            df_import = df_import.rename(columns=col_map)
            required = ["proveedor","base_imponible"]
            missing  = [c for c in required if c not in df_import.columns]
            if missing:
                st.error(f"Faltan columnas: {missing}. Usa la plantilla.")
            else:
                st.markdown(f"**{len(df_import)} facturas encontradas — previsualización:**")
                show_cols = [c for c in ["proveedor","nro_factura","categoria","fecha_factura","base_imponible","pct_iva","estado_col"] if c in df_import.columns]
                st.dataframe(df_import[show_cols], use_container_width=True)

                if st.button("✅  Confirmar importación", key="ap_import_confirm"):
                    ap_df  = load_ap()
                    imported, skipped_rows = [], []
                    for idx, row in df_import.iterrows():
                        try:
                            # ── % IVA: acepta decimal (0.21) o porcentaje ("21%" / "21") ──
                            pct_raw = row.get("pct_iva", "21%")
                            try:
                                pct_num_raw = float(str(pct_raw).replace("%","").strip())
                            except (ValueError, TypeError):
                                pct_num_raw = 21.0
                            if pct_num_raw < 1:          # decimal → multiplicar
                                pct_pct = round(pct_num_raw * 100, 2)
                                pct_num = pct_num_raw
                            else:                        # ya es porcentaje
                                pct_pct = pct_num_raw
                                pct_num = pct_num_raw / 100

                            base = float(row.get("base_imponible", 0) or 0)
                            try:
                                pagado = float(row.get("pagado", 0) or 0)
                            except (ValueError, TypeError):
                                pagado = 0.0

                            try:
                                aranceles_v = float(row.get("aranceles_col", 0) or 0)
                            except (ValueError, TypeError):
                                aranceles_v = 0.0
                            iva_v   = round(base * pct_num, 2)
                            total_v = round(base + iva_v + aranceles_v, 2)
                            pend_v  = max(0.0, round(total_v - pagado, 2))

                            # ── Estado: de la columna o calculado ──
                            estado_raw = str(row.get("estado_col","") or "").strip().lower()
                            if estado_raw == "pagado":
                                estado_v = "Pagado"
                                pend_v   = 0.0
                            elif pend_v <= 0:
                                estado_v = "Pagado"
                            else:
                                estado_v = "Pendiente"

                            # ── Fecha factura: "x emitir" / vacío → "" ──
                            fecha_str = str(row.get("fecha_factura","") or "").strip()
                            fecha_obj = None
                            if fecha_str and fecha_str.lower() not in ["x emitir","nan","nat",""]:
                                try:
                                    ts = pd.to_datetime(fecha_str, dayfirst=True)
                                    if not pd.isna(ts):
                                        fecha_obj = ts.date()
                                except Exception:
                                    pass

                            # ── Fecha vencimiento: columna directa OR columna Días ──
                            fvto = None
                            # 1. Columna "Fecha Vencimiento" (nueva plantilla)
                            fvto_raw = row.get("fecha_vto_col", None)
                            if fvto_raw is not None:
                                try:
                                    ts_v = pd.to_datetime(str(fvto_raw), dayfirst=True)
                                    if not pd.isna(ts_v):
                                        fvto = ts_v.date()
                                except Exception:
                                    pass
                            # 2. Columna "Días Vencimiento" (legacy): si es fecha úsala, si es número calcula
                            if fvto is None:
                                dias_raw = row.get("dias_vto_col", None)
                                if dias_raw is not None and str(dias_raw).strip() not in ["", "nan", "NaT"]:
                                    try:
                                        ts_d = pd.to_datetime(str(dias_raw), dayfirst=True)
                                        if not pd.isna(ts_d):
                                            fvto = ts_d.date()  # era una fecha directa
                                    except Exception:
                                        pass
                                    if fvto is None and fecha_obj:
                                        try:
                                            dias_int = int(float(str(dias_raw).strip()))
                                            fvto = fecha_obj + timedelta(days=dias_int)
                                        except Exception:
                                            pass

                            dias_vto_lbl = str(fvto) if fvto else ""

                            autorizac = str(row.get("autorizacion","No") or "No").strip()
                            autorizac = "Sí" if autorizac.lower() in ["sí","si","yes","s","1","true"] else "No"

                            new_row = {
                                "id":             _next_id(ap_df),
                                "proveedor":      str(row.get("proveedor","") or "").strip(),
                                "nro_factura":    str(row.get("nro_factura","") or "").strip(),
                                "categoria":      str(row.get("categoria","Otros") or "Otros").strip(),
                                "fecha_factura":  str(fecha_obj) if fecha_obj else "",
                                "dias_vto":       dias_vto_lbl,
                                "fecha_vto":      str(fvto) if fvto else "",
                                "fecha_pago_real":"",
                                "base_imponible": base,
                                "pct_iva":        f"{int(pct_pct)}%",
                                "iva":            iva_v,
                                "aranceles":      aranceles_v,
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
                        msg = f"✅ {len(imported)} factura(s) importada(s)."
                        if skipped_rows:
                            msg += f" ⚠️ {len(skipped_rows)} fila(s) omitida(s): {skipped_rows[:3]}"
                        st.session_state["ap_import_msg"] = ("ok", msg)
                    else:
                        st.session_state["ap_import_msg"] = ("err", skipped_rows)
                    st.rerun()

                if "ap_import_msg" in st.session_state:
                    kind, payload = st.session_state.pop("ap_import_msg")
                    if kind == "ok":
                        st.success(payload)
                    else:
                        st.error(f"No se pudo importar ninguna fila. Detalles: {payload}")
        except Exception as e:
            st.error(f"Error leyendo el archivo: {e}")
