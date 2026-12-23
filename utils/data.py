"""
Data layer — PostgreSQL como base de datos permanente.
Lee conexión desde variable de entorno DATABASE_URL.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import date, timedelta

import pandas as pd
import psycopg2
from psycopg2 import pool as pg_pool

# ── CONFIG ────────────────────────────────────────────────────────────────────
_DATABASE_URL = os.environ.get("DATABASE_URL", "")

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
AP_FORMA_PAGO  = ["Pago Standard", "Pago SEPA", "Pago VISA"]
CONF_ESTADOS   = ["Pendiente", "Pagado"]
BANK_CUENTAS   = ["Sabadell", "Bankinter 1", "Bankinter 2"]

# ── CONNECTION POOL ───────────────────────────────────────────────────────────
_pool: pg_pool.ThreadedConnectionPool | None = None

def _get_pool() -> pg_pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        url = _DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        _pool = pg_pool.ThreadedConnectionPool(1, 10, dsn=url)
    return _pool

def _reset_pool():
    global _pool
    if _pool is not None:
        try:
            _pool.closeall()
        except Exception:
            pass
        _pool = None

@contextmanager
def _db():
    global _pool
    pool = _get_pool()
    conn = pool.getconn()
    try:
        # Ping — si la conexión está muerta (Neon idle timeout), reconectar
        try:
            with conn.cursor() as _c:
                _c.execute("SELECT 1")
            conn.reset()  # descarta cualquier transacción abierta
        except Exception:
            try:
                pool.putconn(conn, close=True)
            except Exception:
                pass
            # Si el pool entero está muerto, reiniciarlo
            try:
                _reset_pool()
                pool = _get_pool()
            except Exception:
                pass
            conn = pool.getconn()
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            pool.putconn(conn)
        except Exception:
            pass

# ── SCHEMA DEFINITIONS ────────────────────────────────────────────────────────
AR_COLS = ["id","cliente","nro_factura","categoria","fecha_factura","dias_vto",
           "fecha_vto","base_imponible","pct_iva","iva","total","cobrado","pendiente",
           "estado","notas"]
AP_COLS = ["id","proveedor","nro_factura","categoria","fecha_factura","dias_vto",
           "fecha_vto","fecha_pago_real","base_imponible","pct_iva","iva","aranceles",
           "pct_irpf","importe_retencion",
           "total","pagado","pendiente","autorizacion","estado","forma_pago","notas"]
CONF_COLS  = ["id","proveedor","nro_factura","fecha_pago","plazo_dias","fecha_vto",
              "importe","estado","pendiente","notas"]
BANK_COLS  = ["id","cuenta","fecha","concepto","categoria","entrada","salida","saldo"]
PROJ_COLS  = ["id","nombre","descripcion","color","activo"]
FLOW_COLS  = ["id","proyecto_id","semana","ingresos","gastos"]
IVA_AJUSTE_COLS = ["id","mes","concepto","ajuste_cobros","ajuste_pagos","notas"]

_NUMERIC = {"base_imponible","iva","total","cobrado","pendiente","aranceles","pagado",
            "plazo_dias","importe","entrada","salida","saldo","ingresos","gastos",
            "ajuste_cobros","ajuste_pagos"}

# ── INIT DB ───────────────────────────────────────────────────────────────────
def init_db():
    """Crea las tablas si no existen."""
    sql = """
    CREATE TABLE IF NOT EXISTS receivables (
        id TEXT PRIMARY KEY, cliente TEXT DEFAULT '', nro_factura TEXT DEFAULT '',
        categoria TEXT DEFAULT '', fecha_factura TEXT DEFAULT '', dias_vto TEXT DEFAULT '',
        fecha_vto TEXT DEFAULT '', base_imponible REAL DEFAULT 0, pct_iva TEXT DEFAULT '',
        iva REAL DEFAULT 0, total REAL DEFAULT 0, cobrado REAL DEFAULT 0,
        pendiente REAL DEFAULT 0, estado TEXT DEFAULT '', notas TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS payables (
        id TEXT PRIMARY KEY, proveedor TEXT DEFAULT '', nro_factura TEXT DEFAULT '',
        categoria TEXT DEFAULT '', fecha_factura TEXT DEFAULT '', dias_vto TEXT DEFAULT '',
        fecha_vto TEXT DEFAULT '', fecha_pago_real TEXT DEFAULT '',
        base_imponible REAL DEFAULT 0, pct_iva TEXT DEFAULT '', iva REAL DEFAULT 0,
        aranceles REAL DEFAULT 0, total REAL DEFAULT 0, pagado REAL DEFAULT 0,
        pendiente REAL DEFAULT 0, autorizacion TEXT DEFAULT '', estado TEXT DEFAULT '',
        notas TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS confirming (
        id TEXT PRIMARY KEY, proveedor TEXT DEFAULT '', nro_factura TEXT DEFAULT '',
        fecha_pago TEXT DEFAULT '', plazo_dias REAL DEFAULT 0, fecha_vto TEXT DEFAULT '',
        importe REAL DEFAULT 0, estado TEXT DEFAULT '', pendiente REAL DEFAULT 0,
        notas TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS bancos (
        id TEXT PRIMARY KEY, cuenta TEXT DEFAULT '', fecha TEXT DEFAULT '',
        concepto TEXT DEFAULT '', categoria TEXT DEFAULT '',
        entrada REAL DEFAULT 0, salida REAL DEFAULT 0, saldo REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS proyectos (
        id TEXT PRIMARY KEY, nombre TEXT DEFAULT '', descripcion TEXT DEFAULT '',
        color TEXT DEFAULT '', activo TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS flujos (
        id TEXT PRIMARY KEY, proyecto_id TEXT DEFAULT '', semana TEXT DEFAULT '',
        ingresos REAL DEFAULT 0, gastos REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS iva_ajustes (
        id TEXT PRIMARY KEY, mes TEXT DEFAULT '', concepto TEXT DEFAULT '',
        ajuste_cobros REAL DEFAULT 0, ajuste_pagos REAL DEFAULT 0, notas TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS config (
        key TEXT PRIMARY KEY, value TEXT DEFAULT ''
    );
    INSERT INTO config (key, value) VALUES ('confirming_limit', '150000')
        ON CONFLICT (key) DO NOTHING;
    """
    # Migraciones para columnas añadidas tras la creación inicial de tablas
    migrations = """
    ALTER TABLE payables ADD COLUMN IF NOT EXISTS pct_irpf TEXT DEFAULT 'No aplica';
    ALTER TABLE payables ADD COLUMN IF NOT EXISTS importe_retencion REAL DEFAULT 0;
    ALTER TABLE payables ADD COLUMN IF NOT EXISTS forma_pago TEXT DEFAULT 'Pago Standard';
    """
    with _db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            cur.execute(migrations)

# ── GENERIC LOAD / SAVE ───────────────────────────────────────────────────────
def _load(table: str, cols: list[str]) -> pd.DataFrame:
    with _db() as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT * FROM {table}")
            rows = cur.fetchall()
            col_names = [d[0] for d in cur.description] if cur.description else cols
    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows, columns=col_names)
    for col in cols:
        if col not in df.columns:
            df[col] = 0.0 if col in _NUMERIC else ""
        if col in _NUMERIC:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
        else:
            df[col] = df[col].fillna("")
    try:
        df = df.sort_values("id", key=lambda s: pd.to_numeric(s, errors="coerce").fillna(0))
    except Exception:
        pass
    return df[[c for c in cols if c in df.columns]]

def _save(table: str, df: pd.DataFrame, cols: list[str]):
    rows = []
    for _, row in df.iterrows():
        r = []
        for c in cols:
            v = row.get(c, "")
            if c in _NUMERIC and v not in (None, ""):
                try:
                    r.append(float(v))
                except (ValueError, TypeError):
                    r.append(0.0)
            else:
                r.append(str(v) if v is not None else "")
        rows.append(tuple(r))
    ph = ", ".join(["%s"] * len(cols))
    cols_str = ", ".join(cols)
    with _db() as conn:
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM {table}")
            if rows:
                cur.executemany(f"INSERT INTO {table} ({cols_str}) VALUES ({ph})", rows)

# ── NEXT ID ───────────────────────────────────────────────────────────────────
def _next_id(df: pd.DataFrame) -> str:
    if df.empty:
        return "1"
    ids = pd.to_numeric(df["id"], errors="coerce").dropna()
    return str(int(ids.max()) + 1) if not ids.empty else "1"

# ── PUBLIC LOAD ───────────────────────────────────────────────────────────────
def load_config(key: str, default: str = "") -> str:
    with _db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT value FROM config WHERE key = %s", (key,))
            row = cur.fetchone()
    return row[0] if row else default

def save_config(key: str, value: str):
    with _db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO config (key, value) VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
                (key, value)
            )

def load_ar()           -> pd.DataFrame: return _load("receivables",  AR_COLS)
def load_ap()           -> pd.DataFrame: return _load("payables",     AP_COLS)
def load_conf()         -> pd.DataFrame: return _load("confirming",   CONF_COLS)
def load_bank()         -> pd.DataFrame: return _load("bancos",       BANK_COLS)
def load_proj()         -> pd.DataFrame: return _load("proyectos",    PROJ_COLS)
def load_iva_ajustes()  -> pd.DataFrame: return _load("iva_ajustes",  IVA_AJUSTE_COLS)

def load_flows() -> pd.DataFrame:
    df = _load("flujos", FLOW_COLS)
    if not df.empty and "semana" in df.columns:
        normalized = pd.to_datetime(df["semana"], errors="coerce", dayfirst=False).dt.strftime("%Y-%m-%d")
        df["semana"] = normalized.where(normalized.notna(), df["semana"])
    return df

# ── PUBLIC SAVE ───────────────────────────────────────────────────────────────
def save_ar(df):           _save("receivables",  df, AR_COLS)
def save_ap(df):           _save("payables",     df, AP_COLS)
def save_conf(df):         _save("confirming",   df, CONF_COLS)
def save_bank(df):         _save("bancos",       df, BANK_COLS)
def save_proj(df):         _save("proyectos",    df, PROJ_COLS)
def save_flows(df):        _save("flujos",       df, FLOW_COLS)
def save_iva_ajustes(df):  _save("iva_ajustes",  df, IVA_AJUSTE_COLS)

# ── ADD ROW HELPERS ───────────────────────────────────────────────────────────
def _add_row(load_fn, save_fn, cols, row: dict) -> pd.DataFrame:
    df = load_fn()
    row["id"] = _next_id(df)
    new = {c: row.get(c, "") for c in cols}
    df = pd.concat([df, pd.DataFrame([new])], ignore_index=True)
    save_fn(df)
    return df

def add_ar_row(row):         return _add_row(load_ar,          save_ar,          AR_COLS,          row)
def add_ap_row(row):         return _add_row(load_ap,          save_ap,          AP_COLS,          row)
def add_conf_row(row):       return _add_row(load_conf,        save_conf,        CONF_COLS,        row)
def add_bank_row(row):       return _add_row(load_bank,        save_bank,        BANK_COLS,        row)
def add_proj_row(row):       return _add_row(load_proj,        save_proj,        PROJ_COLS,        row)
def add_flow_row(row):       return _add_row(load_flows,       save_flows,       FLOW_COLS,        row)
def add_iva_ajuste_row(row): return _add_row(load_iva_ajustes, save_iva_ajustes, IVA_AJUSTE_COLS,  row)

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
    if val is None or val == "":
        return None
    try:
        if pd.isna(val):
            return None
    except Exception:
        pass
    s = str(val).strip()
    if not s:
        return None
    # ISO format YYYY-MM-DD → parse directly
    if len(s) >= 10 and s[4] == '-':
        try:
            return pd.to_datetime(s[:10], format="%Y-%m-%d").date()
        except Exception:
            pass
    # DD/MM/YYYY or DD/MM/YY → dayfirst=True
    try:
        return pd.to_datetime(s, dayfirst=True).date()
    except Exception:
        return None

# ── FORECAST ──────────────────────────────────────────────────────────────────
def _visa_payment_date(d: date) -> date:
    """Día 5 del mes siguiente a d (fecha efectiva de pago VISA en caja)."""
    if d.month == 12:
        return date(d.year + 1, 1, 5)
    return date(d.year, d.month + 1, 5)

def compute_forecast(weeks: int = 24) -> pd.DataFrame:
    today  = date.today()
    ws     = today - timedelta(days=today.weekday())
    ar_df, ap_df, conf_df = load_ar(), load_ap(), load_conf()

    # Límite de confirming disponible (límite configurado − lo ya comprometido)
    conf_limit = float(load_config("confirming_limit", "150000"))
    conf_used  = float(conf_df[conf_df["estado"] == "Pendiente"]["pendiente"].sum()) \
                 if not conf_df.empty else 0.0
    conf_avail = max(0.0, conf_limit - conf_used)

    # Pre-calcular fecha efectiva de cada AP pendiente según forma_pago
    ap_pending: list[tuple[date, float, str]] = []  # (fecha_efectiva, importe, forma)
    if not ap_df.empty:
        sub = ap_df[ap_df["estado"] == "Pendiente"].copy()
        for _, row in sub.iterrows():
            d = _parse_date(row.get("fecha_vto", ""))
            if d is None:
                continue
            forma   = str(row.get("forma_pago", "") or "Pago Standard")
            importe = float(row.get("pendiente", 0) or 0)
            if forma == "Pago VISA":
                d = _visa_payment_date(d)
            ap_pending.append((d, importe, forma))

    rows, acum = [], 0.0

    for i in range(weeks):
        w_start = ws + timedelta(weeks=i)
        w_end   = w_start + timedelta(days=6)

        # Ingresos (AR)
        ing = 0.0
        if not ar_df.empty:
            mask = ar_df["estado"].isin(["Pendiente", "Parcialmente cobrado"])
            sub  = ar_df[mask].copy()
            sub["_d"] = sub["fecha_vto"].apply(_parse_date)
            ing = float(sub[sub["_d"].apply(
                lambda d: d is not None and w_start <= d <= w_end)]["pendiente"].sum())

        # Pagos AP — enrutados según forma_pago
        pag_caja = pag_conf_ap = 0.0
        for (d, importe, forma) in ap_pending:
            if not (w_start <= d <= w_end):
                continue
            if forma == "Pago Standard":
                # Primero confirming disponible; si insuficiente → caja
                use_conf = min(importe, conf_avail)
                conf_avail -= use_conf
                pag_conf_ap += use_conf
                pag_caja    += importe - use_conf
            else:
                # SEPA y VISA → siempre caja
                pag_caja += importe

        # Confirming lines existentes venciendo esta semana (pago a banco)
        conf_pend = 0.0
        if not conf_df.empty:
            sub = conf_df[conf_df["estado"] == "Pendiente"].copy()
            sub["_d"] = sub["fecha_vto"].apply(_parse_date)
            conf_pend = float(sub[sub["_d"].apply(
                lambda d: d is not None and w_start <= d <= w_end)]["pendiente"].sum())

        # confirming = Standard cubierto por conf + vencimientos conf existentes
        total_conf = pag_conf_ap + conf_pend
        neto  = ing - pag_caja - total_conf
        acum += neto
        label = f"S{w_start.isocalendar()[1]} - {w_start.strftime('%d/%m')}"
        rows.append({
            "semana":     w_start.isoformat(),
            "label":      label,
            "ingresos":   round(ing, 2),
            "pagos":      round(pag_caja, 2),
            "confirming": round(total_conf, 2),
            "conf_venc":  round(conf_pend, 2),
            "neto":       round(neto, 2),
            "acumulado":  round(acum, 2),
        })

    return pd.DataFrame(rows)
