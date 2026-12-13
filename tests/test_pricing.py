"""Bond math, the carry model and the signal: pure functions, no database."""
from datetime import date

import pandas as pd
import pytest

from basis.bonds import Bond, accrued_interest, clean_price, dv01, first_coupon_date, yield_from_clean
from basis.ctd import breakeven, noise_band, option_payoff, specialness_status
from basis.data.bundesbank import isin_check_digit
from basis.data.investing import last_safe_day
from basis.dates import delivery_date, last_trading_date
from basis.futures import FuturesContract, carry_terms, fair_futures_price, implied_repo
from basis.rates import collateral_regime, gc_spread_on, spread_between

SCHATZ = FuturesContract("FGBS", 2026, 12)
CTD = Bond("DE000BU22148", 2.7, date(2028, 9, 13), date(2026, 7, 16))
SETTLE = date(2026, 10, 2)


# --- bonds -----------------------------------------------------------------

def test_accrued_interest_regular_bond():
    bund = Bond("TEST", 2.5, date(2034, 8, 15))
    assert accrued_interest(bund, date(2026, 2, 15)) == pytest.approx(2.5 * 184 / 365)
    assert accrued_interest(bund, date(2025, 8, 15)) == 0.0


def test_long_first_coupon():
    assert first_coupon_date(Bond("DE000BU2Z064", 2.9, date(2036, 2, 15), date(2026, 1, 9))) == date(2027, 2, 15)


def test_isin_check_digits():
    assert [isin_check_digit(s) for s in ("DE000BU2206", "DE000110240", "DE000BU2Z03")] == [4, 8, 1]


def test_yield_round_trip():
    price = clean_price(CTD, SETTLE, 2.35)
    assert yield_from_clean(CTD, SETTLE, price) == pytest.approx(2.35, abs=1e-8)


def test_dv01_grows_with_maturity():
    bund = Bond("TEST", 2.6, date(2035, 8, 15))
    assert 0 < dv01(CTD, SETTLE, 2.3) < dv01(bund, SETTLE, 2.8)


# --- calendar --------------------------------------------------------------

def test_delivery_calendar():
    assert delivery_date(2026, 12) == date(2026, 12, 10)
    assert last_trading_date(2026, 12) == date(2026, 12, 8)


def test_roll_buffer_drops_the_week_before_expiry():
    assert last_safe_day(2026, 9) == date(2026, 8, 31)  # last trading day 8 Sep 2026


# --- carry model -----------------------------------------------------------

def test_pricer_round_trip():
    fair = fair_futures_price(CTD, 99.9, SETTLE, SCHATZ, 0.02, 0.946091)
    assert implied_repo(CTD, 99.9, SETTLE, SCHATZ, fair, 0.946091) == pytest.approx(0.02)


def test_net_basis_identity():
    """Gross basis - carry(r) equals (r - implied repo) * W, at any repo."""
    dirty, futures, cf, repo = 99.9, 104.6, 0.946091, 0.024
    clean = dirty - accrued_interest(CTD, SETTLE)
    income, weight = carry_terms(CTD, dirty, SETTLE, SCHATZ.delivery)
    irr = implied_repo(CTD, dirty, SETTLE, SCHATZ, futures, cf)
    net = (clean - futures * cf) - (income - repo * weight)
    assert net == pytest.approx((repo - irr) * weight, abs=1e-12)


# --- status ----------------------------------------------------------------

def test_specialness_needs_to_clear_the_noise_band():
    assert specialness_status(10, 20) == "AT GC"
    assert specialness_status(30, 20) == "SPECIAL"
    assert specialness_status(-30, 20) == "ABOVE GC"


# --- repo benchmarks ----------------------------------------------------------

PERIODS = pd.DataFrame({"gc_spread": [-0.0030, 0.0005]}, index=[date(2026, 1, 31), date(2026, 3, 15)])


def test_gc_spread_is_day_weighted_across_periods():
    # 10 days in the first period (22-31 Jan), 20 in the second (1-20 Feb)
    expected = (10 * -30 + 20 * 5) / 30 / 1e4
    assert spread_between(PERIODS, date(2026, 1, 22), date(2026, 2, 21)) == pytest.approx(expected)
    assert spread_between(PERIODS, date(2026, 3, 1), date(2026, 4, 1)) is None  # periods stop 17 days short


def test_live_gc_spread_uses_only_completed_periods():
    assert gc_spread_on(date(2026, 3, 14), PERIODS) == pytest.approx(-0.0030)
    assert gc_spread_on(date(2026, 3, 15), PERIODS) == pytest.approx(0.0005)


def test_collateral_regime():
    assert collateral_regime(pd.Series([0.0, 1.0, 2.0, 3.0, 4.0, 5.0, -9.0])) == ("SCARCE", 0.0)
    assert collateral_regime(pd.Series([0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 9.0]))[0] == "ABUNDANT"


def test_noise_band_of_white_noise():
    irr = pd.Series([0.02 + 0.001 * (-1) ** i for i in range(40)])  # +/- 10 bp alternation
    assert noise_band(irr) == pytest.approx(2 * (0.002 / 2 ** 0.5) / 5 ** 0.5, rel=0.05)


# --- delivery option ---------------------------------------------------------

def test_option_payoff_and_breakeven():
    sc = pd.DataFrame({
        "shift_bp": [-10, -10, 0, 0, 10, 10, 20, 20],
        "isin": ["A", "B"] * 4,
        "price_over_cf": [100.0, 101.0, 100.0, 100.5, 100.0, 99.8, 100.0, 99.0],
    })
    payoff = option_payoff(sc, cf=0.9, ctd="A")
    assert list(payoff.round(6)) == [0.0, 0.0, 0.18, 0.9]  # 0.9 * (100 - cheapest)
    assert breakeven(payoff, 0.5) == (None, 20)
    assert breakeven(payoff, -0.1) == (0, 0)  # no premium: long basis is free
