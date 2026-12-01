"""Convert New York State DOT bid tabulation PDFs into a tidy CSV.

Download the "Bid Tabulation / Spread Report" PDFs from the Bid Tabulations
page on NYSDOT's website (https://www.dot.ny.gov), save them in data/nysdot/ as NYSDOT_<letting-date>_<D-number>.pdf (a .zip of
them works too), then run:

    cd backend && python -m sciq.clean_nysdot

Writes data/nysdot_2026_bid_items.csv with the same columns as the Oregon
file plus `state` and `bidder_name`.

Each PDF has a Vendor Ranking page (bidder names and totals) followed by a
Spread Report (every item's quantity and each bidder's unit price; "Bidder N"
is the bidder ranked N on the first page). The Spread Report prints no item
descriptions or extended amounts. `extended_amount` is quantity x unit price
rounded to the cent. `item_description` and `units` come from NYSDOT's Pay
Item Catalog, matched by item number: export it to Excel from
https://pic.dot.ny.gov (US Customary) and save it in data/nysdot/ as
PIC_*.xlsx. Items not in the catalog keep a blank description, and the unit
the PDF prints ("LS") if any. The catalog's own status (General, PIN Only,
Disapproved) doesn't matter here: a bid item's description is the same
whether or not the item may still be used.

Every contract is checked: each bidder's sum of extended amounts must match
the total printed in the PDF within $1, and the "Bidder N" columns must line
up with the names on the ranking page. Contracts that fail are reported and
left out. Change notices ("All bids for this project have been rejected")
have no bids and are skipped. Sections the PDF marks as alternates or
lump-sum options are skipped rather than guessed at.
"""
from __future__ import annotations

import re
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[2] / "data"
SRC_DIR = DATA / "nysdot"
OUT = DATA / "nysdot_2026_bid_items.csv"
COLUMNS = ["bid_date", "quarter", "contract_no", "region", "project_name", "item_no",
           "item_description", "units", "quantity", "unit_price", "extended_amount",
           "vendor_ranking", "state", "bidder_name"]
PAY_ITEMS_GLOB = "PIC_*.xlsx"
TOLERANCE = 1.00  # dollars

# Section names that mark something other than the base bid.
SKIP_SECTION = re.compile(r"\b(ALTERNATE|ALT\.?\s*\d|LUMP\s*SUM\s*OPTION|OPTION(AL)?)\b", re.I)

_NUM = r"-?[\d,]+\.\d+"
RE_ITEM = re.compile(rf"^(?P<item>\d[\d.]*[A-Z]?) (?P<qty>{_NUM})(?: (?P<unit>[A-Z]{{1,4}}))? "
                     rf"(?P<prices>{_NUM}(?: {_NUM})*)$")
RE_HEADER = re.compile(r"^Item Quantity (?P<bidders>Bidder \d+(?: Bidder \d+)*)$")
RE_SECTION = re.compile(r"^SECTION: (?P<code>\S+) ?(?P<name>.*)$")
RE_TOTALS = re.compile(rf"^Contract Item Totals: (?P<totals>\$?{_NUM}(?: \$?{_NUM})*)$")
RE_VENDOR = re.compile(r"^(?P<rank>\d+) (?P<name>.+?) \$(?P<total>[\d,]+\.\d\d) [\d.]+%$")


class ParseError(ValueError):
    pass


@dataclass
class Contract:
    contract_no: str
    bid_date: datetime | None = None
    region: int | None = None
    project_name: str | None = None
    vendors: dict[int, tuple[str, float]] = field(default_factory=dict)   # rank -> (name, total)
    rows: list[dict] = field(default_factory=list)                        # one per item per bidder
    printed_totals: dict[int, float] = field(default_factory=dict)        # bidder no. -> total
    skipped_sections: list[str] = field(default_factory=list)
    rejected: bool = False


def _num(s: str) -> float:
    return float(s.replace("$", "").replace(",", ""))


def _pages(path: Path) -> list[str]:
    import pdfplumber  # only needed here, so the rest of the app doesn't require it
    with pdfplumber.open(path) as pdf:
        return [p.extract_text() or "" for p in pdf.pages]


def parse_text(pages: list[str], name: str = "") -> Contract:
    """Parse the extracted text of one bid tabulation PDF."""
    full = "\n".join(pages)
    m = re.search(r"Contract ID: (D\d+)", full) or re.search(r"^(D\d{6}),", full, re.M)
    if not m:
        raise ParseError(f"{name}: no contract ID found")
    c = Contract(contract_no=m.group(1))

    if "All bids for this project have been rejected" in full:
        c.rejected = True
        return c

    m = re.search(r"Letting Date:\s*([A-Za-z]+ \d{1,2}, \d{4})", full)
    if m:
        c.bid_date = datetime.strptime(m.group(1), "%B %d, %Y")
    m = re.search(r"Region\(s\):\s*(\d+)", full)
    if m:
        c.region = int(m.group(1))
    m = re.search(r"^Contract Description:\s*(.+)$", full, re.M)
    if m:
        c.project_name = m.group(1).strip().rstrip(".")

    for text in pages:
        if "Vendor Ranking" in text:
            for line in text.splitlines():
                v = RE_VENDOR.match(line.strip())
                if v:
                    c.vendors[int(v["rank"])] = (v["name"].strip(), _num(v["total"]))

    bidders: list[int] = []
    section, skip = None, False
    for text in pages:
        if "Spread Report" not in text:
            continue
        for line in (s.strip() for s in text.splitlines()):
            if h := RE_HEADER.match(line):
                bidders = [int(b) for b in re.findall(r"\d+", h["bidders"])]
            elif s := RE_SECTION.match(line):
                section = f"{s['code']} {s['name']}".strip()
                skip = bool(SKIP_SECTION.search(s["name"]))
                if skip and section not in c.skipped_sections:
                    c.skipped_sections.append(section)
            elif t := RE_TOTALS.match(line):
                totals = [_num(x) for x in t["totals"].split()]
                if len(totals) != len(bidders):
                    raise ParseError(f"{c.contract_no}: {len(totals)} totals for {len(bidders)} bidders")
                c.printed_totals.update(zip(bidders, totals))
            elif i := RE_ITEM.match(line):
                if skip:
                    continue
                if not bidders:
                    raise ParseError(f"{c.contract_no}: item line before a bidder header: {line}")
                prices = [_num(x) for x in i["prices"].split()]
                if len(prices) != len(bidders):
                    raise ParseError(f"{c.contract_no}: {len(prices)} prices for "
                                     f"{len(bidders)} bidders: {line}")
                qty = _num(i["qty"])
                for b, price in zip(bidders, prices):
                    c.rows.append({"bidder_no": b, "item_no": i["item"], "units": i["unit"],
                                   "quantity": qty, "unit_price": price,
                                   "extended_amount": round(qty * price, 2), "section": section})
    return c


def parse_pdf(path: Path | str) -> Contract:
    path = Path(path)
    return parse_text(_pages(path), path.name)


def check(c: Contract) -> list[str]:
    """Problems that mean the contract's numbers can't be trusted (empty list = OK)."""
    problems = []
    if not c.rows:
        return ["no bid items found"]
    sums = pd.DataFrame(c.rows).groupby("bidder_no")["extended_amount"].sum()
    if c.skipped_sections:
        # The printed totals include the skipped sections, so they can't be
        # compared; report instead of guessing which lines they cover.
        problems.append(f"skipped sections {c.skipped_sections}; totals can't be checked")
    for b, total in sorted(c.printed_totals.items()):
        got = sums.get(b, 0.0)
        if abs(got - total) > TOLERANCE and not c.skipped_sections:
            problems.append(f"Bidder {b}: items sum to ${got:,.2f}, PDF total ${total:,.2f}")
    for b in sums.index:
        if b not in c.vendors:
            problems.append(f"Bidder {b} is not on the vendor ranking page")
        elif b in c.printed_totals and abs(c.vendors[b][1] - c.printed_totals[b]) > TOLERANCE:
            problems.append(f"Bidder {b}: ranking page total ${c.vendors[b][1]:,.2f} differs from "
                            f"spread total ${c.printed_totals[b]:,.2f}")
    return problems


def to_frame(c: Contract) -> pd.DataFrame:
    df = pd.DataFrame(c.rows)
    totals = df.groupby("bidder_no")["extended_amount"].sum()
    # Position by contract total; ties keep the PDF's order.
    position = totals.rank(method="first").astype(int)
    df["vendor_ranking"] = df["bidder_no"].map(position)
    df["bidder_name"] = df["bidder_no"].map(lambda b: c.vendors[b][0])
    df["bid_date"] = c.bid_date.date() if c.bid_date else None
    df["quarter"] = f"Q{(c.bid_date.month - 1) // 3 + 1}" if c.bid_date else None
    df["contract_no"] = c.contract_no
    df["region"] = c.region
    df["project_name"] = c.project_name
    df["item_description"] = None
    df["state"] = "NY"
    return df[COLUMNS]


def pdf_paths(src: Path) -> tuple[list[Path], tempfile.TemporaryDirectory | None]:
    """PDFs in src, unzipping any .zip files there into a temporary folder first."""
    pdfs = sorted(src.glob("*.pdf"))
    zips = sorted(src.glob("*.zip"))
    if not zips:
        return pdfs, None
    tmp = tempfile.TemporaryDirectory()
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            for member in zf.namelist():
                if member.lower().endswith(".pdf") and not member.startswith("__MACOSX"):
                    target = Path(tmp.name) / Path(member).name
                    target.write_bytes(zf.read(member))
    known = {p.name for p in pdfs}
    pdfs += sorted(p for p in Path(tmp.name).glob("*.pdf") if p.name not in known)
    return pdfs, tmp


def load_pay_items(path: Path | str) -> pd.DataFrame:
    """NYSDOT Pay Item Catalog export: one row per item number, with description and unit."""
    raw = pd.read_excel(path, dtype=str)  # dtype=str keeps "203.20" from becoming 203.2
    need = {"Item Number", "Item Description", "Units"}
    if missing := need - set(raw.columns):
        raise ValueError(f"{Path(path).name} is missing columns {sorted(missing)}")
    out = pd.DataFrame({"item_no": raw["Item Number"].str.strip(),
                        "description": raw["Item Description"].str.strip(),
                        "catalog_units": raw["Units"].str.strip()})
    out = out[out["item_no"].notna() & (out["item_no"] != "")]
    if out["item_no"].duplicated().any():
        dupes = sorted(out.loc[out["item_no"].duplicated(), "item_no"])[:5]
        raise ValueError(f"{Path(path).name} lists some item numbers twice, e.g. {dupes}")
    return out.replace({"": None})


def add_item_details(df: pd.DataFrame, pay_items: pd.DataFrame) -> pd.DataFrame:
    """Fill item_description and units from the pay item catalog, matched by item number.

    A unit printed in the PDF wins over the catalog's (they agree in every PDF so far).
    """
    m = df.drop(columns=["item_description"]).merge(pay_items, on="item_no", how="left",
                                                    validate="many_to_one")
    m["item_description"] = m.pop("description")
    m["units"] = m["units"].fillna(m.pop("catalog_units"))
    return m[COLUMNS]


def find_pay_items(src: Path) -> Path | None:
    found = sorted(Path(src).glob(PAY_ITEMS_GLOB))
    return found[-1] if found else None


def clean(src: Path | str = SRC_DIR, pay_items: Path | str | None = None,
          ) -> tuple[pd.DataFrame, dict[str, list[str]]]:
    """Parse every PDF in src. Returns the rows and {contract: problems} for left-out files.

    Item descriptions and units come from `pay_items`, or from a PIC_*.xlsx
    in src when that isn't given; without either they stay blank.
    """
    pdfs, tmp = pdf_paths(Path(src))
    frames, left_out = [], {}
    try:
        for path in pdfs:
            try:
                c = parse_pdf(path)
            except ParseError as err:
                left_out[path.stem] = [str(err)]
                continue
            if c.rejected:
                left_out[c.contract_no] = ["all bids rejected (change notice, no bid items)"]
                continue
            problems = check(c)
            if problems:
                left_out[c.contract_no] = problems
                continue
            frames.append(to_frame(c))
    finally:
        if tmp:
            tmp.cleanup()
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
    pay_items = pay_items or find_pay_items(Path(src))
    if pay_items:
        df = add_item_details(df, load_pay_items(pay_items))
    return df, left_out


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else SRC_DIR
    out, left_out = clean(src)
    for contract, problems in left_out.items():
        print(f"Left out {contract}:")
        for p in problems:
            print(f"    {p}")
    if find_pay_items(src) is None:
        print(f"No {PAY_ITEMS_GLOB} pay item list in {src}; item descriptions left blank.")
    unmatched = out[out["item_description"].isna()]
    print(f"Bid lines with no pay item match: {len(unmatched):,} of {len(out):,} "
          f"({unmatched['item_no'].nunique()} item numbers)")
    if len(unmatched):
        print("    " + ", ".join(sorted(unmatched["item_no"].unique())[:30]))
    out.to_csv(OUT, index=False)
    print(f"Wrote {len(out):,} rows for {out['contract_no'].nunique()} contracts "
          f"({out.groupby('contract_no')['bidder_name'].nunique().sum()} bids) to {OUT}")
