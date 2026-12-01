# SupplyChainIQ
Procurement & Project Materials Intelligence Platform

SupplyChainIQ helps a construction project team buy the right materials, from the right supplier, early
enough to keep the job on schedule. It compares supplier bids on an equal basis, recommends a supplier and
explains why, works backward from each material's need-by date to the latest safe order date, tracks
purchase orders, and compares projected cost with budget by trade package.

**React** · **TypeScript** · **Tailwind CSS** · **shadcn/ui** · **Recharts** · **TanStack Table** ·
**Python** · **FastAPI** · **PostgreSQL** · **pytest**

![Bid comparison: recommended supplier and why](docs/screenshots/bid-comparison.png)

It uses two kinds of data:
- **Real public data:** every bid on New York State DOT's July–October 2026 highway and bridge lettings
  (38 contracts, 14,206 bid lines, with contractor names), every ranked bid on Oregon DOT's 2025 contracts
  (59 contracts, 23,429 bid lines), and the U.S. Bureau of Labor Statistics Producer Price Index for construction
  materials, steel, and ready-mix concrete.
- **A sample project built from a real New York job.** The 18 largest material pay items (concrete,
  reinforcing steel, precast box culverts, bridge railing, fill and stone, subbase, asphalt, guide rail) of
  NYSDOT contract D265689, Replacement of Six Culverts (let Aug 13, 2026), with their real item numbers,
  descriptions, units and quantities. Budgets are real NY median bid prices. NYSDOT doesn't publish
  supplier quotes, lead times or POs, so those, the supplier names and the dates are illustrative. The
  original fictional building project is kept as a second sample, and you can load your own from CSV files.

## Contents
- [Screens](#screens)
- [Quick start](#quick-start)
- [Architecture](#architecture)
- [How it works](#how-it-works)
- [Sample results](#sample-results-as-of-dec-1-2026-2-week-buffer)
- [The New York sample project](#the-new-york-sample-project)
- [What the real data shows](#what-the-real-data-shows)
- [API](#api)
- [Data](#data)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Limitations and next steps](#limitations)

## Screens
| Screen | What it shows |
|---|---|
| **Overview** | KPI cards, late and at-risk materials in priority order, projected variance by package, and one purchase recommendation per open material |
| **Bid comparison** | Pick a trade package and compare supplier bids side by side: unit price, freight, excluded scope and the allowance to cover it, evaluated total, lead time, and bid validity. Shows the recommended supplier with plain-language reasons, a chart of what makes up each total, and a NYSDOT price check (NY low, median and high bid prices for the same pay item) |
| **Order-by schedule** | Order-by date for every material, with status indicators (*Past order-by date*, *Order soon*, *Needs bids*, *On track*) and filters |
| **Purchase orders** | Open and received POs, days past the promised date, and committed spend |
| **Budget** | Budget vs committed POs plus forecast from recommended bids, by package |
| **Suppliers** | Scorecard (price vs budget, lead times, recommendations won, on-time delivery), a price-vs-speed chart, and a detail panel per supplier |
| **DOT bids** | Switch between New York (default) and Oregon. Level any contract bidder by bidder, see which items decided who came in lowest, flag bids far above or below the median, and benchmark unit prices across the year. For New York, a contractor table shows each firm's bids, wins, win rate, value won, and how far above the low bid it usually was when it lost |
| **Price trends** | Monthly PPI for construction materials, steel, and ready-mix concrete, and the estimated cost of waiting to buy |
| **Project data** | Import your own project from three CSV files (checked before anything is saved) or restore the sample |

The as-of date, delivery buffer, and warning window can be changed in the bar at the top of every screen;
every number updates to match.

<table>
  <tr>
    <td><img src="docs/screenshots/overview.png" alt="Overview" /></td>
    <td><img src="docs/screenshots/odot-bids.png" alt="DOT bids page for New York: NY/OR toggle, contract leveling and named contractors" /></td>
  </tr>
  <tr>
    <td align="center">Overview</td>
    <td align="center">DOT bids: New York contracts with named contractors (NY/OR toggle)</td>
  </tr>
</table>

## Quick start
You need Python 3.10+, Node 20+, and Docker (for PostgreSQL). GitHub Codespaces has all three.

**Terminal 1: database and API**
```bash
docker compose up -d db              # PostgreSQL on :5432
cd backend
pip install -r requirements.txt
python -m sciq.seed                  # create the tables and load the CSVs in data/
python -m uvicorn sciq.api:app --reload   # API on :8000
```

**Terminal 2: frontend**
```bash
cd frontend
npm install
npm run dev                          # app on :5173 (sends /api requests to :8000)
```

Open http://localhost:5173. In Codespaces, open the forwarded link for port **5173** from the Ports tab.

- **One process instead of two:** run `npm run build` in `frontend/`, and FastAPI serves the built app at
  http://localhost:8000.
- **API docs:** http://localhost:8000/docs (generated by FastAPI).
- **Database:** the connection defaults to `postgresql+psycopg://sciq:sciq@localhost:5432/sciq`, matching
  `docker-compose.yml`. Set `DATABASE_URL` to use another database.
- **Virtual environment (optional):** `python -m venv .venv && source .venv/bin/activate` in `backend/`
  before installing (Windows: `.venv\Scripts\activate`).

## Architecture
```mermaid
flowchart LR
    UI["React app<br/>Tailwind · shadcn/ui<br/>Recharts · TanStack"] -- "JSON over /api" --> API["FastAPI<br/>backend/sciq/api.py"]
    API --> Rules["Procurement rules (pandas)<br/>engine.py · real_bids.py · price_trends.py"]
    API <--> DB[("PostgreSQL<br/>materials · bids · purchase_orders<br/>odot_bid_items · ppi_observations")]
    CSV["CSV files in data/"] -- "python -m sciq.seed" --> DB
```

- **All procurement rules live in Python.** The API loads data from PostgreSQL, calls the rule functions,
  and returns JSON. The React app only displays results, so the numbers on screen and the numbers the tests
  check come from the same code.
- **Results are cached** per combination of settings and cleared when new project data is imported.
- **The database schema** has typed columns, primary keys, and foreign keys (a bid or PO must point to a real
  material). Imports are all-or-nothing: if any check fails, the current data is kept.

## How it works
**Evaluated (leveled) total.** Bids rarely include the same things. A low unit price can hide high freight
or excluded scope. Each bid's evaluated total is `unit price × quantity + freight + exclusion allowance`,
where the allowance is the estimated cost to cover anything the supplier left out.

**Qualified bid.** A bid qualifies when it is still valid on the as-of date and, if ordered that day, would
arrive at least the buffer (default 2 weeks) before the need-by date. The recommendation is the lowest
evaluated total among qualified bids. If no bid qualifies, the app points to the fastest bid and says the
item needs to be expedited or the work resequenced.

**Why a supplier was recommended.** For each material the backend writes out the reasons: the margin over
the next qualified bid, why any cheaper-looking bid lost (expired, too slow, or freight and exclusions),
how much time the delivery leaves before the need-by date, and the position against budget.

**Order-by date.** `need-by date − lead time − buffer`. Materials past that date are flagged first, then
anything due within the warning window (default 14 days).

**Ordered materials** are checked against the supplier's promised date: late if the promise has passed and
nothing was received, at risk if the promise falls after or inside the buffer before the need-by date.

**Projected cost** per package = committed PO amounts + recommended bid totals for items not yet ordered.
Items with no bids yet are carried at budget.

## Sample results (as of Dec 1, 2026, 2-week buffer)
For the New York sample. Quotes, lead times and dates are illustrative, so these show what the app does
rather than facts about the real job.
- **The 16 ft × 8 ft precast box culvert** (M03) is past its order-by date and no quote (13 to 16 weeks)
  can arrive before mid-February, so the app recommends expediting the fastest quote (13 weeks, 15 days
  late) or resequencing the culvert work
- **The 8 ft × 4 ft box culvert and select granular fill** must be ordered within two weeks. The cheapest
  culvert quote needs 16 weeks, so the app recommends the 12-week supplier and shows the premium
- **Footing concrete:** the cheapest quote has expired; **epoxy-coated rebar:** the lowest unit price loses
  once the excluded coating repair is priced in
- **The 9 ft × 5 ft box culvert PO** is 8 days past its promised date; **bedding material** arrived on time
- **Drainage** is projected 15% over budget (precast quotes above the NY median); the project overall is
  about 7% under budget
- **NYSDOT price check:** each material's quotes are shown against the low, median and high NY bid prices
  for the same pay item

## The New York sample project
`python -m sciq.build_ny_sample` (from `backend/`) rebuilds `data/materials.csv`, `bids.csv`,
`purchase_orders.csv` and `project.json` from `data/nysdot_2026_bid_items.csv`. The output is the same every
time.

| | Source |
|---|---|
| Items, descriptions, units, quantities | NYSDOT D265689 bid tabulation (real) |
| Budget unit cost | Median of every NY bid on the same pay item across 38 contracts; this contract's low-bid price when fewer than 3 contracts used it (real) |
| Quote prices | Drawn from the 15th–85th percentile of real NY bids for the item (illustrative) |
| Supplier names, freight, exclusions | Fictional |
| Lead times | Ranges from market reports where one exists: ready-mix 1–2 weeks, rebar 4–8, precast 8–16. Bridge railing (10–16), guide rail (6–10), aggregates and asphalt (1) are assumptions. Sources are listed in `build_ny_sample.py` |
| Need-by dates, POs | A phased schedule from the Aug 13, 2026 letting: culverts and earthwork Dec–Mar, structures Apr–Jun, paving and guide rail Jun–Aug 2027 (illustrative) |

NYSDOT bid prices include installation, so read the quotes as furnished-and-installed prices from suppliers
or subcontractors. A material-only quote (ready-mix at the plant, say) would be lower.

## What the real data shows
- **New York State DOT, July–October 2026:** 38 contracts and $363M in low bids, with a median of 5
  bidders. The second-lowest bid was a median 8.1% above the low bid, and on 5 contracts the gap was
  under 2%. 87 contractors bid; 29 won at least one contract. Two more lettings had all bids rejected.
- **Oregon DOT, 2025:** 59 contracts and $233M in low bids, with a median of 5 bidders. The second-lowest
  bid was a median 7.7% above the low bid, and on 14 contracts the gap was under 2%. The highest bid was a
  median 34% above the low bid, so the bidder you pick matters.
- **Rankings need checking:** on 18 of 59 contracts, ODOT's "rank 1" bidder is not the lowest total of the
  items listed in this file. The file doesn't say why (possible reasons: rejected or corrected bids, or
  items not included). The app shows both ODOT's rank and its own position by total instead of assuming.
- **Prices (BLS PPI through Oct 2026):** construction materials up 12.1% over 12 months and steel mill
  products up 32.9%, while ready-mix concrete is up 2.4%. At those rates, waiting 3 months to buy the open
  packages in the New York sample project would add an estimated $76K.

## API
Project endpoints accept the planning settings as query parameters: `as_of` (date, default 2026-12-01),
`buffer_weeks` (default 2), and `warning_days` (default 14).

| Method | Endpoint | Returns |
|---|---|---|
| GET | `/api/dashboard` | KPIs, items needing attention, budget by package, recommendations |
| GET | `/api/packages` | Trade packages and their materials |
| GET | `/api/materials/{id}/comparison` | Bids side by side, the recommended bid, and the reasons |
| GET | `/api/schedule` | Order-by schedule with a status level for each material |
| GET | `/api/purchase-orders` | POs with days late and status |
| GET | `/api/budget` | Budget, committed, forecast, and variance by package |
| GET | `/api/suppliers` · `/api/suppliers/{name}` | Supplier scorecard and one supplier's bids and POs |
| POST | `/api/project/import` | Replace project data with three CSV files (validated first) |
| POST | `/api/project/reset?sample=ny\|building` | Restore a sample project (default: the New York sample) |
| GET | `/api/odot/summary` · `/api/odot/contracts/{no}` | DOT headline numbers, contracts, and one contract's leveling |
| GET | `/api/odot/contractors` | Per-contractor bids, wins, win rate, value won, and losing margin (New York only) |
| GET | `/api/odot/items` · `/api/odot/benchmark` | Common bid items and unit price benchmarks |

Every `/api/odot/*` endpoint takes `state=NY` (default) or `state=OR`. Responses over 1 KB are gzipped.
| GET | `/api/prices` · `/api/prices/escalation` | PPI series and the cost of waiting |
| GET | `/api/meta` | Defaults and row counts per table |

## Data
### Sources
| Data | Source | File |
|---|---|---|
| New York State DOT bid data, July–Oct 2026 lettings | [NYSDOT](https://www.dot.ny.gov) Bid Tabulations: "Bid Tabulation / Spread Report" PDFs (`data/nysdot/`), converted with `clean_nysdot.py` | `data/nysdot_2026_bid_items.csv` |
| NYSDOT Pay Item Catalog (item descriptions and units for the New York bids) | [pic.dot.ny.gov](https://pic.dot.ny.gov), US Customary export to Excel | `data/nysdot/PIC_US_Customary_Export.xlsx` |
| Oregon DOT 2025 bid data | [ODOT Bid Item Prices](https://www.oregon.gov/odot/business/pages/average_bid_item_prices.aspx), "2025 BID DATA" workbook, converted with `clean_odot.py` | `data/odot_2025_bid_items.csv` |
| Producer Price Index: construction materials (WPUSI012011), steel mill products (WPU1017), ready-mix concrete (WPU1333) | U.S. Bureau of Labor Statistics via [FRED](https://fred.stlouisfed.org/series/WPUSI012011) | `data/ppi_construction.csv` |
| New York sample project | Items and quantities from NYSDOT D265689 and budgets from NY bid prices; quotes, lead times, dates and POs illustrative ([details](#the-new-york-sample-project)), built with `build_ny_sample.py` | `data/materials.csv`, `data/bids.csv`, `data/purchase_orders.csv`, `data/project.json` |
| Building sample project | Fictional, written for this demo | `data/samples/building/` |

The ODOT file does not include bidder names, so bidders are labeled by ODOT's ranking. 381 bid lines on 5
contracts have no ranking and are left out of the analysis. In the ODOT file, an item can appear on
several lines of one contract, and some item numbers (such as `0990` special items) are reused for
different work, so the app treats an item as its number plus its description and keeps repeated lines
separate.

NYSDOT's spread report names every bidder and gives each item's number, quantity, and unit price, but
not its description or (except for lump sums) its unit. Those come from NYSDOT's Pay Item Catalog, matched
by item number; all 1,321 item numbers in the 2026 bids are in it. An item missing from the catalog would
be labeled by its number.
Extended amounts are quantity × unit price; for every contract, each bidder's total matches the total
printed in the PDF to the cent. `vendor_ranking` is the bidder's position by that total. Change notices
where all bids were rejected have no bids and are skipped (two such notices, D265817 and D265849, came with
this batch and aren't kept in `data/nysdot/`), as would be any section marked as an alternate.

To refresh the data, replace the CSV in `data/` and run `python -m sciq.seed` again. For a new ODOT year,
download the workbook and run `python -m sciq.clean_odot "<workbook>.xlsx"` from `backend/`. For new
NYSDOT lettings, add the PDFs (or a .zip of them) to `data/nysdot/` and run `python -m sciq.clean_nysdot`.
It reports how many bid lines have no match in the pay item list; export a fresh `PIC_*.xlsx` if any don't.

### Project files (for importing your own project)
| File | One row per | Columns |
|---|---|---|
| `materials.csv` | material or trade package | material_id, package, csi_division, description, unit, quantity, budget_unit_cost, need_by_date, status, and optionally pay_item (a NYSDOT item number, for the price check) |
| `bids.csv` | supplier bid | bid_id, material_id, supplier, unit_price, freight, lead_time_weeks, exclusions, exclusion_allowance, valid_until |
| `purchase_orders.csv` | purchase order | po_number, material_id, supplier, order_date, promised_date, received_date, po_amount |

Status values: `Not bid`, `Bidding`, `Awarded`, `Ordered`, `Delivered`.

Every import is checked for: missing columns, unreadable dates, negative or non-numeric amounts, duplicate
IDs, bids or POs that point to a material that doesn't exist, lead times that aren't whole weeks, POs
without an order date or promised date, and POs that disagree with status (each `Ordered` or `Delivered`
material has exactly one PO, and only those materials have one).

## Project structure
```
SupplyChainIQ/
├── backend/
│   ├── sciq/
│   │   ├── engine.py         validation, bid leveling, recommendations and reasons,
│   │   │                     order-by dates, PO status, budget, supplier scorecard
│   │   ├── real_bids.py      DOT bidder totals, contract summary, leveling sheet, benchmarks,
│   │   │                     contractor stats
│   │   ├── price_trends.py   PPI summary and cost-of-waiting estimate
│   │   ├── db.py             PostgreSQL schema; loads and saves DataFrames
│   │   ├── api.py            FastAPI endpoints; serves the built frontend
│   │   ├── seed.py           creates the tables and loads data/
│   │   ├── build_ny_sample.py builds the New York sample project from NYSDOT D265689
│   │   ├── clean_odot.py     converts ODOT's Excel workbook to CSV
│   │   └── clean_nysdot.py   converts NYSDOT bid tabulation PDFs to CSV
│   ├── tests/                pytest: rules, database round trip, API
│   ├── requirements.txt      what the app needs
│   └── requirements-dev.txt  plus pytest and httpx, for the tests
├── frontend/
│   └── src/
│       ├── pages/            one React component per screen
│       ├── components/       layout, data table, KPI cards, status badges, charts
│       │   └── ui/           shadcn/ui components
│       └── lib/              API client, formatting, shared settings
├── data/                     CSV source data; the New York sample project
│   ├── nysdot/               NYSDOT bid tab PDFs and the pay item list
│   └── samples/building/     the fictional building sample
├── docs/screenshots/
└── docker-compose.yml        local PostgreSQL
```

## Testing
```bash
cd backend
pip install -r requirements-dev.txt   # the app's requirements plus pytest and httpx
pytest
```
77 tests cover each procurement rule, both sample projects, the data checks, the NYSDOT PDF parser and pay item matching, the DOT and price analysis, the database round
trip (loading from PostgreSQL gives the same results as the CSVs), and every API endpoint, including
rejected imports. The tests use a temporary SQLite database, so PostgreSQL doesn't need to be running. To
run the API tests against PostgreSQL, set `TEST_DATABASE_URL`.

To lint the frontend and check its types and build: `npm run lint` and `npm run build` in `frontend/`.

GitHub Actions (`.github/workflows/ci.yml`) runs the backend tests, the frontend lint, and the frontend
build on every pull request and on pushes to `main`.

## Limitations
- The New York sample's items and quantities are real, but its quotes, lead times, dates and POs are
  illustrative, and NYSDOT bid prices include installation. Real lead times and prices vary by market and
  season.
- DOT data covers New York (July–Oct 2026 lettings) and Oregon (2025) highway and bridge work; unit prices
  don't transfer directly to buildings or other states.
- The cost-of-waiting estimate assumes the last 12 months' price change continues. It is a planning
  estimate, not a forecast.
- The outlier flag (a bid 3× above or below the item median) is a prompt to check scope, not proof of an
  unbalanced bid.
- One PO per material; partial deliveries and change orders are not modeled yet.
- Exclusion allowances are estimates entered by the user, not calculated.
- One project at a time, with no sign-in.

## Next steps
- Track submittal and shop-drawing approval dates, which often drive long-lead orders
- Partial deliveries, change orders, and multiple POs per material
- Export the action list to Excel for weekly procurement meetings
- Sign-in and multiple projects
