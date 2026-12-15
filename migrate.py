"""
migrate.py — Migración one-time de Google Sheets → PostgreSQL
Uso:
    DATABASE_URL="postgresql://..." python migrate.py
Requiere credentials.json en la raíz del proyecto (o GCP_CREDENTIALS en env).
"""
import json
import os
import sys

import pandas as pd
import psycopg2
import gspread
from google.oauth2.service_account import Credentials

SPREADSHEET_ID = "1FvOyOT2xEh_gnQohj6svbchEqnIbvmUDJX6dyxgRkfo"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    print("ERROR: Falta la variable de entorno DATABASE_URL")
    sys.exit(1)
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# ── Google Sheets client ──────────────────────────────────────────────────────
def gs_client():
    creds_json = os.environ.get("GCP_CREDENTIALS")
    if creds_json:
        d = json.loads(creds_json)
    else:
        with open("credentials.json") as f:
            d = json.load(f)
    return gspread.authorize(Credentials.from_service_account_info(d, scopes=SCOPES))

def read_sheet(client, name):
    try:
        ws = client.open_by_key(SPREADSHEET_ID).worksheet(name)
        data = ws.get_all_records(default_blank="")
        return pd.DataFrame(data) if data else pd.DataFrame()
    except gspread.exceptions.WorksheetNotFound:
        print(f"  Pestaña '{name}' no encontrada — omitiendo")
        return pd.DataFrame()

# ── PostgreSQL helpers ────────────────────────────────────────────────────────
def pg_insert(conn, table, df, cols):
    if df.empty:
        print(f"  {table}: sin datos")
        return
    with conn.cursor() as cur:
        cur.execute(f"DELETE FROM {table}")
        ph = ", ".join(["%s"] * len(cols))
        cols_str = ", ".join(cols)
        rows = []
        for _, row in df.iterrows():
            r = []
            for c in cols:
                v = row.get(c, "")
                if v is None or v == "":
                    r.append(None)
                else:
                    r.append(str(v))
            rows.append(tuple(r))
        cur.executemany(f"INSERT INTO {table} ({cols_str}) VALUES ({ph})", rows)
    conn.commit()
    print(f"  {table}: {len(df)} filas migradas")

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    print("Conectando a Google Sheets...")
    client = gs_client()

    print("Conectando a PostgreSQL...")
    conn = psycopg2.connect(DATABASE_URL)

    # Create tables
    from utils.data import init_db
    import os as _os
    _os.environ["DATABASE_URL"] = DATABASE_URL
    init_db()

    # Map: (sheet_name, table_name, columns)
    tables = [
        ("receivables",  "receivables",  ["id","cliente","nro_factura","categoria","fecha_factura","dias_vto","fecha_vto","base_imponible","pct_iva","iva","total","cobrado","pendiente","estado","notas"]),
        ("payables",     "payables",     ["id","proveedor","nro_factura","categoria","fecha_factura","dias_vto","fecha_vto","fecha_pago_real","base_imponible","pct_iva","iva","aranceles","total","pagado","pendiente","autorizacion","estado","notas"]),
        ("confirming",   "confirming",   ["id","proveedor","nro_factura","fecha_pago","plazo_dias","fecha_vto","importe","estado","pendiente","notas"]),
        ("bancos",       "bancos",       ["id","cuenta","fecha","concepto","categoria","entrada","salida","saldo"]),
        ("proyectos",    "proyectos",    ["id","nombre","descripcion","color","activo"]),
        ("flujos",       "flujos",       ["id","proyecto_id","semana","ingresos","gastos"]),
        ("iva_ajustes",  "iva_ajustes",  ["id","mes","concepto","ajuste_cobros","ajuste_pagos","notas"]),
    ]

    print("\nMigrando datos...")
    for sheet_name, table_name, cols in tables:
        print(f"\n→ {sheet_name}")
        df = read_sheet(client, sheet_name)
        if not df.empty:
            # Keep only known columns
            for c in cols:
                if c not in df.columns:
                    df[c] = ""
            df = df[[c for c in cols if c in df.columns]]
        pg_insert(conn, table_name, df, cols)

    conn.close()
    print("\n✓ Migración completada. La app ahora usa PostgreSQL.")

if __name__ == "__main__":
    main()
