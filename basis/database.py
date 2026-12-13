"""Local SQLite database built from the raw files.

The raw files stay the source of truth. The database is rebuilt from them in one go
(scripts/update_data.py), so it never drifts and never holds duplicates.
"""
import sqlite3
from pathlib import Path

import pandas as pd

from .data.bundesbank import load_bundesbank_prices
from .data.ecb import load_dfr, load_estr, load_gc_de
from .data.eurex import REFERENCE, load_deliverables, load_delivery_history
from .data.investing import load_futures_prices

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "bund_basis.db"


TABLES = ("deliverables", "deliveries", "prices", "futures", "issue_dates", "estr", "dfr", "gc_de")


def build(path: Path = DB_PATH) -> dict[str, int]:
    """(Re)create every table from the raw files. Returns the row count per table."""
    tables = {
        "deliverables": load_deliverables(),
        "deliveries": load_delivery_history(),
        "prices": load_bundesbank_prices(),
        "futures": load_futures_prices(),
        "issue_dates": pd.read_csv(REFERENCE / "issue_dates.csv"),
        "estr": load_estr(),
        "dfr": load_dfr(),
        "gc_de": load_gc_de(),
    }
    con = sqlite3.connect(path)
    for name, df in tables.items():
        df.to_sql(name, con, if_exists="replace", index=False)
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS prices_key ON prices (date, isin)")
    con.commit()
    con.close()
    return {name: len(df) for name, df in tables.items()}


def is_built(path: Path = DB_PATH) -> bool:
    if not path.exists():
        return False
    con = sqlite3.connect(path)
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    con.close()
    return set(TABLES) <= names


def ensure_built(path: Path = DB_PATH) -> None:
    """Build the database if it is missing or incomplete (first run after a clone).

    Built under a temporary name and renamed at the end, so a failed build leaves nothing behind.
    """
    if is_built(path):
        return
    tmp = path.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    build(tmp)
    tmp.replace(path)


def query(sql: str, params: tuple = (), date_columns: tuple = ()) -> pd.DataFrame:
    """Run a SQL query. SQLite returns dates as text, so date_columns are parsed back.

    Read-only: a missing database raises instead of being created empty.
    """
    con = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)
    df = pd.read_sql(sql, con, params=params, parse_dates=list(date_columns))
    con.close()
    for col in date_columns:
        df[col] = df[col].dt.date
    return df
