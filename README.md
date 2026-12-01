# SupplyChainIQ
Procurement and materials planning for construction projects

SupplyChainIQ helps a project team buy the right materials from the right supplier, early enough to keep
the job on schedule. It puts supplier bids on an equal footing, recommends one and explains why, works back
from each need-by date to the latest safe order date, tracks purchase orders, and compares projected cost
with budget. Alongside the project, it analyzes real state DOT bid results so you can see what contractors
actually charge.

**React** · **TypeScript** · **Tailwind CSS** · **shadcn/ui** · **Recharts** · **TanStack Table** ·
**Python** · **FastAPI** · **pandas** · **PostgreSQL** · **pytest** · **GitHub Actions**

![A walkthrough: overview, bid comparison with reasons, NYSDOT price check, order-by schedule, New York DOT bids, contract leveling, contractors, Oregon, and price trends](docs/screenshots/walkthrough.gif)

## Highlights
- **Parses real public bid data.** A PDF parser reads New York State DOT's bid tabulations for 38 contracts
  (14,206 bid lines, 87 named contractors) and checks every bidder's items against the total printed in the
  PDF; all of them match to the cent. Oregon DOT's 2025 workbook is loaded alongside, with a NY / OR toggle.
- **Explains its recommendations.** Bids are compared on an evaluated total (price, freight and the cost of
  excluded scope), filtered by whether they arrive in time, and the backend writes out why the winner won.
- **Checks quotes against the market.** Each material's quotes are placed on the range of real NYSDOT bid
  prices for the same pay item.
- **Analyzes contractors.** Contracts bid and won, win rate, value won, and how far above the low bid each
  firm was when it lost.
- **A sample project built from a real job.** Items and quantities from NYSDOT contract D265689, with
  budgets from real NY bid prices, so every screen shows New York data.
- **Engineered to be checked.** All rules live in tested Python (77 pytest tests); FastAPI, PostgreSQL and a
  React + TypeScript frontend; lint, build and tests run in GitHub Actions on every pull request.

## Contents
- [Highlights](#highlights)
- [Feature tour](#feature-tour)
- [What's real and what's illustrative](#whats-real-and-whats-illustrative)
- [Screens](#screens)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [The New York sample project](#the-new-york-sample-project)
- [What the real data shows](#what-the-real-data-shows)
- [Architecture](#architecture)
- [API](#api)
- [Data](#data)
- [Development](#development)
- [Limitations](#limitations) · [Next steps](#next-steps)

## Feature tour
**Bid comparison.** The recommended supplier and why. Here the lowest unit price loses once its freight and
an excluded coating repair are priced in.

![Bid comparison: recommended supplier, reasons, and bids side by side](docs/screenshots/bid-comparison.png)

**NYSDOT price check.** Supplier quotes for epoxy-coated rebar against all 41 New York bids on the same pay
item: NY low, median and high, with the recommended quote ringed.

![NYSDOT price check for epoxy-coated rebar](docs/screenshots/price-check.png)

**Overview.** What has to be bought, what is late, and how cost compares with budget, with a note saying which
parts of the sample are real.

![Procurement overview for the New York sample project](docs/screenshots/overview.png)

**New York DOT bids.** Every NYSDOT contract from the July–October 2026 lettings, with a NY / OR toggle.

![DOT bid results for New York](docs/screenshots/odot-bids.png)

**Contract leveling.** One contract's bidders by total, with the gap to second place and outlier bids.

![Bidder totals for NYSDOT contract D265689](docs/screenshots/contract-leveling.png)

**Contractors.** Every named New York bidder: contracts bid and won, win rate, value won, and margin when they
lost.

![Contractor table for New York](docs/screenshots/contractors.png)

**Price trends.** Producer Price Index for construction materials, steel and ready-mix, and the estimated
cost of waiting to buy.

![Material price trends and the cost of waiting](docs/screenshots/price-trends.png)

## What's real and what's illustrative
| | Real public data | Illustrative |
|---|---|---|
| **New York DOT bids** | Every bid on NYSDOT's July–October 2026 highway and bridge lettings: 38 contracts, 14,206 bid lines, 87 named contractors | |
| **Oregon DOT bids** | Every ranked bid on Oregon DOT's 2025 lettings: 59 contracts, 23,429 bid lines (bidders unnamed) | |
| **Material prices** | BLS Producer Price Index for construction materials, steel mill products and ready-mix concrete | |
| **Sample project** (default) | 18 material pay items from NYSDOT contract D265689, Replacement of Six Culverts: item numbers, descriptions, units, quantities; budgets from NY bid prices | Supplier names and quotes, freight, exclusions, lead times, need-by dates, POs |
| **Building sample** | | Everything (a fictional 13-material building project) |

NYSDOT doesn't publish supplier quotes, lead times or purchase orders, so the sample project generates
those inside the real NY price range. The app says so on the Overview screen. You can also load your own
project from three CSV files.

## Screens
| Screen | What it shows |
|---|---|
| **Overview** | KPI cards, late and at-risk materials in priority order, projected variance by package, and one purchase recommendation per open material |
| **Bid comparison** | Supplier bids side by side for one material: unit price, freight, excluded scope and the allowance to cover it, evaluated total, lead time, bid validity. The recommended supplier with plain-language reasons, a breakdown of each total, and a **NYSDOT price check**: the NY low, median and high bid price for the same pay item, with each quote placed on that range |
| **Order-by schedule** | The order-by date for every material, with a status (*Past order-by date*, *Order soon*, *Needs bids*, *On track*) and filters |
| **Purchase orders** | Open and received POs, days past the promised date, and committed spend |
| **Budget** | Budget vs committed POs plus forecast from recommended bids, by package |
| **Suppliers** | Scorecard (price vs budget, lead time, recommendations won, on-time delivery), a price-vs-speed chart, and a detail panel per supplier |
| **DOT bids** | New York (default) or Oregon. Level any contract bidder by bidder, see which items decided who came in lowest, flag bids far above or below the median, and benchmark unit prices over the season. For New York, a contractor table: contracts bid and won, win rate, value won, and how far above the low bid each firm was when it lost |
| **Price trends** | Monthly PPI for construction materials, steel and ready-mix, and the estimated cost of waiting to buy |
| **Project data** | Import your own project (checked before anything is saved) or restore either sample |

The as-of date, delivery buffer and warning window are set in the bar at the top of every screen, and every
number updates to match.

## Quick start
You need Python 3.11 or newer (CI uses 3.13), Node 20 or newer, and Docker for PostgreSQL. GitHub
Codespaces has all three.

**Terminal 1: database and API**
```bash
docker compose up -d db                    # PostgreSQL on :5432
cd backend
pip install -r requirements.txt
python -m sciq.seed                        # create the tables; load the New York sample and public data
python -m uvicorn sciq.api:app --reload    # API on :8000
```

**Terminal 2: frontend**
```bash
cd frontend
npm install
npm run dev                                # app on :5173; /api requests go to :8000
```

Open http://localhost:5173. In Codespaces, open the forwarded link for port **5173** from the Ports tab.

- **Building sample instead:** `python -m sciq.seed building`, or use the buttons on the Project data screen.
- **One process instead of two:** run `npm run build` in `frontend/` and FastAPI serves the built app at
  http://localhost:8000.
- **API docs:** http://localhost:8000/docs (generated by FastAPI).
- **Database:** defaults to `postgresql+psycopg://sciq:sciq@localhost:5432/sciq`, matching
  `docker-compose.yml`. Set `DATABASE_URL` to use another one. Existing databases are upgraded in place when
  you seed.

## How it works
All of these rules live in `backend/sciq/engine.py`, and the tests check each one.

**Evaluated (leveled) total.** A low unit price can hide high freight or excluded scope, so each bid is
compared on `unit price × quantity + freight + exclusion allowance`. The allowance is the estimated cost of
covering whatever the supplier left out.

**Qualified bid.** A bid qualifies if it is still valid on the as-of date and, ordered that day, would
arrive at least the buffer (default 2 weeks) before the need-by date. The recommendation is the lowest
evaluated total among qualified bids. If none qualifies, the app points to the fastest bid and says to
expedite it or resequence the work.

**Why a supplier was recommended.** The backend writes out the reasons: the margin over the next qualified
bid, why any cheaper-looking bid lost (expired, too slow, or freight and exclusions), how much time the
delivery leaves, and the position against budget.

**Order-by date** = `need-by date − lead time − buffer`. Materials past it are flagged first, then anything
due within the warning window (default 14 days).

**Ordered materials** are checked against the promised date: late if the promise has passed with nothing
received, at risk if the promise falls inside the buffer or after the need-by date.

**Projected cost** per package = committed PO amounts + recommended bid totals for items not yet ordered.
Items with no bids yet are carried at budget.

**Cost of waiting** applies each package's trailing 12-month PPI change (steel for Metals, ready-mix for
Concrete, all construction materials otherwise) to the recommended bid, pro rata.

## The New York sample project
The default project is NYSDOT contract **D265689, Replacement of Six Culverts** (Region 4, let August 13,
2026, low bid $7.25M, 8 bidders), reduced to its 18 largest material pay items: structural and footing
concrete, reinforcing steel, precast box culverts and wingwalls, bridge railing, fill and stone, subbase,
asphalt, and guide rail.

| | Source |
|---|---|
| Items, descriptions, units, quantities | The D265689 bid tabulation (real) |
| Budget unit cost | Median of every NY bid on the same pay item across 38 contracts, or this contract's low-bid price when fewer than 3 contracts used the item (real) |
| Quote prices | Drawn from the 15th–85th percentile of real NY bids on the item (illustrative) |
| Supplier names, freight, exclusions | Fictional |
| Lead times | From market reports where one exists: ready-mix 1–2 weeks, rebar 4–8, precast 8–16. Bridge railing (10–16), guide rail (6–10), aggregates and asphalt (1) are assumptions. Sources are listed in `backend/sciq/build_ny_sample.py` |
| Need-by dates, POs | A phased schedule from the letting: culverts and earthwork Dec–Mar, structures Apr–Jun, paving and guide rail Jun–Aug 2027 (illustrative) |

NYSDOT bid prices include installation, so read the quotes as furnished-and-installed prices from suppliers
or subcontractors; a material-only quote would be lower. `python -m sciq.build_ny_sample` (from `backend/`)
rebuilds the sample from the parsed bids and gives the same files every time.

**What the app shows for it** (as of Dec 1, 2026, with a 2-week buffer). Because the quotes and dates are
illustrative, these demonstrate the app rather than describe the real job.
- **16 ft × 8 ft box culvert:** past its order-by date, and no quote (13–16 weeks) arrives before
  mid-February, so the app recommends expediting the fastest quote or resequencing the culvert work.
- **8 ft × 4 ft box culvert and select granular fill:** order within two weeks. The cheapest culvert quote
  needs 16 weeks, so the app recommends the 12-week supplier and shows the premium.
- **Footing concrete:** the cheapest quote has expired. **Epoxy-coated rebar:** the lowest unit price loses
  once its excluded coating repair is priced in.
- **9 ft × 5 ft box culvert PO:** 8 days past its promised date. **Bedding material:** delivered on time.
- **Budget:** Drainage is projected 15% over (precast quotes above the NY median); the project overall is
  about 7% under.

## What the real data shows
- **New York, July–October 2026:** 38 contracts and $363M in low bids, with a median of 5 bidders. The
  second-lowest bid was a median 8.1% above the low bid, and on 5 contracts the gap was under 2%. Of 87
  contractors who bid, 29 won at least one contract.
- **Oregon, 2025:** 59 contracts and $233M in low bids, with a median of 5 bidders. The second-lowest bid
  was a median 7.7% above the low bid, under 2% on 14 contracts, and the highest bid a median 34% above, so
  the choice of bidder matters.
- **Oregon's rankings need checking:** on 18 of 59 contracts, ODOT's "rank 1" bidder isn't the lowest total
  of the items in its file, and the file doesn't say why (a rejected or corrected bid, or missing items, are
  possible reasons). The app shows both ODOT's rank and its own position by total.
- **Prices (BLS PPI through October 2026):** construction materials up 12.1% over 12 months, steel mill
  products up 32.9%, ready-mix concrete up 2.4%. At those rates, waiting 3 months to buy the open packages in
  the New York sample would add an estimated $76K.

## Architecture
```mermaid
flowchart LR
    UI["React app<br/>Tailwind · shadcn/ui<br/>Recharts · TanStack"] -- "JSON over /api" --> API["FastAPI<br/>backend/sciq/api.py"]
    API --> Rules["Rules and analysis (pandas)<br/>engine.py · real_bids.py · price_trends.py"]
    API <--> DB[("PostgreSQL<br/>materials · bids · purchase_orders · project_info<br/>odot_bid_items · ppi_observations")]
    CSV["CSV files in data/"] -- "python -m sciq.seed" --> DB
    PDF["NYSDOT bid tab PDFs"] -- "python -m sciq.clean_nysdot" --> CSV
```

- **All rules live in Python.** The API loads data from PostgreSQL, calls the rule functions and returns
  JSON. The React app only displays results, so what's on screen and what the tests check come from the same
  code.
- **Results are cached** per combination of settings (and per state for DOT data), and cleared when project
  data changes. Responses over 1 KB are gzipped.
- **The schema** has typed columns, primary keys and foreign keys (a bid or PO must point to a real
  material). Imports are all-or-nothing: if any check fails, the current data is kept.

## API
Project endpoints take the planning settings as query parameters: `as_of` (default 2026-12-01),
`buffer_weeks` (default 2) and `warning_days` (default 14). DOT endpoints take `state=NY` (default) or
`state=OR`.

| Method | Endpoint | Returns |
|---|---|---|
| GET | `/api/dashboard` | KPIs, items needing attention, budget by package, recommendations |
| GET | `/api/packages` | Trade packages and their materials |
| GET | `/api/materials/{id}/comparison` | Bids side by side, the recommended bid, the reasons, and the NYSDOT price check |
| GET | `/api/recommendations` | One purchase recommendation per open material |
| GET | `/api/schedule` | Order-by schedule with a status for each material |
| GET | `/api/purchase-orders` | POs with days late and status |
| GET | `/api/budget` | Budget, committed, forecast and variance by package |
| GET | `/api/suppliers` · `/api/suppliers/{name}` | Supplier scorecard; one supplier's bids and POs |
| POST | `/api/project/import` | Replace the project with three CSV files (checked first) |
| POST | `/api/project/reset?sample=ny\|building` | Restore a sample project (default `ny`) |
| GET | `/api/odot/summary` | DOT headline numbers and every contract |
| GET | `/api/odot/contracts/{no}` | One contract's leveling: bidder totals, items, drivers, outliers |
| GET | `/api/odot/contractors` | Per-contractor bids, wins, value won and losing margin (New York only) |
| GET | `/api/odot/items` · `/api/odot/benchmark` | Common bid items; unit price benchmark for one item |
| GET | `/api/prices` · `/api/prices/escalation` | PPI series; the cost of waiting |
| GET | `/api/meta` | Defaults, row counts, the loaded project and the available samples |

## Data
### Sources
| Data | Source | File |
|---|---|---|
| New York DOT bids, July–Oct 2026 | [NYSDOT](https://www.dot.ny.gov) Bid Tabulations ("Bid Tabulation / Spread Report" PDFs in `data/nysdot/`), converted with `clean_nysdot.py` | `data/nysdot_2026_bid_items.csv` |
| NYSDOT Pay Item Catalog | [pic.dot.ny.gov](https://pic.dot.ny.gov), US Customary export to Excel | `data/nysdot/PIC_US_Customary_Export.xlsx` |
| Oregon DOT bids, 2025 | [ODOT Bid Item Prices](https://www.oregon.gov/odot/business/pages/average_bid_item_prices.aspx), "2025 BID DATA" workbook, converted with `clean_odot.py` | `data/odot_2025_bid_items.csv` |
| Producer Price Index: construction materials (WPUSI012011), steel mill products (WPU1017), ready-mix concrete (WPU1333) | U.S. Bureau of Labor Statistics via [FRED](https://fred.stlouisfed.org/series/WPUSI012011) | `data/ppi_construction.csv` |
| New York sample project | Built from the NYSDOT data by `build_ny_sample.py` ([details](#the-new-york-sample-project)) | `data/materials.csv`, `bids.csv`, `purchase_orders.csv`, `project.json` |
| Building sample project | Fictional, written for this demo | `data/samples/building/` |

**New York.** The spread report names every bidder and gives each item's number, quantity and unit price,
but not its description, and its unit only for lump sums. Descriptions and units come from the Pay Item
Catalog, matched by item number (all 1,321 item numbers in these bids are in it). Extended amounts are
quantity × unit price; for every contract, each bidder's total matches the total printed in the PDF to the
cent. `vendor_ranking` is the bidder's position by that total. Change notices where all bids were rejected
have no bids and are skipped, as would be any section marked as an alternate.

**Oregon.** The file doesn't name bidders, so they're labeled by ODOT's ranking. 381 bid lines on 5
contracts have no ranking and are left out. An item can appear on several lines of one contract, and some
item numbers (such as `0990` special items) are reused for different work, so an item is its number plus
its description and repeated lines stay separate.

### Refreshing the data
Run these from `backend/`, then `python -m sciq.seed` to load the results.
- **New NYSDOT lettings:** add the PDFs (or a .zip of them) to `data/nysdot/` and run
  `python -m sciq.clean_nysdot`. It reports any bid lines with no match in the pay item list; if there are
  some, export a fresh `PIC_*.xlsx` from pic.dot.ny.gov into `data/nysdot/`.
- **A new ODOT year:** download the workbook and run `python -m sciq.clean_odot "<workbook>.xlsx"`.
- **The New York sample:** `python -m sciq.build_ny_sample`.

### Importing your own project
| File | One row per | Columns |
|---|---|---|
| `materials.csv` | material or trade package | material_id, package, csi_division, description, unit, quantity, budget_unit_cost, need_by_date, status; optionally pay_item (a NYSDOT item number, for the price check) |
| `bids.csv` | supplier bid | bid_id, material_id, supplier, unit_price, freight, lead_time_weeks, exclusions, exclusion_allowance, valid_until |
| `purchase_orders.csv` | purchase order | po_number, material_id, supplier, order_date, promised_date, received_date, po_amount |

Status values: `Not bid`, `Bidding`, `Awarded`, `Ordered`, `Delivered`.

Each import is checked for missing columns, unreadable dates, negative or non-numeric amounts, duplicate
IDs, bids or POs pointing to a material that doesn't exist, lead times that aren't whole weeks, POs without
an order or promised date, and POs that disagree with status (each `Ordered` or `Delivered` material has
exactly one PO, and only those materials have one).

## Development
### Project structure
```
SupplyChainIQ/
├── backend/
│   ├── sciq/
│   │   ├── engine.py            validation, bid leveling, recommendations and reasons,
│   │   │                        order-by dates, PO status, budget, supplier scorecard
│   │   ├── real_bids.py         DOT bidder totals, contract summary, leveling sheet,
│   │   │                        benchmarks, contractor stats, NYSDOT price check
│   │   ├── price_trends.py      PPI summary and cost of waiting
│   │   ├── db.py                PostgreSQL schema; loads and saves DataFrames
│   │   ├── api.py               FastAPI endpoints; serves the built frontend
│   │   ├── seed.py              creates the tables and loads data/
│   │   ├── build_ny_sample.py   builds the New York sample project
│   │   ├── clean_nysdot.py      NYSDOT bid tab PDFs to CSV
│   │   └── clean_odot.py        ODOT Excel workbook to CSV
│   ├── tests/                   pytest, with PDF and Excel fixtures
│   ├── requirements.txt         what the app needs
│   └── requirements-dev.txt     plus pytest and httpx
├── frontend/src/
│   ├── pages/                   one React component per screen
│   ├── components/              layout, data table, KPI cards, status badges, charts
│   │   └── ui/                  shadcn/ui components
│   └── lib/                     API client, formatting, settings, status helpers
├── data/                        public data CSVs and the New York sample project
│   ├── nysdot/                  NYSDOT bid tab PDFs and the pay item list
│   └── samples/building/        the building sample
├── docs/screenshots/
├── .github/workflows/ci.yml     tests, lint and build on every pull request
└── docker-compose.yml           local PostgreSQL
```

### Tests and checks
```bash
cd backend
pip install -r requirements-dev.txt
pytest                                     # 77 tests, about 8 seconds

cd ../frontend
npm run lint
npm run build                              # type-checks, then builds
```

The tests cover each procurement rule, both sample projects, import checks, the NYSDOT parser and pay item
matching, the DOT and price analysis, the database round trip (loading from PostgreSQL gives the same
results as the CSVs) and every API endpoint. They use a temporary SQLite database, so PostgreSQL doesn't
need to be running; set `TEST_DATABASE_URL` to run them against PostgreSQL.

GitHub Actions runs the backend tests, the frontend lint and the frontend build on every pull request and
every push to `main`.

## Limitations
- The New York sample's items, quantities and budgets are real; its quotes, lead times, dates and POs are
  illustrative, and NYSDOT bid prices include installation.
- DOT data covers highway and bridge work in New York (July–October 2026) and Oregon (2025). Unit prices
  don't transfer directly to buildings or other states.
- The cost of waiting assumes the last 12 months' price change continues. It's a planning estimate, not a
  forecast.
- The outlier flag (a bid at least 3× above or below the item median) is a prompt to check scope, not proof
  of an unbalanced bid.
- Exclusion allowances are entered by the user, not calculated.
- One PO per material: partial deliveries and change orders aren't modeled yet.
- One project at a time, with no sign-in.

## Next steps
- Track submittal and shop-drawing approval dates, which often drive long-lead orders
- Partial deliveries, change orders and multiple POs per material
- Export the action list to Excel for weekly procurement meetings
- Sign-in and multiple projects
