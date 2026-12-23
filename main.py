"""
ARRELS Barcelona — Cash Flow
FastAPI backend: sirve la SPA y expone endpoints JSON.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac as _hmac
import logging
import os
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

# ── AUTH CONFIG ───────────────────────────────────────────────────────────────
_LOGIN_PASSWORD = os.environ.get("LOGIN_PASSWORD", "")
_SECRET_KEY     = os.environ.get("SECRET_KEY", "arrels-cf-secret-key-2024")
_DEFAULT_SECRET = "arrels-cf-secret-key-2024"

def _make_token(pw: str) -> str:
    return _hmac.new(_SECRET_KEY.encode(), pw.encode(), hashlib.sha256).hexdigest()

def _valid_session(cookie: str | None) -> bool:
    if not _LOGIN_PASSWORD:
        return True
    if not cookie:
        return False
    return _hmac.compare_digest(cookie, _make_token(_LOGIN_PASSWORD))

from utils.data import (
    AR_CATEGORIAS, AR_DIAS_VTO, AR_IVA, AR_ESTADOS,
    AP_CATEGORIAS, AP_DIAS_VTO, AP_IVA, AP_ESTADOS, AP_AUTORIZACION, AP_FORMA_PAGO,
    CONF_ESTADOS, BANK_CUENTAS, init_db,
    load_ar, load_ap, load_conf, load_bank, load_proj, load_flows, load_iva_ajustes,
    load_config, save_config,
    save_ar, save_ap, save_conf, save_bank, save_proj, save_flows, save_iva_ajustes,
    add_ar_row, add_ap_row, add_conf_row, add_bank_row, add_proj_row, add_flow_row, add_iva_ajuste_row,
    compute_forecast, _parse_date, _next_id, AR_COLS, AP_COLS, CONF_COLS, _NUMERIC,
)

logger = logging.getLogger("arrels")

async def _db_keepalive():
    """Pinga la BD al arrancar y luego cada 4 minutos para evitar que Neon la suspenda."""
    from utils.data import _db
    while True:
        try:
            with _db():  # _db() ya hace SELECT 1 internamente al conectar
                pass
            logger.info("DB keep-alive OK")
        except Exception as e:
            logger.warning("DB keep-alive error: %s", e)
        await asyncio.sleep(240)  # 4 minutos

def _coerce(col: str, v):
    """Coerciona un valor al tipo correcto antes de asignarlo a un DataFrame."""
    if col in _NUMERIC:
        if v is None or v == "":
            return 0.0
        try:
            return float(v)
        except (ValueError, TypeError):
            return 0.0
    return v

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
        logger.info("Base de datos PostgreSQL inicializada")
        if _LOGIN_PASSWORD and _SECRET_KEY == _DEFAULT_SECRET:
            logger.warning("⚠️  SECRET_KEY usa el valor por defecto — define SECRET_KEY en Render para mayor seguridad.")
    except Exception as e:
        logger.error("Error inicializando DB: %s", e)
    asyncio.create_task(_db_keepalive())
    yield

app = FastAPI(title="ARRELS Cash Flow", docs_url=None, redoc_url=None, lifespan=lifespan)

_ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "https://arrels-cashflow.fly.dev")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[_ALLOWED_ORIGIN],
    allow_methods=["GET","POST","PUT","DELETE"],
    allow_headers=["*"],
    allow_credentials=True,
)

# ── AUTH MIDDLEWARE ───────────────────────────────────────────────────────────
@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    if not _LOGIN_PASSWORD:
        return await call_next(request)
    path = request.url.path
    # Allow public paths
    if path in ("/login", "/logout") or path.startswith("/static/"):
        return await call_next(request)
    session = request.cookies.get("session")
    if not _valid_session(session):
        if path.startswith("/api/"):
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
        return RedirectResponse("/login")
    return await call_next(request)

@app.get("/health")
async def health():
    return JSONResponse({"status": "ok"})

@app.api_route("/login", methods=["GET", "HEAD"])
async def login_page(request: Request):
    return FileResponse(str(static_dir / "login.html"),
                        headers={"Cache-Control": "no-cache, no-store, must-revalidate"})

@app.post("/login")
async def login(request: Request):
    form = await request.form()
    password = form.get("password", "")
    if _LOGIN_PASSWORD and password == _LOGIN_PASSWORD:
        response = RedirectResponse("/", status_code=302)
        response.set_cookie("session", _make_token(_LOGIN_PASSWORD),
                            httponly=True, max_age=86400 * 30, samesite="lax")
        return response
    return RedirectResponse("/login?error=1", status_code=302)

@app.get("/logout")
async def logout():
    response = RedirectResponse("/login", status_code=302)
    response.delete_cookie("session")
    return response

# ── STATIC FILES ──────────────────────────────────────────────────────────────
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

@app.get("/")
async def index():
    return FileResponse(
        str(static_dir / "index.html"),
        headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"},
    )

@app.get("/manifest.json")
async def manifest():
    return FileResponse(
        str(static_dir / "manifest.json"),
        media_type="application/manifest+json",
        headers={"Cache-Control": "public, max-age=86400"},
    )

# ── HELPERS ───────────────────────────────────────────────────────────────────
_CACHE_HEADERS = {"Cache-Control": "no-store"}

def df_to_records(df: pd.DataFrame) -> list[dict]:
    return df.where(pd.notna(df), None).to_dict(orient="records")

def fmt(val: float) -> str:
    return f"{val:,.0f} €".replace(",", ".")

def cached_json(data: dict) -> JSONResponse:
    return JSONResponse(content=data, headers=_CACHE_HEADERS)

# ── DASHBOARD ─────────────────────────────────────────────────────────────────
@app.get("/api/dashboard")
async def dashboard():
    today = date.today()
    ar    = load_ar()
    ap    = load_ap()
    conf  = load_conf()
    bank  = load_bank()
    fc    = compute_forecast(weeks=24)

    # Posición bancaria — último saldo registrado por cuenta (no suma de filas)
    bank_total = 0.0
    bank_by_cuenta = {}
    if not bank.empty:
        for cuenta in bank["cuenta"].unique():
            sub = bank[bank["cuenta"] == cuenta]
            saldo_cuenta = float(sub["saldo"].iloc[-1]) if not sub.empty else 0.0
            bank_by_cuenta[cuenta] = saldo_cuenta
            bank_total += saldo_cuenta

    # AR pendiente total
    ar_pend = float(ar.loc[ar["estado"].isin(["Pendiente","Parcialmente cobrado"]), "pendiente"].sum()) if not ar.empty else 0.0
    # AP pendiente total
    ap_pend = float(ap.loc[ap["estado"] == "Pendiente", "pendiente"].sum()) if not ap.empty else 0.0

    # Alertas
    today_dt = today
    ar_venc  = ar.loc[ar["estado"].isin(["Pendiente","Parcialmente cobrado"])] if not ar.empty else pd.DataFrame()
    if not ar_venc.empty:
        ar_venc = ar_venc[ar_venc["fecha_vto"].apply(lambda x: (d := _parse_date(x)) is not None and d < today_dt)]
    cobros_venc_count  = len(ar_venc)
    cobros_venc_amount = float(ar_venc["pendiente"].sum()) if not ar_venc.empty else 0.0

    ap_venc = ap.loc[ap["estado"] == "Pendiente"] if not ap.empty else pd.DataFrame()
    if not ap_venc.empty:
        ap_venc = ap_venc[ap_venc["fecha_vto"].apply(lambda x: (d := _parse_date(x)) is not None and d < today_dt)]
    pagos_venc_count  = len(ap_venc)
    pagos_venc_amount = float(ap_venc["pendiente"].sum()) if not ap_venc.empty else 0.0

    week_end = today + timedelta(days=6 - today.weekday())
    conf_week = conf.loc[conf["estado"] == "Pendiente"] if not conf.empty else pd.DataFrame()
    if not conf_week.empty:
        conf_week = conf_week[conf_week["fecha_vto"].apply(
            lambda x: (d := _parse_date(x)) is not None and today_dt <= d <= week_end
        )]
    conf_count  = len(conf_week)
    conf_amount = float(conf_week["pendiente"].sum()) if not conf_week.empty else 0.0

    # Forecast
    fc_records = fc.to_dict(orient="records")

    # Alerta caja insuficiente — proyección semanal de saldo de caja
    caja_insuf = None
    running_caja = bank_total
    for _, row in fc.iterrows():
        running_caja += row.get("ingresos", 0)
        running_caja -= row.get("pagos", 0)      # caja directa (SEPA, VISA, Standard overflow)
        running_caja -= row.get("conf_venc", 0)  # vencimientos confirming existentes → caja
        if running_caja < 0 and caja_insuf is None:
            caja_insuf = {"semana": row["label"], "deficit": round(-running_caja, 2)}

    return cached_json({
        "bank_total": round(bank_total, 2),
        "bank_by_cuenta": bank_by_cuenta,
        "ar_pendiente": round(ar_pend, 2),
        "ap_pendiente": round(ap_pend, 2),
        "net_forecast": round(bank_total + fc["neto"].sum(), 2),
        "alerts": {
            "cobros_vencidos": {"count": cobros_venc_count, "amount": round(cobros_venc_amount, 2)},
            "pagos_vencidos":  {"count": pagos_venc_count,  "amount": round(pagos_venc_amount,  2)},
            "confirming":      {"count": conf_count,         "amount": round(conf_amount,         2)},
            "caja_insuficiente": caja_insuf,
        },
        "forecast": fc_records,
        "week": f"Semana {today.isocalendar()[1]}",
        "today": today.isoformat(),
    })

# ── AR (Cobros) ───────────────────────────────────────────────────────────────
@app.get("/api/ar")
async def get_ar():
    return cached_json({
        "data": df_to_records(load_ar()),
        "meta": {
            "categorias": AR_CATEGORIAS, "dias_vto": AR_DIAS_VTO,
            "iva": AR_IVA, "estados": AR_ESTADOS,
        }
    })

@app.post("/api/ar")
async def post_ar(request: Request):
    body = await request.json()
    df = add_ar_row(body)
    return {"ok": True, "data": df_to_records(df)}

@app.delete("/api/ar/all")
async def delete_ar_all():
    df = load_ar()
    save_ar(pd.DataFrame(columns=df.columns if not df.empty else AR_COLS))
    return {"ok": True}

@app.delete("/api/ar/{row_id}")
async def delete_ar(row_id: str):
    df = load_ar()
    df = df[df["id"].astype(str) != row_id]
    save_ar(df)
    return {"ok": True}

@app.put("/api/ar/{row_id}")
async def put_ar(row_id: str, request: Request):
    try:
        body = await request.json()
        df = load_ar()
        idx = df[df["id"].astype(str) == row_id].index
        if idx.empty:
            raise HTTPException(404, "Row not found")
        for k, v in body.items():
            if k in df.columns:
                df.at[idx[0], k] = _coerce(k, v)
        save_ar(df)
        return {"ok": True, "data": df_to_records(df)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("PUT AR %s: %s", row_id, e)
        raise HTTPException(500, detail=str(e))

@app.post("/api/ar/import")
async def import_ar(request: Request):
    try:
        body = await request.json()
        rows = body.get("rows", [])
        df = load_ar()
        next_id_val = int(_next_id(df)) if not df.empty else 1
        new_rows = []
        for r in rows:
            r["id"] = str(next_id_val)
            next_id_val += 1
            new_rows.append({c: r.get(c, "") for c in AR_COLS})
        if new_rows:
            df = pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
            save_ar(df)
        return {"ok": True, "data": df_to_records(df)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Import AR: %s", e)
        raise HTTPException(500, detail=str(e))

# ── AP (Pagos) ────────────────────────────────────────────────────────────────
@app.get("/api/ap")
async def get_ap():
    return cached_json({
        "data": df_to_records(load_ap()),
        "meta": {
            "categorias": AP_CATEGORIAS, "dias_vto": AP_DIAS_VTO,
            "iva": AP_IVA, "estados": AP_ESTADOS, "autorizacion": AP_AUTORIZACION,
            "forma_pago": AP_FORMA_PAGO,
        }
    })

@app.post("/api/ap")
async def post_ap(request: Request):
    body = await request.json()
    df = add_ap_row(body)
    return {"ok": True, "data": df_to_records(df)}

@app.post("/api/ap/import")
async def import_ap(request: Request):
    try:
        body = await request.json()
        rows = body.get("rows", [])
        df = load_ap()
        next_id_val = int(_next_id(df)) if not df.empty else 1
        new_rows = []
        for r in rows:
            r["id"] = str(next_id_val)
            next_id_val += 1
            new_rows.append({c: r.get(c, "") for c in AP_COLS})
        if new_rows:
            df = pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
            save_ap(df)
        return {"ok": True, "data": df_to_records(df)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Import AP: %s", e)
        raise HTTPException(500, detail=str(e))

@app.delete("/api/ap/all")
async def delete_ap_all():
    df = load_ap()
    save_ap(pd.DataFrame(columns=df.columns if not df.empty else AP_COLS))
    return {"ok": True}

@app.delete("/api/ap/{row_id}")
async def delete_ap(row_id: str):
    df = load_ap()
    df = df[df["id"].astype(str) != row_id]
    save_ap(df)
    return {"ok": True}

@app.put("/api/ap/{row_id}")
async def put_ap(row_id: str, request: Request):
    try:
        body = await request.json()
        df = load_ap()
        idx = df[df["id"].astype(str) == row_id].index
        if idx.empty:
            raise HTTPException(404, "Row not found")
        for k, v in body.items():
            if k in df.columns:
                df.at[idx[0], k] = _coerce(k, v)
        save_ap(df)
        return {"ok": True, "data": df_to_records(df)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("PUT AP %s: %s", row_id, e)
        raise HTTPException(500, detail=str(e))

# ── CONFIRMING ────────────────────────────────────────────────────────────────
@app.get("/api/config")
async def get_config_api():
    return cached_json({"confirming_limit": float(load_config("confirming_limit", "150000"))})

@app.put("/api/config")
async def put_config_api(request: Request):
    body = await request.json()
    for key, value in body.items():
        save_config(key, str(value))
    return {"ok": True}

@app.get("/api/conf")
async def get_conf():
    return cached_json({"data": df_to_records(load_conf()), "meta": {"estados": CONF_ESTADOS}})

@app.post("/api/conf")
async def post_conf(request: Request):
    body = await request.json()
    df = add_conf_row(body)
    return {"ok": True, "data": df_to_records(df)}

@app.post("/api/conf/import")
async def import_conf(request: Request):
    try:
        body = await request.json()
        rows = body.get("rows", [])
        df = load_conf()
        next_id_val = int(_next_id(df)) if not df.empty else 1
        new_rows = []
        for r in rows:
            r["id"] = str(next_id_val)
            next_id_val += 1
            new_rows.append({c: r.get(c, "") for c in CONF_COLS})
        if new_rows:
            df = pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
            save_conf(df)
        return {"ok": True, "data": df_to_records(df)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Import Conf: %s", e)
        raise HTTPException(500, detail=str(e))

@app.delete("/api/conf/all")
async def delete_conf_all():
    df = load_conf()
    save_conf(pd.DataFrame(columns=df.columns if not df.empty else CONF_COLS))
    return {"ok": True}

@app.delete("/api/conf/{row_id}")
async def delete_conf(row_id: str):
    df = load_conf()
    df = df[df["id"].astype(str) != row_id]
    save_conf(df)
    return {"ok": True}

@app.put("/api/conf/{row_id}")
async def put_conf(row_id: str, request: Request):
    try:
        body = await request.json()
        df = load_conf()
        idx = df[df["id"].astype(str) == row_id].index
        if idx.empty:
            raise HTTPException(404, "Row not found")
        for k, v in body.items():
            if k in df.columns:
                df.at[idx[0], k] = _coerce(k, v)
        save_conf(df)
        return {"ok": True, "data": df_to_records(df)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("PUT Conf %s: %s", row_id, e)
        raise HTTPException(500, detail=str(e))

# ── BANCOS ────────────────────────────────────────────────────────────────────
@app.get("/api/bancos")
async def get_bancos():
    return cached_json({"data": df_to_records(load_bank()), "meta": {"cuentas": BANK_CUENTAS}})

@app.post("/api/bancos")
async def post_banco(request: Request):
    body = await request.json()
    df = add_bank_row(body)
    return {"ok": True, "data": df_to_records(df)}

@app.delete("/api/bancos/{row_id}")
async def delete_banco(row_id: str):
    df = load_bank()
    df = df[df["id"].astype(str) != row_id]
    save_bank(df)
    return {"ok": True}

@app.put("/api/bancos/saldo")
async def put_banco_saldo(request: Request):
    """Upsert el saldo actual de una cuenta (un único registro por cuenta)."""
    try:
        body = await request.json()
        cuenta = str(body.get("cuenta", "")).strip()
        saldo  = float(body.get("saldo", 0))
        fecha  = str(body.get("fecha", ""))
        if not cuenta:
            raise HTTPException(400, detail="cuenta es obligatoria")
        df = load_bank()
        # Eliminar registros anteriores de tipo "Saldo manual" para esta cuenta
        df = df[~((df["cuenta"] == cuenta) & (df["concepto"] == "Saldo manual"))]
        new_row = {
            "id":        str(_next_id(df)),
            "cuenta":    cuenta,
            "fecha":     fecha,
            "concepto":  "Saldo manual",
            "categoria": "Saldo",
            "entrada":   "0",
            "salida":    "0",
            "saldo":     str(saldo),
        }
        df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
        save_bank(df)
        return {"ok": True, "data": df_to_records(df), "meta": {"cuentas": BANK_CUENTAS}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("PUT banco saldo: %s", e)
        raise HTTPException(500, detail=str(e))

@app.post("/api/bancos/import")
async def import_bancos(request: Request):
    try:
        body = await request.json()
        rows = body.get("rows", [])
        df = load_bank()
        next_id_val = int(_next_id(df)) if not df.empty else 1
        new_rows = []
        for r in rows:
            r["id"] = str(next_id_val)
            next_id_val += 1
            new_rows.append(r)
        if new_rows:
            df = pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
            save_bank(df)
        return {"ok": True, "data": df_to_records(df)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Import bancos: %s", e)
        raise HTTPException(500, detail=str(e))

# ── IVA ───────────────────────────────────────────────────────────────────────
_MESES_ES = ["Enero","Febrero","Marzo","Abril","Mayo","Junio",
             "Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"]

import calendar as _calendar

def _iva_vto(year: int, month: int, cuota: float) -> str:
    """
    - A ingresar (cuota >= 0): último día del mes + 20 días
    - A devolver (cuota < 0):  último día del mes + 45 días
    """
    last_day = _calendar.monthrange(year, month)[1]
    base = date(year, month, last_day)
    days = 20 if cuota >= 0 else 45
    vto = base + timedelta(days=days)
    return vto.strftime("%d/%m/%Y")

@app.get("/api/iva")
async def get_iva():
    ar = load_ar()
    ap = load_ap()
    ajustes = load_iva_ajustes()

    months: dict[str, dict] = {}

    # IVA repercutido (AR) — criterio devengo: TODAS las facturas por fecha_factura
    if not ar.empty:
        for _, row in ar.iterrows():
            d = _parse_date(row.get("fecha_factura"))
            if not d: continue
            key = f"{d.year}-{d.month:02d}"
            months.setdefault(key, {"mes": key, "iva_repercutido": 0.0, "iva_soportado": 0.0})
            months[key]["iva_repercutido"] += float(row.get("iva") or 0)

    # IVA soportado (AP) — criterio devengo: TODAS las facturas por fecha_factura
    if not ap.empty:
        for _, row in ap.iterrows():
            d = _parse_date(row.get("fecha_factura"))
            if not d: continue
            key = f"{d.year}-{d.month:02d}"
            months.setdefault(key, {"mes": key, "iva_repercutido": 0.0, "iva_soportado": 0.0})
            months[key]["iva_soportado"] += float(row.get("iva") or 0)

    # Ajustes manuales
    if not ajustes.empty:
        for _, row in ajustes.iterrows():
            key = str(row.get("mes", "")).strip()
            if not key: continue
            months.setdefault(key, {"mes": key, "iva_repercutido": 0.0, "iva_soportado": 0.0})
            months[key]["iva_repercutido"] += float(row.get("ajuste_cobros") or 0)
            months[key]["iva_soportado"]   += float(row.get("ajuste_pagos")  or 0)

    # Rellena meses vacíos: desde el primero con datos hasta
    # max(último mes con datos, hoy + 3 meses) — así nunca faltan meses
    # aunque haya facturas futuras más allá del horizonte de 3 meses.
    today = date.today()
    if months:
        keys_sorted = sorted(months.keys())
        first_key = keys_sorted[0]
        last_key  = keys_sorted[-1]
        start_yr, start_mo = int(first_key[:4]), int(first_key[5:])
        last_data_yr, last_data_mo = int(last_key[:4]), int(last_key[5:])
    else:
        start_yr, start_mo = today.year, today.month
        last_data_yr, last_data_mo = today.year, today.month

    # Mínimo: hoy + 3 meses
    min_end_mo = today.month + 3
    min_end_yr = today.year
    while min_end_mo > 12:
        min_end_mo -= 12
        min_end_yr += 1

    # Usar el mayor de los dos
    if (last_data_yr, last_data_mo) > (min_end_yr, min_end_mo):
        end_yr, end_mo = last_data_yr, last_data_mo
    else:
        end_yr, end_mo = min_end_yr, min_end_mo

    yr, mo = start_yr, start_mo
    while (yr, mo) <= (end_yr, end_mo):
        key = f"{yr}-{mo:02d}"
        months.setdefault(key, {"mes": key, "iva_repercutido": 0.0, "iva_soportado": 0.0})
        mo += 1
        if mo > 12:
            mo = 1
            yr += 1

    result = []
    for key in sorted(months.keys()):
        m = months[key]
        yr, mo = int(key[:4]), int(key[5:])
        # cuota = repercutido - soportado
        # positivo → A INGRESAR en Hacienda (salida de caja)
        # negativo → A DEVOLVER por Hacienda (entrada de caja)
        cuota = round(m["iva_repercutido"] - m["iva_soportado"], 2)
        result.append({
            "mes":            key,
            "mes_label":      f"{_MESES_ES[mo - 1]} {yr}",
            "iva_repercutido": round(m["iva_repercutido"], 2),
            "iva_soportado":   round(m["iva_soportado"],   2),
            "cuota":           cuota,          # + = a pagar, - = a devolver
            "vto_hacienda":    _iva_vto(yr, mo, cuota),
        })

    return {"data": result}

@app.get("/api/iva-ajustes")
async def get_iva_ajustes():
    return cached_json({"data": df_to_records(load_iva_ajustes())})

@app.post("/api/iva-ajustes")
async def post_iva_ajuste(req: Request):
    body = await req.json()
    df = add_iva_ajuste_row({
        "mes":           str(body.get("mes", "")),
        "concepto":      str(body.get("concepto", "")),
        "ajuste_cobros": float(body.get("ajuste_cobros") or 0),
        "ajuste_pagos":  float(body.get("ajuste_pagos")  or 0),
        "notas":         str(body.get("notas", "")),
    })
    return {"ok": True, "data": df_to_records(df)}

@app.put("/api/iva-ajustes/{row_id}")
async def put_iva_ajuste(row_id: str, request: Request):
    try:
        body = await request.json()
        df = load_iva_ajustes()
        idx = df[df["id"].astype(str) == row_id].index
        if idx.empty:
            raise HTTPException(404, "Row not found")
        for k, v in body.items():
            if k in df.columns:
                df.at[idx[0], k] = _coerce(k, v)
        save_iva_ajustes(df)
        return {"ok": True, "data": df_to_records(df)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("PUT IVA ajuste %s: %s", row_id, e)
        raise HTTPException(500, detail=str(e))

@app.delete("/api/iva-ajustes/all")
async def delete_iva_ajustes_all():
    df = load_iva_ajustes()
    save_iva_ajustes(pd.DataFrame(columns=df.columns if not df.empty else ["id","mes","concepto","ajuste_cobros","ajuste_pagos","notas"]))
    return {"ok": True}

@app.delete("/api/iva-ajustes/{id}")
async def delete_iva_ajuste(id: str):
    df = load_iva_ajustes()
    df = df[df["id"].astype(str) != str(id)]
    save_iva_ajustes(df)
    return {"ok": True}

# ── ESCENARIOS ────────────────────────────────────────────────────────────────
@app.get("/api/escenarios")
async def get_escenarios():
    base = compute_forecast(weeks=24).to_dict(orient="records")
    projs = df_to_records(load_proj())
    flows = df_to_records(load_flows())
    return {"base": base, "proyectos": projs, "flujos": flows}

@app.post("/api/escenarios/proyecto")
async def add_proyecto(request: Request):
    body = await request.json()
    df = add_proj_row(body)
    return {"ok": True, "data": df_to_records(df)}

@app.delete("/api/escenarios/proyecto/{proj_id}")
async def del_proyecto(proj_id: str):
    df = load_proj()
    df = df[df["id"].astype(str) != proj_id]
    # Also delete all flujos for this project
    flows = load_flows()
    flows = flows[flows["proyecto_id"].astype(str) != proj_id]
    save_proj(df)
    save_flows(flows)
    return {"ok": True}

@app.post("/api/escenarios/flujo")
async def add_flujo(request: Request):
    body = await request.json()
    df = add_flow_row(body)
    return {"ok": True, "data": df_to_records(df)}

@app.delete("/api/escenarios/flujo/{flow_id}")
async def del_flujo(flow_id: str):
    df = load_flows()
    df = df[df["id"].astype(str) != flow_id]
    save_flows(df)
    return {"ok": True}

# ── RUN ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
