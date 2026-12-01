"""SupplyChainIQ API. Run with:  uvicorn sciq.api:app --reload

Every number comes from engine.py, real_bids.py, or price_trends.py; this
module only loads data from the database, calls those functions, and turns
the results into JSON.
"""
from __future__ import annotations

import datetime as dt
import math
import threading
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import db
from . import engine as e
from . import price_trends as pt
from . import real_bids as rb
from . import seed as seed_mod

DEFAULT_AS_OF = dt.date(2026, 12, 1)
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

# Risk labels grouped by how urgent they are, for status colors in the UI.
RISK_LEVEL = {
    "Past order-by date": "critical", "Promised after need-by date": "critical",
    "PO past promised date": "critical", "Order soon": "warning", "Needs bids": "warning",
    "Ordered, inside buffer": "warning", "On track": "ok", "Ordered, on track": "ok",
    "Delivered": "done",
}


# ---------------------------------------------------------------- JSON helpers

def jsonable(obj):
    """Convert pandas / numpy values into plain JSON types (NaN becomes null)."""
    if isinstance(obj, pd.DataFrame):
        return records(obj)
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if obj is None or obj is pd.NaT or obj is pd.NA:
        return None
    if isinstance(obj, (pd.Timestamp, dt.datetime)):
        return obj.strftime("%Y-%m-%d")
    if isinstance(obj, dt.date):
        return obj.isoformat()
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    return obj


def records(df: pd.DataFrame) -> list[dict]:
    return [jsonable(r) for r in df.astype(object).to_dict(orient="records")]


# ---------------------------------------------------------------- data store

class Store:
    """Loads data from the database once and caches the analysis results.

    Importing new data bumps `version`, which clears every cached result.
    """

    def __init__(self, engine=None):
        self.engine = engine or db.get_engine()
        self.version = 0
        self._lock = threading.Lock()

    def invalidate(self):
        with self._lock:
            self.version += 1
            self.project.cache_clear()
            self.project_info.cache_clear()
            self.results.cache_clear()
            self.odot.cache_clear()
            self.odot_contract.cache_clear()
            self.ppi.cache_clear()

    @lru_cache(maxsize=1)
    def project(self):
        return db.load_project(self.engine)

    @lru_cache(maxsize=1)
    def project_info(self):
        return db.load_project_info(self.engine)

    @lru_cache(maxsize=64)
    def results(self, as_of: dt.date, buffer_weeks: int, warning_days: int):
        s = self.settings(as_of, buffer_weeks, warning_days)
        return e.run_all(self.project(), s)

    @staticmethod
    def settings(as_of, buffer_weeks, warning_days) -> e.Settings:
        return e.Settings(as_of=pd.Timestamp(as_of), buffer_weeks=buffer_weeks,
                          warning_days=warning_days)

    @lru_cache(maxsize=len(db.STATES))
    def odot(self, state: str):
        df = db.load_odot(self.engine, state)
        if df is None:
            return None
        summary = rb.contract_summary(df)
        headline = rb.headline(df, summary)
        # Only states that publish bidder names can count contractors.
        headline["contractors"] = int(df["bidder_name"].nunique()) if "bidder_name" in df else None
        return {"df": df, "summary": summary, "headline": headline,
                "items": rb.common_items(df, min_contracts=8),
                "contractors": rb.contractor_stats(df) if "bidder_name" in df else None}

    @lru_cache(maxsize=256)
    def odot_contract(self, state: str, contract_no: str) -> dict:
        """One contract's leveling, ready for JSON. Raises KeyError if there's no such contract."""
        return contract_detail(self.odot(state), contract_no)

    @lru_cache(maxsize=1)
    def ppi(self):
        return db.load_ppi(self.engine)


app = FastAPI(title="SupplyChainIQ API", version="2.0")
app.add_middleware(GZipMiddleware, minimum_size=1000)
store: Store | None = None


def get_store() -> Store:
    global store
    if store is None:
        store = Store()
    return store


class Params:
    """The settings every project screen shares (the old sidebar)."""

    def __init__(self,
                 as_of: dt.date = Query(DEFAULT_AS_OF, description="The 'today' used for dates"),
                 buffer_weeks: int = Query(2, ge=0, le=12),
                 warning_days: int = Query(14, ge=1, le=90)):
        self.as_of, self.buffer_weeks, self.warning_days = as_of, buffer_weeks, warning_days

    def key(self):
        return self.as_of, self.buffer_weeks, self.warning_days


def run(p: Params, st: Store) -> dict:
    try:
        return st.results(*p.key())
    except e.DataError as err:
        raise HTTPException(400, f"Data problem: {err}") from err


def with_level(schedule: pd.DataFrame) -> pd.DataFrame:
    return schedule.assign(level=schedule["risk"].map(RISK_LEVEL).fillna("ok"))


# ---------------------------------------------------------------- project endpoints

@app.get("/api/meta")
def meta(st: Store = Depends(get_store)):
    tables = db.counts(st.engine)
    return {"default_as_of": DEFAULT_AS_OF.isoformat(), "default_buffer_weeks": 2,
            "default_warning_days": 14, "risk_levels": RISK_LEVEL,
            "tables": tables, "has_odot": tables["odot_bid_items"] > 0,
            "has_ppi": tables["ppi_observations"] > 0, "project": st.project_info(),
            "samples": {k: seed_mod.sample_info(k)["name"] for k in seed_mod.SAMPLES}}


@app.get("/api/dashboard")
def dashboard(p: Params = Depends(), st: Store = Depends(get_store)):
    r = run(p, st)
    sched = with_level(r["schedule"])
    attention = sched[sched["level"].isin(["critical", "warning"])]
    risk_counts = sched.groupby("level").size().to_dict()
    return jsonable({"kpis": r["kpis"], "attention": attention, "budget": r["budget"],
                     "recommendations": r["recommendations"], "risk_counts": risk_counts})


@app.get("/api/packages")
def packages(p: Params = Depends(), st: Store = Depends(get_store)):
    """Trade packages and their materials, for the bid comparison picker."""
    r = run(p, st)
    m = st.project()["materials"]
    lev = r["leveled"]
    bid_counts = lev.groupby("material_id").size()
    actions = r["recommendations"].set_index("material_id")["action"]
    out = []
    for pkg, g in m.groupby("package", sort=True):
        out.append({"package": pkg, "materials": [
            {"material_id": row.material_id, "description": row.description, "status": row.status,
             "bids": int(bid_counts.get(row.material_id, 0)),
             "action": actions.get(row.material_id, "Already ordered")}
            for row in g.itertuples()]})
    return out


@app.get("/api/materials/{material_id}/comparison")
def comparison(material_id: str, p: Params = Depends(), st: Store = Depends(get_store)):
    r = run(p, st)
    s = st.settings(*p.key())
    try:
        c = e.bid_comparison(r["leveled"], r["recommendations"], st.project()["materials"],
                             material_id, s)
    except KeyError:
        raise HTTPException(404, f"No material {material_id}")
    cols = ["bid_id", "supplier", "unit_price", "material_cost", "freight", "exclusions",
            "exclusion_allowance", "leveled_total", "vs_budget", "lead_time_weeks",
            "arrives_if_ordered_today", "valid_until", "bid_valid", "meets_schedule",
            "qualified", "note"]
    c["bids"] = c["bids"][cols]
    # NYSDOT price check: what NY highway bidders charged for the same pay item.
    ny = st.odot("NY") if c["material"]["pay_item"] else None
    c["price_check"] = rb.price_check(ny["df"], c["material"]["pay_item"]) if ny else None
    return jsonable(c)


@app.get("/api/recommendations")
def recommendations(p: Params = Depends(), st: Store = Depends(get_store)):
    return jsonable(run(p, st)["recommendations"])


@app.get("/api/schedule")
def schedule(p: Params = Depends(), st: Store = Depends(get_store)):
    return jsonable(with_level(run(p, st)["schedule"]))


@app.get("/api/purchase-orders")
def purchase_orders(p: Params = Depends(), st: Store = Depends(get_store)):
    pos = run(p, st)["pos"]
    cols = ["po_number", "material_id", "description", "supplier", "order_date",
            "promised_date", "received_date", "need_by_date", "po_amount", "state",
            "days_late", "on_time", "po_status"]
    return jsonable(pos[cols])


@app.get("/api/budget")
def budget(p: Params = Depends(), st: Store = Depends(get_store)):
    return jsonable(run(p, st)["budget"])


@app.get("/api/suppliers")
def suppliers(p: Params = Depends(), st: Store = Depends(get_store)):
    return jsonable(run(p, st)["suppliers"])


@app.get("/api/suppliers/{name}")
def supplier_detail(name: str, p: Params = Depends(), st: Store = Depends(get_store)):
    r = run(p, st)
    card = r["suppliers"][r["suppliers"]["supplier"] == name]
    if card.empty:
        raise HTTPException(404, f"No supplier {name}")
    lev = r["leveled"][r["leveled"]["supplier"] == name]
    bids = lev.assign(result=np.where(lev["recommended"], "Recommended", lev["note"]))[
        ["bid_id", "material_id", "package", "description", "unit_price", "leveled_total",
         "vs_budget", "lead_time_weeks", "valid_until", "result"]]
    pos = r["pos"][r["pos"]["supplier"] == name][
        ["po_number", "material_id", "description", "promised_date", "received_date",
         "po_amount", "po_status", "on_time"]]
    return jsonable({"scorecard": card.iloc[0].to_dict(), "bids": bids, "purchase_orders": pos})


@app.post("/api/project/import")
async def import_project(materials: UploadFile = File(...), bids: UploadFile = File(...),
                         purchase_orders: UploadFile = File(...),
                         st: Store = Depends(get_store)):
    """Replace the project data with three uploaded CSVs (validated first)."""
    try:
        frames = {
            "materials": pd.read_csv(materials.file, dtype=e.CSV_DTYPES),
            "bids": pd.read_csv(bids.file),
            "purchase_orders": pd.read_csv(purchase_orders.file),
        }
        db.replace_project(st.engine, frames)
    except (e.DataError, KeyError) as err:
        raise HTTPException(400, f"Data problem: {err}") from err
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as err:
        raise HTTPException(400, f"Could not read CSV: {err}") from err
    st.invalidate()
    return {"ok": True, "tables": db.counts(st.engine)}


@app.post("/api/project/reset")
def reset_project(sample: Literal["ny", "building"] = Query(seed_mod.DEFAULT_SAMPLE,
                  description="ny: the sample built from NYSDOT contract D265689; building: the fictional building"),
                  st: Store = Depends(get_store)):
    """Replace the project with one of the sample projects."""
    seed_mod.load_sample(st.engine, sample)
    st.invalidate()
    return {"ok": True, "tables": db.counts(st.engine)}


# ---------------------------------------------------------------- DOT bid endpoints
# The paths keep their original /api/odot/ names; ?state= picks the state.

State = Literal["NY", "OR"]
STATE_QUERY = Query("NY", description="Which state's DOT bids: NY (New York) or OR (Oregon)")


def odot_or_404(st: Store, state: str):
    o = st.odot(state)
    if o is None:
        raise HTTPException(404, f"DOT bid data for {state} not loaded. Run python -m sciq.seed.")
    return o


@app.get("/api/odot/summary")
def odot_summary(state: State = STATE_QUERY, st: Store = Depends(get_store)):
    o = odot_or_404(st, state)
    return jsonable({"state": state, "headline": o["headline"], "contracts": o["summary"]})


def contract_detail(o: dict, contract_no: str) -> dict:
    df = o["df"]
    one = df[df["contract_no"] == contract_no]
    if one.empty:
        raise KeyError(contract_no)
    totals = rb.bidder_totals(one)
    sheet = rb.leveling_sheet(df, contract_no)
    order = totals["bidder"].tolist()
    price_cols = {f"{b} unit price": b for b in order}
    lines = []
    for row in sheet.to_dict(orient="records"):
        lines.append({
            "item_no": row["item_no"], "item": row["item"], "quantity": row["quantity"],
            "prices": {b: row[c] for c, b in price_cols.items()},
            "median_unit_price": row["median_unit_price"], "spread_pct": row["spread_pct"],
            "outlier_bid": bool(row["outlier_bid"]), "low_vs_second": row["low_vs_second"],
            "low_bidder_amount": row["low_bidder_amount"],
        })
    drivers = sorted(lines, key=lambda x: abs(x["low_vs_second"] or 0), reverse=True)[:5] \
        if len(order) > 1 else []
    info = o["summary"][o["summary"]["contract_no"] == contract_no].iloc[0].to_dict()
    return jsonable({"contract": info, "bidders": order, "totals": totals, "lines": lines,
                     "drivers": drivers, "flagged": sum(x["outlier_bid"] for x in lines)})


@app.get("/api/odot/contracts/{contract_no}")
def odot_contract(contract_no: str, state: State = STATE_QUERY, st: Store = Depends(get_store)):
    odot_or_404(st, state)
    try:
        return st.odot_contract(state, contract_no)
    except KeyError:
        raise HTTPException(404, f"No contract {contract_no}")


@app.get("/api/odot/contractors")
def odot_contractors(state: State = STATE_QUERY, st: Store = Depends(get_store)):
    """Bids, wins, and losing margins per contractor (states that publish names only)."""
    o = odot_or_404(st, state)
    if o["contractors"] is None:
        raise HTTPException(404, f"{state} DOT data doesn't name bidders, so there are no contractor stats.")
    return jsonable(o["contractors"])


@app.get("/api/odot/items")
def odot_items(state: State = STATE_QUERY, st: Store = Depends(get_store)):
    return jsonable(odot_or_404(st, state)["items"])


@app.get("/api/odot/benchmark")
def odot_benchmark(item_no: str, item: str | None = None, state: State = STATE_QUERY,
                   st: Store = Depends(get_store)):
    o = odot_or_404(st, state)
    bench = rb.item_benchmark(o["df"], item_no, item)
    if bench.empty:
        raise HTTPException(404, f"No bids for item {item_no}")
    return jsonable({
        "rows": bench,
        "contracts": len(bench),
        "median_winning_price": bench["low_bidder_price"].median(),
        "lowest": bench["lowest"].min(), "highest": bench["highest"].max(),
    })


# ---------------------------------------------------------------- price trends

def ppi_or_404(st: Store):
    ppi = st.ppi()
    if ppi is None:
        raise HTTPException(404, "PPI data not loaded. Run python -m sciq.seed.")
    return ppi


@app.get("/api/prices")
def prices(since_year: int = Query(2015, ge=1900), st: Store = Depends(get_store)):
    ppi = ppi_or_404(st)
    series = ppi[ppi.index.year >= since_year].reset_index()
    return jsonable({"summary": pt.summary(ppi), "names": pt.SERIES_NAMES,
                     "package_series": pt.PACKAGE_SERIES, "default_series": pt.DEFAULT_SERIES,
                     "series": series, "first_year": int(ppi.index.year.min())})


@app.get("/api/prices/escalation")
def escalation(delay_months: int = Query(3, ge=1, le=24), p: Params = Depends(),
               st: Store = Depends(get_store)):
    ppi = ppi_or_404(st)
    r = run(p, st)
    esc = pt.escalation(r["recommendations"], st.project()["materials"], ppi, delay_months)
    return jsonable({"rows": esc, "total": esc["cost_of_waiting"].sum(),
                     "delay_months": delay_months})


# ---------------------------------------------------------------- built frontend

if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        """Serve the React app; client-side routes all get index.html."""
        if path.startswith("api/"):
            raise HTTPException(404)
        file = (FRONTEND_DIST / path).resolve()
        inside = file.is_relative_to(FRONTEND_DIST.resolve())
        return FileResponse(file if path and inside and file.is_file()
                            else FRONTEND_DIST / "index.html")
