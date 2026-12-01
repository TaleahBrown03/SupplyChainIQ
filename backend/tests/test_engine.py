import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sciq import engine as e  # noqa: E402

AS_OF = pd.Timestamp("2026-12-01")


def settings(**kw):
    return e.Settings(as_of=AS_OF, **kw)


def frames(materials, bids=None, pos=None):
    m = pd.DataFrame(materials)
    b = pd.DataFrame(bids or [], columns=e.REQUIRED_COLUMNS["bids"])
    p = pd.DataFrame(pos or [], columns=e.REQUIRED_COLUMNS["purchase_orders"])
    return e.validate({"materials": m, "bids": b, "purchase_orders": p})


def material(mid="M1", need="2027-06-01", status="Bidding", qty=10, budget=100):
    return dict(material_id=mid, package="Pkg", csi_division="01", description="Item",
                unit="EA", quantity=qty, budget_unit_cost=budget, need_by_date=need,
                status=status)


def bid(bid_id, mid="M1", supplier="S", price=100, freight=0, lead=4,
        excl="", allowance=0, valid="2027-01-31"):
    return dict(bid_id=bid_id, material_id=mid, supplier=supplier, unit_price=price,
                freight=freight, lead_time_weeks=lead, exclusions=excl,
                exclusion_allowance=allowance, valid_until=valid)


# ---------------------------------------------------------------- bid leveling

def test_leveled_total_includes_freight_and_exclusions():
    f = frames([material(qty=10)], [bid("B1", price=100, freight=50, allowance=200)])
    lev = e.level_bids(f["materials"], f["bids"], settings())
    assert lev.loc[0, "leveled_total"] == 10 * 100 + 50 + 200


def test_exclusion_can_flip_the_winner():
    f = frames([material(qty=10)], [
        bid("B1", supplier="Cheap", price=90, allowance=300),   # 1,200
        bid("B2", supplier="Complete", price=100),              # 1,000
    ])
    lev = e.level_bids(f["materials"], f["bids"], settings())
    assert lev.loc[lev["recommended"], "supplier"].item() == "Complete"


def test_expired_bid_is_not_qualified():
    f = frames([material()], [bid("B1", valid="2026-11-30")])
    lev = e.level_bids(f["materials"], f["bids"], settings())
    assert not lev.loc[0, "qualified"]
    assert "expired" in lev.loc[0, "note"]


def test_bid_too_slow_for_schedule_is_not_qualified():
    # Ordered Dec 1 with 26-week lead arrives Jun 1; need-by Jun 1 minus 2-week buffer = May 18
    f = frames([material(need="2027-06-01")], [bid("B1", lead=26)])
    lev = e.level_bids(f["materials"], f["bids"], settings(buffer_weeks=2))
    assert not lev.loc[0, "meets_schedule"]


def test_arrival_exactly_at_buffer_line_qualifies():
    # 24 weeks from Dec 1 = May 18 = Jun 1 minus 2 weeks
    f = frames([material(need="2027-06-01")], [bid("B1", lead=24)])
    lev = e.level_bids(f["materials"], f["bids"], settings(buffer_weeks=2))
    assert lev.loc[0, "qualified"]


def test_faster_bid_recommended_when_cheapest_misses_schedule():
    f = frames([material(need="2027-06-01")], [
        bid("B1", supplier="Cheap", price=80, lead=30),
        bid("B2", supplier="Fast", price=95, lead=20),
    ])
    lev = e.level_bids(f["materials"], f["bids"], settings())
    recs = e.recommendations(lev, f["materials"])
    assert recs.loc[0, "supplier"] == "Fast"
    assert recs.loc[0, "lowest_supplier"] == "Cheap"
    assert recs.loc[0, "premium_over_lowest"] == 150
    assert "faster" in recs.loc[0, "action"]


def test_no_qualified_bid_falls_back_to_fastest():
    f = frames([material(need="2027-03-01")], [
        bid("B1", supplier="Slow", lead=30), bid("B2", supplier="Less slow", lead=20),
    ])
    lev = e.level_bids(f["materials"], f["bids"], settings())
    recs = e.recommendations(lev, f["materials"])
    assert recs.loc[0, "supplier"] == "Less slow"
    assert "expedite" in recs.loc[0, "action"]


def test_material_with_no_bids_needs_bids():
    f = frames([material(status="Not bid")])
    lev = e.level_bids(f["materials"], f["bids"], settings())
    recs = e.recommendations(lev, f["materials"])
    assert recs.loc[0, "action"] == "Send out for bids"


# ---------------------------------------------------------------- order-by dates

def schedule_for(need, lead, **kw):
    f = frames([material(need=need)], [bid("B1", lead=lead)])
    lev = e.level_bids(f["materials"], f["bids"], settings(**kw))
    return e.material_schedule(f["materials"], lev, f["purchase_orders"], settings(**kw)).iloc[0]


def test_order_by_date_is_need_by_minus_lead_minus_buffer():
    row = schedule_for("2027-06-01", 10, buffer_weeks=2)
    assert row.order_by_date == pd.Timestamp("2027-06-01") - pd.Timedelta(weeks=12)
    assert row.risk == "On track"


def test_order_soon_inside_warning_window():
    # order-by = Jun 1 - 26 weeks = Dec 1 (today)
    row = schedule_for("2027-06-15", 26, buffer_weeks=2)
    assert row.risk == "Order soon"
    assert row.days_to_order_by == 0


def test_past_order_by_date():
    row = schedule_for("2027-03-01", 20, buffer_weeks=2)
    assert row.risk == "Past order-by date"
    assert row.days_to_order_by < 0


def po(received="", promised="2027-01-15", amount=1000):
    return dict(po_number="PO-1", material_id="M1", supplier="S", order_date="2026-10-01",
                promised_date=promised, received_date=received, po_amount=amount)


def test_ordered_material_checks_promised_date():
    f = frames([material(status="Ordered", need="2027-01-10")], pos=[po(promised="2027-01-15")])
    lev = e.level_bids(f["materials"], f["bids"], settings())
    row = e.material_schedule(f["materials"], lev, f["purchase_orders"], settings()).iloc[0]
    assert row.risk == "Promised after need-by date"


def test_open_po_past_promise_is_flagged():
    f = frames([material(status="Ordered")], pos=[po(promised="2026-11-25")])
    lev = e.level_bids(f["materials"], f["bids"], settings())
    row = e.material_schedule(f["materials"], lev, f["purchase_orders"], settings()).iloc[0]
    assert row.risk == "PO past promised date"
    table = e.po_status(f["purchase_orders"], f["materials"], settings())
    assert table.loc[0, "days_late"] == 6


# ---------------------------------------------------------------- POs and budget

def test_received_po_days_late():
    f = frames([material(status="Delivered")], pos=[po(promised="2026-11-20", received="2026-11-24")])
    table = e.po_status(f["purchase_orders"], f["materials"], settings())
    assert table.loc[0, "days_late"] == 4
    assert table.loc[0, "po_status"] == "Received 4 days late"


def test_open_po_not_late_before_promise():
    f = frames([material(status="Ordered")], pos=[po(promised="2027-01-15")])
    table = e.po_status(f["purchase_orders"], f["materials"], settings())
    assert table.loc[0, "days_late"] == 0


def test_budget_uses_po_for_ordered_and_bid_for_open():
    f = frames(
        [material("M1", status="Ordered", qty=10, budget=100),
         material("M2", status="Bidding", qty=10, budget=100),
         material("M3", status="Not bid", qty=10, budget=100)],
        bids=[bid("B1", mid="M2", price=120)],
        pos=[po(amount=900)],
    )
    r = e.run_all(f, settings())
    row = r["budget"].iloc[0]
    assert row.budget == 3000
    assert row.projected_cost == 900 + 1200 + 1000


# ---------------------------------------------------------------- validation

def test_missing_column_is_reported():
    m = pd.DataFrame([material()]).drop(columns="need_by_date")
    with pytest.raises(e.DataError, match="missing columns"):
        e.validate({"materials": m,
                    "bids": pd.DataFrame(columns=e.REQUIRED_COLUMNS["bids"]),
                    "purchase_orders": pd.DataFrame(columns=e.REQUIRED_COLUMNS["purchase_orders"])})


def test_bad_date_is_reported():
    with pytest.raises(e.DataError, match="unreadable dates"):
        frames([material(need="soon")])


def test_negative_price_is_reported():
    with pytest.raises(e.DataError, match="unit_price"):
        frames([material()], [bid("B1", price=-5)])


def test_bid_for_unknown_material_is_reported():
    with pytest.raises(e.DataError, match="not in materials"):
        frames([material()], [bid("B1", mid="M99")])


# ---------------------------------------------------------------- sample data

BUILDING = e.DATA_DIR / "samples" / "building"


def test_ny_sample_results():
    """The default sample: 18 pay items from NYSDOT D265689 with illustrative quotes and dates."""
    f = e.load_data()
    assert len(f["materials"]) == 18 and f["materials"]["pay_item"].notna().all()
    assert "606.10" in set(f["materials"]["pay_item"])          # read as text, not 606.1
    r = e.run_all(f, settings())
    risk = r["schedule"].set_index("material_id")["risk"]
    assert risk["M03"] == "Past order-by date"
    assert risk["M02"] == "PO past promised date"
    assert risk["M04"] == "Order soon" and risk["M06"] == "Order soon"
    assert risk["M01"] == "Delivered"
    rec = r["recommendations"].set_index("material_id")
    assert "expedite" in rec.loc["M03", "action"]
    assert rec.loc["M04", "action"].startswith("Award to faster bidder")
    assert r["kpis"]["late_pos"] == 1 and r["kpis"]["materials"] == 18


def test_ny_sample_budget_is_ny_median_price():
    from sciq import build_ny_sample as ny
    stats = ny.item_stats(rb.load(rb.NYSDOT_CSV))
    m = e.load_data()["materials"].set_index("pay_item")
    # 556.0202 is on 9 NY contracts: budget is the median of all NY bids.
    assert m.loc["556.0202", "budget_unit_cost"] == pytest.approx(stats.loc["556.0202", "median"])
    # 603.64160815 is only on this contract: budget falls back to its low-bid price.
    assert stats.loc["603.64160815", "contracts"] < 3
    assert m.loc["603.64160815", "budget_unit_cost"] == pytest.approx(stats.loc["603.64160815", "low_bid_price"])


def test_ny_sample_is_reproducible(tmp_path):
    from sciq import build_ny_sample as ny
    ny.write(ny.build(pd.read_csv(rb.NYSDOT_CSV, dtype={"item_no": str, "contract_no": str})), tmp_path)
    for name in ("materials", "bids", "purchase_orders"):
        assert (tmp_path / f"{name}.csv").read_text() == (e.DATA_DIR / f"{name}.csv").read_text()


def test_building_sample_results():
    r = e.run_all(e.load_data(BUILDING), settings())
    risk = r["schedule"].set_index("material_id")["risk"]
    assert risk["M11"] == "Past order-by date"
    assert risk["M10"] == "PO past promised date"
    assert risk["M05"] == "Order soon" and risk["M13"] == "Order soon"
    assert risk["M07"] == "Needs bids"
    rec = r["recommendations"].set_index("material_id")
    assert rec.loc["M08", "supplier"] == "Metro Plumbing Distributors"
    assert rec.loc["M05", "supplier"] == "Skyline Glazing"
    assert r["kpis"]["late_pos"] == 2


# ---------------------------------------------------------------- real ODOT bids
from sciq import real_bids as rb  # noqa: E402
from sciq import price_trends as pt  # noqa: E402


def odot_rows(rows):
    df = pd.DataFrame(rows, columns=["contract_no", "item_no", "quantity", "unit_price", "vendor_ranking"])
    df["extended_amount"] = df["quantity"] * df["unit_price"]
    df["bid_date"] = pd.Timestamp("2025-03-01")
    df["quarter"], df["region"], df["project_name"] = "Q1", 1, "Test project"
    df["item_description"], df["units"] = df["item_no"], "EACH"
    return df


def test_odot_positions_follow_totals_not_odot_rank(tmp_path):
    rows = [("C1", "A", 10, 100, 1), ("C1", "B", 1, 500, 1),   # Rank 1 total 1,500
            ("C1", "A", 10, 90, 2), ("C1", "B", 1, 400, 2)]    # Rank 2 total 1,300
    path = tmp_path / "odot.csv"
    odot_rows(rows).to_csv(path, index=False)
    df = rb.load(path)
    t = rb.bidder_totals(df)
    assert t.iloc[0]["bidder"] == "Rank 2" and t.iloc[0]["position"] == 1
    s = rb.contract_summary(df)
    assert not s.loc[0, "rank1_is_lowest_listed"]
    assert s.loc[0, "gap_to_second_pct"] == pytest.approx(1500 / 1300 - 1)


def test_odot_unranked_rows_excluded_by_default(tmp_path):
    rows = [("C1", "A", 1, 100, 1), ("C1", "A", 1, 50, None)]
    path = tmp_path / "odot.csv"
    odot_rows(rows).to_csv(path, index=False)
    assert len(rb.load(path)) == 1
    assert len(rb.load(path, include_unranked=True)) == 2


def test_leveling_sheet_explains_gap(tmp_path):
    rows = [("C1", "A", 10, 100, 1), ("C1", "B", 1, 1000, 1),
            ("C1", "A", 10, 120, 2), ("C1", "B", 1, 900, 2)]
    path = tmp_path / "odot.csv"
    odot_rows(rows).to_csv(path, index=False)
    sheet = rb.leveling_sheet(rb.load(path), "C1").set_index("item_no")
    # Rank 1 total 2,000 vs Rank 2 total 2,100; Rank 1 is 200 cheaper on A, 100 dearer on B
    assert sheet.loc["A", "low_vs_second"] == -200
    assert sheet.loc["B", "low_vs_second"] == 100


def test_bidder_name_used_as_label_when_present():
    df = odot_rows([("C1", "A", 1, 100, 1), ("C1", "A", 1, 120, 2)])
    df["bidder_name"] = ["ACME INC", "BETA LLC"]
    df["item_description"], df["units"] = None, None
    out = rb.prepare(df)
    assert list(out["bidder"]) == ["ACME INC", "BETA LLC"]
    assert list(out["item"]) == ["Item A", "Item A"]
    assert rb.bidder_totals(out).iloc[0]["bidder"] == "ACME INC"


def test_contractor_stats():
    # C1: ACME 100 (won), BETA 110; C2: BETA 200 (won), ACME 260; C3: ACME alone 50 (won)
    df = odot_rows([("C1", "A", 1, 100, 1), ("C1", "A", 1, 110, 2),
                    ("C2", "A", 1, 200, 1), ("C2", "A", 1, 260, 2),
                    ("C3", "A", 1, 50, 1)])
    df["bidder_name"] = ["ACME", "BETA", "BETA", "ACME", "ACME"]
    s = rb.contractor_stats(rb.prepare(df)).set_index("contractor")
    assert list(s.index) == ["ACME", "BETA"]
    assert s.loc["ACME", "contracts_bid"] == 3 and s.loc["ACME", "contracts_won"] == 2
    assert s.loc["ACME", "win_rate"] == pytest.approx(2 / 3)
    assert s.loc["ACME", "won_value"] == 150
    assert s.loc["ACME", "median_over_low_when_lost"] == pytest.approx(0.3)
    assert s.loc["BETA", "won_value"] == 200
    assert s.loc["BETA", "median_over_low_when_lost"] == pytest.approx(0.1)


def test_contractor_stats_need_names():
    with pytest.raises(ValueError):
        rb.contractor_stats(rb.prepare(odot_rows([("C1", "A", 1, 100, 1)])))


def test_real_odot_file_loads():
    if not rb.ODOT_CSV.exists():
        pytest.skip("ODOT data not present")
    df = rb.load()
    s = rb.contract_summary(df)
    assert s["contract_no"].nunique() == 59
    assert (s["low_total"] > 0).all()


# ---------------------------------------------------------------- price trends

def test_ppi_summary_and_escalation(tmp_path):
    dates = pd.date_range("2024-10-01", "2025-10-01", freq="MS")
    path = tmp_path / "ppi.csv"
    pd.DataFrame({"observation_date": dates, "WPUSI012011": [100.0] * 12 + [110.0],
                  "WPU1017": [100.0] * 12 + [120.0]}).to_csv(path, index=False)
    ppi = pt.load(path)
    stats = pt.summary(ppi).set_index("series")
    assert stats.loc["WPUSI012011", "change_12m"] == pytest.approx(0.10)
    f = e.load_data()
    r = e.run_all(f, settings())
    esc = pt.escalation(r["recommendations"], f["materials"], ppi, delay_months=6).set_index("material_id")
    rebar = r["recommendations"].set_index("material_id").loc["M10", "leveled_total"]
    assert esc.loc["M10", "cost_of_waiting"] == pytest.approx(rebar * 0.20 * 6 / 12)  # Metals uses steel
    assert esc.loc["M03", "ppi_series"] == "WPUSI012011"                               # Drainage: all materials


# ---------------------------------------------------------------- regression tests

def test_runs_with_no_purchase_orders():
    f = frames([material()], [bid("B1")])
    r = e.run_all(f, settings())
    assert r["suppliers"].loc[0, "pos"] == 0
    assert r["kpis"]["late_pos"] == 0


def test_po_for_material_not_marked_ordered_is_reported():
    with pytest.raises(e.DataError, match="have a PO but status"):
        frames([material(status="Awarded")], pos=[po()])


def test_ordered_material_without_po_is_reported():
    with pytest.raises(e.DataError, match="have no PO"):
        frames([material(status="Ordered")])


def test_two_pos_for_one_material_is_reported():
    second = dict(po(), po_number="PO-2")
    with pytest.raises(e.DataError, match="more than one PO"):
        frames([material(status="Ordered")], pos=[po(), second])


def test_po_without_promised_date_is_reported():
    with pytest.raises(e.DataError, match="promised_date"):
        frames([material(status="Ordered")], pos=[po(promised="")])


def test_fractional_lead_time_is_reported():
    with pytest.raises(e.DataError, match="whole weeks"):
        frames([material()], [bid("B1", lead=2.5)])


def test_tied_lowest_bid_is_not_called_faster_bidder():
    f = frames([material()], [bid("B1", supplier="A", price=100),
                              bid("B2", supplier="B", price=100)])
    rec = e.run_all(f, settings())["recommendations"]
    assert rec.loc[0, "action"] == "Award to lowest qualified bidder"


def test_zero_budget_does_not_give_infinite_pct():
    f = frames([material(budget=0)], [bid("B1")])
    sup = e.run_all(f, settings())["suppliers"]
    assert sup["avg_pct_vs_budget"].isna().all()


def test_repeated_item_lines_stay_separate(tmp_path):
    # Item A appears twice on the contract (e.g. two sections), with different quantities
    rows = [("C1", "A", 10, 100, 1), ("C1", "A", 5, 100, 1),
            ("C1", "A", 10, 110, 2), ("C1", "A", 5, 90, 2)]
    path = tmp_path / "odot.csv"
    odot_rows(rows).to_csv(path, index=False)
    df = rb.load(path)
    assert len(rb.leveling_sheet(df, "C1")) == 2
    bench = rb.item_benchmark(df, "A")
    assert len(bench) == 2
    assert sorted(bench["low_bidder_price"]) == [100, 100]


def test_reused_item_number_is_split_by_description(tmp_path):
    df = odot_rows([("C1", "0990", 1, 100, 1), ("C1", "0990", 1, 900, 1)])
    df["item_description"] = ["Signal modification", "Sign structure"]
    path = tmp_path / "odot.csv"
    df.to_csv(path, index=False)
    df = rb.load(path)
    assert len(rb.leveling_sheet(df, "C1")) == 2
    bench = rb.item_benchmark(df, "0990", "Sign Structure (EACH)")
    assert bench["low_bidder_price"].tolist() == [900]
