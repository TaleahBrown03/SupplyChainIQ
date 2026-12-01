"""API tests. They use a temporary SQLite database, so Postgres isn't needed
to run them; set TEST_DATABASE_URL to run the same tests against Postgres."""
import io
import os

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from sciq import api, db, seed
from sciq import engine as e
from sciq import real_bids as rb


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    url = os.environ.get("TEST_DATABASE_URL") or \
        f"sqlite:///{tmp_path_factory.mktemp('db') / 'test.db'}"
    eng = db.get_engine(url)
    db.metadata.drop_all(eng)
    seed.seed(eng)
    api.store = api.Store(eng)
    yield TestClient(api.app)
    api.store = None


def test_dashboard_matches_engine(client):
    d = client.get("/api/dashboard").json()
    expected = e.run_all(e.load_data(), e.Settings(as_of=pd.Timestamp("2026-12-01")))["kpis"]
    assert d["kpis"] == expected
    assert d["attention"][0]["material_id"] == "M03"
    assert d["attention"][0]["level"] == "critical"


def test_settings_change_results(client):
    base = client.get("/api/schedule").json()
    later = client.get("/api/schedule", params={"as_of": "2027-03-01", "buffer_weeks": 4}).json()
    risk = lambda rows: {r["material_id"]: r["risk"] for r in rows}
    assert risk(base) != risk(later)


def test_invalid_settings_rejected(client):
    assert client.get("/api/schedule", params={"buffer_weeks": -1}).status_code == 422


def test_comparison_explains_recommendation(client):
    c = client.get("/api/materials/M10/comparison").json()
    rec = next(b for b in c["bids"] if b["bid_id"] == c["recommended_bid_id"])
    assert rec["leveled_total"] == min(b["leveled_total"] for b in c["bids"] if b["qualified"])
    assert any("lowest unit price" in r and "excluded" in r for r in c["reasons"])
    assert c["material"]["package"] == "Metals"


def test_comparison_without_qualified_bid_points_to_fastest(client):
    c = client.get("/api/materials/M03/comparison").json()
    assert "expedite" in c["action"]
    fastest = min(c["bids"], key=lambda b: b["lead_time_weeks"])
    assert c["recommended_bid_id"] == fastest["bid_id"]


def test_unknown_material_is_404(client):
    assert client.get("/api/materials/NOPE/comparison").status_code == 404


def test_packages_cover_all_materials(client):
    pk = client.get("/api/packages").json()
    assert sum(len(p["materials"]) for p in pk) == 18


def test_supplier_detail(client):
    name = client.get("/api/suppliers").json()[0]["supplier"]
    d = client.get(f"/api/suppliers/{name}").json()
    assert d["scorecard"]["supplier"] == name and len(d["bids"]) >= 1


def csv_bytes(df):
    return io.BytesIO(df.to_csv(index=False).encode())


def sample_files(materials=None):
    f = seed.load_sample_project()
    if materials is not None:
        f["materials"] = materials
    return {n: (f"{n}.csv", csv_bytes(df), "text/csv") for n, df in f.items()}


def test_bad_import_is_rejected_and_keeps_old_data(client):
    m = seed.load_sample_project()["materials"]
    m.loc[0, "status"] = "Lost"
    r = client.post("/api/project/import", files=sample_files(m))
    assert r.status_code == 400 and "unknown status" in r.json()["detail"]
    assert client.get("/api/dashboard").json()["kpis"]["materials"] == 18


def test_import_replaces_data_then_reset_restores(client):
    m = seed.load_sample_project()["materials"]
    m.loc[m["material_id"] == "M10", "quantity"] = 40000
    assert client.post("/api/project/import", files=sample_files(m)).status_code == 200
    assert client.get("/api/meta").json()["project"]["name"] == "Imported project"
    budget = {b["package"]: b for b in client.get("/api/budget").json()}
    assert budget["Metals"]["budget"] > 0
    rebar = next(x for x in client.get("/api/materials/M10/comparison").json()["bids"])
    assert rebar["material_cost"] == rebar["unit_price"] * 40000
    assert client.post("/api/project/reset").status_code == 200
    rebar = next(x for x in client.get("/api/materials/M10/comparison").json()["bids"])
    assert rebar["material_cost"] == rebar["unit_price"] * 11048


def test_reset_to_either_sample(client):
    assert client.post("/api/project/reset", params={"sample": "building"}).status_code == 200
    meta = client.get("/api/meta").json()
    assert meta["project"]["name"] == "Building sample project" and meta["tables"]["materials"] == 13
    assert client.get("/api/materials/M11/comparison").json()["price_check"] is None
    assert client.post("/api/project/reset", params={"sample": "nope"}).status_code == 422
    assert client.post("/api/project/reset").status_code == 200
    meta = client.get("/api/meta").json()
    assert meta["project"]["name"].startswith("Six Culverts Replacement (sample based on NYSDOT D265689)")
    assert "illustrative" in meta["project"]["note"] and set(meta["samples"]) == {"ny", "building"}


def test_comparison_has_nysdot_price_check(client):
    if not rb.NYSDOT_CSV.exists():
        pytest.skip("NYSDOT data not present")
    c = client.get("/api/materials/M10/comparison").json()
    assert c["material"]["pay_item"] == "556.0202"
    pc = c["price_check"]
    assert pc["contracts"] == 9 and pc["bids"] == 41
    assert pc["low"] <= pc["median"] <= pc["high"] and pc["median"] == 4.4


def test_odot_endpoints(client):
    if client.get("/api/meta").json()["has_odot"] is False:
        pytest.skip("ODOT data not present")
    OR = {"state": "OR"}  # the default state is NY; these checks are Oregon's
    s = client.get("/api/odot/summary", params=OR).json()
    assert s["headline"]["contracts"] == 59
    cno = s["contracts"][0]["contract_no"]
    c = client.get(f"/api/odot/contracts/{cno}", params=OR).json()
    assert c["bidders"] and len(c["totals"]) == len(c["bidders"])
    assert client.get("/api/odot/contracts/NOPE", params=OR).status_code == 404
    b = client.get("/api/odot/benchmark", params={"item_no": "0640-0100000M", **OR}).json()
    assert b["contracts"] == len(b["rows"]) > 0


def test_dot_endpoints_default_to_new_york(client):
    if not rb.NYSDOT_CSV.exists():
        pytest.skip("NYSDOT data not present")
    s = client.get("/api/odot/summary").json()
    assert s == client.get("/api/odot/summary", params={"state": "NY"}).json()
    assert s["headline"]["contracts"] == 38
    c = client.get("/api/odot/contracts/D265824").json()
    assert c["bidders"] == ["ROAD SAFETY SYSTEMS LLC", "J FLETCHER CREAMER & SON INC", "ELDERLEE INC"]
    assert [round(t["total"], 2) for t in c["totals"]] == [406247.0, 595740.0, 751871.0]
    # An Oregon contract isn't found under New York, and vice versa.
    or_cno = client.get("/api/odot/summary", params={"state": "OR"}).json()["contracts"][0]["contract_no"]
    assert client.get(f"/api/odot/contracts/{or_cno}").status_code == 404
    assert client.get("/api/odot/contracts/D265824", params={"state": "OR"}).status_code == 404
    assert client.get("/api/odot/items").json()
    assert client.get("/api/odot/summary", params={"state": "TX"}).status_code == 422


def test_contractors_endpoint(client):
    if not rb.NYSDOT_CSV.exists():
        pytest.skip("NYSDOT data not present")
    rows = client.get("/api/odot/contractors", params={"state": "NY"}).json()
    assert sum(r["contracts_won"] for r in rows) == 38       # one winner per contract
    s = client.get("/api/odot/summary").json()
    assert sum(r["won_value"] for r in rows) == pytest.approx(s["headline"]["low_bid_value"])
    assert len(rows) == s["headline"]["contractors"]
    assert all(0 <= r["win_rate"] <= 1 for r in rows)
    assert client.get("/api/odot/contractors", params={"state": "OR"}).status_code == 404


def test_prices_and_escalation(client):
    if client.get("/api/meta").json()["has_ppi"] is False:
        pytest.skip("PPI data not present")
    p = client.get("/api/prices").json()
    assert {s["series"] for s in p["summary"]} >= {"WPUSI012011"}
    esc = client.get("/api/prices/escalation", params={"delay_months": 6}).json()
    assert esc["total"] == pytest.approx(sum(r["cost_of_waiting"] or 0 for r in esc["rows"]))


def test_db_round_trip_matches_csv(client):
    eng = api.store.engine
    a, b = db.load_project(eng), e.load_data()

    def norm(df):
        return df.apply(lambda c: c.astype("datetime64[us]")
                        if pd.api.types.is_datetime64_any_dtype(c) else c)
    a, b = {k: norm(v) for k, v in a.items()}, {k: norm(v) for k, v in b.items()}
    for name in a:
        pd.testing.assert_frame_equal(
            a[name].sort_values(a[name].columns[0]).reset_index(drop=True)[b[name].columns],
            b[name].sort_values(b[name].columns[0]).reset_index(drop=True),
            check_dtype=False)


def test_old_database_gets_state_columns(tmp_path):
    """A database made before the multi-state change is upgraded in place, and
    its existing rows (always Oregon) are found under state=OR."""
    from sqlalchemy import text
    eng = db.get_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE odot_bid_items (id INTEGER PRIMARY KEY, bid_date DATE NOT NULL, "
                          "year INTEGER, quarter VARCHAR(4), contract_no VARCHAR(20) NOT NULL, region INTEGER, "
                          "project_name TEXT, item_no VARCHAR(20) NOT NULL, item_description TEXT, "
                          "units VARCHAR(20), quantity FLOAT, unit_price FLOAT, extended_amount FLOAT, "
                          "vendor_ranking INTEGER)"))
        conn.execute(text("INSERT INTO odot_bid_items (bid_date, quarter, contract_no, region, project_name, "
                          "item_no, item_description, units, quantity, unit_price, extended_amount, "
                          "vendor_ranking) VALUES ('2025-01-09', 'Q1', '1', 1, 'P', 'A', 'X', 'EACH', 1, 5, 5, 1)"))
    db.create_schema(eng)
    assert db.odot_counts(eng) == {"NY": 0, "OR": 1}
    assert db.load_odot(eng, "OR")["bidder"].tolist() == ["Rank 1"]
    assert db.load_odot(eng, "NY") is None


def test_contract_results_are_cached_per_state_and_cleared(client):
    if not rb.NYSDOT_CSV.exists():
        pytest.skip("NYSDOT data not present")
    st = api.store
    st.invalidate()
    first = client.get("/api/odot/contracts/D265824").json()
    assert client.get("/api/odot/contracts/D265824").json() == first
    info = st.odot_contract.cache_info()
    assert (info.hits, info.currsize) == (1, 1)
    st.invalidate()
    assert st.odot_contract.cache_info().currsize == 0
    assert client.get("/api/odot/contracts/D265824").json() == first


def test_large_responses_are_gzipped(client):
    r = client.get("/api/odot/summary", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip"
    small = client.get("/api/odot/contracts/NOPE", headers={"Accept-Encoding": "gzip"})
    assert small.status_code == 404 and "content-encoding" not in small.headers  # under 1,000 bytes


def test_meta_flags_come_from_row_counts(client):
    m = client.get("/api/meta").json()
    assert m["has_odot"] == (m["tables"]["odot_bid_items"] > 0)
    assert m["has_ppi"] == (m["tables"]["ppi_observations"] > 0)
