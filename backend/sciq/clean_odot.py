"""Convert Oregon DOT's annual bid data workbook into a tidy CSV.

Download "2025 BID DATA" from the ODOT Bid Item Prices page
(https://www.oregon.gov/odot/business/pages/average_bid_item_prices.aspx), then run:

    cd backend && python -m sciq.clean_odot "2025 - BID DATA PROGRAM.xlsx"

Writes data/odot_2025_bid_items.csv. Values are copied as published; only the
column names are changed and blank title rows are dropped.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[2] / "data" / "odot_2025_bid_items.csv"
RENAME = {
    "BID DATE": "bid_date", "YEAR": "year", "QUARTER": "quarter",
    "CONTRACT NO.": "contract_no", "REGION": "region", "PROJECT NAME": "project_name",
    "ITEM NO.": "item_no", "ITEM DESCRIPTION": "item_description", "UNITS": "units",
    "QUANTITY": "quantity", "CALCULATED UNIT PRICE": "unit_price",
    "EXTENDED AMT.": "extended_amount", "VENDOR RANKING": "vendor_ranking",
}


def clean(xlsx: str | Path) -> pd.DataFrame:
    raw = pd.read_excel(xlsx, sheet_name="BID DATA", header=None)
    header_row = raw.index[raw.apply(lambda col: col.astype(str).str.strip()).eq("CONTRACT NO.").any(axis=1)][0]
    df = pd.read_excel(xlsx, sheet_name="BID DATA", header=header_row)
    df.columns = [str(c).strip() for c in df.columns]
    missing = set(RENAME) - set(df.columns)
    if missing:
        raise ValueError(f"Workbook is missing expected columns: {sorted(missing)}")
    df = df[list(RENAME)].rename(columns=RENAME).dropna(subset=["contract_no", "item_no"])
    df["contract_no"] = df["contract_no"].astype(str).str.strip()
    df["bid_date"] = pd.to_datetime(df["bid_date"]).dt.date
    df["vendor_ranking"] = df["vendor_ranking"].astype("Int64")
    return df


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = clean(sys.argv[1])
    OUT.parent.mkdir(exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"Wrote {len(out):,} rows for {out['contract_no'].nunique()} contracts to {OUT}")
