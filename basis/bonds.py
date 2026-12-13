"""German government bond math: accrued interest, price-yield, conversion factor, DV01.

German govies pay one coupon a year, on the anniversary of the maturity date,
and accrue interest ACT/ACT (ICMA). New issues are the one subtlety: interest
runs from the issue date, and the first coupon is usually long (more than a year).
"""
from dataclasses import dataclass
from datetime import date

from dateutil.relativedelta import relativedelta

ONE_YEAR = relativedelta(years=1)


@dataclass(frozen=True)
class Bond:
    isin: str
    coupon: float                       # in %, e.g. 2.5
    maturity: date
    interest_start: date | None = None  # only needed for recent issues


def previous_coupon_date(bond: Bond, d: date) -> date:
    """Latest anniversary of the maturity date on or before d."""
    years_left = bond.maturity.year - d.year
    c = bond.maturity - relativedelta(years=years_left)
    if c > d:
        c -= ONE_YEAR
    return c


def first_coupon_date(bond: Bond) -> date:
    """Long first coupon: the first maturity anniversary at least one year after issue."""
    one_year_after_issue = bond.interest_start + ONE_YEAR
    c = previous_coupon_date(bond, one_year_after_issue)
    return c if c == one_year_after_issue else c + ONE_YEAR


def in_first_period(bond: Bond, d: date) -> bool:
    return bond.interest_start is not None and d < first_coupon_date(bond)


def next_coupon_date(bond: Bond, d: date) -> date:
    """First coupon payment strictly after d."""
    if in_first_period(bond, d):
        return first_coupon_date(bond)
    return previous_coupon_date(bond, d) + ONE_YEAR


def accrual_start(bond: Bond, d: date) -> date:
    """Date from which interest has been accruing as of d."""
    if in_first_period(bond, d):
        return bond.interest_start
    return previous_coupon_date(bond, d)


def year_fraction(bond: Bond, start: date, end: date) -> float:
    """ACT/ACT (ICMA) between two dates, period by period: works across a long first coupon."""
    if end <= start:
        return 0.0  # quoted before issue: nothing accrued
    frac = 0.0
    p = previous_coupon_date(bond, start)
    while p < end:
        q = p + ONE_YEAR
        frac += (min(end, q) - max(start, p)).days / (q - p).days
        p = q
    return frac


def accrued_interest(bond: Bond, settle: date) -> float:
    """Accrued interest per 100 nominal."""
    return bond.coupon * year_fraction(bond, accrual_start(bond, settle), settle)


def next_coupon_amount(bond: Bond, d: date) -> float:
    """Cash paid on the next coupon date, per 100. Bigger than the coupon during a long first period."""
    return bond.coupon * year_fraction(bond, accrual_start(bond, d), next_coupon_date(bond, d))


def dirty_price(bond: Bond, settle: date, yield_pct: float) -> float:
    """Dirty price per 100 from an annual-compounding yield, ACT/ACT (ICMA), as the Bundesbank quotes."""
    y = yield_pct / 100
    nc = next_coupon_date(bond, settle)
    f = year_fraction(bond, settle, nc)
    n_after = bond.maturity.year - nc.year  # coupons after the next one

    pv = next_coupon_amount(bond, settle) / (1 + y) ** f
    pv += sum(bond.coupon / (1 + y) ** (f + k) for k in range(1, n_after + 1))
    pv += 100 / (1 + y) ** (f + n_after)
    return pv


def clean_price(bond: Bond, settle: date, yield_pct: float) -> float:
    return dirty_price(bond, settle, yield_pct) - accrued_interest(bond, settle)


def conversion_factor(bond: Bond, delivery: date, notional_coupon: float) -> float:
    """Eurex conversion factor: clean price per 1 at the notional coupon yield on delivery, 6 decimals."""
    return round(clean_price(bond, delivery, notional_coupon) / 100, 6)


def yield_from_clean(bond: Bond, settle: date, clean: float, guess: float = 3.0) -> float:
    """Annual yield in % that reprices the bond to a clean price (Newton)."""
    target = clean + accrued_interest(bond, settle)
    y = guess
    for _ in range(50):
        p = dirty_price(bond, settle, y)
        slope = (dirty_price(bond, settle, y + 1e-4) - p) / 1e-4
        step = (p - target) / slope
        y -= step
        if abs(step) < 1e-10:
            break
    return y


def dv01(bond: Bond, settle: date, yield_pct: float) -> float:
    """Price gain per 100 nominal for a 1 bp fall in yield."""
    return dirty_price(bond, settle, yield_pct - 0.005) - dirty_price(bond, settle, yield_pct + 0.005)
