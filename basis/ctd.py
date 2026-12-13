"""Live contract analytics: every deliverable day by day, the CTD, its implied specialness, the delivery option.

Implied specialness = repo - CTD implied repo: how far below GC the futures price the
CTD's financing. A desk compares it with the CTD's actual special rate.

Bonds are fixed at noon (Bundesbank), futures settle at 17:15 (Eurex). The gap adds
noise to every level, so levels are read on 5-day averages with a noise band. The
relative signal (one bond against another) is clean: both use the same futures price.
"""
from datetime import date

import numpy as np
import pandas as pd

from .bonds import Bond, clean_price, dv01, yield_from_clean
from .contracts import CONTRACT_SIZE
from .data.eurex import load_issue_dates
from .database import query
from .futures import FuturesContract, carry_terms, implied_repo

AVG = 5  # days in the averages behind every level metric


def basket_history(contract: FuturesContract) -> pd.DataFrame:
    """One row per (day, deliverable): prices, gross basis, carry terms, implied repo, CTD flag."""
    rows = query("""
        SELECT p.date, p.settle, d.isin, d.coupon, d.maturity, d.eurex_cf AS cf,
               p.clean, p.dirty, f.close AS futures
        FROM deliverables d
        JOIN prices p ON p.isin = d.isin
        JOIN futures f ON f.date = p.date AND f.product = d.product AND f.year = ? AND f.month = ?
        WHERE d.product = ? AND d.last_trading = ?
        ORDER BY p.date, d.isin
    """, params=(contract.year, contract.month, contract.product, str(contract.last_trading)),
        date_columns=("date", "settle", "maturity"))

    issue_dates = load_issue_dates()
    terms, irr = [], []
    for r in rows.itertuples():
        bond = Bond(r.isin, r.coupon, r.maturity, issue_dates.get(r.isin))
        terms.append(carry_terms(bond, r.dirty, r.settle, contract.delivery))
        irr.append(implied_repo(bond, r.dirty, r.settle, contract, r.futures, r.cf))

    rows["gross_basis"] = rows["clean"] - rows["futures"] * rows["cf"]
    rows[["income", "weight"]] = terms
    rows["implied_repo"] = irr
    rows["is_ctd"] = rows["implied_repo"] == rows.groupby("date")["implied_repo"].transform("max")
    return rows


def at_repo(basket: pd.DataFrame, rates: pd.DataFrame) -> pd.DataFrame:
    """Add €STR, GC, repo (per date, from rates.term_repo), carry, net basis and implied specialness."""
    out = basket.join(rates[["estr", "gc", "repo"]], on="date")
    out["carry"] = out["income"] - out["repo"] * out["weight"]
    out["net_basis"] = out["gross_basis"] - out["carry"]
    out["specialness_bp"] = (out["repo"] - out["implied_repo"]) * 1e4
    return out


def ctd_path(basket: pd.DataFrame) -> pd.DataFrame:
    """CTD of each day with 5-day averages."""
    ctd = basket[basket["is_ctd"]].set_index("date").sort_index()
    for col in ("implied_repo", "net_basis", "repo", "specialness_bp"):
        ctd[f"{col}_avg"] = ctd[col].rolling(AVG, min_periods=1).mean()
    return ctd


def noise_band(irr: pd.Series) -> float:
    """About a 95% band on a 5-day average of the implied repo.

    Day-to-day changes carry the noise twice, so the level noise is std(diff) / sqrt(2).
    """
    sigma = irr.diff().std() / np.sqrt(2)
    return float(2 * sigma / np.sqrt(AVG))


def specialness_status(spec_bp: float, band_bp: float) -> str:
    """CTD financing priced by the futures, from 5-day implied specialness and its noise band.

    SPECIAL: implied repo below GC. Long basis pays off only if the CTD repos at least that special.
    ABOVE GC: cash-and-carry earns above GC (buy CTD, repo it at GC, sell futures).
    """
    if spec_bp > band_bp:
        return "SPECIAL"
    if spec_bp < -band_bp:
        return "ABOVE GC"
    return "AT GC"


def futures_risk(ctd_row: pd.Series, contract: FuturesContract) -> dict:
    """Futures-implied yield of the CTD and futures DV01 in EUR per contract."""
    bond = Bond(ctd_row["isin"], ctd_row["coupon"], ctd_row["maturity"], load_issue_dates().get(ctd_row["isin"]))
    fwd_clean = ctd_row["futures"] * ctd_row["cf"]
    y = yield_from_clean(bond, contract.delivery, fwd_clean)
    return {
        "implied_yield": y / 100,
        "dv01_eur": dv01(bond, contract.delivery, y) / ctd_row["cf"] * CONTRACT_SIZE / 100,
    }


def ctd_scenarios(contract: FuturesContract, trade_day: date, shifts_bp=range(-150, 155, 5)) -> pd.DataFrame:
    """Price / CF of every deliverable at delivery for parallel yield shifts.

    Yields come from our pricer on today's clean prices. Simplifications: today's
    yields are applied at delivery, and shifts are parallel.
    """
    basket = query("""
        SELECT d.isin, d.coupon, d.maturity, d.eurex_cf, p.clean, p.settle
        FROM deliverables d JOIN prices p ON p.isin = d.isin
        WHERE d.product = ? AND d.last_trading = ? AND p.date = ?
    """, params=(contract.product, str(contract.last_trading), str(trade_day)), date_columns=("maturity", "settle"))

    issue_dates = load_issue_dates()
    bonds = [Bond(r.isin, r.coupon, r.maturity, issue_dates.get(r.isin)) for r in basket.itertuples()]
    yields = [yield_from_clean(b, r.settle, r.clean) for b, r in zip(bonds, basket.itertuples(), strict=True)]
    rows = []
    for shift in shifts_bp:
        for bond, y, r in zip(bonds, yields, basket.itertuples(), strict=True):
            price = clean_price(bond, contract.delivery, y + shift / 100)
            rows.append({"shift_bp": shift, "isin": r.isin, "price_over_cf": price / r.eurex_cf})

    df = pd.DataFrame(rows)
    df["is_ctd"] = df["price_over_cf"] == df.groupby("shift_bp")["price_over_cf"].transform("min")
    return df


def switch_points(scenarios: pd.DataFrame) -> dict:
    """Today's CTD and the smallest move up and down that makes another bond the CTD."""
    ctd = scenarios[scenarios["is_ctd"]].set_index("shift_bp")["isin"]
    today = ctd.loc[0]
    up = ctd[(ctd.index > 0) & (ctd != today)]
    down = ctd[(ctd.index < 0) & (ctd != today)]
    return {
        "ctd": today,
        "up_bp": int(up.index[0]) if not up.empty else None,
        "new_up": up.iloc[0] if not up.empty else None,
        "down_bp": int(down.index[-1]) if not down.empty else None,
        "new_down": down.iloc[-1] if not down.empty else None,
    }


def option_payoff(scenarios: pd.DataFrame, cf: float, ctd: str) -> pd.Series:
    """Long basis on today's CTD, value at delivery per yield shift: CF * (its price/CF - cheapest price/CF).

    Zero while it stays cheapest; positive once another bond takes over (the short delivers that one).
    """
    p = scenarios.pivot(index="shift_bp", columns="isin", values="price_over_cf")
    return cf * (p[ctd] - p.min(axis=1))


def breakeven(payoff: pd.Series, premium: float) -> tuple[int | None, int | None]:
    """Smallest moves down and up at which the payoff covers the net basis paid.

    (0, 0) if the net basis is not positive: long basis costs nothing. None: not within the grid.
    """
    if premium <= 0:
        return 0, 0
    covered = payoff[payoff >= premium]
    down, up = covered[covered.index < 0], covered[covered.index > 0]
    return (int(down.index.max()) if len(down) else None, int(up.index.min()) if len(up) else None)
