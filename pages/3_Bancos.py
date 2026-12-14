"""
Página: Bancos — Conciliación de cuentas corrientes
"""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import io
from datetime import date

st.set_page_config(page_title="ARRELS · Bancos", page_icon="💼", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, fmt_eur, alert
from utils.data   import (load_bank, save_bank, _next_id, BANK_CUENTAS)

inject_css()
sidebar_logo()

# ── SIDEBAR ───────────────────────────────────────────────────────────────────
bank_df_sb = load_bank()
st.sidebar.markdown("### Cuentas")
if not bank_df_sb.empty:
    for cuenta in bank_df_sb["cuenta"].unique():
        sub = bank_df_sb[bank_df_sb["cuenta"] == cuenta]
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

page_header("🏦", "Bancos — Conciliación de cuentas",
            subtitle="Importa los extractos bancarios y consulta el saldo de cada cuenta")

bank_df = load_bank()
today   = date.today()

# ── ACCOUNT BALANCE CARDS ─────────────────────────────────────────────────────
cols_cuentas = st.columns(len(BANK_CUENTAS))
for i, cuenta in enumerate(BANK_CUENTAS):
    sub = bank_df[bank_df["cuenta"] == cuenta] if not bank_df.empty else pd.DataFrame()
    if not sub.empty:
        last_saldo = float(sub.sort_values("fecha").iloc[-1]["saldo"])
        last_fecha = sub.sort_values("fecha").iloc[-1]["fecha"]
        cols_cuentas[i].metric(
            f"{cuenta}",
            fmt_eur(last_saldo),
            help=f"Saldo del último movimiento importado ({last_fecha})"
        )
    else:
        cols_cuentas[i].metric(f"{cuenta}", "Sin datos",
                               help="Importa un extracto para ver el saldo")

st.markdown("---")

# ── ENTRADA MANUAL ────────────────────────────────────────────────────────────
with st.expander("➕  Añadir movimiento manualmente"):
    with st.form("nuevo_movimiento", clear_on_submit=True):
        r1c1, r1c2, r1c3 = st.columns([2, 2, 3])
        cuenta_m   = r1c1.selectbox("Cuenta *", BANK_CUENTAS, key="bank_m_cuenta")
        fecha_m    = r1c2.date_input("Fecha *", value=today, key="bank_m_fecha")
        concepto_m = r1c3.text_input("Concepto *", placeholder="Descripción del movimiento")

        r2c1, r2c2, r2c3, r2c4 = st.columns([2, 2, 2, 2])
        categoria_m = r2c1.text_input("Categoría", placeholder="Nóminas, Alquiler…")
        entrada_m   = r2c2.number_input("Entrada (+) €", min_value=0.0, step=100.0, value=0.0)
        salida_m    = r2c3.number_input("Salida (-)  €", min_value=0.0, step=100.0, value=0.0)
        saldo_m     = r2c4.number_input("Saldo €", step=100.0, value=0.0)

        if st.form_submit_button("Guardar movimiento", use_container_width=True):
            if not concepto_m.strip():
                st.error("El concepto es obligatorio.")
            else:
                bank_df2 = load_bank()
                new_row_b = {
                    "id":        _next_id(bank_df2),
                    "cuenta":    cuenta_m,
                    "fecha":     str(fecha_m),
                    "concepto":  concepto_m.strip(),
                    "categoria": categoria_m.strip(),
                    "entrada":   entrada_m,
                    "salida":    salida_m,
                    "saldo":     saldo_m,
                }
                bank_df2 = pd.concat([bank_df2, pd.DataFrame([new_row_b])], ignore_index=True)
                save_bank(bank_df2)
                st.success(f"Movimiento guardado en {cuenta_m}.")
                st.rerun()

# ── IMPORTAR EXTRACTO ─────────────────────────────────────────────────────────
section_title("Importar extracto bancario")

col_sel, col_info = st.columns([2, 3])
cuenta_sel = col_sel.selectbox("Cuenta bancaria", BANK_CUENTAS, key="bank_cuenta_sel")
col_info.info(
    "El Excel del banco debe tener exactamente estas columnas: "
    "**Fecha · Concepto · Categoría · Entrada (+) · Salida (-) · Saldo**"
)

uploaded_b = st.file_uploader(
    f"Sube el extracto de {cuenta_sel} (.xlsx)", type=["xlsx", "xls"], key="bank_upload"
)

if uploaded_b:
    try:
        df_raw = pd.read_excel(uploaded_b)
        df_raw.columns = df_raw.columns.str.strip()

        col_map_candidates = {
            "fecha":     ["Fecha", "FECHA", "fecha"],
            "concepto":  ["Concepto", "CONCEPTO", "concepto", "Descripción", "Descripcion"],
            "categoria": ["Categoría", "Categoria", "CATEGORÍA", "categoria", "Category"],
            "entrada":   ["Entrada (+)", "Entrada", "entrada", "Haber", "Crédito"],
            "salida":    ["Salida (-)", "Salida", "salida", "Debe", "Débito"],
            "saldo":     ["Saldo", "SALDO", "saldo", "Balance"],
        }
        mapped = {}
        for field, candidates in col_map_candidates.items():
            for c in candidates:
                if c in df_raw.columns:
                    mapped[c] = field
                    break

        df_import_b = df_raw.rename(columns=mapped)
        required_b  = ["fecha", "concepto", "saldo"]
        missing_b   = [c for c in required_b if c not in df_import_b.columns]

        if missing_b:
            st.error(f"No encuentro las columnas: {missing_b}. ¿El archivo tiene el formato correcto?")
            st.write("Columnas detectadas:", list(df_raw.columns))
        else:
            for num_col in ["entrada", "salida", "saldo"]:
                if num_col in df_import_b.columns:
                    df_import_b[num_col] = (
                        df_import_b[num_col].astype(str)
                        .str.replace(".", "", regex=False)
                        .str.replace(",", ".", regex=False)
                        .str.replace("[^0-9.\\-]", "", regex=True)
                    )
                    df_import_b[num_col] = pd.to_numeric(df_import_b[num_col], errors="coerce").fillna(0.0)
                else:
                    df_import_b[num_col] = 0.0

            if "categoria" not in df_import_b.columns:
                df_import_b["categoria"] = ""

            df_import_b = df_import_b.dropna(subset=["fecha"])
            df_import_b = df_import_b[df_import_b["saldo"] != 0]

            st.markdown(f"**{len(df_import_b)} movimientos encontrados — previsualización:**")
            st.dataframe(
                df_import_b[["fecha", "concepto", "categoria", "entrada", "salida", "saldo"]].head(20),
                use_container_width=True
            )
            if len(df_import_b) > 20:
                st.caption(f"Mostrando los primeros 20 de {len(df_import_b)} movimientos.")

            modo = st.radio(
                "¿Qué quieres hacer con los movimientos existentes de esta cuenta?",
                ["Añadir sin duplicar (recomendado)", "Reemplazar todo"],
                horizontal=True, key="bank_import_mode"
            )

            if st.button("Confirmar importación", key="bank_import_confirm"):
                existing = load_bank()

                if modo == "Reemplazar todo" or existing.empty:
                    if not existing.empty:
                        existing = existing[existing["cuenta"] != cuenta_sel]
                else:
                    existing = existing.copy()

                new_rows_b = []
                next_id_b  = int(_next_id(existing)) if not existing.empty else 1

                dup_keys = set()
                if not existing.empty and modo != "Reemplazar todo":
                    sub_ex = existing[existing["cuenta"] == cuenta_sel]
                    for _, r in sub_ex.iterrows():
                        dup_keys.add((str(r["fecha"]), str(r["concepto"]), str(r["saldo"])))

                skipped_b = 0
                for _, row in df_import_b.iterrows():
                    fecha_str_b = str(row["fecha"])
                    try:
                        fecha_str_b = pd.to_datetime(fecha_str_b, dayfirst=True).strftime("%Y-%m-%d")
                    except Exception:
                        pass
                    key_b = (fecha_str_b, str(row.get("concepto", "")), str(row.get("saldo", "")))
                    if key_b in dup_keys:
                        skipped_b += 1
                        continue
                    new_rows_b.append({
                        "id":        str(next_id_b),
                        "cuenta":    cuenta_sel,
                        "fecha":     fecha_str_b,
                        "concepto":  str(row.get("concepto", "")).strip(),
                        "categoria": str(row.get("categoria", "")).strip(),
                        "entrada":   float(row.get("entrada", 0)),
                        "salida":    float(row.get("salida",  0)),
                        "saldo":     float(row.get("saldo",   0)),
                    })
                    next_id_b += 1

                if new_rows_b:
                    combined_b = pd.concat(
                        [existing, pd.DataFrame(new_rows_b)], ignore_index=True
                    )
                    save_bank(combined_b)
                    st.success(f"{len(new_rows_b)} movimientos importados correctamente."
                               + (f" ({skipped_b} duplicados omitidos)" if skipped_b else ""))
                else:
                    st.info("No hay movimientos nuevos que añadir (todos son duplicados).")
                st.rerun()

    except Exception as e:
        st.error(f"Error leyendo el archivo: {e}")

# ── TABLA DE MOVIMIENTOS ──────────────────────────────────────────────────────
st.markdown("---")
section_title("Movimientos importados")

if bank_df.empty:
    st.info("Aún no hay movimientos importados. Usa el importador de arriba.")
else:
    fc1, fc2, fc3 = st.columns([2, 2, 2])
    filtro_cuenta_b = fc1.multiselect("Cuenta", BANK_CUENTAS, default=[], key="bank_cuenta_f")
    filtro_desde_b  = fc2.date_input("Desde", value=date(today.year, 1, 1))
    filtro_hasta_b  = fc3.date_input("Hasta", value=today)

    df_view_b = bank_df.copy()
    if filtro_cuenta_b:
        df_view_b = df_view_b[df_view_b["cuenta"].isin(filtro_cuenta_b)]

    def parse_d_b(v):
        try:
            ts = pd.to_datetime(v)
            return None if pd.isna(ts) else ts.date()
        except Exception:
            return None

    df_view_b["_fecha_d"] = df_view_b["fecha"].apply(parse_d_b)
    df_view_b = df_view_b[
        df_view_b["_fecha_d"].apply(lambda d: (filtro_desde_b <= d <= filtro_hasta_b) if d else False)
    ]
    df_view_b = df_view_b.drop(columns=["_fecha_d", "id"])
    df_view_b = df_view_b.sort_values("fecha", ascending=False)

    def _fmt_bk(v):
        try:
            ts = pd.to_datetime(v)
            return ts.strftime("%d/%m/%y") if not pd.isna(ts) else ""
        except Exception:
            return ""

    df_show_b = df_view_b.copy()
    df_show_b["fecha"] = df_show_b["fecha"].apply(_fmt_bk)
    df_show_b = df_show_b.rename(columns={
        "cuenta": "Cuenta", "fecha": "Fecha", "concepto": "Concepto",
        "categoria": "Categoría", "entrada": "Entrada (+)", "salida": "Salida (-)", "saldo": "Saldo"
    })

    def row_color_b(row):
        if row["Entrada (+)"] > 0: return ["background-color:#F0FFF4"] * len(row)
        if row["Salida (-)"] > 0:  return ["background-color:#FFF5F5"] * len(row)
        return [""] * len(row)

    styled_b = df_show_b.style.apply(row_color_b, axis=1).format({
        "Entrada (+)": lambda x: fmt_eur(x) if x and x != 0 else "",
        "Salida (-)":  lambda x: fmt_eur(x) if x and x != 0 else "",
        "Saldo":       lambda x: fmt_eur(x) if isinstance(x, (int, float)) else x,
    })
    st.dataframe(styled_b, use_container_width=True, height=420, hide_index=True)
    st.caption(f"{len(df_view_b)} movimientos · "
               f"Total entradas: **{fmt_eur(df_view_b['entrada'].sum())}** · "
               f"Total salidas: **{fmt_eur(df_view_b['salida'].sum())}**")

    buf_bk = io.BytesIO()
    with pd.ExcelWriter(buf_bk, engine="openpyxl") as w:
        df_show_b.to_excel(w, index=False, sheet_name="Bancos")
    st.download_button("⬇️  Descargar Excel", data=buf_bk.getvalue(),
                       file_name="bancos.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    with st.expander("Eliminar movimientos de una cuenta"):
        cuenta_del = st.selectbox("Cuenta a eliminar", BANK_CUENTAS, key="bank_del_cuenta")
        if st.button("Eliminar extracto completo", type="secondary", key="bank_del_btn"):
            bank_df3 = load_bank()
            bank_df3 = bank_df3[bank_df3["cuenta"] != cuenta_del]
            save_bank(bank_df3)
            st.success(f"Movimientos de {cuenta_del} eliminados.")
            st.rerun()

# ── BORRAR TODOS LOS DATOS ────────────────────────────────────────────────────
st.markdown("---")
with st.expander("Borrar TODOS los movimientos bancarios"):
    st.warning("Esta acción elimina todos los movimientos de todas las cuentas. No se puede deshacer.")
    if st.button("Confirmar borrado completo", key="bank_clear_all"):
        save_bank(pd.DataFrame(columns=load_bank().columns))
        st.success("Todos los movimientos bancarios eliminados.")
        st.rerun()
