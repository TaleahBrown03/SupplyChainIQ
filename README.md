# SupplyChainIQ
Procurement & Project Materials Intelligence Platform

SupplyChainIQ is a Python and Streamlit app that helps a construction project team buy the right materials,
from the right supplier, early enough to keep the job on schedule. It compares supplier bids on an equal
basis, works backward from the date each material is needed on site to the latest safe order date, tracks
purchase orders, and compares projected cost with budget by trade package.

It uses two kinds of data:
- **Real public data:** every ranked bid on Oregon DOT's 2025 highway and bridge contracts (59 contracts,
  23,429 bid lines) and the U.S. Bureau of Labor Statistics Producer Price Index for construction materials,
  steel, and ready-mix concrete.
- **A fictional sample project** (13 materials across concrete, steel, openings, finishes, MEP, and
  elevators) for the parts that need private company data: supplier lead times, quotes, and purchase
  orders. Supplier names and prices there are made up. The app can analyze your own CSV files with the
  same columns.

## What it does
- **Bid leveling:** puts every bid on the same basis (unit price × quantity + freight + an allowance for any
  scope the supplier excluded), flags expired bids and bids whose lead time misses the schedule, and
  recommends the lowest qualified bid
- **Purchase recommendations:** one action per open material: award to the lowest qualified bidder, award to
  a faster bidder when the cheapest one can't make the date, expedite, or send out for bids
- **Order-by schedule:** order-by date = need-by date − lead time − delivery buffer, with each material marked
  *Past order-by date*, *Order soon*, *Needs bids*, or *On track*
- **Purchase order tracker:** open and received POs, days past the promised date, committed spend
- **Budget by package:** budget vs committed POs plus forecast from recommended bids
- **Supplier scorecard:** bids submitted, average price vs budget, lead times, recommendations won, and
  on-time delivery on POs
- **Action list:** the items that need attention first, in plain language
- **Real ODOT bids:** level any of Oregon DOT's 2025 contracts bidder by bidder, see which items decided who
  came in lowest, flag bids far above or below the median, and benchmark unit prices for common items
  (aggregate base, asphalt, concrete curbs, storm pipe) across the year
- **Price trends:** monthly PPI for construction materials, steel, and ready-mix concrete, plus an estimate
  of what it costs to wait before ordering, using each package's last-12-month price change

## How it works
**Leveled total.** Bids rarely include the same things. A low unit price can hide high freight or excluded
scope. Each bid's leveled total is `unit price × quantity + freight + exclusion allowance`, where the
allowance is the estimated cost to cover anything the supplier left out.

**Qualified bid.** A bid qualifies when it is still valid on the as-of date and, if ordered that day, would
arrive at least the buffer (default 2 weeks) before the need-by date. The recommendation is the lowest
leveled total among qualified bids. If no bid qualifies, the app points to the fastest bid and says the
item needs to be expedited or the work resequenced.

**Order-by date.** `need-by date − lead time − buffer`. Materials past that date are flagged first, then
anything due within the warning window (default 14 days).

**Ordered materials** are checked against the supplier's promised date: late if the promise has passed and
nothing was received, at risk if the promise falls after or inside the buffer before the need-by date.

**Projected cost** per package = committed PO amounts + recommended bid totals for items not yet ordered.
Items with no bids yet are carried at budget.

All settings (as-of date, buffer, warning window) can be changed in the sidebar.

## Sample results (as of Dec 1, 2026, 2-week buffer)
- **Switchgear** is past its order-by date and no bid can arrive in time, so the app recommends expediting
  the fastest bid (20 weeks) or resequencing the electrical work
- **Curtain wall and elevators** must be ordered now. The cheapest bid for each misses the schedule, so the
  app recommends a faster supplier and shows the price premium
- **Plumbing fixtures:** the lowest unit price loses after the fixture-carrier exclusion is priced in
- **Ductwork PO** is 6 days past its promised date; **rebar** arrived 4 days late
- **Metals** is projected about 4% over budget, driven by the structural steel PO

## What the real data shows
- **Oregon DOT, 2025:** 59 contracts and $233M in low bids, with a median of 5 bidders. The second-lowest
  bid was a median 7.7% above the low bid, and on 14 contracts the gap was under 2%. The highest bid was
  a median 34% above the low bid, so the bidder you pick matters.
- **Rankings need checking:** on 18 of 59 contracts, ODOT's "rank 1" bidder is not the lowest total of
  the items listed in this file. The file doesn't say why (possible reasons: rejected or corrected bids,
  or items not included). The app shows both ODOT's rank and its own position by total instead of assuming.
- **Prices (BLS PPI through Oct 2026):** construction materials up 12.1% over 12 months and steel mill
  products up 32.9%, while ready-mix concrete is up 2.4%. At those rates, waiting 3 months to buy the open
  packages in the sample project would add an estimated $226K.

## Data sources
| Data | Source | File |
|---|---|---|
| Oregon DOT 2025 bid data | [ODOT Bid Item Prices](https://www.oregon.gov/odot/business/pages/average_bid_item_prices.aspx), "2025 BID DATA" workbook, converted with `clean_odot.py` | `data/odot_2025_bid_items.csv` |
| Producer Price Index: construction materials (WPUSI012011), steel mill products (WPU1017), ready-mix concrete (WPU1333) | U.S. Bureau of Labor Statistics via [FRED](https://fred.stlouisfed.org/series/WPUSI012011) | `data/ppi_construction.csv` |
| Sample project materials, quotes, and POs | Fictional, written for this demo | `data/materials.csv`, `data/bids.csv`, `data/purchase_orders.csv` |

The ODOT file does not include bidder names, so bidders are labeled by ODOT's ranking. 381 bid lines on 5
contracts have no ranking and are left out of the analysis. To refresh the price data, download the same
series from FRED as CSV and replace `data/ppi_construction.csv`.

## Run it
Python 3.10 or newer:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Run the tests with `pytest`.

## Data files
| File | One row per | Key columns |
|---|---|---|
| `data/materials.csv` | material or trade package | package, CSI division, quantity, budget unit cost, need-by date, status |
| `data/bids.csv` | supplier bid | supplier, unit price, freight, lead time (weeks), exclusions, exclusion allowance, valid until |
| `data/purchase_orders.csv` | purchase order | supplier, order date, promised date, received date, PO amount |

Status values: `Not bid`, `Bidding`, `Awarded`, `Ordered`, `Delivered`. The app checks for missing columns,
unreadable dates, negative or non-numeric amounts, duplicate IDs, and bids or POs that point to a material
that doesn't exist. It also checks that lead times are whole weeks, that every PO has an order date and a
promised date, and that POs and statuses agree: each `Ordered` or `Delivered` material has exactly one PO,
and only those materials have one.

In the ODOT file, an item can appear on several lines of one contract, and some item numbers (such as
`0990` special items) are reused for different work. The app treats an item as its number plus its
description and keeps repeated lines separate.

## Files
| File | Purpose |
|---|---|
| `engine.py` | Loading, validation, bid leveling, order-by dates, PO status, budget, supplier scorecard |
| `real_bids.py` | Oregon DOT bid analysis: bidder totals, contract summary, leveling sheet, unit price benchmarks |
| `price_trends.py` | PPI loading, price change summary, cost-of-waiting estimate |
| `clean_odot.py` | Converts ODOT's Excel workbook into the tidy CSV the app reads |
| `app.py` | Streamlit dashboard |
| `tests/test_engine.py` | pytest tests for each rule plus checks on the sample data |

## Limitations
- The sample project is fictional and small. Real lead times and prices vary by market and season.
- ODOT data is highway and bridge work in Oregon; unit prices don't transfer directly to buildings or
  other states.
- The cost-of-waiting estimate assumes the last 12 months' price change continues. It is a planning
  estimate, not a forecast.
- The outlier flag (a bid 3× above or below the item median) is a prompt to check scope, not proof of an
  unbalanced bid.
- One PO per material; partial deliveries and change orders are not modeled yet.
- Exclusion allowances are estimates entered by the user, not calculated.

## Next steps
- Track submittal and shop-drawing approval dates, which often drive long-lead orders
- Partial deliveries, change orders, and multiple POs per material
- Export the action list to Excel for weekly procurement meetings
