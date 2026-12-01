"""The vectorized engine and real_bids functions must give exactly the same
output as the row-by-row versions they replaced (kept in reference_impl.py).

Each case runs both versions over a grid of settings and several variants of
the sample project chosen to reach every branch: no POs, materials without
bids, every bid expired, deliveries early and late.
"""
import itertools

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from sciq import engine as e
from sciq import real_bids as rb
from tests import reference_impl as ref

AS_OF = pd.date_range("2026-03-01", "2028-03-01", freq="37D")
BUFFERS = [0, 2, 6]
WARNINGS = [1, 14, 60]


def variants():
    yield "building sample", e.load_data(e.DATA_DIR / "samples" / "building")
    base = e.load_data()
    yield "sample", base

    m, b, p = (base[k].copy() for k in ("materials", "bids", "purchase_orders"))
    no_po = m.assign(status=m["status"].replace({"Ordered": "Bidding", "Delivered": "Awarded"}))
    yield "no POs", {"materials": no_po, "bids": b, "purchase_orders": p.iloc[0:0]}

    some = sorted(b["material_id"].unique())[::2]
    yield "missing bids", {"materials": m, "bids": b[~b["material_id"].isin(some)], "purchase_orders": p}

    yield "all bids expired", {"materials": m, "bids": b.assign(valid_until=pd.Timestamp("2020-01-01")),
                               "purchase_orders": p}

    received = p.assign(received_date=p["promised_date"] + pd.to_timedelta(
        [(-3 + 5 * i) % 11 - 4 for i in range(len(p))], unit="D"))
    delivered = m.assign(status=m["status"].replace({"Ordered": "Delivered"}))
    yield "all delivered", {"materials": delivered, "bids": b, "purchase_orders": received}

    yield "no bids", {"materials": m, "bids": b.iloc[0:0], "purchase_orders": p}


CASES = list(variants())


def settings_grid():
    """Every as-of date, each paired with the next buffer / warning combination in turn."""
    combos = itertools.cycle(itertools.product(BUFFERS, WARNINGS))
    return [e.Settings(as_of=a, buffer_weeks=bw, warning_days=w)
            for a, (bw, w) in zip(AS_OF, combos)]


@pytest.mark.parametrize("name,frames", CASES, ids=[c[0] for c in CASES])
def test_engine_matches_reference(name, frames):
    frames = e.validate(frames)
    m, b, p = frames["materials"], frames["bids"], frames["purchase_orders"]
    for s in settings_grid():
        leveled = e.level_bids(m, b, s)
        assert_frame_equal(leveled, ref.level_bids(m, b, s))
        assert_frame_equal(e.recommendations(leveled, m), ref.recommendations(leveled, m))
        assert_frame_equal(e.po_status(p, m, s), ref.po_status(p, m, s))
        assert_frame_equal(e.material_schedule(m, leveled, p, s),
                           ref.material_schedule(m, leveled, p, s))


def toy_bids():
    """Small DOT data with one bidder, a tie, and a Rank 1 that isn't lowest."""
    rows = [("C1", 1, 100), ("C1", 2, 120), ("C1", 3, 90),      # rank 3 is lowest total
            ("C2", 1, 500),                                      # one bidder
            ("C3", 1, 300), ("C3", 2, 300)]                      # tie
    df = pd.DataFrame(rows, columns=["contract_no", "vendor_ranking", "unit_price"])
    df["quantity"], df["item_no"] = 1.0, "A"
    df["extended_amount"] = df["unit_price"]
    df["bid_date"] = pd.Timestamp("2025-03-01")
    df["quarter"], df["region"], df["project_name"] = "Q1", 1, "Toy"
    df["item_description"], df["units"] = "Thing", "EACH"
    return rb.prepare(df)


DOT = [("toy", toy_bids)] + [(s, (lambda p=p: rb.load(p))) for s, p in rb.DOT_CSVS.items()]


@pytest.mark.parametrize("name,load", DOT, ids=[d[0] for d in DOT])
def test_contract_summary_matches_reference(name, load):
    try:
        df = load()
    except FileNotFoundError:
        pytest.skip(f"{name} data not present")
    assert_frame_equal(rb.contract_summary(df), ref.contract_summary(df))
