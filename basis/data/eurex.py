"""Free Eurex files, plus the issue-date reference table.

- deliverable-bonds-and-conversion-factors.csv: daily clearing file, every deliverable
  of the live contracts with its conversion factor.
- notified-bonds.xlsx: bonds actually delivered into each contract since 2009.
- data/reference/issue_dates.csv: interest start of recent bonds, implied from
  Bundesbank accrued interest (scripts/infer_issue_dates.py).
"""
from datetime import date
from functools import cache
from pathlib import Path

import pandas as pd

from ..contracts import CONTRACT_SIZE, CONTRACTS, DELIVERY_MONTHS

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "eurex"
REFERENCE = ROOT / "data" / "reference"
ISIN_FIXES = {"DE00BU25034": "DE000BU25034"}  # typo in the delivery file


def load_deliverables(path: Path = RAW / "deliverable-bonds-and-conversion-factors.csv") -> pd.DataFrame:
    """One row per (contract, deliverable), German contracts only.

    Contract codes look like 'FGBL SI 20261208 PS': product, then last trading day.
    """
    df = pd.read_csv(path, sep=";")
    df.columns = ["contract", "isin", "coupon", "maturity", "eurex_cf"]

    parts = df["contract"].str.split()
    df["product"] = parts.str[0]
    df["last_trading"] = pd.to_datetime(parts.str[2], format="%Y%m%d").dt.date
    df["maturity"] = pd.to_datetime(df["maturity"], format="%d.%m.%Y").dt.date

    df = df[df["product"].isin(CONTRACTS)]
    return df[["product", "last_trading", "isin", "coupon", "maturity", "eurex_cf"]].reset_index(drop=True)


@cache
def load_issue_dates(path: Path = REFERENCE / "issue_dates.csv") -> dict[str, date]:
    """Interest start date per ISIN, for bonds issued with a long first coupon."""
    ref = pd.read_csv(path, parse_dates=["interest_start"])
    return dict(zip(ref["isin"], ref["interest_start"].dt.date, strict=True))


def load_delivery_history(path: Path = RAW / "notified-bonds.xlsx") -> pd.DataFrame:
    """Bonds delivered into each German contract since 2009.

    One row per (year, product, delivery month, bond) with the number of contracts delivered.
    """
    rows = []
    for sheet, table in pd.read_excel(path, sheet_name=None, header=None).items():
        if not sheet.isdigit():  # summary sheet
            continue
        product = None
        for _, r in table.iterrows():
            if r[1] == "ISIN":  # block header: 'FGBL | ISIN | Coupon ...'
                product = r[0]
                continue
            if product is None or not isinstance(r[1], str) or r[1] == "Total":
                continue
            for col, month in zip(range(5, 9), DELIVERY_MONTHS, strict=True):
                contracts = pd.to_numeric(r[col], errors="coerce")
                rows.append({
                    "year": int(sheet),
                    "product": product,
                    "month": month,
                    "isin": ISIN_FIXES.get(r[1].strip(), r[1].strip()),
                    "coupon": pd.to_numeric(r[2], errors="coerce"),
                    "maturity": pd.to_datetime(r[3], errors="coerce"),
                    "contracts": 0 if pd.isna(contracts) else int(contracts),
                })

    df = pd.DataFrame(rows)
    df = df[df["product"].isin(CONTRACTS)].copy()

    # A few cells are broken (a maturity typed '8/1572028'). The same bond appears
    # on other rows, so its values are taken from there.
    for col in ("coupon", "maturity"):
        df[col] = df.groupby("isin")[col].transform("first")

    df["maturity"] = df["maturity"].dt.date
    df["nominal_eur"] = df["contracts"] * CONTRACT_SIZE
    return df.sort_values(["product", "year", "month", "isin"]).reset_index(drop=True)
