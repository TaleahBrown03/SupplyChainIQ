"""Core logic for SupplyChainIQ.

Everything the dashboard shows comes from the functions in this file, so the
dashboard and the tests always use the same rules.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

REQUIRED_COLUMNS = {
    "materials": [
        "material_id", "package", "csi_division", "description", "unit",
        "quantity", "budget_unit_cost", "need_by_date", "status",
    ],
    "bids": [
        "bid_id", "material_id", "supplier", "unit_price", "freight",
        "lead_time_weeks", "exclusions", "exclusion_allowance", "valid_until",
    ],
    "purchase_orders": [
        "po_number", "material_id", "supplier", "order_date",
        "promised_date", "received_date", "po_amount",
    ],
}

DATE_COLUMNS = {
    "materials": ["need_by_date"],
    "bids": ["valid_until"],
    "purchase_orders": ["order_date", "promised_date", "received_date"],
}

# Read as text so codes like "03" and pay items like "606.10" keep their digits.
CSV_DTYPES = {"csi_division": str, "pay_item": str}

STATUSES = ["Not bid", "Bidding", "Awarded", "Ordered", "Delivered"]
ORDERED_STATUSES = {"Ordered", "Delivered"}


@dataclass
class Settings:
    """Values the user can change in the sidebar."""

    as_of: pd.Timestamp
    buffer_weeks: int = 2      # safety time between delivery and need-by date
    warning_days: int = 14     # how soon an order-by date counts as "due soon"


class DataError(ValueError):
    """Raised when an input file is missing columns or has bad values."""


# ---------------------------------------------------------------- loading

def load_data(data_dir: Path | str = DATA_DIR) -> dict[str, pd.DataFrame]:
    """Read the three CSV files, check them, and return clean DataFrames."""
    data_dir = Path(data_dir)
    frames = {}
    for name in REQUIRED_COLUMNS:
        path = data_dir / f"{name}.csv"
        if not path.exists():
            raise DataError(f"Missing file: {path.name}")
        df = pd.read_csv(path, dtype=CSV_DTYPES)
        frames[name] = df
    return validate(frames)


def validate(frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Check columns, dates, numbers, and links between files."""
    out = {}
    for name, cols in REQUIRED_COLUMNS.items():
        df = frames[name].copy()
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise DataError(f"{name}: missing columns {missing}")
        for col in DATE_COLUMNS[name]:
            parsed = pd.to_datetime(df[col], errors="coerce")
            bad = parsed.isna() & df[col].notna() & (df[col].astype(str).str.strip() != "")
            if bad.any():
                raise DataError(f"{name}: unreadable dates in {col}: {df.loc[bad, col].tolist()}")
            df[col] = parsed
        out[name] = df

    m, b, p = out["materials"], out["bids"], out["purchase_orders"]

    if m["material_id"].duplicated().any():
        raise DataError("materials: duplicate material_id values")
    if b["bid_id"].duplicated().any():
        raise DataError("bids: duplicate bid_id values")
    if p["po_number"].duplicated().any():
        raise DataError("purchase_orders: duplicate po_number values")

    unknown_status = set(m["status"]) - set(STATUSES)
    if unknown_status:
        raise DataError(f"materials: unknown status values {sorted(unknown_status)}")
    if m["need_by_date"].isna().any():
        raise DataError("materials: every material needs a need_by_date")
    for col in ("order_date", "promised_date"):
        if p[col].isna().any():
            raise DataError(f"purchase_orders: every PO needs a {col}")

    for name, df, cols in [
        ("materials", m, ["quantity", "budget_unit_cost"]),
        ("bids", b, ["unit_price", "freight", "lead_time_weeks", "exclusion_allowance"]),
        ("purchase_orders", p, ["po_amount"]),
    ]:
        for col in cols:
            df[col] = pd.to_numeric(df[col].fillna(0) if col in ("freight", "exclusion_allowance") else df[col],
                                    errors="coerce")
            if df[col].isna().any() or (df[col] < 0).any():
                raise DataError(f"{name}: {col} must be a number of zero or more")
    if (b["lead_time_weeks"] % 1 != 0).any():
        raise DataError("bids: lead_time_weeks must be whole weeks")

    known = set(m["material_id"])
    for name, df in [("bids", b), ("purchase_orders", p)]:
        orphans = set(df["material_id"]) - known
        if orphans:
            raise DataError(f"{name}: material_id not in materials: {sorted(orphans)}")

    # One PO per material, and the material's status has to agree with it.
    # Otherwise the schedule and budget would quietly disagree.
    if p["material_id"].duplicated().any():
        dupes = sorted(set(p.loc[p["material_id"].duplicated(), "material_id"]))
        raise DataError(f"purchase_orders: more than one PO for {dupes} (one PO per material)")
    status = m.set_index("material_id")["status"]
    with_po = set(p["material_id"])
    not_ordered = sorted(mid for mid in with_po if status[mid] not in ORDERED_STATUSES)
    if not_ordered:
        raise DataError(f"materials: {not_ordered} have a PO but status is not Ordered or Delivered")
    no_po = sorted(set(status[status.isin(ORDERED_STATUSES)].index) - with_po)
    if no_po:
        raise DataError(f"materials: {no_po} are Ordered or Delivered but have no PO")

    b["exclusions"] = b["exclusions"].fillna("")
    return out


# ---------------------------------------------------------------- helpers

def _select(conditions, choices, default, index) -> pd.Series:
    """np.select as a string Series: the first true condition picks the choice."""
    if len(index) == 0:
        # Matches what the row-by-row .apply gave for an empty table.
        return pd.Series(index=index, dtype="float64")
    conds = [np.asarray(pd.Series(c, index=index).fillna(False), dtype=bool) for c in conditions]
    picks = [np.asarray(pd.Series(c, index=index), dtype=object) if isinstance(c, pd.Series)
             else c for c in choices]
    default = np.asarray(default, dtype=object) if isinstance(default, pd.Series) else default
    return pd.Series(np.select(conds, picks, default=default), index=index, dtype="str")


def _all_nat_as_seconds(dates: pd.Series) -> pd.Series:
    """An all-empty date column is datetime64[s], as the row-built table gave."""
    return dates.astype("datetime64[s]") if dates.isna().all() else dates


# ---------------------------------------------------------------- bid leveling

def level_bids(materials: pd.DataFrame, bids: pd.DataFrame, s: Settings) -> pd.DataFrame:
    """Put every bid on the same basis and rank them per material.

    Leveled total = unit price x quantity + freight + an allowance for any scope
    the supplier excluded. A bid is *qualified* when it is still valid on the
    as-of date and, if ordered on that date, would arrive at least
    `buffer_weeks` before the material is needed. The recommended bid is the
    lowest leveled total among qualified bids.
    """
    df = bids.merge(
        materials[["material_id", "package", "description", "unit", "quantity",
                   "budget_unit_cost", "need_by_date"]],
        on="material_id", how="left",
    )
    df["material_cost"] = df["unit_price"] * df["quantity"]
    df["leveled_total"] = df["material_cost"] + df["freight"] + df["exclusion_allowance"]
    df["budget"] = df["budget_unit_cost"] * df["quantity"]
    df["vs_budget"] = df["leveled_total"] - df["budget"]
    df["arrives_if_ordered_today"] = s.as_of + pd.to_timedelta(df["lead_time_weeks"] * 7, unit="D")
    latest_ok = df["need_by_date"] - pd.Timedelta(weeks=s.buffer_weeks)
    df["meets_schedule"] = df["arrives_if_ordered_today"] <= latest_ok
    df["bid_valid"] = df["valid_until"] >= s.as_of
    df["qualified"] = df["meets_schedule"] & df["bid_valid"]
    # Only materials still being bought get a recommendation; bids on ordered
    # materials are kept for the supplier scorecard.
    status = df["material_id"].map(materials.set_index("material_id")["status"])
    df["open"] = ~status.isin(ORDERED_STATUSES)

    expired, slow = ~df["bid_valid"], ~df["meets_schedule"]
    df["note"] = _select(
        [~df["open"], expired & slow, expired, slow],
        ["Already ordered", "bid expired; lead time misses need-by date", "bid expired",
         "lead time misses need-by date"],
        "Qualified", df.index)
    df["rank"] = (
        df[df["qualified"] & df["open"]]
        .groupby("material_id")["leveled_total"]
        .rank(method="first")
    )
    df["recommended"] = df["rank"] == 1
    df["lowest_price"] = df["leveled_total"] == df.groupby("material_id")["leveled_total"].transform("min")
    return df.sort_values(["material_id", "qualified", "leveled_total"],
                          ascending=[True, False, True]).reset_index(drop=True)


def recommendations(leveled: pd.DataFrame, materials: pd.DataFrame) -> pd.DataFrame:
    """One row per material that still needs a purchase decision."""
    open_items = materials[~materials["status"].isin(ORDERED_STATUSES)]
    cols = ["material_id", "supplier", "leveled_total", "lead_time_weeks", "vs_budget"]
    rec = leveled[leveled["recommended"]][cols]
    # No qualified bid: fall back to the fastest bid, since that is the best
    # chance of meeting the date. The action column says it needs expediting.
    no_rec = set(leveled.loc[leveled["open"], "material_id"]) - set(rec["material_id"])
    fastest = (leveled[leveled["material_id"].isin(no_rec)]
               .sort_values(["lead_time_weeks", "leveled_total"])
               .groupby("material_id").head(1)[cols])
    rec = pd.concat([rec, fastest], ignore_index=True)
    rec = rec[rec["material_id"].isin(open_items["material_id"])]
    lowest = (leveled.sort_values("leveled_total")
              .groupby("material_id").first()[["supplier", "leveled_total"]]
              .rename(columns={"supplier": "lowest_supplier", "leveled_total": "lowest_total"}))
    counts = leveled.groupby("material_id").agg(bids=("bid_id", "count"),
                                                qualified_bids=("qualified", "sum"))
    out = (open_items[["material_id", "package", "description", "need_by_date"]]
           .merge(counts, on="material_id", how="left")
           .merge(rec, on="material_id", how="left")
           .merge(lowest, on="material_id", how="left"))
    out[["bids", "qualified_bids"]] = out[["bids", "qualified_bids"]].fillna(0).astype(int)
    out["premium_over_lowest"] = out["leveled_total"] - out["lowest_total"]

    out["action"] = _select(
        [out["bids"] == 0, out["qualified_bids"] == 0, out["leveled_total"] > out["lowest_total"]],
        ["Send out for bids", "No bid meets schedule: expedite fastest bid or resequence work",
         "Award to faster bidder (lowest bid misses schedule or expired)"],
        "Award to lowest qualified bidder", out.index)
    return out


# ---------------------------------------------------------------- order-by dates

def material_schedule(materials: pd.DataFrame, leveled: pd.DataFrame,
                      pos: pd.DataFrame, s: Settings) -> pd.DataFrame:
    """Work back from each need-by date to the latest safe order date.

    Order-by date = need-by date - lead time - buffer. For materials not yet
    ordered, the lead time comes from the recommended bid, or from the fastest
    bid if none qualifies. Ordered materials are checked against the date the
    supplier promised.
    """
    m = materials
    buffer = pd.Timedelta(weeks=s.buffer_weeks)
    need = m["need_by_date"]

    # Ordered materials: checked against the PO (one per material; the first if not).
    po = pos.drop_duplicates("material_id").set_index("material_id")
    def from_po(col):  # reindex (not map) keeps the datetime dtype when there are no POs
        return pd.Series(po[col].reindex(m["material_id"]).to_numpy(), index=m.index)
    received, promised = from_po("received_date"), from_po("promised_date")
    ordered = m["status"].isin(ORDERED_STATUSES) & m["material_id"].isin(po.index)
    delivered = received.where(received.notna(), promised)

    # Open materials: lead time of the recommended bid, else the fastest bid.
    rec_lead = leveled[leveled["recommended"]].groupby("material_id")["lead_time_weeks"].first()
    fast_lead = leveled.groupby("material_id")["lead_time_weeks"].min()
    lead = m["material_id"].map(rec_lead).fillna(m["material_id"].map(fast_lead))
    has_bids = ~ordered & lead.notna()
    lead = lead.where(has_bids)
    lead_td = pd.to_timedelta(lead * 7, unit="D")
    order_by = (need - lead_td - buffer).where(has_bids)

    risk = _select(
        [ordered & received.notna(),
         ordered & (promised < s.as_of),
         ordered & (delivered > need),
         ordered & (delivered > need - buffer),
         ordered,
         ~has_bids,
         order_by < s.as_of,
         order_by <= s.as_of + pd.Timedelta(days=s.warning_days)],
        ["Delivered", "PO past promised date", "Promised after need-by date",
         "Ordered, inside buffer", "Ordered, on track", "Needs bids", "Past order-by date",
         "Order soon"],
        "On track", m.index)

    out = pd.DataFrame({
        "material_id": m["material_id"], "package": m["package"],
        "description": m["description"], "status": m["status"], "need_by_date": need,
        "lead_time_weeks": lead.astype("Int64"),
        "order_by_date": _all_nat_as_seconds(order_by),
        "expected_delivery": _all_nat_as_seconds(delivered.where(ordered, s.as_of + lead_td)),
        "risk": risk,
        "days_to_order_by": (order_by - s.as_of).dt.days.astype("Int64"),
    }).reset_index(drop=True)
    order = {"Past order-by date": 0, "Promised after need-by date": 1, "PO past promised date": 1,
             "Order soon": 2,
             "Needs bids": 3, "Ordered, inside buffer": 4, "On track": 5,
             "Ordered, on track": 6, "Delivered": 7}
    out["_sort"] = out["risk"].map(order)
    return out.sort_values(["_sort", "order_by_date"]).drop(columns="_sort").reset_index(drop=True)


# ---------------------------------------------------------------- purchase orders

def po_status(pos: pd.DataFrame, materials: pd.DataFrame, s: Settings) -> pd.DataFrame:
    """Open and closed POs with days late."""
    df = pos.merge(materials[["material_id", "description", "need_by_date"]],
                   on="material_id", how="left")
    received = df["received_date"].notna()
    df["state"] = received.map({True: "Received", False: "Open"})
    end = df["received_date"].where(received, s.as_of)
    df["days_late"] = (end - df["promised_date"]).dt.days.clip(lower=0)
    # An open PO is only late once its promised date has passed.
    df.loc[~received & (df["promised_date"] >= s.as_of), "days_late"] = 0
    df["on_time"] = df["days_late"] == 0

    days = df["days_late"].astype(str)
    df["po_status"] = _select(
        [received & df["on_time"], received, df["on_time"]],
        ["Received on time", "Received " + days + " days late", "Open, on time"],
        "Open, " + days + " days past promise", df.index)
    return df


def budget_summary(materials: pd.DataFrame, pos: pd.DataFrame,
                   recs: pd.DataFrame) -> pd.DataFrame:
    """Budget vs committed (POs) and forecast (recommended bids) by package."""
    m = materials.copy()
    m["budget"] = m["quantity"] * m["budget_unit_cost"]
    committed = pos.groupby("material_id")["po_amount"].sum()
    forecast = recs.set_index("material_id")["leveled_total"]
    m["committed"] = m["material_id"].map(committed).fillna(0)
    m["forecast_open"] = m["material_id"].map(forecast)
    # Items with no bids yet are forecast at budget until they are bid.
    m["forecast_open"] = m["forecast_open"].where(
        ~m["status"].isin(ORDERED_STATUSES), 0).fillna(m["budget"])
    m["projected_cost"] = m["committed"] + m["forecast_open"]
    g = m.groupby("package")[["budget", "committed", "forecast_open", "projected_cost"]].sum()
    g["variance"] = g["projected_cost"] - g["budget"]
    g["variance_pct"] = g["variance"] / g["budget"]
    return g.sort_values("variance", ascending=False).reset_index()


# ---------------------------------------------------------------- suppliers

def supplier_scorecard(leveled: pd.DataFrame, po_table: pd.DataFrame) -> pd.DataFrame:
    """Per supplier: bids, price vs budget, recommendations, PO delivery record."""
    b = leveled.assign(
        pct_vs_budget=leveled["vs_budget"] / leveled["budget"].where(leveled["budget"] > 0))
    g = b.groupby("supplier").agg(
        bids=("bid_id", "count"),
        avg_pct_vs_budget=("pct_vs_budget", "mean"),
        avg_lead_weeks=("lead_time_weeks", "mean"),
        recommended=("recommended", "sum"),
    )
    if not po_table.empty:
        late_cols = po_table.assign(late=~po_table["on_time"])
        p = late_cols.groupby("supplier").agg(
            pos=("po_number", "count"),
            late_pos=("late", "sum"),
            committed=("po_amount", "sum"),
        )
        g = g.join(p, how="left")
    else:
        g = g.assign(pos=0, late_pos=0, committed=0.0)
    g[["pos", "late_pos", "committed"]] = g[["pos", "late_pos", "committed"]].fillna(0)
    g["on_time_rate"] = (1 - g["late_pos"] / g["pos"]).where(g["pos"] > 0)
    g[["recommended", "pos", "late_pos"]] = g[["recommended", "pos", "late_pos"]].astype(int)
    return g.reset_index().sort_values(["recommended", "bids"], ascending=False)


# ---------------------------------------------------------------- headline numbers

def kpis(materials, schedule, po_table, budget) -> dict:
    return {
        "materials": len(materials),
        "past_order_by": int((schedule["risk"] == "Past order-by date").sum()),
        "po_past_promise": int((schedule["risk"] == "PO past promised date").sum()),
        "order_soon": int((schedule["risk"] == "Order soon").sum()),
        "needs_bids": int((schedule["risk"] == "Needs bids").sum()),
        "late_pos": int((~po_table["on_time"]).sum()),
        "budget": float(budget["budget"].sum()),
        "projected": float(budget["projected_cost"].sum()),
    }


def run_all(frames: dict[str, pd.DataFrame], s: Settings) -> dict:
    """Run every analysis once; the dashboard and tests both call this."""
    m, b, p = frames["materials"], frames["bids"], frames["purchase_orders"]
    leveled = level_bids(m, b, s)
    recs = recommendations(leveled, m)
    schedule = material_schedule(m, leveled, p, s)
    po_table = po_status(p, m, s)
    budget = budget_summary(m, p, recs)
    return {
        "leveled": leveled, "recommendations": recs, "schedule": schedule,
        "pos": po_table, "budget": budget,
        "suppliers": supplier_scorecard(leveled, po_table),
        "kpis": kpis(m, schedule, po_table, budget),
    }


# ---------------------------------------------------------------- bid comparison

def _money(x: float) -> str:
    return f"${x:,.2f}" if abs(x) < 100 and x != int(x) else f"${x:,.0f}"


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def bid_comparison(leveled: pd.DataFrame, recs: pd.DataFrame, materials: pd.DataFrame,
                   material_id: str, s: Settings) -> dict:
    """Side-by-side bids for one material, the recommendation, and why.

    Returns the material, its bids (cheapest evaluated total first), the
    recommended bid (if any), the action, and a list of plain-language reasons.
    """
    if material_id not in set(materials["material_id"]):
        raise KeyError(material_id)
    m = materials.set_index("material_id").loc[material_id]
    budget = float(m["quantity"] * m["budget_unit_cost"])
    latest_ok = m["need_by_date"] - pd.Timedelta(weeks=s.buffer_weeks)
    bids = (leveled[leveled["material_id"] == material_id]
            .sort_values("leveled_total").reset_index(drop=True))
    rec_row = recs[recs["material_id"] == material_id]
    action = rec_row["action"].iloc[0] if len(rec_row) else "Already ordered"
    material = {
        "material_id": material_id, "package": m["package"], "description": m["description"],
        "unit": m["unit"], "quantity": float(m["quantity"]), "status": m["status"],
        "budget": budget, "need_by_date": m["need_by_date"], "latest_safe_delivery": latest_ok,
        "pay_item": m["pay_item"] if "pay_item" in m.index and pd.notna(m["pay_item"]) else None,
    }
    out = {"material": material, "bids": bids, "recommended_bid_id": None,
           "action": action, "reasons": []}
    reasons = out["reasons"]

    if m["status"] in ORDERED_STATUSES:
        reasons.append("This material is already ordered. Bids are kept for the supplier record.")
        return out
    if bids.empty:
        reasons.append("No bids received yet. Send the package out for bids.")
        return out

    qualified = bids[bids["qualified"]]
    lowest_price = bids.loc[bids["unit_price"].idxmin()]

    if qualified.empty:
        fastest = bids.sort_values(["lead_time_weeks", "leveled_total"]).iloc[0]
        out["recommended_bid_id"] = fastest["bid_id"]
        late = (fastest["arrives_if_ordered_today"] - latest_ok).days
        reasons.append(f"No bid is both valid and able to arrive by {latest_ok:%b %d, %Y} "
                       f"(need-by date minus the {s.buffer_weeks}-week buffer).")
        reasons.append(f"{fastest['supplier']} is the fastest at {int(fastest['lead_time_weeks'])} "
                       f"weeks, arriving {fastest['arrives_if_ordered_today']:%b %d, %Y}, "
                       f"{late} days late. Ask them to expedite, or resequence the work.")
        return out

    rec = qualified.iloc[0]
    out["recommended_bid_id"] = rec["bid_id"]
    n = len(qualified)
    reasons.append(f"Lowest evaluated total of the {n} qualified bid{'s' if n > 1 else ''}: "
                   f"{_money(rec['leveled_total'])}.")
    if n > 1:
        nxt = qualified.iloc[1]
        reasons.append(f"{_money(nxt['leveled_total'] - rec['leveled_total'])} less than "
                       f"{nxt['supplier']}, the next qualified bid.")

    # Explain each bid that looks cheaper on paper but lost.
    for _, b in bids.iterrows():
        if b["bid_id"] == rec["bid_id"]:
            continue
        cheaper_unit = b["bid_id"] == lowest_price["bid_id"] and b["unit_price"] < rec["unit_price"]
        if not b["qualified"] and b["leveled_total"] < rec["leveled_total"]:
            reasons.append(f"{b['supplier']} would be {_money(rec['leveled_total'] - b['leveled_total'])} "
                           f"cheaper, but {b['note']}.")
        elif cheaper_unit:
            adders = []
            if b["freight"] > rec["freight"]:
                adders.append(f"{_money(b['freight'])} freight")
            if b["exclusion_allowance"] > 0:
                adders.append(f"{_money(b['exclusion_allowance'])} to cover excluded "
                              f"{_lower_first(b['exclusions']) or 'scope'}")
            why = " and ".join(adders) if adders else "its other costs"
            reasons.append(f"{b['supplier']} quoted the lowest unit price "
                           f"({_money(b['unit_price'])}/{m['unit']}), but {why} bring its "
                           f"evaluated total to {_money(b['leveled_total'])}.")

    spare = (latest_ok - rec["arrives_if_ordered_today"]).days
    when = (f"{spare} days before the latest safe delivery date" if spare > 0
            else "right at the latest safe delivery date, with no float left")
    reasons.append(f"Arrives {rec['arrives_if_ordered_today']:%b %d, %Y} if ordered today, {when}.")
    diff = rec["leveled_total"] - budget
    pct = diff / budget if budget else float("nan")
    reasons.append(f"{_money(abs(diff))} {'over' if diff > 0 else 'under'} budget"
                   + (f" ({abs(pct):.1%})." if budget else "."))
    if rec["exclusions"]:
        reasons.append(f"{rec['supplier']} excludes {_lower_first(rec['exclusions'])}; "
                       f"{_money(rec['exclusion_allowance'])} is carried to cover it.")
    return out
