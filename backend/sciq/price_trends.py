"""Material price trends from the U.S. Bureau of Labor Statistics Producer
Price Index (PPI), downloaded as a CSV from FRED (fred.stlouisfed.org).

The file has a date column (observation_date or DATE) and one column per
series ID. Index values are relative (1982 = 100), so they show how fast
prices are rising, not dollar prices.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

PPI_CSV = Path(__file__).resolve().parents[2] / "data" / "ppi_construction.csv"

SERIES_NAMES = {
    "WPUSI012011": "Construction materials (all)",
    "WPU1017": "Steel mill products",
    "WPU1333": "Ready-mix concrete",
}

# Which index to use for each package in the sample project when estimating
# escalation. Anything not listed uses the all-materials index.
PACKAGE_SERIES = {"Metals": "WPU1017", "Concrete": "WPU1333"}
DEFAULT_SERIES = "WPUSI012011"


def load(path: Path | str = PPI_CSV) -> pd.DataFrame:
    """Return a monthly table indexed by date with one column per series."""
    return prepare(pd.read_csv(path))


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Clean a wide table: a date column plus one column per series ID."""
    df = df.copy()
    date_col = next((c for c in df.columns if c.lower() in ("observation_date", "date")), None)
    if date_col is None:
        raise ValueError("PPI file needs an observation_date or DATE column")
    df[date_col] = pd.to_datetime(df[date_col])
    df = df.set_index(date_col).sort_index()
    df.index.name = "date"
    # FRED marks missing months with "." in older downloads
    df = df.apply(pd.to_numeric, errors="coerce").dropna(how="all")
    if df.empty or df.shape[1] == 0:
        raise ValueError("PPI file has no series columns")
    return df


def summary(ppi: pd.DataFrame) -> pd.DataFrame:
    """Latest value and percent change over 3, 12, and 36 months per series."""
    rows = []
    for col in ppi.columns:
        s = ppi[col].dropna()
        if s.empty:
            continue
        latest_date, latest = s.index[-1], s.iloc[-1]

        def change(months):
            past = s[s.index <= latest_date - pd.DateOffset(months=months)]
            return latest / past.iloc[-1] - 1 if len(past) else float("nan")

        rows.append({
            "series": col, "name": SERIES_NAMES.get(col, col),
            "latest_month": latest_date, "latest_index": latest,
            "change_3m": change(3), "change_12m": change(12), "change_36m": change(36),
        })
    return pd.DataFrame(rows)


def escalation(recommendations: pd.DataFrame, materials: pd.DataFrame,
               ppi: pd.DataFrame, delay_months: int = 3) -> pd.DataFrame:
    """Estimated cost of waiting `delay_months` to buy each open material.

    Uses each package's trailing 12-month PPI change as an annual rate and
    applies it pro rata. This is a rough planning estimate, not a forecast.
    """
    stats = summary(ppi).set_index("series")["change_12m"]
    r = recommendations.dropna(subset=["leveled_total"]).merge(
        materials[["material_id", "package"]].drop_duplicates(),
        on=["material_id", "package"] if "package" in recommendations else "material_id",
        how="left")
    r["ppi_series"] = r["package"].map(PACKAGE_SERIES).fillna(DEFAULT_SERIES)
    r.loc[~r["ppi_series"].isin(stats.index), "ppi_series"] = DEFAULT_SERIES
    if DEFAULT_SERIES not in stats.index:
        r = r[r["ppi_series"].isin(stats.index)]
    r["annual_rate"] = r["ppi_series"].map(stats)
    r["cost_of_waiting"] = r["leveled_total"] * r["annual_rate"] * delay_months / 12
    return r[["material_id", "package", "description", "supplier", "leveled_total",
              "ppi_series", "annual_rate", "cost_of_waiting"]]
