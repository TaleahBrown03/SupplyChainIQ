"""Create the database tables and load the CSV files in data/.

    python -m sciq.seed

Loads the New York sample project (python -m sciq.seed building loads the
building sample instead), plus the DOT bids (New York and Oregon) and the PPI
series when those files are present. Existing rows in those tables are replaced.
"""
from __future__ import annotations

import json

import pandas as pd

from . import db
from . import engine as e
from . import price_trends as pt
from . import real_bids as rb


# "ny" is built from a real NYSDOT contract by build_ny_sample.py; "building"
# is the original fictional building project.
SAMPLES = {"ny": e.DATA_DIR, "building": e.DATA_DIR / "samples" / "building"}
DEFAULT_SAMPLE = "ny"


def load_sample_project(sample: str = DEFAULT_SAMPLE) -> dict[str, pd.DataFrame]:
    """Read one sample project's three CSVs without validating (db does that)."""
    return {name: pd.read_csv(SAMPLES[sample] / f"{name}.csv", dtype=e.CSV_DTYPES)
            for name in e.REQUIRED_COLUMNS}


def sample_info(sample: str = DEFAULT_SAMPLE) -> dict:
    """The sample's name, note and source, from project.json next to its CSVs."""
    return json.loads((SAMPLES[sample] / "project.json").read_text())


def load_sample(engine, sample: str = DEFAULT_SAMPLE) -> None:
    db.replace_project(engine, load_sample_project(sample), sample_info(sample))


def seed(engine=None, include_public_data: bool = True, sample: str = DEFAULT_SAMPLE) -> dict[str, int]:
    engine = engine or db.get_engine()
    db.create_schema(engine)
    load_sample(engine, sample)
    if include_public_data:
        for state, path in rb.DOT_CSVS.items():
            if path.exists():
                db.replace_odot(engine, pd.read_csv(path, dtype={"contract_no": str, "item_no": str}),
                                state)
    if include_public_data and pt.PPI_CSV.exists():
        db.replace_ppi(engine, pt.load())
    return db.counts(engine)


if __name__ == "__main__":
    import sys
    for table, n in seed(sample=sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SAMPLE).items():
        print(f"{table:<18} {n:>7,} rows")
