"""Build the New York sample project from a real NYSDOT contract.

    cd backend && python -m sciq.build_ny_sample

Writes data/materials.csv, data/bids.csv, data/purchase_orders.csv and
data/project.json. The output is deterministic (fixed random seed), so
re-running it gives the same files.

What is real and what is illustrative
-------------------------------------
Real (from data/nysdot_2026_bid_items.csv, parsed from NYSDOT's bid tabs):
  - The contract: D265689, Replacement of Six Culverts, NYSDOT Region 4,
    let 2026-08-13 (low bid $7,247,024.50, 8 bidders).
  - Each material's pay item number, description, unit and quantity.
  - Budget unit cost: the median unit price of every bid on that item number
    across all 38 parsed NY contracts, or this contract's low-bid unit price
    when fewer than 3 contracts used the item.
  - The price range supplier quotes are drawn from (see below).

Illustrative (NYSDOT doesn't publish any of this):
  - Supplier names (all fictional), quotes, freight, exclusions, lead times,
    quote validity, need-by dates, statuses and purchase orders.

Quote prices: each quote's unit price is the q-th quantile of all NY bid unit
prices for that item number, with q drawn uniformly from 0.15 to 0.85, so
quotes sit inside the real spread without its extremes. Note that NYSDOT bid
prices are furnished-and-installed prices, so read the quotes as
furnish-and-install quotes from suppliers or subcontractors on the same
basis as the bid item. A material-only quote (e.g. ready-mix at the plant)
would be lower.

Lead-time assumptions (weeks), with sources as of late 2026
------------------------------------------------------------
ready_mix  1-2   Cemstone, "Dispatch Guidelines 2026" (orders placed up to 7 days
                 ahead, 14 days for 200+ CY):
                 https://cemstone.com/wp-content/uploads/2026/04/DISPATCH_GUIDELINES_2026.pdf
                 Cumming Group delivery-time table (ready-mix about 1-2 weeks):
                 https://cumming-group.com/?p=42182
rebar      4-8   SteelOrbis, "ISA reports US rebar market recovery accelerating in
                 Q2 2026" and long-steel market reports (new-production lead times
                 4-6 weeks, down from 6-8):
                 https://www.steelorbis.com/steel-news/latest-news/isa-reports-us-rebar-market-recovery-accelerating-in-q2-2026-1451268.htm
                 Builder Muse, "Steel prices construction outlook 2026" (4-8 weeks
                 for standard sizes): https://buildermuse.com/economy/steel-prices-construction-outlook-2026/
precast    8-16  Ontario MTO, draft CDED B912 (Nov 2025): precast culvert manufacture
                 typically needs 8 weeks:
                 https://tcp.mto.gov.on.ca/sites/default/files/2025-08/DRAFT%20CDED%20B912%20-%20November%202025.pdf
                 The 16-week upper end is a planning assumption (no published figure found).
fab_steel  10-16 ASSUMPTION. No published 2026 lead time for bridge railing found.
                 Context: Steel Market Update (June 2026) reports mill lead times on
                 sheet and plate "remain elevated":
                 https://www.steelmarketupdate.com/2026/06/25/smu-survey-lead-times-remain-elevated-on-sheet-and-plate/
                 Skanska (Summer 2026) puts structural steel packages at 40-50 weeks,
                 but railing is miscellaneous steel, not a structural package:
                 https://interactive.usa.skanska.com/2026-summer-construction-market-trends/page-3
guide_rail 6-10  ASSUMPTION. No published box beam lead time found; same Steel Market
                 Update context as above.
aggregate  1     ASSUMPTION: stocked quarry products (fill, stone, bedding, subbase).
asphalt    1     ASSUMPTION: hot-mix is made to order during the paving season.

Schedule: phased from the letting date (2026-08-13), assuming award and
notice to proceed in fall 2026. Phase 1 (Dec 2026-Mar 2027): bedding, fill,
stone and the precast culverts. Phase 2 (Apr-Jun 2027): footings, headwalls,
reinforcing and bridge railing. Phase 3 (Jun-Aug 2027): subbase, asphalt and
guide rail. The app's default as-of date is 2026-12-01.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[2] / "data"
NY_CSV = DATA / "nysdot_2026_bid_items.csv"
CONTRACT = "D265689"
MIN_CONTRACTS_FOR_MEDIAN = 3
QUOTE_QUANTILES = (0.15, 0.85)
SEED = 2026

PROJECT = {
    "name": f"Six Culverts Replacement (sample based on NYSDOT {CONTRACT})",
    "note": "Quantities and items from a real NYSDOT contract; supplier quotes, lead times, "
            "dates and POs are illustrative.",
    "source": f"NYSDOT contract {CONTRACT}, Replacement of Six Culverts (Region 4), let 2026-08-13",
}

PACKAGES = {"Concrete": "03", "Metals": "05", "Earthwork": "31", "Paving": "32",
            "Drainage": "33", "Safety": "34"}           # CSI MasterFormat divisions

LEAD = {"ready_mix": (1, 2), "rebar": (4, 8), "precast": (8, 16), "fab_steel": (10, 16),
        "guide_rail": (6, 10), "aggregate": (1, 1), "asphalt": (1, 1)}

# Fictional suppliers, by what they sell.
SUPPLIERS = {
    "ready_mix": ["Kestrel Ready-Mix", "Bluestone Batch Co.", "Hollow Creek Concrete"],
    "rebar": ["Halfmoon Rebar Supply", "Ironweed Reinforcing", "Tern Island Steel"],
    "precast": ["Tamarack Precast", "Granite Ledge Precast", "Owlhead Concrete Products",
                "Stillwater Box Culvert Co."],
    "fab_steel": ["Copperline Rail Fabricators", "Ridgeback Metalworks", "Seneca Fold Iron"],
    "guide_rail": ["Northfork Guide Rail", "Ridgeback Metalworks", "Pine Hollow Highway Safety"],
    "aggregate": ["Cobble Ridge Aggregates", "Sable Hill Quarry", "Fernbrook Stone"],
    "asphalt": ["Blackcap Asphalt", "Lantern Bay Paving Materials", "Cobble Ridge Aggregates"],
}
FREIGHT_PCT = {"ready_mix": (0, 0), "rebar": (0.01, 0.02), "precast": (0.03, 0.06),
               "fab_steel": (0.02, 0.04), "guide_rail": (0.01, 0.03), "aggregate": (0, 0.02),
               "asphalt": (0, 0)}


@dataclass
class Item:
    material_id: str
    pay_item: str
    package: str
    kind: str                      # key into LEAD / SUPPLIERS / FREIGHT_PCT
    need_by: str
    status: str = "Bidding"
    quotes: int = 3
    leads: list[int] | None = None  # fixed lead times (weeks) per quote, else drawn from LEAD
    po: dict | None = None          # for Ordered / Delivered items
    scenario: dict = field(default_factory=dict)


ITEMS = [
    # Phase 1: drainage and earthwork
    Item("M01", "620.0801", "Earthwork", "aggregate", "2026-12-07", "Delivered",
         po={"order_date": "2026-10-26", "promised_date": "2026-11-20", "received_date": "2026-11-18"}),
    Item("M02", "603.64090515", "Drainage", "precast", "2027-01-11", "Ordered", quotes=3,
         po={"order_date": "2026-09-14", "promised_date": "2026-11-23", "received_date": None}),
    Item("M03", "603.64160815", "Drainage", "precast", "2027-03-01", quotes=3, leads=[16, 14, 13]),
    Item("M04", "603.63080415", "Drainage", "precast", "2027-03-22", quotes=2, leads=[16, 12]),
    Item("M05", "603.67000001", "Drainage", "precast", "2027-04-12", quotes=2, leads=[10, 12],
         scenario={"exclusion": ("Lifting inserts and rigging hardware", 3800)}),
    Item("M06", "203.07", "Earthwork", "aggregate", "2027-01-04", quotes=3,
         scenario={"exclusion": ("Delivery to site (priced FOB quarry)", "qty*9")}),
    Item("M07", "620.05", "Earthwork", "aggregate", "2027-01-18", "Ordered", quotes=2,
         po={"order_date": "2026-11-09", "promised_date": "2026-12-14", "received_date": None}),
    # Phase 2: structures
    Item("M08", "555.0011", "Concrete", "ready_mix", "2027-04-19", quotes=3,
         scenario={"expired_cheapest": "2026-11-15"}),
    Item("M09", "556.0201", "Metals", "rebar", "2027-04-12", "Ordered", quotes=3,
         po={"order_date": "2026-11-16", "promised_date": "2027-01-18", "received_date": None}),
    Item("M10", "556.0202", "Metals", "rebar", "2027-05-03", quotes=3,
         scenario={"exclusion_flips": "Epoxy touch-up material and field repair of coating damage"}),
    Item("M11", "555.0021", "Concrete", "ready_mix", "2027-05-10", quotes=3),
    Item("M12", "568.70", "Metals", "fab_steel", "2027-06-07", quotes=3,
         scenario={"exclusion": ("Anchor bolts and galvanizing touch-up", 2600)}),
    Item("M13", "568.51", "Metals", "fab_steel", "2027-06-07", quotes=2),
    # Phase 3: paving and safety
    Item("M14", "304.12", "Paving", "aggregate", "2027-06-14", quotes=3),
    Item("M15", "404.3789", "Paving", "asphalt", "2027-07-12", quotes=2),
    Item("M16", "404.1989", "Paving", "asphalt", "2027-07-26", quotes=3),
    Item("M17", "404.0983", "Paving", "asphalt", "2027-08-16", quotes=2),
    Item("M18", "606.10", "Safety", "guide_rail", "2027-08-30", quotes=4),
]


def _round_price(p: float) -> float:
    if p >= 100:
        return float(round(p))
    if p >= 10:
        return round(p * 2) / 2
    return round(p, 2)


def item_stats(ny: pd.DataFrame, contract: str = CONTRACT) -> pd.DataFrame:
    """Per item number on `contract`: real description, unit, quantity, and NY price stats."""
    c = ny[(ny["contract_no"] == contract) & (ny["vendor_ranking"] == 1)].set_index("item_no")
    usage = ny.groupby("item_no").agg(contracts=("contract_no", "nunique"),
                                      median=("unit_price", "median"))
    out = c[["item_description", "units", "quantity", "unit_price"]].rename(
        columns={"unit_price": "low_bid_price"}).join(usage)
    out["budget_unit_cost"] = out["median"].where(out["contracts"] >= MIN_CONTRACTS_FOR_MEDIAN,
                                                  out["low_bid_price"])
    return out


def build(ny: pd.DataFrame) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(SEED)
    stats = item_stats(ny)
    materials, bids, pos = [], [], []
    for it in ITEMS:
        s = stats.loc[it.pay_item]
        qty = float(s["quantity"])
        materials.append({
            "material_id": it.material_id, "package": it.package, "csi_division": PACKAGES[it.package],
            "description": s["item_description"].strip().capitalize() if s["item_description"].isupper()
            else s["item_description"].strip(),
            "unit": s["units"], "quantity": qty, "budget_unit_cost": round(float(s["budget_unit_cost"]), 2),
            "need_by_date": it.need_by, "status": it.status, "pay_item": it.pay_item,
        })

        prices_all = ny.loc[ny["item_no"] == it.pay_item, "unit_price"].to_numpy()
        names = list(rng.choice(SUPPLIERS[it.kind], size=min(it.quotes, len(SUPPLIERS[it.kind])),
                                replace=False))
        qs = sorted(rng.uniform(*QUOTE_QUANTILES, size=len(names)))
        prices = [_round_price(float(np.quantile(prices_all, q))) for q in qs]
        lo, hi = LEAD[it.kind]
        leads = it.leads or [int(rng.integers(lo, hi + 1)) for _ in names]
        rows = []
        for name, price, lead in zip(names, prices, leads):
            f_lo, f_hi = FREIGHT_PCT[it.kind]
            freight = round(price * qty * rng.uniform(f_lo, f_hi), -1) if f_hi else 0.0
            rows.append({"material_id": it.material_id, "supplier": name, "unit_price": price,
                         "freight": freight, "lead_time_weeks": lead, "exclusions": "",
                         "exclusion_allowance": 0.0, "valid_until": "2027-02-26"})
        # Scenarios that make each screen show something: rows are cheapest first.
        sc = it.scenario
        if "expired_cheapest" in sc:
            rows[0]["valid_until"] = sc["expired_cheapest"]
        if "exclusion" in sc:
            text, amount = sc["exclusion"]
            target = rows[-1]
            target["exclusions"] = text
            target["exclusion_allowance"] = qty * 9 if amount == "qty*9" else float(amount)
        if "exclusion_flips" in sc and len(rows) > 1:
            total = lambda r: r["unit_price"] * qty + r["freight"] + r["exclusion_allowance"]
            gap = total(rows[1]) - total(rows[0])
            rows[0]["exclusions"] = sc["exclusion_flips"]
            rows[0]["exclusion_allowance"] = round(gap + 0.02 * rows[0]["unit_price"] * qty, -1)
        bids.extend(rows)

        if it.po:
            pick = rows[0]
            pos.append({"material_id": it.material_id, "supplier": pick["supplier"],
                        **it.po, "po_amount": round(pick["unit_price"] * qty + pick["freight"], 2)})

    b = pd.DataFrame(bids)
    b.insert(0, "bid_id", [f"B{i:03d}" for i in range(1, len(b) + 1)])
    p = pd.DataFrame(pos)
    p.insert(0, "po_number", [f"PO-{2001 + i}" for i in range(len(p))])
    p = p[["po_number", "material_id", "supplier", "order_date", "promised_date", "received_date",
           "po_amount"]]
    return {"materials": pd.DataFrame(materials), "bids": b, "purchase_orders": p}


def write(frames: dict[str, pd.DataFrame], out: Path = DATA) -> None:
    for name, df in frames.items():
        df.to_csv(out / f"{name}.csv", index=False)
    (out / "project.json").write_text(json.dumps(PROJECT, indent=2) + "\n")


if __name__ == "__main__":
    ny = pd.read_csv(NY_CSV, dtype={"item_no": str, "contract_no": str})
    frames = build(ny)
    write(frames)
    for name, df in frames.items():
        print(f"{name:<16} {len(df):>3} rows")
