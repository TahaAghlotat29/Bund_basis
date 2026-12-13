"""Past expiries: every deliverable day by day, priced against the GC DE repo realised to delivery.

Past baskets are rebuilt with deliverable_basket (validated against Eurex deliveries).
Realised GC DE = €STR compounded to delivery + the GC spread of the periods crossed:
exact after the fact, no flat-rate assumption.

Quality rule: an expiry is kept only if every futures close lies inside its day's
range. Bund and Bobl closes before June 2025 fail it: Investing mixed contracts.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from .baskets import deliverable_basket
from .bonds import Bond
from .contracts import LIVE
from .ctd import AVG
from .data.eurex import load_issue_dates
from .database import query
from .futures import FuturesContract, carry_terms, implied_repo
from .rates import realized_estr, realized_gc_spread

HISTORY = Path(__file__).resolve().parents[1] / "data" / "processed" / "basket_history.csv"
LATE = (0, 21)      # days to delivery read as "into delivery"
IRR_MIN_DAYS = 20   # implied repo blows up close to delivery (it divides by days left)


def expiry_history(product: str, year: int, month: int) -> pd.DataFrame:
    """One row per (day, deliverable): implied repo, financing weight W, realised €STR and GC spread."""
    contract = FuturesContract(product, year, month)
    futures = query("SELECT date, close, in_range FROM futures WHERE product = ? AND year = ? AND month = ?",
                    params=(product, year, month), date_columns=("date",))
    valid = bool(futures["in_range"].all())
    issue_dates = load_issue_dates()

    rows = []
    for day, price in zip(futures["date"], futures["close"], strict=True):
        prices = query("SELECT isin, dirty, settle FROM prices WHERE date = ?",
                       params=(str(day),), date_columns=("settle",))
        if prices.empty:
            continue  # no Bundesbank file for that month
        basket = deliverable_basket(product, year, month, day).merge(prices, on="isin")
        if len(basket) < 2:
            continue  # one bond: no delivery choice
        settle = basket["settle"].iloc[0]
        estr = realized_estr(settle, contract.delivery)
        gc_spread = realized_gc_spread(settle, contract.delivery)
        for r in basket.itertuples():
            bond = Bond(r.isin, r.coupon, r.maturity, issue_dates.get(r.isin))
            rows.append({
                "date": day,
                "days_to_delivery": (contract.delivery - day).days,
                "isin": r.isin,
                "irr": implied_repo(bond, r.dirty, r.settle, contract, price, r.cf),
                "weight": carry_terms(bond, r.dirty, r.settle, contract.delivery)[1],
                "estr": estr,
                "gc_spread": gc_spread,
            })
    return pd.DataFrame(rows).assign(product=product, year=year, month=month, valid=valid)


def build_history(path: Path = HISTORY) -> pd.DataFrame:
    """Every past expiry in the database, saved for the dashboard."""
    expiries = query("SELECT DISTINCT product, year, month FROM futures ORDER BY product, year, month")
    live = (expiries["year"] == LIVE[0]) & (expiries["month"] == LIVE[1])
    expiries = expiries[~live]  # the live contract has no realised repo yet
    frames = [expiry_history(r.product, r.year, r.month) for r in expiries.itertuples()]
    history = pd.concat([f for f in frames if not f.empty], ignore_index=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    history.to_csv(path, index=False)
    return history


def load_baskets(desk_bp: float = 0.0, path: Path = HISTORY) -> pd.DataFrame:
    """Every deliverable of every clean expiry at realised repo = GC DE + desk_bp: net basis, specialness."""
    b = pd.read_csv(path, parse_dates=["date"])
    b = b[b["valid"]].dropna(subset=["estr", "gc_spread"]).copy()
    b["contract"] = b["product"] + " " + b["year"].astype(str) + "-" + b["month"].astype(str).str.zfill(2)
    b["gc"] = b["estr"] + b["gc_spread"]
    b["repo"] = b["gc"] + desk_bp / 1e4
    b["net_basis"] = (b["repo"] - b["irr"]) * b["weight"]  # net(r) = (r - irr) * W
    b["specialness_bp"] = (b["repo"] - b["irr"]) * 1e4
    return b.sort_values(["contract", "date", "isin"]).reset_index(drop=True)


def load_history(desk_bp: float = 0.0, path: Path = HISTORY) -> pd.DataFrame:
    """CTD of each day (highest implied repo), with 5-day averages per expiry."""
    b = load_baskets(desk_bp, path)
    h = b.loc[b.groupby(["contract", "date"])["irr"].idxmax()].rename(columns={"isin": "ctd"})
    for col in ("net_basis", "specialness_bp"):
        h[f"{col}_avg"] = h.groupby("contract")[col].transform(lambda s: s.rolling(AVG, min_periods=1).mean())
    return h.reset_index(drop=True)


def convergence(h: pd.DataFrame, product: str) -> pd.DataFrame:
    """CTD implied specialness (5-day average) by days to delivery: median and interquartile range.

    Stops IRR_MIN_DAYS before delivery, where the implied repo stops meaning anything.
    """
    d = h[(h["product"] == product) & (h["days_to_delivery"] >= IRR_MIN_DAYS)]
    g = d.groupby("days_to_delivery")["specialness_bp_avg"]
    out = pd.DataFrame({"p25": g.quantile(0.25), "median": g.median(), "p75": g.quantile(0.75), "n": g.size()})
    out = out[out["n"] >= 3]
    # Bundesbank files cover two months a quarter: reindex so the gap shows instead of a straight line
    return out.reindex(range(out.index.min(), out.index.max() + 1))


def percentile_at(h: pd.DataFrame, product: str, days: int, value: float, window: int = 5) -> tuple[float, int]:
    """Percentile of value among past 5-day specialness at the same point of the cycle (+/- window days)."""
    d = reference_window(h, product, days, window)
    ref = d["specialness_bp_avg"].to_numpy()
    return (float((ref < value).mean()) if len(ref) else np.nan), d["contract"].nunique()


def reference_window(h: pd.DataFrame, product: str, days: int, window: int = 5) -> pd.DataFrame:
    """Past CTD rows within +/- window days of days to delivery, never inside IRR_MIN_DAYS."""
    lo = max(days - window, IRR_MIN_DAYS)
    return h[(h["product"] == product) & h["days_to_delivery"].between(lo, days + window)]


def expiry_summary(h: pd.DataFrame) -> pd.DataFrame:
    """One row per expiry: CTD specialness and GC spread far from delivery, net basis into delivery."""
    rows = []
    for (product, contract), d in h.groupby(["product", "contract"]):
        far = d[d["days_to_delivery"] >= IRR_MIN_DAYS]
        rows.append({
            "product": product,
            "contract": contract,
            "expiry": contract.split()[1],
            "specialness_bp": far["specialness_bp"].median() if len(far) >= IRR_MIN_DAYS else np.nan,
            "gc_spread_bp": d["gc_spread"].mean() * 1e4,
            "net_late": d.loc[d["days_to_delivery"].between(*LATE), "net_basis"].median(),
        })
    return pd.DataFrame(rows)
