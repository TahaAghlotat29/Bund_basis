"""Physical delivery: was our CTD the bond delivered, and how much of its issue went through.

A large delivered share means many shorts sourced the same bond at once: the setup
for a squeeze. Issue volume includes ECB and Finanzagentur holdings, so the share of
free float is higher: the share shown is a lower bound.
"""
import numpy as np
import pandas as pd

from .baskets import deliverable_basket
from .contracts import CONTRACT_SIZE
from .database import query
from .dates import last_trading_date

DRAINED_ALERT = 0.15  # share of a CTD issue already delivered: squeeze risk beyond


def compare_with_deliveries(since_year: int = 2022) -> pd.DataFrame:
    """Per expiry: our CTD on the last trading day against the bond Eurex reports as delivered."""
    deliveries = query("SELECT product, year, month, isin, contracts FROM deliveries "
                       "WHERE contracts > 0 AND year >= ?", params=(since_year,))
    rows = []
    for (product, year, month), delivered in deliveries.groupby(["product", "year", "month"]):
        basket = deliverable_basket(product, year, month, last_trading_date(year, month))
        if basket.empty:
            continue  # no Bundesbank prices on the last trading day
        main = delivered.sort_values("contracts", ascending=False)["isin"].iloc[0]
        rows.append({
            "contract": f"{product} {year}-{month:02d}",
            "product": product,
            "our_ctd": basket["isin"].iloc[0],
            "delivered": main,
            "match": basket["isin"].iloc[0] == main,
            "delivered_in_basket": main in set(basket["isin"]),
        })
    return pd.DataFrame(rows)


def delivery_pressure(checks: pd.DataFrame, since_year: int = 2022) -> pd.DataFrame:
    """One row per (expiry, delivered bond): contracts, nominal delivered, issue size, share.

    Expiries whose reported bond lies outside the basket (Eurex file error) are left out.
    """
    consistent = set(checks.loc[checks["delivered_in_basket"], "contract"])
    deliveries = query("SELECT product, year, month, isin, coupon, maturity, contracts FROM deliveries "
                       "WHERE contracts > 0 AND year >= ?", params=(since_year,), date_columns=("maturity",))
    rows = []
    for r in deliveries.itertuples():
        contract = f"{r.product} {r.year}-{r.month:02d}"
        if contract not in consistent:
            continue
        volume = query("SELECT issue_volume_bn FROM prices WHERE date = ? AND isin = ?",
                       params=(str(last_trading_date(r.year, r.month)), r.isin))
        if volume.empty:
            continue
        delivered_bn = r.contracts * CONTRACT_SIZE / 1e9
        issue_bn = float(volume["issue_volume_bn"].iloc[0])
        rows.append({
            "contract": contract,
            "product": r.product,
            "expiry": f"{r.year}-{r.month:02d}",
            "isin": r.isin,
            "coupon": r.coupon,
            "maturity": r.maturity,
            "contracts": r.contracts,
            "delivered_bn": delivered_bn,
            "issue_bn": issue_bn,
            "share": delivered_bn / issue_bn,
        })
    return pd.DataFrame(rows)


def repeat_deliveries(pressure: pd.DataFrame) -> pd.DataFrame:
    """Bonds delivered over several expiries: cumulative share of the (latest) issue."""
    b = pressure.groupby(["product", "isin", "coupon", "maturity"]).agg(
        expiries=("contract", "count"), delivered_bn=("delivered_bn", "sum"), issue_bn=("issue_bn", "max"))
    b["cumulative"] = b["delivered_bn"] / b["issue_bn"]
    return b[b["expiries"] > 1].sort_values("cumulative", ascending=False).reset_index()


def spearman(x: pd.Series, y: pd.Series) -> tuple[float, float, int]:
    """Rank correlation, its 5% two-sided significance threshold (1.96 / sqrt(n - 1)), and n."""
    d = pd.concat([x, y], axis=1).dropna()
    n = len(d)
    if n < 4:
        return np.nan, np.nan, n
    rho = float(d.rank().corr().iloc[0, 1])
    return rho, 1.96 / np.sqrt(n - 1), n
