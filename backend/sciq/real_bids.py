"""Analysis of real state DOT bid results.

Sources:
- Oregon DOT "2025 BID DATA" workbook (Bid Item Prices page), converted to
  data/odot_2025_bid_items.csv by clean_odot.py. Bidder names are not
  published, so bidders are identified by ODOT's vendor ranking ("Rank 1", ...).
- New York State DOT bid tabulation PDFs (July-Oct 2026 lettings), converted to
  data/nysdot_2026_bid_items.csv by clean_nysdot.py. These name every bidder,
  so the `bidder_name` column is used as the bidder label.

Each row is one bidder's price for one bid item on one contract.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
ODOT_CSV = DATA_DIR / "odot_2025_bid_items.csv"
NYSDOT_CSV = DATA_DIR / "nysdot_2026_bid_items.csv"
DOT_CSVS = {"OR": ODOT_CSV, "NY": NYSDOT_CSV}
COLUMNS = ["bid_date", "quarter", "contract_no", "region", "project_name", "item_no",
           "item_description", "units", "quantity", "unit_price", "extended_amount",
           "vendor_ranking"]


def load(path: Path | str = ODOT_CSV, include_unranked: bool = False) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"contract_no": str, "item_no": str})
    return prepare(df, include_unranked)


def prepare(df: pd.DataFrame, include_unranked: bool = False) -> pd.DataFrame:
    """Check columns and add the bidder, item, and line fields used below."""
    df = df.copy()
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"ODOT file is missing columns: {sorted(missing)}")
    df["bid_date"] = pd.to_datetime(df["bid_date"])
    df["vendor_ranking"] = df["vendor_ranking"].astype("Int64")
    if not include_unranked:
        # ODOT leaves the ranking blank for a few bids and the file doesn't say
        # why, so they are left out of the ranking analysis by default.
        df = df[df["vendor_ranking"].notna()].copy()
    df["bidder"] = df["vendor_ranking"].map(
        lambda r: "Unranked" if pd.isna(r) else f"Rank {int(r)}")
    if "bidder_name" in df.columns:
        df["bidder"] = df["bidder_name"].where(df["bidder_name"].notna(), df["bidder"])
    # NYSDOT's spread report prints no descriptions and only some units, so
    # fall back to the item number and leave out a missing unit.
    desc = df["item_description"].astype(object).where(df["item_description"].notna())
    desc = desc.fillna("Item " + df["item_no"].astype(str)).str.title()
    units = df["units"].astype(object).where(df["units"].notna())
    df["item"] = desc + (" (" + units + ")").fillna("")
    # The same item can appear on several lines of one contract (different
    # sections of the job). Number those lines so they stay separate rows;
    # sorting by quantity lines them up across bidders.
    # Some item numbers (e.g. 0990 special items) are reused with different
    # descriptions, so an item is the number plus its description.
    df = df.sort_values(["contract_no", "bidder", "item_no", "item", "quantity"], kind="stable")
    df["line"] = df.groupby(["contract_no", "bidder", "item_no", "item"]).cumcount()
    return df.sort_index()


def bidder_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Total of the listed items for each bidder on each contract.

    `position` is this bidder's place when bidders are sorted by that total.
    It can differ from ODOT's own ranking (see README).
    """
    t = (df.groupby(["contract_no", "bidder", "vendor_ranking"], dropna=False)
         .agg(total=("extended_amount", "sum"), items=("item_no", "count"))
         .reset_index())
    t["position"] = t.groupby("contract_no")["total"].rank(method="first").astype(int)
    low = t.groupby("contract_no")["total"].transform("min")
    t["over_low_pct"] = t["total"] / low - 1
    return t.sort_values(["contract_no", "position"]).reset_index(drop=True)


def contract_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per contract: bidders, low bid, gap to second, and spread."""
    t = bidder_totals(df)
    info = (df.groupby("contract_no")
            .agg(bid_date=("bid_date", "first"), region=("region", "first"),
                 project_name=("project_name", "first"),
                 bid_items=("item_no", "nunique"))
            .reset_index())

    by_total = t.sort_values(["contract_no", "total"], kind="stable")
    second = by_total[by_total.groupby("contract_no").cumcount() == 1].set_index("contract_no")["total"]
    rank1_lowest = ((t["vendor_ranking"] == 1) & (t["position"] == 1)).fillna(False).astype(bool)
    g = t.groupby("contract_no")
    s = pd.DataFrame({
        "bidders": g.size(),
        "low_total": g["total"].min(),
        "second_total": second,           # NaN when there's only one bidder
        "high_total": g["total"].max(),
        "rank1_is_lowest_listed": rank1_lowest.groupby(t["contract_no"]).any(),
    }).rename_axis("contract_no").reset_index()
    s["gap_to_second_pct"] = s["second_total"] / s["low_total"] - 1
    s["high_over_low_pct"] = s["high_total"] / s["low_total"] - 1
    return info.merge(s, on="contract_no").sort_values("bid_date").reset_index(drop=True)


def leveling_sheet(df: pd.DataFrame, contract_no: str) -> pd.DataFrame:
    """Bid leveling for one contract: every item, every bidder's unit price.

    `low_vs_second` is how much more (+) or less (-) the lowest-total bidder
    charged on the item than the second-lowest bidder. Items with large
    values explain why the low bidder won. An item is flagged when one
    bidder's price is at least 3x or at most 1/3 of the item's median price,
    a common sign of scope confusion or an unbalanced bid. Only items worth at
    least 0.5% of the low bid are flagged.
    """
    c = df[df["contract_no"] == contract_no]
    if c.empty:
        raise KeyError(contract_no)
    order = bidder_totals(c).sort_values("position")["bidder"].tolist()
    keys = ["item_no", "line", "item", "quantity"]
    prices = c.pivot_table(index=keys, columns="bidder", values="unit_price",
                           aggfunc="first").reindex(columns=order)
    amounts = c.pivot_table(index=keys, columns="bidder", values="extended_amount",
                            aggfunc="first").reindex(columns=order)
    out = prices.copy()
    out.columns = [f"{b} unit price" for b in order]
    median = prices.median(axis=1)
    out["median_unit_price"] = median
    out["spread_pct"] = prices.max(axis=1) / prices.min(axis=1).where(prices.min(axis=1) > 0) - 1
    ratio = prices.div(median.where(median > 0), axis=0)
    # Only flag items big enough to matter: median extended amount of at
    # least 0.5% of the low bid.
    material = amounts.median(axis=1) >= 0.005 * amounts[order[0]].sum()
    out["outlier_bid"] = ((ratio >= 3) | (ratio <= 1 / 3)).any(axis=1) & material
    if len(order) > 1:
        out["low_vs_second"] = amounts[order[0]] - amounts[order[1]]
    else:
        out["low_vs_second"] = 0.0
    out["low_bidder_amount"] = amounts[order[0]]
    out = out.reset_index().drop(columns="line")
    return out.sort_values("low_bidder_amount", ascending=False).reset_index(drop=True)


def item_benchmark(df: pd.DataFrame, item_no: str, item: str | None = None) -> pd.DataFrame:
    """Unit prices for one item on every contract that used it, by bid date.

    Pass `item` (the description label) too for item numbers that ODOT reuses
    for different work.
    """
    i = df[df["item_no"] == item_no]
    if item is not None:
        i = i[i["item"] == item]
    low = bidder_totals(df[df["contract_no"].isin(i["contract_no"].unique())])
    low = low[low["position"] == 1][["contract_no", "bidder"]]
    winning = i.merge(low, on=["contract_no", "bidder"])[["contract_no", "item", "line", "unit_price"]]
    g = (i.groupby(["contract_no", "item", "line", "bid_date", "quarter", "project_name", "quantity"])
         ["unit_price"].agg(lowest="min", median="median", highest="max", bidders="count")
         .reset_index()
         .merge(winning.rename(columns={"unit_price": "low_bidder_price"}),
                on=["contract_no", "item", "line"], how="left"))
    return g.drop(columns=["item", "line"]).sort_values("bid_date").reset_index(drop=True)


def common_items(df: pd.DataFrame, min_contracts: int = 15) -> pd.DataFrame:
    """Items used on many contracts, for the benchmark picker."""
    g = (df.groupby(["item_no", "item"])
         .agg(contracts=("contract_no", "nunique"), bids=("unit_price", "count"),
              median_unit_price=("unit_price", "median"))
         .reset_index())
    return g[g["contracts"] >= min_contracts].sort_values("contracts", ascending=False)


def contractor_stats(df: pd.DataFrame) -> pd.DataFrame:
    """One row per named contractor: how often they bid and won, and by how much they lost.

    A contractor wins a contract when theirs is the lowest total. `won_value`
    is the sum of their winning (low) bids. `median_over_low_when_lost` is the
    median of how far above the low bid they were on the contracts they lost
    (NaN if they never lost). Needs bidder names, so it works for New York
    but not Oregon.
    """
    if "bidder_name" not in df.columns or df["bidder_name"].isna().all():
        raise ValueError("Contractor stats need bidder names, which this data doesn't have")
    t = bidder_totals(df[df["bidder_name"].notna()])
    t["won"] = t["position"] == 1
    lost_over = t["over_low_pct"].where(~t["won"])
    out = (t.assign(won_value=t["total"].where(t["won"], 0.0), lost_over=lost_over)
           .groupby("bidder")
           .agg(contracts_bid=("contract_no", "nunique"), contracts_won=("won", "sum"),
                won_value=("won_value", "sum"), median_over_low_when_lost=("lost_over", "median"))
           .reset_index().rename(columns={"bidder": "contractor"}))
    out["contracts_won"] = out["contracts_won"].astype(int)
    out["win_rate"] = out["contracts_won"] / out["contracts_bid"]
    cols = ["contractor", "contracts_bid", "contracts_won", "win_rate", "won_value",
            "median_over_low_when_lost"]
    return (out[cols].sort_values(["contracts_won", "won_value", "contracts_bid", "contractor"],
                                  ascending=[False, False, False, True])
            .reset_index(drop=True))


def price_check(df: pd.DataFrame, item_no: str) -> dict | None:
    """Every bid's unit price for one pay item across all contracts: low, median, high.

    Also the median of the winning (low-bidder) prices. None if no contract used the item.
    """
    i = df[df["item_no"] == item_no]
    if i.empty:
        return None
    winners = bidder_totals(df[df["contract_no"].isin(i["contract_no"].unique())])
    winners = winners[winners["position"] == 1][["contract_no", "bidder"]]
    won = i.merge(winners, on=["contract_no", "bidder"])["unit_price"]
    return {
        "item_no": item_no, "item": i["item"].iloc[0],
        "contracts": int(i["contract_no"].nunique()), "bids": int(len(i)),
        "low": float(i["unit_price"].min()), "median": float(i["unit_price"].median()),
        "high": float(i["unit_price"].max()),
        "median_winning": float(won.median()) if len(won) else None,
        "first_bid": i["bid_date"].min(), "last_bid": i["bid_date"].max(),
    }


def headline(df: pd.DataFrame, summary: pd.DataFrame) -> dict:
    return {
        "contracts": int(summary.shape[0]),
        "bid_lines": int(len(df)),
        "first_bid": df["bid_date"].min(),
        "last_bid": df["bid_date"].max(),
        "low_bid_value": float(summary["low_total"].sum()),
        "median_bidders": float(summary["bidders"].median()),
        "median_gap_to_second": float(summary["gap_to_second_pct"].median()),
        "rank1_mismatch": int((~summary["rank1_is_lowest_listed"]).sum()),
    }
