"""Find the issue date of recent bonds from Bundesbank prices, and add it to issue_dates.csv.

    uv run python -m scripts.infer_issue_dates

For a bond still in its first coupon period, interest accrues from the issue date.
Dirty minus clean price gives the Bundesbank's accrued interest: every candidate
issue date is tried and the one that matches on every trading day is kept.
"""
from datetime import timedelta

import pandas as pd

from basis.bonds import Bond, accrued_interest
from basis.data.bundesbank import load_bundesbank_prices
from basis.data.eurex import REFERENCE, load_issue_dates

TOLERANCE = 1e-5


def matches(bond: Bond, days: pd.DataFrame) -> bool:
    """True if our accrued interest equals the Bundesbank's on every day."""
    return all(
        abs(accrued_interest(bond, r.settle) - (r.dirty - r.clean)) < TOLERANCE
        for r in days.itertuples()
    )


def main() -> None:
    prices = load_bundesbank_prices()
    known = load_issue_dates()
    new_rows = []

    for isin, days in prices.groupby("isin"):
        coupon, maturity = days["coupon"].iloc[0], days["maturity"].iloc[0]
        if matches(Bond(isin, coupon, maturity, known.get(isin)), days):
            continue
        if isin in known:
            print(f"{isin}: the date in issue_dates.csv does not match, check it by hand")
            continue

        first_settle = days["settle"].iloc[0]
        candidates = [first_settle - timedelta(days=k) for k in range(0, 800)]
        # cheap filter on 3 days, then the full history
        found = [d for d in candidates
                 if matches(Bond(isin, coupon, maturity, d), days.head(3))
                 and matches(Bond(isin, coupon, maturity, d), days)]

        if len(found) == 1:
            new_rows.append({"isin": isin, "interest_start": found[0],
                             "source": "implied from Bundesbank dirty prices"})
            print(f"{isin}: issued {found[0]}")
        else:
            print(f"{isin}: {len(found)} possible dates, left out")

    if new_rows:
        path = REFERENCE / "issue_dates.csv"
        pd.concat([pd.read_csv(path), pd.DataFrame(new_rows)]).to_csv(path, index=False)


if __name__ == "__main__":
    main()
