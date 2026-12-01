"""SupplyChainIQ dashboard. Run with:  streamlit run app.py"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import streamlit as st

import engine as e
import price_trends as pt
import real_bids as rb

st.set_page_config(page_title="SupplyChainIQ", layout="wide")

DEFAULT_AS_OF = dt.date(2026, 12, 1)
RISK_COLORS = {
    "Past order-by date": "#f8d7da", "Promised after need-by date": "#f8d7da",
    "PO past promised date": "#f8d7da", "Order soon": "#fff3cd", "Needs bids": "#fff3cd",
    "Ordered, inside buffer": "#fff3cd",
}


def money(x) -> str:
    if pd.isna(x):
        return "-"
    sign = "-" if x < 0 else ""
    x = abs(x)
    if x >= 1_000_000:
        return f"{sign}${x / 1_000_000:,.2f}M"
    return f"{sign}${x:,.0f}"


def show(df: pd.DataFrame, money_cols=(), pct_cols=(), date_cols=(), highlight=None):
    view = df.copy()
    for c in money_cols:
        view[c] = view[c].map(money)
    for c in pct_cols:
        view[c] = view[c].map(lambda v: "-" if pd.isna(v) else f"{v:+.1%}")
    for c in [c for c in view.columns if c == "quantity"]:
        view[c] = view[c].map(lambda v: "-" if pd.isna(v)
                              else f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}")
    for c in date_cols:
        view[c] = pd.to_datetime(view[c]).dt.strftime("%b %d, %Y").fillna("-")
    view = view.astype(object).where(view.notna(), "-").astype(str)
    view.columns = [c.replace("_", " ").capitalize() for c in view.columns]
    if highlight:
        col = highlight.replace("_", " ").capitalize()
        styled = view.style.apply(
            lambda r: [f"background-color: {RISK_COLORS.get(r[col], '')}"] * len(r), axis=1)
        st.dataframe(styled, hide_index=True, width="stretch")
    else:
        st.dataframe(view, hide_index=True, width="stretch")


# ---------------------------------------------------------------- sidebar
st.sidebar.header("Settings")
as_of = st.sidebar.date_input("As-of date", DEFAULT_AS_OF,
                              help="The 'today' used for order-by dates and late POs.")
buffer_weeks = st.sidebar.slider("Delivery buffer (weeks)", 0, 6, 2,
                                 help="Materials should arrive this long before they are needed on site.")
warning_days = st.sidebar.slider("Warn when order-by date is within (days)", 7, 45, 14)

st.sidebar.divider()
st.sidebar.subheader("Use your own data (optional)")
st.sidebar.caption("Upload all three CSVs with the same columns as the files in /data.")
uploads = {name: st.sidebar.file_uploader(f"{name}.csv", type="csv", key=name)
           for name in e.REQUIRED_COLUMNS}

settings = e.Settings(as_of=pd.Timestamp(as_of), buffer_weeks=buffer_weeks,
                      warning_days=warning_days)


@st.cache_data
def sample_data():
    return e.load_data()


try:
    given = [n for n, f in uploads.items() if f]
    if given and len(given) < len(uploads):
        st.sidebar.warning("Upload all three files to use your own data. "
                           "Showing the sample project until then.")
    if all(uploads.values()):
        frames = e.validate({n: pd.read_csv(f, dtype={"csi_division": str})
                             for n, f in uploads.items()})
        source = "your uploaded files"
    else:
        frames = sample_data()
        source = "sample project data (fictional)"
    r = e.run_all(frames, settings)
except e.DataError as err:
    st.error(f"Data problem: {err}")
    st.stop()

# ---------------------------------------------------------------- header
st.title("SupplyChainIQ")
st.caption(f"Procurement and project materials tracking for a construction project • "
           f"Data: {source} • As of {as_of:%B %d, %Y}")

k = r["kpis"]
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Materials tracked", k["materials"])
c2.metric("Past order-by date", k["past_order_by"])
c3.metric("Order within warning window", k["order_soon"])
c4.metric("POs past promised date", k["po_past_promise"],
          help="Open POs whose promised date has passed and nothing has been received.")
c5.metric("Projected vs budget", money(k["projected"]),
          delta=money(k["projected"] - k["budget"]), delta_color="inverse")

tabs = st.tabs(["Action list", "Bid leveling", "Order-by schedule",
                "Purchase orders", "Budget", "Suppliers", "Real ODOT bids",
                "Price trends", "How it works"])

# ---------------------------------------------------------------- action list
with tabs[0]:
    st.subheader("What needs attention")
    sched = r["schedule"]
    urgent = sched[sched["risk"].isin(RISK_COLORS)]
    if urgent.empty:
        st.success("Nothing urgent with these settings.")
    for _, row in urgent.iterrows():
        msg = f"**{row.material_id} {row.description}** ({row.package}): {row.risk}"
        if pd.notna(row.order_by_date):
            msg += f". Order by {row.order_by_date:%b %d, %Y}, needed on site {row.need_by_date:%b %d, %Y}."
        else:
            msg += f". Needed on site {row.need_by_date:%b %d, %Y}."
        (st.error if RISK_COLORS[row.risk] == "#f8d7da" else st.warning)(msg)

    st.subheader("Purchase recommendations")
    recs = r["recommendations"].copy()
    recs["lead_time_weeks"] = recs["lead_time_weeks"].astype("Int64")
    show(recs[["material_id", "description", "action", "supplier",
                               "leveled_total", "lead_time_weeks", "vs_budget",
                               "lowest_supplier", "premium_over_lowest"]],
         money_cols=["leveled_total", "vs_budget", "premium_over_lowest"])

# ---------------------------------------------------------------- bid leveling
with tabs[1]:
    st.subheader("Bid leveling")
    st.caption("Leveled total = unit price × quantity + freight + an allowance for excluded scope. "
               "A bid qualifies if it is still valid and, ordered today, arrives before the "
               "need-by date minus the buffer.")
    lev = r["leveled"]
    st.caption("Showing materials that still need a purchase decision.")
    options = (lev.loc[lev["open"], ["material_id", "description"]].drop_duplicates()
               .set_index("material_id")["description"])
    mid = st.selectbox("Material", options.index,
                       format_func=lambda m: f"{m} {options[m]}")
    if mid is None:
        st.info("Every material with bids has already been ordered.")
    else:
        one = lev[lev["material_id"] == mid].copy()
        one["result"] = one.apply(lambda x: "Recommended" if x.recommended else x.note, axis=1)
        show(one[["supplier", "result", "unit_price", "material_cost", "freight", "exclusions",
                  "exclusion_allowance", "leveled_total", "vs_budget", "lead_time_weeks",
                  "arrives_if_ordered_today", "valid_until"]],
             money_cols=["unit_price", "material_cost", "freight", "exclusion_allowance",
                         "leveled_total", "vs_budget"],
             date_cols=["arrives_if_ordered_today", "valid_until"])
        st.bar_chart(one.set_index("supplier")["leveled_total"], horizontal=True)

# ---------------------------------------------------------------- schedule
with tabs[2]:
    st.subheader("Order-by schedule")
    st.caption("Order-by date = need-by date − supplier lead time − buffer.")
    show(r["schedule"][["material_id", "package", "description", "status", "risk",
                        "need_by_date", "lead_time_weeks", "order_by_date",
                        "days_to_order_by", "expected_delivery"]],
         date_cols=["need_by_date", "order_by_date", "expected_delivery"], highlight="risk")

# ---------------------------------------------------------------- POs
with tabs[3]:
    st.subheader("Purchase order tracker")
    p = r["pos"]
    show(p[["po_number", "material_id", "description", "supplier", "order_date",
            "promised_date", "received_date", "po_amount", "po_status"]],
         money_cols=["po_amount"], date_cols=["order_date", "promised_date", "received_date"])
    st.metric("Committed on POs", money(p["po_amount"].sum()))

# ---------------------------------------------------------------- budget
with tabs[4]:
    st.subheader("Budget by package")
    st.caption("Projected cost = committed POs + recommended bids for items not yet ordered "
               "(items with no bids are carried at budget).")
    b = r["budget"]
    show(b, money_cols=["budget", "committed", "forecast_open", "projected_cost", "variance"],
         pct_cols=["variance_pct"])
    st.bar_chart(b.set_index("package")["variance"])

# ---------------------------------------------------------------- suppliers
with tabs[5]:
    st.subheader("Supplier scorecard")
    sup = r["suppliers"].copy()
    sup["on_time_rate"] = sup["on_time_rate"].map(lambda v: "-" if pd.isna(v) else f"{v:.0%}")
    sup["avg_lead_weeks"] = sup["avg_lead_weeks"].round(1)
    show(sup, money_cols=["committed"], pct_cols=["avg_pct_vs_budget"])

# ---------------------------------------------------------------- real ODOT bids
@st.cache_data
def odot():
    df = rb.load()
    return df, rb.contract_summary(df)


with tabs[6]:
    st.subheader("Real bids: Oregon DOT, 2025")
    st.caption("Every bid item from every ranked bidder on ODOT's 2025 highway and bridge lettings, "
               "from ODOT's public Bid Item Prices data. Bidder names are not in the file, so bidders "
               "are shown by ODOT's ranking.")
    if not rb.ODOT_CSV.exists():
        st.info("Add data/odot_2025_bid_items.csv (see clean_odot.py) to use this tab.")
    else:
        od, summ = odot()
        h = rb.headline(od, summ)
        a, b_, c, d = st.columns(4)
        a.metric("Contracts", h["contracts"])
        b_.metric("Bid lines", f"{h['bid_lines']:,}")
        c.metric("Total of low bids", money(h["low_bid_value"]))
        d.metric("Median gap, low to 2nd bid", f"{h['median_gap_to_second']:.1%}")
        st.caption(f"Bid openings {h['first_bid']:%b %d} to {h['last_bid']:%b %d, %Y}. "
                   f"Median {h['median_bidders']:.0f} bidders per contract.")

        st.markdown("#### All contracts")
        show(summ[["contract_no", "bid_date", "project_name", "bidders", "low_total",
                   "gap_to_second_pct", "high_over_low_pct"]],
             money_cols=["low_total"], pct_cols=["gap_to_second_pct", "high_over_low_pct"],
             date_cols=["bid_date"])

        st.markdown("#### Level one contract")
        names = summ.set_index("contract_no")["project_name"]
        default = int(summ["bidders"].idxmax())
        cno = st.selectbox("Contract", names.index, index=default,
                           format_func=lambda c: f"{c} {names[c]}")
        one = od[od["contract_no"] == cno]
        totals = rb.bidder_totals(one)
        chart = totals.assign(label=totals["position"].map("{:02d}".format) + " · " + totals["bidder"])
        st.bar_chart(chart.set_index("label")["total"], horizontal=True)
        st.caption("Bars are sorted from lowest to highest total. ODOT's own rank is shown after the dot.")
        show(totals[["position", "bidder", "total", "over_low_pct", "items"]],
             money_cols=["total"], pct_cols=["over_low_pct"])
        sheet = rb.leveling_sheet(od, cno)
        low_name = totals.iloc[0]["bidder"]
        if len(totals) > 1:
            second = totals.iloc[1]["bidder"]
            drivers = sheet.reindex(sheet["low_vs_second"].abs().sort_values(ascending=False).index).head(5)
            st.markdown(f"**Why {low_name} came in lowest:** the five items with the biggest dollar "
                        f"difference against {second}. Negative means {low_name} was cheaper.")
            show(drivers[["item", "quantity", "low_vs_second", "low_bidder_amount"]],
                 money_cols=["low_vs_second", "low_bidder_amount"])
        flagged = sheet[sheet["outlier_bid"]]
        if len(flagged):
            st.warning(f"{len(flagged)} item(s) have a bid at least 3× above or below the median "
                       "price. Check scope and quantities with the bidder before award.")
        with st.expander("Full leveling sheet (unit prices by bidder)"):
            price_cols = [c for c in sheet.columns if c.endswith("unit price")]
            show(sheet[["item", "quantity"] + price_cols + ["median_unit_price", "spread_pct",
                                                            "outlier_bid"]],
                 money_cols=price_cols + ["median_unit_price"], pct_cols=["spread_pct"])

        st.markdown("#### Unit price benchmark")
        items = rb.common_items(od, min_contracts=8)
        items = items.reset_index(drop=True)
        start = next((i for i, no in enumerate(items["item_no"]) if no == "0640-0100000M"), 0)
        row = st.selectbox("Bid item", items.index, index=start,
                           format_func=lambda i: f"{items.at[i, 'item_no']} {items.at[i, 'item']}")
        bench = rb.item_benchmark(od, items.at[row, "item_no"], items.at[row, "item"])
        m1, m2, m3 = st.columns(3)
        m1.metric("Contracts using it", len(bench))
        m2.metric("Median winning price", money(bench["low_bidder_price"].median()))
        m3.metric("Range of all bids", f"{money(bench['lowest'].min())} to {money(bench['highest'].max())}")
        pts = (bench.rename(columns={"low_bidder_price": "Winning bid", "median": "Median bid",
                                     "bid_date": "Bid date"})
               .melt(id_vars="Bid date", value_vars=["Winning bid", "Median bid"],
                     var_name="Price", value_name="Unit price"))
        st.scatter_chart(pts, x="Bid date", y="Unit price", color="Price")
        st.caption("A $0 unit price is a real bid: contractors sometimes move an item's cost into "
                   "other items, which is worth checking before award.")
        show(bench[["bid_date", "project_name", "quantity", "low_bidder_price", "lowest",
                    "median", "highest", "bidders"]],
             money_cols=["low_bidder_price", "lowest", "median", "highest"], date_cols=["bid_date"])

# ---------------------------------------------------------------- price trends
with tabs[7]:
    st.subheader("Material price trends")
    st.caption("U.S. Bureau of Labor Statistics Producer Price Index, from FRED. Index values "
               "(1982 = 100) show how fast prices are rising, not dollar prices.")
    if not pt.PPI_CSV.exists():
        st.info("Add data/ppi_construction.csv downloaded from FRED to use this tab.")
    else:
        ppi = pt.load()
        stats = pt.summary(ppi)
        show(stats[["name", "series", "latest_month", "latest_index", "change_3m",
                    "change_12m", "change_36m"]],
             pct_cols=["change_3m", "change_12m", "change_36m"], date_cols=["latest_month"])
        start = st.slider("Show from year", int(ppi.index.year.min()), int(ppi.index.year.max()),
                          max(int(ppi.index.year.min()), int(ppi.index.year.max()) - 6))
        st.line_chart(ppi[ppi.index.year >= start].rename(columns=pt.SERIES_NAMES))
        st.markdown("#### Cost of waiting to buy")
        delay = st.slider("If we wait this many months to order", 1, 12, 3)
        esc = pt.escalation(r["recommendations"], frames["materials"], ppi, delay)
        st.metric(f"Estimated added cost of waiting {delay} months", money(esc["cost_of_waiting"].sum()))
        st.caption("Each package's last-12-month price change, applied to the recommended bid. "
                   "A rough planning estimate, not a forecast.")
        show(esc, money_cols=["leveled_total", "cost_of_waiting"], pct_cols=["annual_rate"])

# ---------------------------------------------------------------- notes
with tabs[8]:
    readme = (Path(__file__).parent / "README.md").read_text(encoding="utf-8")
    st.markdown(readme.split("## How it works", 1)[-1].split("\n## ", 1)[0])
