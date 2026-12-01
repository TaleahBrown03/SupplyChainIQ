"""Create the database tables and load the CSV files in data/.

    python -m sciq.seed

Loads the sample project, plus the DOT bids (New York and Oregon) and the PPI
series when those files are present. Existing rows in those tables are replaced.
"""
from __future__ import annotations

import pandas as pd

from . import db
from . import engine as e
from . import price_trends as pt
from . import real_bids as rb


def load_sample_project() -> dict[str, pd.DataFrame]:
    """Read the three sample project CSVs without validating (db does that)."""
    return {name: pd.read_csv(e.DATA_DIR / f"{name}.csv", dtype={"csi_division": str})
            for name in e.REQUIRED_COLUMNS}


def seed(engine=None, include_public_data: bool = True) -> dict[str, int]:
    engine = engine or db.get_engine()
    db.create_schema(engine)
    db.replace_project(engine, load_sample_project())
    if include_public_data:
        for state, path in rb.DOT_CSVS.items():
            if path.exists():
                db.replace_odot(engine, pd.read_csv(path, dtype={"contract_no": str, "item_no": str}),
                                state)
    if include_public_data and pt.PPI_CSV.exists():
        db.replace_ppi(engine, pt.load())
    return db.counts(engine)


if __name__ == "__main__":
    for table, n in seed().items():
        print(f"{table:<18} {n:>7,} rows")
