"""
Data layer — CSV files stored locally (or in a synced Google Drive folder).
Change DATA_DIR to point to your shared Google Drive folder path.
"""
from __future__ import annotations

import os
import pandas as pd
from datetime import date, timedelta
from pathlib import Path

# ── CONFIG ────────────────────────────────────────────────────────────────────
# Change this path to your Google Drive folder to share data between offices:
# e.g. "/Users/daniel/Google Drive/ARRELS/cashflow-data/"
_GDRIVE = Path("/Users/danielcastillo/Library/CloudStorage/GoogleDrive-daniel.crossreference@gmail.com/My Drive/arrels-cashflow-data")
DATA_DIR = _GDRIVE if _GDRIVE.parent.exists() else Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# ── SCHEMA DEFINITIONS ────────────────────────────────────────────────────────
AR_COLS = {
    "id":              "object",
    "cliente":         "object",
    "categoria":       "object",
    "fecha_factura":   "object",   # stored as ISO string
    "dias_vto":        "object",   # can be "30","45","Abono","Inmediato"…
    "fecha_vto":       "object",
    "base_imponible":  "float64",
    "pct_iva":         "object",   # "0%","21%"
    "iva":             "float64",
    "total":           "float64",
    "cobrado":         "float64",
    "pendiente":       "float64",
    "estado":          "object",
    "notas":           "object",
}

AP_COLS = {
    "id":              "object",
    "proveedor":       "object",
    "nro_factura":     "object",
    "categoria":       "object",
    "fecha_factura":   "object",
    "dias_vto":        "object",
    "fecha_vto":       "object",
    "fecha_pago_real": "object",
    "base_imponible":  "float64",
    "pct_iva":         "object",
    "iva":             "float64",
    "total":           "float64",
    "pagado":          "float64",
    "pendiente":       "float64",
    "autorizacion":    "object",
    "estado":          "object",
    "notas":           "object",
}

CONF_COLS = {
    "id":              "object",
    "proveedor":       "object",
    "nro_factura":     "object",
    "fecha_pago":      "object",
    "plazo_dias":      "float64",
    "fecha_vto":       "object",
    "importe":         "float64",
    "estado":          "object",
    "pendiente":       "float64",
    "notas":           "object",
}

BANK_COLS = {
    "id":              "object",
    "banco":           "object",
    "fecha":           "object",
    "concepto":        "object",
    "importe":         "float64",
    "tipo":            "object",   # "Ingreso" / "Gasto"
    "semana":          "object",
}

# ── DROPDOWN LISTS ────────────────────────────────────────────────────────────
AR_CATEGORIAS  = ["Wholesale cash-in", "Subvenciones públicas", "Donaciones privadas",
                   "Cuotas y aportaciones", "Venta de servicios", "Devolución IVA", "Otros"]
AR_DIAS_VTO    = ["Inmediato", "30", "45", "60", "90", "120", "Abono", "Plan de pagos"]
AR_IVA         = ["0%", "21%"]
AR_ESTADOS     = ["Pendiente", "Parcialmente cobrado", "Cobrado"]

AP_CATEGORIAS  = ["Personal y RRHH", "Alquiler y suministros", "Servicios externos",
                   "Design", "Producción Textil", "Material y consumibles",
                   "Seguros", "Viajes y formación", "Confirming", "Otros"]
AP_DIAS_VTO    = ["30", "60", "90", "120"]
AP_IVA         = ["21%", "10%", "4%", "0%"]
AP_ESTADOS     = ["Pendiente", "Pagado", "Cancelado"]
AP_AUTORIZACION = ["Sí", "No"]

CONF_ESTADOS   = ["Pendiente", "Pagado"]
BANCOS         = ["Sabadell", "Bankinter 1", "Bankinter 2"]

# ── HELPERS ───────────────────────────────────────────────────────────────────
def _file(name: str) -> Path:
    return DATA_DIR / f"{name}.csv"

def _next_id(df: pd.DataFrame) -> str:
    if df.empty:
        return "1"
    ids = pd.to_numeric(df["id"], errors="coerce").dropna()
    return str(int(ids.max()) + 1) if not ids.empty else "1"

def _load(name: str, cols: dict) -> pd.DataFrame:
    path = _file(name)
    if path.exists() and path.stat().st_size > 0:
        df = pd.read_csv(path, dtype=str)
        # ensure all columns exist
        for col in cols:
            if col not in df.columns:
                df[col] = ""
        # cast numeric
        for col, dtype in cols.items():
            if dtype == "float64":
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
        return df[list(cols.keys())]
    return pd.DataFrame({col: pd.Series(dtype=("float64" if t == "float64" else "object"))
                         for col, t in cols.items()})

def _save(name: str, df: pd.DataFrame):
    df.to_csv(_file(name), index=False)

# ── PUBLIC API ────────────────────────────────────────────────────────────────
def load_ar() -> pd.DataFrame:   return _load("receivables",    AR_COLS)
def load_ap() -> pd.DataFrame:   return _load("payables",       AP_COLS)
def load_conf() -> pd.DataFrame: return _load("confirming",     CONF_COLS)
def load_bank() -> pd.DataFrame: return _load("bank_movements", BANK_COLS)

def save_ar(df):   _save("receivables",    df)
def save_ap(df):   _save("payables",       df)
def save_conf(df): _save("confirming",     df)
def save_bank(df): _save("bank_movements", df)

def add_ar_row(row: dict) -> pd.DataFrame:
    df = load_ar()
    row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_ar(df)
    return df

def add_ap_row(row: dict) -> pd.DataFrame:
    df = load_ap()
    row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_ap(df)
    return df

def add_conf_row(row: dict) -> pd.DataFrame:
    df = load_conf()
    row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_conf(df)
    return df

# ── DATE UTILS ────────────────────────────────────────────────────────────────
def week_start(d: date) -> date:
    """Monday of the ISO week containing d."""
    return d - timedelta(days=d.weekday())

def iso_week_label(d: date) -> str:
    return f"S{d.isocalendar()[1]:02d}"

def calc_fecha_vto(fecha_factura: date, dias_vto: str) -> date | None:
    mapping = {"Inmediato": 0, "Abono": 0, "Plan de pagos": 0}
    if dias_vto in mapping:
        return fecha_factura + timedelta(days=mapping[dias_vto])
    try:
        return fecha_factura + timedelta(days=int(dias_vto))
    except (ValueError, TypeError):
        return None

def compute_forecast(weeks: int = 24) -> pd.DataFrame:
    """
    Returns a DataFrame with one row per week:
      semana, label, ingresos, pagos, confirming, neto, acumulado
    """
    today     = date.today()
    ws        = week_start(today)
    ar_df     = load_ar()
    ap_df     = load_ap()
    conf_df   = load_conf()

    rows = []
    acum = 0.0
    for i in range(weeks):
        wstart = ws + timedelta(weeks=i)
        wend   = wstart + timedelta(days=6)

        # AR — cobros esperados en la semana
        ing = 0.0
        if not ar_df.empty:
            mask = (
                ar_df["estado"].isin(["Pendiente", "Parcialmente cobrado"]) &
                ar_df["fecha_vto"].apply(
                    lambda x: wstart <= _parse_date(x) <= wend if _parse_date(x) else False
                )
            )
            ing = ar_df.loc[mask, "pendiente"].sum()

        # AP — pagos esperados
        pag = 0.0
        if not ap_df.empty:
            mask = (
                (ap_df["estado"] == "Pendiente") &
                ap_df["fecha_vto"].apply(
                    lambda x: wstart <= _parse_date(x) <= wend if _parse_date(x) else False
                )
            )
            pag = ap_df.loc[mask, "pendiente"].sum()

        # Confirming — cargos esperados
        conf = 0.0
        if not conf_df.empty:
            mask = (
                (conf_df["estado"] == "Pendiente") &
                conf_df["fecha_vto"].apply(
                    lambda x: wstart <= _parse_date(x) <= wend if _parse_date(x) else False
                )
            )
            conf = conf_df.loc[mask, "pendiente"].sum()

        neto  = ing - pag - conf
        acum += neto
        rows.append({
            "semana":     wstart,
            "label":      f"S{wstart.isocalendar()[1]:02d}",
            "ingresos":   ing,
            "pagos":      -pag,
            "confirming": -conf,
            "neto":       neto,
            "acumulado":  acum,
        })

    return pd.DataFrame(rows)

def _parse_date(val) -> date | None:
    if pd.isna(val) or val == "" or val is None:
        return None
    try:
        return pd.to_datetime(val).date()
    except Exception:
        return None
