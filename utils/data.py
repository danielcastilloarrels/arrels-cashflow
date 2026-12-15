"""
Data layer — Google Sheets como base de datos permanente.
Lee credenciales desde variable de entorno GCP_CREDENTIALS (JSON string)
o desde credentials.json en la raíz del proyecto (desarrollo local).
"""
from __future__ import annotations

import json
import os
import time
from datetime import date, timedelta
from pathlib import Path

import gspread
import pandas as pd
from cachetools import TTLCache, cached
from cachetools.keys import hashkey
from google.oauth2.service_account import Credentials

# ── CONFIG ────────────────────────────────────────────────────────────────────
SPREADSHEET_ID = "1FvOyOT2xEh_gnQohj6svbchEqnIbvmUDJX6dyxgRkfo"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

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

# ── GOOGLE SHEETS CLIENT ──────────────────────────────────────────────────────
_client_cache: dict = {}

def get_client() -> gspread.Client:
    """Autentica con Google Sheets. Singleton con reconexión automática."""
    if "client" not in _client_cache:
        creds_json = os.environ.get("GCP_CREDENTIALS")
        if creds_json:
            creds_dict = json.loads(creds_json)
        else:
            creds_file = Path(__file__).parent.parent / "credentials.json"
            with open(creds_file) as f:
                creds_dict = json.load(f)
        creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
        _client_cache["client"] = gspread.authorize(creds)
    return _client_cache["client"]

def _get_worksheet(name: str) -> gspread.Worksheet:
    """Devuelve la pestaña con ese nombre, creándola si no existe."""
    client = get_client()
    spreadsheet = client.open_by_key(SPREADSHEET_ID)
    try:
        return spreadsheet.worksheet(name)
    except gspread.exceptions.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title=name, rows=1000, cols=30)
        return ws

# ── READ / WRITE (con reintentos automáticos ante error 429) ──────────────────
def _retry(fn, retries: int = 4, base_wait: float = 5.0):
    """Ejecuta fn() con backoff exponencial si Google devuelve 429."""
    for attempt in range(retries):
        try:
            return fn()
        except gspread.exceptions.APIError as e:
            if attempt < retries - 1 and "429" in str(e):
                time.sleep(base_wait * (2 ** attempt))
            else:
                raise

# ── CACHE (TTL 90s) ───────────────────────────────────────────────────────────
_cache: TTLCache = TTLCache(maxsize=20, ttl=300)

def _cache_key(sheet_name: str) -> str:
    return sheet_name

def _load(sheet_name: str, cols: dict) -> pd.DataFrame:
    key = _cache_key(sheet_name)
    if key in _cache:
        return _cache[key]
    ws   = _get_worksheet(sheet_name)
    data = _retry(lambda: ws.get_all_records(default_blank=""))
    if not data:
        df = pd.DataFrame({c: pd.Series(dtype=("float64" if t == "float64" else "object"))
                           for c, t in cols.items()})
    else:
        df = pd.DataFrame(data)
        for col in cols:
            if col not in df.columns:
                df[col] = ""
        for col, dtype in cols.items():
            if dtype == "float64":
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
        df = df[list(cols.keys())]
    _cache[key] = df
    return df

def _save(sheet_name: str, df: pd.DataFrame):
    ws   = _get_worksheet(sheet_name)
    rows = [df.columns.tolist()] + (df.fillna("").astype(str).values.tolist() if not df.empty else [])
    _retry(lambda: (ws.clear(), ws.update(rows)))
    # Invalida cache
    _cache.pop(_cache_key(sheet_name), None)

# ── SCHEMAS ───────────────────────────────────────────────────────────────────
AR_COLS = {
    "id": "object", "cliente": "object", "nro_factura": "object", "categoria": "object",
    "fecha_factura": "object", "dias_vto": "object", "fecha_vto": "object",
    "base_imponible": "float64", "pct_iva": "object", "iva": "float64",
    "total": "float64", "cobrado": "float64", "pendiente": "float64",
    "estado": "object", "notas": "object",
}
AP_COLS = {
    "id": "object", "proveedor": "object", "nro_factura": "object",
    "categoria": "object", "fecha_factura": "object", "dias_vto": "object",
    "fecha_vto": "object", "fecha_pago_real": "object", "base_imponible": "float64",
    "pct_iva": "object", "iva": "float64", "aranceles": "float64", "total": "float64",
    "pagado": "float64", "pendiente": "float64", "autorizacion": "object",
    "estado": "object", "notas": "object",
}
CONF_COLS = {
    "id": "object", "proveedor": "object", "nro_factura": "object",
    "fecha_pago": "object", "plazo_dias": "float64", "fecha_vto": "object",
    "importe": "float64", "estado": "object", "pendiente": "float64", "notas": "object",
}
BANK_COLS = {
    "id": "object", "cuenta": "object", "fecha": "object",
    "concepto": "object", "categoria": "object",
    "entrada": "float64", "salida": "float64", "saldo": "float64",
}
BANK_CUENTAS = ["Sabadell", "Bankinter 1", "Bankinter 2"]

PROJ_COLS = {
    "id": "object", "nombre": "object", "descripcion": "object",
    "color": "object", "activo": "object",
}
FLOW_COLS = {
    "id": "object", "proyecto_id": "object", "semana": "object",
    "ingresos": "float64", "gastos": "float64",
}
IVA_AJUSTE_COLS = {
    "id": "object", "mes": "object", "concepto": "object",
    "ajuste_cobros": "float64", "ajuste_pagos": "float64", "notas": "object",
}

# ── PUBLIC API ────────────────────────────────────────────────────────────────
def load_ar()           -> pd.DataFrame: return _load("receivables",  AR_COLS)
def load_ap()           -> pd.DataFrame: return _load("payables",     AP_COLS)
def load_conf()         -> pd.DataFrame: return _load("confirming",   CONF_COLS)
def load_bank()         -> pd.DataFrame: return _load("bancos",       BANK_COLS)
def load_proj()         -> pd.DataFrame: return _load("proyectos",    PROJ_COLS)
def load_iva_ajustes()  -> pd.DataFrame: return _load("iva_ajustes",  IVA_AJUSTE_COLS)

def load_flows() -> pd.DataFrame:
    df = _load("flujos", FLOW_COLS)
    # Normalize semana to YYYY-MM-DD regardless of how Google Sheets stored it
    # (Sheets may auto-format date strings as "DD/MM/YYYY" or serial numbers)
    if not df.empty and "semana" in df.columns:
        normalized = pd.to_datetime(df["semana"], errors="coerce", dayfirst=True).dt.strftime("%Y-%m-%d")
        df["semana"] = normalized.where(normalized.notna(), df["semana"])
    return df

def save_ar(df):           _save("receivables", df)
def save_ap(df):           _save("payables",    df)
def save_conf(df):         _save("confirming",  df)
def save_bank(df):         _save("bancos",      df)
def save_proj(df):         _save("proyectos",   df)
def save_flows(df):        _save("flujos",      df)
def save_iva_ajustes(df):  _save("iva_ajustes", df)

def _next_id(df: pd.DataFrame) -> str:
    if df.empty: return "1"
    ids = pd.to_numeric(df["id"], errors="coerce").dropna()
    return str(int(ids.max()) + 1) if not ids.empty else "1"

def add_ar_row(row: dict) -> pd.DataFrame:
    df = load_ar(); row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_ar(df); return df

def add_ap_row(row: dict) -> pd.DataFrame:
    df = load_ap(); row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_ap(df); return df

def add_conf_row(row: dict) -> pd.DataFrame:
    df = load_conf(); row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_conf(df); return df

def add_bank_row(row: dict) -> pd.DataFrame:
    df = load_bank(); row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_bank(df); return df

def add_proj_row(row: dict) -> pd.DataFrame:
    df = load_proj(); row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_proj(df); return df

def add_flow_row(row: dict) -> pd.DataFrame:
    df = load_flows(); row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_flows(df); return df

def add_iva_ajuste_row(row: dict) -> pd.DataFrame:
    df = load_iva_ajustes(); row["id"] = _next_id(df)
    df = pd.concat([df, pd.DataFrame([{k: row.get(k, "") for k in IVA_AJUSTE_COLS}])], ignore_index=True)
    save_iva_ajustes(df); return df

# ── DATE UTILS ────────────────────────────────────────────────────────────────
def calc_fecha_vto(fecha_factura: date, dias_vto: str) -> date | None:
    mapping = {"Inmediato": 0, "Abono": 0, "Plan de pagos": 0}
    if dias_vto in mapping:
        return fecha_factura + timedelta(days=mapping[dias_vto])
    try:
        return fecha_factura + timedelta(days=int(dias_vto))
    except (ValueError, TypeError):
        return None

def _parse_date(val) -> date | None:
    if pd.isna(val) or val == "" or val is None: return None
    try: return pd.to_datetime(val).date()
    except: return None

# ── FORECAST ──────────────────────────────────────────────────────────────────
def compute_forecast(weeks: int = 24) -> pd.DataFrame:
    today = date.today()
    ws    = today - timedelta(days=today.weekday())
    ar_df, ap_df, conf_df = load_ar(), load_ap(), load_conf()
    rows, acum = [], 0.0
    for i in range(weeks):
        wstart = ws + timedelta(weeks=i)
        wend   = wstart + timedelta(days=6)
        def in_week(x): d = _parse_date(x); return wstart <= d <= wend if d else False
        ing  = ar_df.loc[ar_df["estado"].isin(["Pendiente","Parcialmente cobrado"]) & ar_df["fecha_vto"].apply(in_week), "pendiente"].sum() if not ar_df.empty else 0.0
        pag  = ap_df.loc[(ap_df["estado"]=="Pendiente") & ap_df["fecha_vto"].apply(in_week), "pendiente"].sum() if not ap_df.empty else 0.0
        conf = conf_df.loc[(conf_df["estado"]=="Pendiente") & conf_df["fecha_vto"].apply(in_week), "pendiente"].sum() if not conf_df.empty else 0.0
        neto  = ing - pag - conf; acum += neto
        rows.append({
            "semana": wstart.isoformat(), "label": f"S{wstart.isocalendar()[1]:02d}",
            "ingresos": round(ing, 2), "pagos": round(pag, 2), "confirming": round(conf, 2),
            "neto": round(neto, 2), "acumulado": round(acum, 2),
        })
    return pd.DataFrame(rows)
