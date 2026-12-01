"""The pre-vectorization versions of five functions, copied verbatim, as an
oracle: test_equivalence.py checks the faster versions give identical output."""
import pandas as pd

from sciq.engine import ORDERED_STATUSES, Settings  # noqa: F401
from sciq.real_bids import bidder_totals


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

    def reason(r):
        if not r.open:
            return "Already ordered"
        problems = []
        if not r.bid_valid:
            problems.append("bid expired")
        if not r.meets_schedule:
            problems.append("lead time misses need-by date")
        return "; ".join(problems) if problems else "Qualified"

    df["note"] = df.apply(reason, axis=1)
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

    def action(r):
        if r.bids == 0:
            return "Send out for bids"
        if r.qualified_bids == 0:
            return "No bid meets schedule: expedite fastest bid or resequence work"
        if r.leveled_total > r.lowest_total:
            return "Award to faster bidder (lowest bid misses schedule or expired)"
        return "Award to lowest qualified bidder"

    out["action"] = out.apply(action, axis=1)
    return out


def material_schedule(materials: pd.DataFrame, leveled: pd.DataFrame,
                      pos: pd.DataFrame, s: Settings) -> pd.DataFrame:
    """Work back from each need-by date to the latest safe order date.

    Order-by date = need-by date - lead time - buffer. For materials not yet
    ordered, the lead time comes from the recommended bid, or from the fastest
    bid if none qualifies. Ordered materials are checked against the date the
    supplier promised.
    """
    rows = []
    for _, m in materials.iterrows():
        mb = leveled[leveled["material_id"] == m.material_id]
        po = pos[pos["material_id"] == m.material_id]
        buffer = pd.Timedelta(weeks=s.buffer_weeks)
        row = {
            "material_id": m.material_id, "package": m.package,
            "description": m.description, "status": m.status,
            "need_by_date": m.need_by_date, "lead_time_weeks": None,
            "order_by_date": pd.NaT, "expected_delivery": pd.NaT,
        }
        if m.status in ORDERED_STATUSES and not po.empty:
            p = po.iloc[0]
            delivered = p.received_date if pd.notna(p.received_date) else p.promised_date
            row["expected_delivery"] = delivered
            if pd.notna(p.received_date):
                risk = "Delivered"
            elif p.promised_date < s.as_of:
                risk = "PO past promised date"
            elif delivered > m.need_by_date:
                risk = "Promised after need-by date"
            elif delivered > m.need_by_date - buffer:
                risk = "Ordered, inside buffer"
            else:
                risk = "Ordered, on track"
        elif mb.empty:
            risk = "Needs bids"
        else:
            pick = mb[mb["recommended"]]
            if pick.empty:
                pick = mb.sort_values("lead_time_weeks").head(1)
            lead = int(pick["lead_time_weeks"].iloc[0])
            order_by = m.need_by_date - pd.Timedelta(weeks=lead) - buffer
            row["lead_time_weeks"] = lead
            row["order_by_date"] = order_by
            row["expected_delivery"] = s.as_of + pd.Timedelta(weeks=lead)
            if order_by < s.as_of:
                risk = "Past order-by date"
            elif order_by <= s.as_of + pd.Timedelta(days=s.warning_days):
                risk = "Order soon"
            else:
                risk = "On track"
        row["risk"] = risk
        row["days_to_order_by"] = (
            (row["order_by_date"] - s.as_of).days if pd.notna(row["order_by_date"]) else None
        )
        rows.append(row)
    out = pd.DataFrame(rows)
    out["lead_time_weeks"] = out["lead_time_weeks"].astype("Int64")
    out["days_to_order_by"] = out["days_to_order_by"].astype("Int64")
    order = {"Past order-by date": 0, "Promised after need-by date": 1, "PO past promised date": 1,
             "Order soon": 2,
             "Needs bids": 3, "Ordered, inside buffer": 4, "On track": 5,
             "Ordered, on track": 6, "Delivered": 7}
    out["_sort"] = out["risk"].map(order)
    return out.sort_values(["_sort", "order_by_date"]).drop(columns="_sort").reset_index(drop=True)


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

    def label(r):
        if r.state == "Received":
            return "Received on time" if r.on_time else f"Received {r.days_late} days late"
        return "Open, on time" if r.on_time else f"Open, {r.days_late} days past promise"

    df["po_status"] = df.apply(label, axis=1)
    return df


def contract_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per contract: bidders, low bid, gap to second, and spread."""
    t = bidder_totals(df)
    info = (df.groupby("contract_no")
            .agg(bid_date=("bid_date", "first"), region=("region", "first"),
                 project_name=("project_name", "first"),
                 bid_items=("item_no", "nunique"))
            .reset_index())

    def per_contract(g):
        totals = g.sort_values("total")["total"].tolist()
        rank1 = g.loc[g["vendor_ranking"] == 1, "position"]
        return pd.Series({
            "bidders": len(g),
            "low_total": totals[0],
            "second_total": totals[1] if len(totals) > 1 else float("nan"),
            "high_total": totals[-1],
            "rank1_is_lowest_listed": bool((rank1 == 1).any()) if len(rank1) else False,
        })

    s = t.groupby("contract_no").apply(per_contract, include_groups=False).reset_index()
    s["gap_to_second_pct"] = s["second_total"] / s["low_total"] - 1
    s["high_over_low_pct"] = s["high_total"] / s["low_total"] - 1
    return info.merge(s, on="contract_no").sort_values("bid_date").reset_index(drop=True)
