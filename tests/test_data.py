"""Everything validated against Eurex and the Bundesbank, frozen as tests.

Needs the database: uv run python -m scripts.update_data
"""
from datetime import date

import pytest

from basis.baskets import deliverable_basket
from basis.bonds import Bond, accrued_interest, conversion_factor
from basis.contracts import CONTRACTS
from basis.ctd import basket_history
from basis.data.eurex import load_deliverables, load_issue_dates
from basis.database import query
from basis.dates import delivery_date, last_trading_date
from basis.deliveries import compare_with_deliveries
from basis.futures import FuturesContract
from basis.history import load_baskets, load_history


def test_last_trading_dates_match_eurex():
    for ltd in load_deliverables()["last_trading"].unique():
        assert last_trading_date(ltd.year, ltd.month) == ltd


def test_every_conversion_factor_matches_eurex():
    issue_dates = load_issue_dates()
    for r in load_deliverables().itertuples():
        bond = Bond(r.isin, r.coupon, r.maturity, issue_dates.get(r.isin))
        delivery = delivery_date(r.last_trading.year, r.last_trading.month)
        assert conversion_factor(bond, delivery, CONTRACTS[r.product]["notional_coupon"]) == r.eurex_cf, r.isin


def test_settlement_convention_changed_in_2026():
    days = query("SELECT DISTINCT date, settle FROM prices", date_columns=("date", "settle"))
    settle = dict(zip(days["date"], days["settle"], strict=True))
    assert settle[date(2022, 3, 4)] == date(2022, 3, 7)  # Friday -> Monday, old convention
    assert settle[date(2026, 9, 4)] == date(2026, 9, 8)  # Friday -> Tuesday, since June 2026


def test_accrued_interest_matches_bundesbank_everywhere():
    prices = query("SELECT isin, coupon, maturity, clean, dirty, settle FROM prices",
                   date_columns=("maturity", "settle"))
    issue_dates = load_issue_dates()
    wrong = {r.isin for r in prices.itertuples()
             if abs(accrued_interest(Bond(r.isin, r.coupon, r.maturity, issue_dates.get(r.isin)), r.settle)
                    - (r.dirty - r.clean)) > 1e-5}
    assert wrong == set()


def test_rebuilt_baskets_match_eurex():
    for (product, ltd), eurex in load_deliverables().groupby(["product", "last_trading"]):
        ours = set(deliverable_basket(product, ltd.year, ltd.month, date(2026, 9, 30))["isin"])
        expected = set(eurex["isin"]) - {"DE000BU22155"}  # issued in October, not priced on 30 September
        assert ours == expected, f"{product} {ltd}"


def test_our_ctd_is_the_delivered_bond():
    result = compare_with_deliveries()
    misses = result[~result["match"]]
    # only miss: Eurex reports a June 2025 Bobl delivery in a bond outside the basket
    assert list(misses["contract"]) == ["FGBM 2025-06"]
    assert not misses["delivered_in_basket"].iloc[0]


def test_schatz_dec26_ctd_in_september():
    h = basket_history(FuturesContract("FGBS", 2026, 12))
    ctd = h[h["is_ctd"]]
    assert set(ctd["isin"]) == {"DE000BU22148"} and len(ctd) == 16
    assert ctd.set_index("date").loc[date(2026, 9, 9), "implied_repo"] == pytest.approx(0.02321, abs=1e-5)


def test_history_drops_mixed_contract_expiries():
    """Bund and Bobl closes before June 2025 lie outside the day's range: excluded."""
    h = load_history()
    for product in ("FGBL", "FGBM"):
        d = h[h["product"] == product]
        assert (d["year"] * 100 + d["month"]).min() == 202506
    assert h["contract"].str.startswith("FGBS").any() and h["year"].min() == 2022


def test_realised_repo_is_gc_de():
    """Past repo = realised €STR + realised S/N GC spread; specialness = repo - implied repo."""
    b = load_baskets(desk_bp=5)
    assert b["gc_spread"].notna().all()
    assert ((b["repo"] - b["estr"] - b["gc_spread"]) * 1e4).round(9).eq(5).all()
    assert (b["specialness_bp"] - (b["repo"] - b["irr"]) * 1e4).abs().max() < 1e-9
    # 2022: collateral scarcity, German GC far below €STR
    assert b.loc[b["year"] == 2022, "gc_spread"].mean() < -0.0020
