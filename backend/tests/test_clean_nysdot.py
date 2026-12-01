"""Tests for the NYSDOT bid tabulation parser.

Fixtures in tests/fixtures/ are two real NYSDOT PDFs: a 3-bidder contract
(D265824) and a change notice where all bids were rejected (D265849).
"""
import shutil
import zipfile
from pathlib import Path

import pytest

from sciq import clean_nysdot as cn

FIXTURES = Path(__file__).parent / "fixtures"
BID_PDF = FIXTURES / "NYSDOT_2026-07-30_D265824.pdf"
REJECTED_PDF = FIXTURES / "NYSDOT_2026-10-15_D265849.pdf"


@pytest.fixture(scope="module")
def contract():
    return cn.parse_pdf(BID_PDF)


def test_header_fields(contract):
    assert contract.contract_no == "D265824"
    assert contract.bid_date.date().isoformat() == "2026-07-30"
    assert contract.region == 8
    assert contract.project_name == "I-684 SAFETY GUIDERAIL TERMNAL REPLACEMENTS"


def test_bidder_names_and_printed_totals(contract):
    assert contract.vendors == {1: ("ROAD SAFETY SYSTEMS LLC", 406247.0),
                                2: ("J FLETCHER CREAMER & SON INC", 595740.0),
                                3: ("ELDERLEE INC", 751871.0)}
    assert contract.printed_totals == {1: 406247.0, 2: 595740.0, 3: 751871.0}


def test_items_reconcile_with_printed_totals(contract):
    assert cn.check(contract) == []
    df = cn.to_frame(contract)
    sums = df.groupby("bidder_name")["extended_amount"].sum()
    assert sums["ROAD SAFETY SYSTEMS LLC"] == pytest.approx(406247.0, abs=1)
    assert sums["ELDERLEE INC"] == pytest.approx(751871.0, abs=1)


def test_output_columns_and_values(contract):
    df = cn.to_frame(contract)
    assert list(df.columns) == cn.COLUMNS
    assert len(df) == 63 and df["item_no"].nunique() == 21
    assert set(df["state"]) == {"NY"} and set(df["quarter"]) == {"Q3"}
    row = df[(df["item_no"] == "418.7603") & (df["vendor_ranking"] == 2)].iloc[0]
    assert row["bidder_name"] == "J FLETCHER CREAMER & SON INC"
    assert (row["quantity"], row["unit_price"], row["extended_amount"]) == (1927.0, 7.0, 13489.0)
    ls = df[df["item_no"] == "619.01"]
    assert set(ls["units"]) == {"LS"} and ls["extended_amount"].max() == 157779.0


def test_vendor_ranking_is_position_by_total(contract):
    df = cn.to_frame(contract)
    by_rank = df.groupby("vendor_ranking")["extended_amount"].sum()
    assert by_rank.is_monotonic_increasing
    assert df.loc[df["vendor_ranking"] == 1, "bidder_name"].iloc[0] == "ROAD SAFETY SYSTEMS LLC"


def test_rejected_change_notice_is_skipped():
    c = cn.parse_pdf(REJECTED_PDF)
    assert c.contract_no == "D265849" and c.rejected and not c.rows


def test_clean_reads_zip_and_reports_left_out(tmp_path):
    shutil.copy(BID_PDF, tmp_path)
    with zipfile.ZipFile(tmp_path / "tabs.zip", "w") as zf:
        zf.write(REJECTED_PDF, REJECTED_PDF.name)
    df, left_out = cn.clean(tmp_path)
    assert set(df["contract_no"]) == {"D265824"}
    assert list(left_out) == ["D265849"]


SPREAD = """Spread Report Page 1 of 1
Contract ID: D999999 Project(s): X Letting: 20260101
Item Quantity Bidder 1 Bidder 2
SECTION: 0001 Base Bid
100.01 2.000 10.00000 12.00000
SECTION: 0002 Alternate A
200.01 1.000 LS 500.00000 400.00000
Contract Item Totals: $520.00 $424.00"""
RANKING = """Vendor Ranking Page 1 of 1
Contract ID: D999999 Counties: Albany Fed Aid #: TBD
Letting Date:January 1, 2026 10:30 A.M. Region(s): 01
Contract Description: TEST
Rank Vendor Name Total Bid Low Bid
1 ACME INC $520.00 100.00%
2 BETA LLC $424.00 81.54%"""


def test_alternate_section_is_skipped_and_reported():
    c = cn.parse_text([RANKING, SPREAD])
    assert c.skipped_sections == ["0002 Alternate A"]
    assert {r["item_no"] for r in c.rows} == {"100.01"}
    assert any("skipped sections" in p for p in cn.check(c))


def test_mismatched_total_is_reported():
    base = SPREAD.replace("Alternate A", "More work")
    c = cn.parse_text([RANKING, base])
    assert cn.check(c) == []
    c = cn.parse_text([RANKING, base.replace("$520.00 $424.00", "$530.00 $424.00")])
    assert cn.check(c) == ["Bidder 1: items sum to $520.00, PDF total $530.00",
                           "Bidder 1: ranking page total $520.00 differs from spread total $530.00"]


def test_wrong_price_count_raises():
    with pytest.raises(cn.ParseError):
        cn.parse_text([RANKING, SPREAD.replace("10.00000 12.00000", "10.00000")])


PAY_ITEMS = FIXTURES / "PIC_sample.xlsx"   # the real catalog's rows for D265824, minus 418.7603


def test_pay_items_fill_description_and_units(contract):
    df = cn.add_item_details(cn.to_frame(contract), cn.load_pay_items(PAY_ITEMS))
    assert list(df.columns) == cn.COLUMNS and len(df) == 63
    row = df[df["item_no"] == "203.24010017"].iloc[0]
    assert (row["item_description"], row["units"]) == ("SHOULDER BACKUP MATERIAL", "TON")
    ls = df[df["item_no"] == "619.01"].iloc[0]
    assert (ls["item_description"], ls["units"]) == ("BASIC WORK ZONE TRAFFIC CONTROL", "LS")
    # An item missing from the catalog keeps a blank description and no unit.
    missing = df[df["item_no"] == "418.7603"]
    assert len(missing) == 3 and missing["item_description"].isna().all() and missing["units"].isna().all()
    assert df["item_description"].notna().sum() == 60


def test_pdf_unit_wins_over_catalog(contract):
    catalog = cn.load_pay_items(PAY_ITEMS)
    catalog.loc[catalog["item_no"] == "619.01", "catalog_units"] = "EACH"
    df = cn.add_item_details(cn.to_frame(contract), catalog)
    assert set(df.loc[df["item_no"] == "619.01", "units"]) == {"LS"}


def test_clean_finds_pay_item_list_in_folder(tmp_path):
    shutil.copy(BID_PDF, tmp_path)
    df, _ = cn.clean(tmp_path)
    assert df["item_description"].isna().all()          # no catalog: left blank
    shutil.copy(PAY_ITEMS, tmp_path)
    df, _ = cn.clean(tmp_path)
    assert df["item_description"].notna().sum() == 60


def test_pay_item_list_keeps_item_numbers_as_text():
    items = cn.load_pay_items(PAY_ITEMS)["item_no"]
    assert "203.24010017" in set(items) and items.is_unique
