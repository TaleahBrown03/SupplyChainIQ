"""PostgreSQL storage for SupplyChainIQ.

The analysis code in engine.py, real_bids.py, and price_trends.py works on
pandas DataFrames. This module moves those DataFrames in and out of the
database, so the rules stay in one place and the storage can change without
touching them.

Set DATABASE_URL to point at your database, for example
    postgresql+psycopg://sciq:sciq@localhost:5432/sciq
Any SQLAlchemy URL works; the tests use SQLite.
"""
from __future__ import annotations

import os

import pandas as pd
from sqlalchemy import (Column, Date, Float, ForeignKey, Integer, MetaData, String, Table, Text,
                        create_engine, delete, func, inspect, or_, select, text)
from sqlalchemy.engine import Engine

from . import engine as e
from . import price_trends as pt
from . import real_bids as rb

DEFAULT_URL = "postgresql+psycopg://sciq:sciq@localhost:5432/sciq"

metadata = MetaData()

materials = Table(
    "materials", metadata,
    Column("material_id", String(32), primary_key=True),
    Column("package", String(100), nullable=False),
    Column("csi_division", String(10)),
    Column("description", Text, nullable=False),
    Column("unit", String(20), nullable=False),
    Column("quantity", Float, nullable=False),
    Column("budget_unit_cost", Float, nullable=False),
    Column("need_by_date", Date, nullable=False),
    Column("status", String(20), nullable=False),
)

bids = Table(
    "bids", metadata,
    Column("bid_id", String(32), primary_key=True),
    Column("material_id", String(32), ForeignKey("materials.material_id"), nullable=False),
    Column("supplier", String(200), nullable=False),
    Column("unit_price", Float, nullable=False),
    Column("freight", Float, nullable=False),
    Column("lead_time_weeks", Integer, nullable=False),
    Column("exclusions", Text),
    Column("exclusion_allowance", Float, nullable=False),
    Column("valid_until", Date),
)

purchase_orders = Table(
    "purchase_orders", metadata,
    Column("po_number", String(32), primary_key=True),
    Column("material_id", String(32), ForeignKey("materials.material_id"), nullable=False),
    Column("supplier", String(200), nullable=False),
    Column("order_date", Date, nullable=False),
    Column("promised_date", Date, nullable=False),
    Column("received_date", Date),
    Column("po_amount", Float, nullable=False),
)

odot_bid_items = Table(
    "odot_bid_items", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("bid_date", Date, nullable=False),
    Column("year", Integer),
    Column("quarter", String(4)),
    Column("contract_no", String(20), nullable=False, index=True),
    Column("region", Integer),
    Column("project_name", Text),
    Column("item_no", String(20), nullable=False, index=True),
    Column("item_description", Text),
    Column("units", String(20)),
    Column("quantity", Float),
    Column("unit_price", Float),
    Column("extended_amount", Float),
    Column("vendor_ranking", Integer),
    # Added for multi-state DOT data. NULL state means a row loaded before the
    # column existed, which was always Oregon.
    Column("state", String(2), index=True),
    Column("bidder_name", Text),
)

ppi_observations = Table(
    "ppi_observations", metadata,
    Column("series_id", String(32), primary_key=True),
    Column("observation_date", Date, primary_key=True),
    Column("value", Float, nullable=False),
)

PROJECT_TABLES = {"materials": materials, "bids": bids, "purchase_orders": purchase_orders}


def get_engine(url: str | None = None) -> Engine:
    return create_engine(url or os.environ.get("DATABASE_URL", DEFAULT_URL), future=True)


def create_schema(engine: Engine) -> None:
    metadata.create_all(engine)
    # create_all doesn't add columns to an existing table, so add the
    # multi-state columns to databases made before they existed.
    have = {c["name"] for c in inspect(engine).get_columns(odot_bid_items.name)}
    with engine.begin() as conn:
        for col in ("state", "bidder_name"):
            if col not in have:
                kind = odot_bid_items.c[col].type.compile(engine.dialect)
                conn.execute(text(f"ALTER TABLE {odot_bid_items.name} ADD COLUMN {col} {kind}"))


def _for_db(df: pd.DataFrame, table: Table) -> pd.DataFrame:
    """Keep the table's columns and turn timestamps into plain dates."""
    cols = [c.name for c in table.columns if c.name in df.columns]
    out = df[cols].copy()
    for c in table.columns:
        if isinstance(c.type, Date) and c.name in out:
            out[c.name] = pd.to_datetime(out[c.name]).dt.date
            out[c.name] = out[c.name].astype(object).where(out[c.name].notna(), None)
    return out


# ---------------------------------------------------------------- project data

def replace_project(engine: Engine, frames: dict[str, pd.DataFrame]) -> None:
    """Validate the three project tables and replace what is stored, all or nothing."""
    clean = e.validate(frames)
    with engine.begin() as conn:
        for t in (purchase_orders, bids, materials):        # children first
            conn.execute(delete(t))
        for name in ("materials", "bids", "purchase_orders"):  # parents first
            t = PROJECT_TABLES[name]
            _for_db(clean[name], t).to_sql(t.name, conn, if_exists="append", index=False)


def load_project(engine: Engine) -> dict[str, pd.DataFrame]:
    with engine.connect() as conn:
        frames = {name: pd.read_sql(select(t), conn) for name, t in PROJECT_TABLES.items()}
    frames["materials"]["csi_division"] = frames["materials"]["csi_division"].astype(str)
    return e.validate(frames)


# ---------------------------------------------------------------- DOT bids

STATES = ("NY", "OR")


def _state_filter(state: str):
    c = odot_bid_items.c.state
    return or_(c == state, c.is_(None)) if state == "OR" else c == state


def replace_odot(engine: Engine, df: pd.DataFrame, state: str = "OR") -> None:
    """Replace one state's DOT bid rows (other states are kept)."""
    df = df.assign(state=state)
    with engine.begin() as conn:
        conn.execute(delete(odot_bid_items).where(_state_filter(state)))
        _for_db(df, odot_bid_items).to_sql(odot_bid_items.name, conn, if_exists="append",
                                           index=False, chunksize=5000)


def load_odot(engine: Engine, state: str = "OR") -> pd.DataFrame | None:
    """One state's DOT rows prepared for analysis, or None when it has none."""
    with engine.connect() as conn:
        df = pd.read_sql(select(odot_bid_items).where(_state_filter(state))
                         .order_by(odot_bid_items.c.id), conn)
    if df.empty:
        return None
    df = df.drop(columns="id")
    if df["bidder_name"].isna().all():
        df = df.drop(columns="bidder_name")
    df["contract_no"] = df["contract_no"].astype(str)
    df["item_no"] = df["item_no"].astype(str)
    return rb.prepare(df)


# ---------------------------------------------------------------- price index

def replace_ppi(engine: Engine, wide: pd.DataFrame) -> None:
    """Store a wide PPI table (date index, one column per series) in long form."""
    long = (wide.rename_axis("observation_date").reset_index()
            .melt(id_vars="observation_date", var_name="series_id", value_name="value")
            .dropna(subset=["value"]))
    with engine.begin() as conn:
        conn.execute(delete(ppi_observations))
        _for_db(long, ppi_observations).to_sql(ppi_observations.name, conn,
                                               if_exists="append", index=False, chunksize=5000)


def load_ppi(engine: Engine) -> pd.DataFrame | None:
    with engine.connect() as conn:
        long = pd.read_sql(select(ppi_observations), conn)
    if long.empty:
        return None
    wide = long.pivot(index="observation_date", columns="series_id", values="value")
    wide.columns.name = None
    known = [s for s in pt.SERIES_NAMES if s in wide.columns]
    wide = wide[known + [c for c in wide.columns if c not in known]]
    return pt.prepare(wide.reset_index())


def counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {t.name: conn.execute(select(func.count()).select_from(t)).scalar_one()
                for t in metadata.sorted_tables}


def odot_counts(engine: Engine) -> dict[str, int]:
    """DOT bid rows per state."""
    with engine.connect() as conn:
        return {s: conn.execute(select(func.count()).select_from(odot_bid_items)
                                .where(_state_filter(s))).scalar_one() for s in STATES}
