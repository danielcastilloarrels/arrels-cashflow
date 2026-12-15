"""
fix_dates.py — Corrige fechas MM/DD/YYYY → DD/MM/YYYY en receivables y payables.
Uso: python3 fix_dates.py
Requiere DATABASE_URL en entorno.
"""
import os, re, sys
import psycopg2

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    print("ERROR: Falta DATABASE_URL"); sys.exit(1)
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

conn = psycopg2.connect(DATABASE_URL)
cur = conn.cursor()

TABLES = [
    ("receivables", ["fecha_factura", "fecha_vto"]),
    ("payables",    ["fecha_factura", "fecha_vto", "fecha_pago_real"]),
]

fixed = 0
for table, cols in TABLES:
    cur.execute(f"SELECT id, {', '.join(cols)} FROM {table}")
    rows = cur.fetchall()
    for row in rows:
        id_ = row[0]
        for i, col in enumerate(cols):
            val = str(row[i + 1]) if row[i + 1] else ""
            if not val or val in ("", "None"):
                continue
            # Solo procesar formato M/D/YYYY o MM/DD/YYYY
            m = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})$', val)
            if not m:
                continue
            p1, p2, year = m.groups()
            d1, d2 = int(p1), int(p2)
            if d1 > 12:
                # Ya es DD/MM (el día es >12), no tocar
                continue
            # d1 ≤ 12: podría ser mes primero (US). Intercambiar.
            new_val = f"{p2.zfill(2)}/{p1.zfill(2)}/{year}"
            cur.execute(
                f"UPDATE {table} SET {col} = %s WHERE id = %s",
                (new_val, id_)
            )
            print(f"  {table}.{col} [{id_}]: {val} → {new_val}")
            fixed += 1

conn.commit()
cur.close()
conn.close()
print(f"\n✓ {fixed} fechas corregidas.")
