"""Empirical study of past expiries: CTD implied specialness, collateral regime, delivery pressure.

    uv run python -m scripts.basis_study --spread-bp 0
"""
import argparse

import pandas as pd

from basis.contracts import PRODUCTS
from basis.deliveries import compare_with_deliveries, delivery_pressure, spearman
from basis.history import expiry_summary, load_history


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spread-bp", type=float, default=0.0, help="repo vs realised GC DE, bp")
    args = parser.parse_args()
    print(f"Repo = realised GC DE {args.spread_bp:+.0f} bp. Specialness = repo - CTD implied repo, bp.\n")

    s = expiry_summary(load_history(args.spread_bp))
    share = delivery_pressure(compare_with_deliveries()).groupby("contract")["share"].max()
    s = s.join(share, on="contract")
    rows = []
    for product, d in s.groupby("product"):
        far = d.dropna(subset=["specialness_bp"])
        rho_gc, crit_gc, n_gc = spearman(far["gc_spread_bp"], far["specialness_bp"])
        rho_dv, crit_dv, n_dv = spearman(d["net_late"], d["share"])
        rows.append({"contract": PRODUCTS[product], "specialness median": far["specialness_bp"].median(),
                     "since Jun-23": far.loc[far["expiry"] >= "2023-06", "specialness_bp"].median(),
                     "rho regime": rho_gc, "5% (regime)": crit_gc, "n": n_gc,
                     "rho pressure/net basis": rho_dv, "5% (pressure)": crit_dv, "n ": n_dv})
    print(pd.DataFrame(rows).round(2).to_string(index=False))
    print("\nrho regime < 0: the scarcer German collateral (GC far below €STR), the more special the CTD.")


if __name__ == "__main__":
    main()
