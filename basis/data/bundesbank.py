"""Loader for the Bundesbank daily prices of listed Federal securities.

One XLSX per month, one sheet per trading day. Prices are Bundesbank reference
prices on the Frankfurt Stock Exchange, fixed around noon.

The file layout changed in mid-2026, so both formats are handled. The settlement
convention behind the dirty prices changed too (Friday quotes settled on Monday in
older files, on Tuesday since June 2026), so it is read from the data.
"""
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ..bonds import Bond, accrued_interest

BUNDESBANK = Path(__file__).resolve().parents[2] / "data" / "raw" / "bundesbank"

NEW_FORMAT_COLUMNS = ["isin", "coupon", "description", "maturity", "residual_life",
                      "issue_volume_bn", "clean", "yield_", "dirty"]

# coupons given as 0.0 in the Bundesbank files; the real ones are implied by the
# published accrued interest and yields
COUPON_FIXES = {"DE0001104891": 0.4, "DE0001104909": 2.2}


def _parse_new_format(table: pd.DataFrame) -> pd.DataFrame:
    """Since mid-2026: one header row, one column per field."""
    df = table.iloc[2:, :9].copy()
    df.columns = NEW_FORMAT_COLUMNS
    df = df[df["isin"].astype(str).str.startswith("DE")].copy()  # drops the footnotes
    df["maturity"] = pd.to_datetime(df["maturity"]).dt.date
    return df


def isin_check_digit(first_11_chars: str) -> int:
    """ISIN check digit (Luhn): letters become 10..35, then double every other
    digit starting from the right."""
    digits = "".join(str(int(c, 36)) for c in first_11_chars.upper())
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * 2 if i % 2 == 0 else int(d)
        total += n // 10 + n % 10
    return (10 - total % 10) % 10


def _parse_old_format(table: pd.DataFrame) -> pd.DataFrame:
    rows = table[table[0] == "DE000"]
    check_digit = pd.to_numeric(rows[2], errors="coerce")
    # some rows have no check digit (e.g. BU2Z03): computed here
    missing = check_digit.isna()
    check_digit[missing] = [isin_check_digit("DE000" + str(s)) for s in rows.loc[missing, 1]]

    return pd.DataFrame({
        "isin": "DE000" + rows[1].astype(str) + check_digit.astype(int).astype(str),
        "check_digit_fixed": missing,
        "coupon": rows[3],
        "description": rows[4],
        "maturity": pd.to_datetime(rows[5], format="%d.%m.%Y", errors="coerce").dt.date,
        "issue_volume_bn": rows[7],
        "clean": rows[8],
        "yield_": rows[9],
        "dirty": rows[10],
    })


def load_bundesbank_month(path: Path) -> pd.DataFrame:
    """All trading days of one monthly file. Inflation-linked bonds are left out."""
    frames = []
    for sheet, table in pd.read_excel(path, sheet_name=None, header=None).items():
        new_format = str(table.iloc[1, 0]).strip() == "ISIN"
        df = _parse_new_format(table) if new_format else _parse_old_format(table)

        df["description"] = df["description"].astype(str).str.replace("\n", " ").str.strip()
        inflation_linked = df["description"].str.contains("I/L") | df["description"].str.contains("index")
        df = df[~inflation_linked].copy()
        # sheet names carry typos ('13.08.024', '04.08.22025'), so only the day is
        # read from them; year and month come from the file name (YYYY-MM-...)
        year, month = int(path.stem[:4]), int(path.stem[5:7])
        df["date"] = date(year, month, int(sheet.split(".")[0]))
        frames.append(df)

    df = pd.concat(frames, ignore_index=True)
    if "check_digit_fixed" in df:
        fixed = df.loc[df["check_digit_fixed"].fillna(False).astype(bool), "isin"].unique()
        if len(fixed):
            print(f"{path.name}: ISIN check digit computed for {list(fixed)}")
    for col in ("coupon", "issue_volume_bn", "clean", "yield_", "dirty"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    to_fix = df["isin"].isin(COUPON_FIXES.keys())
    if to_fix.any():
        df.loc[to_fix, "coupon"] = df.loc[to_fix, "isin"].map(COUPON_FIXES)
        print(f"{path.name}: coupon fixed for {sorted(df.loc[to_fix, 'isin'].unique())}")
    missing = df["clean"].isna() | df["dirty"].isna()
    if missing.any():
        print(f"{path.name}: {missing.sum()} rows without a price, left out")
    df = df[~missing]
    return df[["date", "isin", "description", "coupon", "maturity",
               "issue_volume_bn", "clean", "dirty", "yield_"]]


def _infer_settlement(day_rows: pd.DataFrame):
    """Settlement date behind one day of Bundesbank dirty prices: the date that makes
    our accrued interest match theirs on the most coupon-paying bonds."""
    day = day_rows["date"].iloc[0]
    coupon_bonds = day_rows[day_rows["coupon"] > 0]

    def hits(settle):
        return sum(
            abs(accrued_interest(Bond(r.isin, r.coupon, r.maturity), settle) - (r.dirty - r.clean)) < 1e-5
            for r in coupon_bonds.itertuples()
        )

    # up to J+7: before Christmas or Easter, settlement can land on J+6
    candidates = [day + timedelta(days=k) for k in range(1, 8)]
    scores = {settle: hits(settle) for settle in candidates}
    best = max(candidates, key=scores.get)
    if scores[best] == 0:
        raise ValueError(f"{day}: no settlement date between J+1 and J+7 matches the Bundesbank accrued interest")
    return best


def load_bundesbank_prices(folder: Path = BUNDESBANK) -> pd.DataFrame:
    """Every monthly file in the folder, stacked into one table, with the settlement
    date of each trading day."""
    files = sorted(folder.glob("*.xlsx"))
    df = pd.concat([load_bundesbank_month(f) for f in files], ignore_index=True)
    df = df.drop_duplicates(["date", "isin"]).sort_values(["date", "maturity"]).reset_index(drop=True)

    settle_by_day = {day: _infer_settlement(rows) for day, rows in df.groupby("date")}
    df["settle"] = df["date"].map(settle_by_day)
    return df