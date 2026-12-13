from __future__ import annotations

import pandas as pd
import streamlit as st

from basis.contracts import LIVE
from basis.ctd import (
    at_repo,
    basket_history,
    breakeven,
    ctd_path,
    ctd_scenarios,
    futures_risk,
    noise_band,
    option_payoff,
    specialness_status,
    switch_points,
)
from basis.database import ensure_built, query
from basis.deliveries import compare_with_deliveries, delivery_pressure, repeat_deliveries
from basis.futures import FuturesContract
from basis.history import convergence, expiry_summary, load_history, percentile_at, reference_window
from basis.rates import CURVE, collateral_regime, gc_periods, term_repo


@st.cache_resource(show_spinner="First run: building the database from the raw files, about 15 seconds")
def database() -> None:
    ensure_built()


def contract(product: str) -> FuturesContract:
    return FuturesContract(product, *LIVE)


@st.cache_data
def _basket(product: str) -> pd.DataFrame:
    return basket_history(contract(product))


@st.cache_data
def history() -> pd.DataFrame:
    return load_history()


@st.cache_data
def summary() -> pd.DataFrame:
    return expiry_summary(history())


@st.cache_data
def regime() -> dict:
    """Funding regime: €STR vs DFR (daily), German GC vs €STR (per period), GC curve, regime label."""
    p = gc_periods()
    rates = query("SELECT e.date, e.estr, d.dfr FROM estr e JOIN dfr d ON d.date = e.date ORDER BY e.date",
                  date_columns=("date",)).set_index("date")
    label, pct = collateral_regime(p["gc_spread"])
    return {
        "estr_dfr": (rates["estr"] - rates["dfr"]) * 1e4,
        "gc_spread": p["gc_spread"] * 1e4,
        "curve": p[CURVE].sub(p["estr"], axis=0) * 1e4,
        "label": label, "pct": pct, "since": p.index.min(),
    }


@st.cache_data
def live(product: str) -> dict:
    """Everything shown about one live contract, at repo = GC DE."""
    c = contract(product)
    raw = _basket(product)
    basket = at_repo(raw, term_repo(sorted(raw["date"].unique())))
    ctd = ctd_path(basket)
    asof = ctd.index.max()
    last = ctd.loc[asof]
    band_bp = noise_band(ctd["implied_repo"]) * 1e4
    spec = float(last["specialness_bp_avg"])
    days = (c.delivery - asof).days

    h = history()
    pct, n_exp = percentile_at(h, product, days, spec)
    sc = ctd_scenarios(c, asof)
    payoff = option_payoff(sc, last["cf"], last["isin"])
    premium = float(last["net_basis_avg"])

    return {
        "contract": c, "asof": asof, "days": days, "basket": basket, "ctd": ctd, "last": last,
        "latest": basket[basket["date"] == asof].sort_values("implied_repo", ascending=False),
        "band_bp": band_bp, "spec": spec, "status": specialness_status(spec, band_bp),
        "pct": pct, "n_exp": n_exp, "risk": futures_risk(last, c),
        "switch": switch_points(sc), "payoff": payoff, "premium": premium, "breakeven": breakeven(payoff, premium),
        "path": ctd.assign(days_to_delivery=[(c.delivery - d).days for d in ctd.index]),
        "convergence": convergence(h, product),
        "reference": reference_window(h, product, days)["specialness_bp_avg"],
    }


@st.cache_data
def deliveries() -> dict:
    pressure = delivery_pressure(compare_with_deliveries())
    return {"pressure": pressure, "repeat": repeat_deliveries(pressure)}


@st.cache_data
def drained(isin: str, day) -> dict:
    """Outstanding issue of a bond (EUR bn) and the share of it already delivered into past expiries."""
    issue = float(query("SELECT issue_volume_bn FROM prices WHERE isin = ? AND date = ?",
                        params=(isin, str(day)))["issue_volume_bn"].iloc[0])
    past = deliveries()["pressure"].query("isin == @isin")
    return {"issue_bn": issue, "share": past["delivered_bn"].sum() / issue, "expiries": len(past)}
