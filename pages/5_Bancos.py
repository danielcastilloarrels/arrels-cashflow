"""
Página: Bancos — Conciliación de cuentas corrientes
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import io
from datetime import date

st.set_page_config(page_title="Bancos · ARRELS", page_icon="🏦", layout="wide")

from utils.styles import inject_css, sidebar_logo, page_header, section_title, fmt_eur, alert
from utils.data   import (load_bank, save_bank, _next_id, BANK_CUENTAS)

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

page_header("🏦", "Bancos — Conciliación de cuentas",
            subtitle="Importa los extractos bancarios y consulta el saldo de cada cuenta")

bank_df = load_bank()
today   = date.today()

# ── KPIs por cuenta ───────────────────────────────────────────────────────────
cols = st.columns(len(BANK_CUENTAS))
for i, cuenta in enumerate(BANK_CUENTAS):
    sub = bank_df[bank_df["cuenta"] == cuenta] if not bank_df.empty else pd.DataFrame()
    if not sub.empty:
        last_saldo = float(sub.sort_values("fecha").iloc[-1]["saldo"])
        last_fecha = sub.sort_values("fecha").iloc[-1]["fecha"]
        cols[i].metric(f"💳 {cuenta}", fmt_eur(last_saldo),
                       help=f"Saldo del último movimiento importado ({last_fecha})")
    else:
        cols[i].metric(f"💳 {cuenta}", "Sin datos", help="Importa un extracto para ver el saldo")

st.markdown("---")

# ── ENTRADA MANUAL ────────────────────────────────────────────────────────────
section_title("➕  Añadir movimiento manualmente")

with st.form("nuevo_movimiento", clear_on_submit=True):
    r1c1, r1c2, r1c3 = st.columns([2, 2, 3])
    cuenta_m  = r1c1.selectbox("Cuenta *", BANK_CUENTAS, key="bank_m_cuenta")
    fecha_m   = r1c2.date_input("Fecha *", value=today, key="bank_m_fecha")
    concepto_m= r1c3.text_input("Concepto *", placeholder="Descripción del movimiento")

    r2c1, r2c2, r2c3, r2c4 = st.columns([2, 2, 2, 2])
    categoria_m = r2c1.text_input("Categoría", placeholder="Nóminas, Alquiler…")
    entrada_m   = r2c2.number_input("Entrada (+) €", min_value=0.0, step=100.0, value=0.0)
    salida_m    = r2c3.number_input("Salida (-)  €", min_value=0.0, step=100.0, value=0.0)
    saldo_m     = r2c4.number_input("Saldo €", step=100.0, value=0.0)

    if st.form_submit_button("✅  Guardar movimiento", use_container_width=True):
        if not concepto_m.strip():
            st.error("El concepto es obligatorio.")
        else:
            bank_df2 = load_bank()
            new_row = {
                "id":       _next_id(bank_df2),
                "cuenta":   cuenta_m,
                "fecha":    str(fecha_m),
                "concepto": concepto_m.strip(),
                "categoria":categoria_m.strip(),
                "entrada":  entrada_m,
                "salida":   salida_m,
                "saldo":    saldo_m,
            }
            bank_df2 = pd.concat([bank_df2, pd.DataFrame([new_row])], ignore_index=True)
            save_bank(bank_df2)
            st.success(f"Movimiento guardado en {cuenta_m}.")
            st.rerun()

st.markdown("---")

# ── IMPORTAR EXTRACTO ─────────────────────────────────────────────────────────
section_title("📂  Importar extracto bancario (Excel del banco)")

col_sel, col_info = st.columns([2, 3])
cuenta_sel = col_sel.selectbox("Cuenta bancaria", BANK_CUENTAS, key="bank_cuenta_sel")
col_info.info(
    "El Excel del banco debe tener exactamente estas columnas: "
    "**Fecha · Concepto · Categoría · Entrada (+) · Salida (-) · Saldo**"
)

uploaded = st.file_uploader(
    f"Sube el extracto de {cuenta_sel} (.xlsx)", type=["xlsx","xls"], key="bank_upload"
)

if uploaded:
    try:
        df_raw = pd.read_excel(uploaded)
        df_raw.columns = df_raw.columns.str.strip()

        # Columnas esperadas (toleramos variantes con/sin paréntesis)
        col_map_candidates = {
            "fecha":     ["Fecha","FECHA","fecha"],
            "concepto":  ["Concepto","CONCEPTO","concepto","Descripción","Descripcion"],
            "categoria": ["Categoría","Categoria","CATEGORÍA","categoria","Category"],
            "entrada":   ["Entrada (+)","Entrada","entrada","Haber","Crédito"],
            "salida":    ["Salida (-)","Salida","salida","Debe","Débito"],
            "saldo":     ["Saldo","SALDO","saldo","Balance"],
        }
        mapped = {}
        for field, candidates in col_map_candidates.items():
            for c in candidates:
                if c in df_raw.columns:
                    mapped[c] = field
                    break

        df_import = df_raw.rename(columns=mapped)
        required = ["fecha","concepto","saldo"]
        missing  = [c for c in required if c not in df_import.columns]

        if missing:
            st.error(f"No encuentro las columnas: {missing}. ¿El archivo tiene el formato correcto?")
            st.write("Columnas detectadas:", list(df_raw.columns))
        else:
            # Limpiar y convertir
            for num_col in ["entrada","salida","saldo"]:
                if num_col in df_import.columns:
                    df_import[num_col] = (
                        df_import[num_col].astype(str)
                        .str.replace(".", "", regex=False)
                        .str.replace(",", ".", regex=False)
                        .str.replace("[^0-9.\\-]", "", regex=True)
                    )
                    df_import[num_col] = pd.to_numeric(df_import[num_col], errors="coerce").fillna(0.0)
                else:
                    df_import[num_col] = 0.0

            if "categoria" not in df_import.columns:
                df_import["categoria"] = ""

            # Eliminar filas sin fecha o sin saldo
            df_import = df_import.dropna(subset=["fecha"])
            df_import = df_import[df_import["saldo"] != 0]

            st.markdown(f"**{len(df_import)} movimientos encontrados — previsualización:**")
            st.dataframe(
                df_import[["fecha","concepto","categoria","entrada","salida","saldo"]].head(20),
                use_container_width=True
            )
            if len(df_import) > 20:
                st.caption(f"Mostrando los primeros 20 de {len(df_import)} movimientos.")

            # Opción: reemplazar o añadir
            modo = st.radio(
                "¿Qué quieres hacer con los movimientos existentes de esta cuenta?",
                ["Añadir sin duplicar (recomendado)", "Reemplazar todo"],
                horizontal=True, key="bank_import_mode"
            )

            if st.button("✅  Confirmar importación", key="bank_import_confirm"):
                existing = load_bank()

                if modo == "Reemplazar todo" or existing.empty:
                    # Eliminar movimientos de esta cuenta y sustituir
                    if not existing.empty:
                        existing = existing[existing["cuenta"] != cuenta_sel]
                else:
                    existing = existing.copy()

                new_rows = []
                next_id  = int(_next_id(existing)) if not existing.empty else 1

                # Detectar duplicados: mismo cuenta+fecha+concepto+saldo
                dup_keys = set()
                if not existing.empty and modo != "Reemplazar todo":
                    sub_ex = existing[existing["cuenta"] == cuenta_sel]
                    for _, r in sub_ex.iterrows():
                        dup_keys.add((str(r["fecha"]), str(r["concepto"]), str(r["saldo"])))

                skipped = 0
                for _, row in df_import.iterrows():
                    fecha_str = str(row["fecha"])
                    try:
                        fecha_str = pd.to_datetime(fecha_str, dayfirst=True).strftime("%Y-%m-%d")
                    except Exception:
                        pass
                    key = (fecha_str, str(row.get("concepto","")), str(row.get("saldo","")))
                    if key in dup_keys:
                        skipped += 1
                        continue
                    new_rows.append({
                        "id":       str(next_id),
                        "cuenta":   cuenta_sel,
                        "fecha":    fecha_str,
                        "concepto": str(row.get("concepto","")).strip(),
                        "categoria":str(row.get("categoria","")).strip(),
                        "entrada":  float(row.get("entrada", 0)),
                        "salida":   float(row.get("salida",  0)),
                        "saldo":    float(row.get("saldo",   0)),
                    })
                    next_id += 1

                if new_rows:
                    combined = pd.concat(
                        [existing, pd.DataFrame(new_rows)], ignore_index=True
                    )
                    save_bank(combined)
                    st.success(f"✅ {len(new_rows)} movimientos importados correctamente."
                               + (f" ({skipped} duplicados omitidos)" if skipped else ""))
                else:
                    st.info("No hay movimientos nuevos que añadir (todos son duplicados).")
                st.rerun()

    except Exception as e:
        st.error(f"Error leyendo el archivo: {e}")

# ── TABLA DE MOVIMIENTOS ──────────────────────────────────────────────────────
st.markdown("---")
section_title("📋  Movimientos importados")

if bank_df.empty:
    st.info("Aún no hay movimientos importados. Usa el importador de arriba.")
else:
    fc1, fc2, fc3 = st.columns([2, 2, 2])
    filtro_cuenta = fc1.multiselect("Cuenta", BANK_CUENTAS, default=[])
    filtro_desde  = fc2.date_input("Desde", value=date(today.year, 1, 1))
    filtro_hasta  = fc3.date_input("Hasta", value=today)

    df_view = bank_df.copy()
    if filtro_cuenta:
        df_view = df_view[df_view["cuenta"].isin(filtro_cuenta)]

    def parse_d(v):
        try:
            ts = pd.to_datetime(v)
            return None if pd.isna(ts) else ts.date()
        except: return None

    df_view["_fecha_d"] = df_view["fecha"].apply(parse_d)
    df_view = df_view[
        df_view["_fecha_d"].apply(lambda d: (filtro_desde <= d <= filtro_hasta) if d else False)
    ]
    df_view = df_view.drop(columns=["_fecha_d","id"])
    df_view = df_view.sort_values("fecha", ascending=False)

    def _fmt_bk(v):
        try:
            ts = pd.to_datetime(v)
            return ts.strftime("%d/%m/%y") if not pd.isna(ts) else ""
        except: return ""

    df_show = df_view.copy()
    df_show["fecha"] = df_show["fecha"].apply(_fmt_bk)
    df_show = df_show.rename(columns={
        "cuenta":"Cuenta","fecha":"Fecha","concepto":"Concepto",
        "categoria":"Categoría","entrada":"Entrada (+)","salida":"Salida (-)","saldo":"Saldo"
    })

    def row_color(row):
        if row["Entrada (+)"] > 0: return ["background-color:#F0FFF4"]*len(row)
        if row["Salida (-)"] > 0:  return ["background-color:#FFF5F5"]*len(row)
        return [""]*len(row)

    styled = df_show.style.apply(row_color, axis=1).format({
        "Entrada (+)": lambda x: fmt_eur(x) if x and x != 0 else "",
        "Salida (-)":  lambda x: fmt_eur(x) if x and x != 0 else "",
        "Saldo":       lambda x: fmt_eur(x) if isinstance(x,(int,float)) else x,
    })
    st.dataframe(styled, use_container_width=True, height=420, hide_index=True)
    st.caption(f"{len(df_view)} movimientos · "
               f"Total entradas: **{fmt_eur(df_view['entrada'].sum())}** · "
               f"Total salidas: **{fmt_eur(df_view['salida'].sum())}**")

    # ── Descarga XLS ──────────────────────────────────────────────────────────
    _buf_bk = io.BytesIO()
    with pd.ExcelWriter(_buf_bk, engine="openpyxl") as _w:
        df_show.to_excel(_w, index=False, sheet_name="Bancos")
    st.download_button("⬇️  Descargar Excel", data=_buf_bk.getvalue(),
                       file_name="bancos.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    # ── Eliminar extracto de una cuenta ───────────────────────────────────────
    with st.expander("🗑️  Eliminar movimientos de una cuenta"):
        cuenta_del = st.selectbox("Cuenta a eliminar", BANK_CUENTAS, key="bank_del_cuenta")
        if st.button("Eliminar extracto completo", type="secondary", key="bank_del_btn"):
            bank_df2 = load_bank()
            bank_df2 = bank_df2[bank_df2["cuenta"] != cuenta_del]
            save_bank(bank_df2)
            st.success(f"Movimientos de {cuenta_del} eliminados.")
            st.rerun()

# ── BORRAR TODOS LOS DATOS ────────────────────────────────────────────────────
st.markdown("---")
with st.expander("🗑️  Borrar TODOS los movimientos bancarios"):
    st.warning("⚠️ Esta acción elimina **todos** los movimientos de todas las cuentas. No se puede deshacer.")
    if st.button("Confirmar borrado completo", key="bank_clear_all"):
        save_bank(pd.DataFrame(columns=load_bank().columns))
        st.success("Todos los movimientos bancarios eliminados.")
        st.rerun()
