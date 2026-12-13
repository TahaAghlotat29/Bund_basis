"""Deliverable baskets, rebuilt from Bundesbank prices with the Eurex rules for German govies.

The Eurex file only lists live contracts, so past baskets are rebuilt here:
- residual maturity at delivery within the contract window, in calendar months,
- original maturity of 11 years at most (not for the Buxl),
- minimum issue amount of EUR 4bn, reached before the first calendar day of the
  month before the previous delivery month.
"""
import re
from datetime import date
from functools import cache

import pandas as pd
from dateutil.relativedelta import relativedelta

from .bonds import Bond, conversion_factor
from .contracts import CONTRACTS
from .data.eurex import load_issue_dates
from .database import query
from .dates import delivery_date

MAX_ORIGINAL_YEARS = 11
MIN_ISSUE_BN = 4.0  # Eurex minimum issue amount for German govies, Buxl included


@cache
def issue_years() -> dict[str, int]:
    """Issue year of each Bund, read from old-format descriptions such as 'Bund 05'."""
    descriptions = query("SELECT DISTINCT isin, description FROM prices")
    years = {}
    for r in descriptions.itertuples():
        m = re.match(r"^Bund (\d{2})\b", r.description)
        if m:
            yy = int(m.group(1))
            years[r.isin] = 2000 + yy if yy < 50 else 1900 + yy
    return years


def eligibility_cutoff(year: int, month: int) -> date:
    """Date by which a bond must reach the minimum issue amount (1 March 2025 for June 2025)."""
    return date(year, month, 1) - relativedelta(months=3)


def deliverable_basket(product: str, year: int, month: int, trade_day: date) -> pd.DataFrame:
    """Deliverables on trade_day with conversion factor and clean price, cheapest first
    (lowest clean price / conversion factor)."""
    delivery = delivery_date(year, month)
    low, high = CONTRACTS[product]["maturity_window"]

    basket = query("SELECT isin, description, coupon, maturity, clean, issue_volume_bn "
                   "FROM prices WHERE date = ?", params=(str(trade_day),), date_columns=("maturity",))

    # Eurex measures the window in calendar months (1.75 years = 21 months), not days
    low_date = delivery + relativedelta(months=round(low * 12))
    high_date = delivery + relativedelta(months=round(high * 12))
    basket = basket[[low_date <= m <= high_date for m in basket["maturity"]]].copy()

    if product != "FGBX":
        years = issue_years()
        original = [m.year - years[i] if i in years else None
                    for i, m in zip(basket["isin"], basket["maturity"], strict=True)]
        basket = basket[~(pd.Series(original, index=basket.index) > MAX_ORIGINAL_YEARS)]

    # Minimum issue amount reached in time. Volumes before the cutoff are not held, so
    # recent bonds are checked on their issue date; older ones met it long ago.
    issue_dates = load_issue_dates()
    cutoff = eligibility_cutoff(year, month)
    in_time = [issue_dates.get(i) is None or issue_dates[i] < cutoff for i in basket["isin"]]
    basket = basket[pd.Series(in_time, index=basket.index) & (basket["issue_volume_bn"] >= MIN_ISSUE_BN)].copy()

    basket["cf"] = [
        conversion_factor(Bond(r.isin, r.coupon, r.maturity, issue_dates.get(r.isin)),
                          delivery, CONTRACTS[product]["notional_coupon"])
        for r in basket.itertuples()
    ]
    basket["price_over_cf"] = basket["clean"] / basket["cf"]
    return basket.sort_values("price_over_cf").reset_index(drop=True)
