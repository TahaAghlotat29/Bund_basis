"""Repo benchmarks: €STR (unsecured overnight) and German GC (MMSR, secured, per maintenance period).

The repo used everywhere is GC DE = €STR + the S/N German GC spread to €STR:
  live:     latest €STR fixing + the spread of the last completed period, both flat to delivery;
  realised: €STR compounded to delivery + the day-weighted spread of the periods crossed.
S/N, not 1M: same value date as a bond trade, and free of rate expectations (1M jumps
about 15 bp ahead of each hike, which realised €STR already captures).
"""
from datetime import date, timedelta
from functools import cache

import numpy as np
import pandas as pd

from .data.ecb import TENORS
from .database import query

GC_TENOR = "SN"  # spot-next German GC: the collateral spread to €STR
CURVE = list(TENORS.values())  # ON, TN, SN, 1W, 1M


def estr_on(day: date) -> float:
    """Latest €STR fixing known on day. Assumed flat to delivery."""
    fixing = query("SELECT estr FROM estr WHERE date <= ? ORDER BY date DESC LIMIT 1", params=(str(day),))
    return float(fixing["estr"].iloc[0])


def realized_estr(settle: date, delivery: date) -> float | None:
    """€STR compounded from settle to delivery, as a simple ACT/360 rate.

    Each fixing applies until the next one. None if the fixings stop short of delivery.
    """
    fixings = query("SELECT date, estr FROM estr WHERE date < ? ORDER BY date",
                    params=(str(delivery),), date_columns=("date",))
    fixings = fixings[fixings["date"] >= fixings.loc[fixings["date"] <= settle, "date"].max()]
    if fixings.empty or fixings["date"].max() < delivery - timedelta(days=5):
        return None

    growth = 1.0
    ends = [*fixings["date"].iloc[1:], delivery]
    for start, end, rate in zip(fixings["date"], ends, fixings["estr"], strict=True):
        days = (min(end, delivery) - max(start, settle)).days
        if days > 0:
            growth *= 1 + rate * days / 360
    return (growth - 1) * 360 / (delivery - settle).days


@cache
def gc_periods() -> pd.DataFrame:
    """One row per maintenance period (indexed by its last day): GC DE mid per tenor, mean €STR, GC spread.

    Mid = average of the cash borrowing and lending rates. Periods before €STR existed are dropped.
    """
    gc = query("SELECT period_end, tenor, rate FROM gc_de", date_columns=("period_end",))
    p = gc.pivot_table(index="period_end", columns="tenor", values="rate", aggfunc="mean")[CURVE]
    estr = query("SELECT date, estr FROM estr", date_columns=("date",)).set_index("date")["estr"]

    p["start"] = [None, *(d + timedelta(days=1) for d in p.index[:-1])]
    p = p.iloc[1:]
    p = p[p["start"] >= estr.index.min()].copy()
    p["estr"] = [estr[(estr.index >= s) & (estr.index <= e)].mean() for s, e in zip(p["start"], p.index, strict=True)]
    p["gc_spread"] = p[GC_TENOR] - p["estr"]
    return p


def gc_spread_on(day: date, periods: pd.DataFrame | None = None) -> float:
    """GC spread to €STR of the last period completed on day (the information a desk had)."""
    p = gc_periods() if periods is None else periods
    known = p[p.index <= day]
    return float(known["gc_spread"].iloc[-1]) if len(known) else np.nan


def spread_between(periods: pd.DataFrame, start: date, end: date) -> float | None:
    """Day-weighted GC spread over [start, end): each day takes the spread of its period.

    None if the periods stop more than 5 days short of end.
    """
    ends = list(periods.index)
    if ends[-1] < end - timedelta(days=5):
        return None
    days = [start + timedelta(days=k) for k in range((end - start).days)]
    idx = np.minimum(np.searchsorted(ends, days), len(ends) - 1)  # first period ending on or after the day
    return float(periods["gc_spread"].to_numpy()[idx].mean())


def realized_gc_spread(settle: date, delivery: date) -> float | None:
    """GC spread to €STR realised from settle to delivery."""
    return spread_between(gc_periods(), settle, delivery)


def term_repo(days, desk_bp: float = 0.0) -> pd.DataFrame:
    """Live repo per day: €STR, GC DE (= €STR + GC spread) and the desk repo (GC DE + desk_bp)."""
    out = pd.DataFrame({"estr": [estr_on(d) for d in days], "gc_spread": [gc_spread_on(d) for d in days]},
                       index=pd.Index(days, name="date"))
    out["gc"] = out["estr"] + out["gc_spread"]
    out["repo"] = out["gc"] + desk_bp / 1e4
    return out


def collateral_regime(gc_spread: pd.Series, low: float = 0.2, high: float = 0.8) -> tuple[str, float]:
    """Regime from the percentile of the latest GC spread to €STR among all periods.

    SCARCE: GC far below €STR, cash chases collateral (2022). ABUNDANT: GC at or above €STR (QT).
    """
    pct = float((gc_spread < gc_spread.iloc[-1]).mean())
    return ("SCARCE" if pct < low else "ABUNDANT" if pct > high else "NORMAL"), pct
