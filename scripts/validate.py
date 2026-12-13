"""Every check behind the numbers, in one report.

    uv run python -m scripts.validate
"""
from basis.bonds import Bond, accrued_interest, conversion_factor, dirty_price
from basis.contracts import CONTRACTS
from basis.data.eurex import load_deliverables, load_issue_dates
from basis.database import query
from basis.dates import delivery_date
from basis.deliveries import compare_with_deliveries


def main() -> None:
    issue_dates = load_issue_dates()

    def bond(r) -> Bond:
        return Bond(r.isin, r.coupon, r.maturity, issue_dates.get(r.isin))

    d = load_deliverables()
    cf_ok = sum(conversion_factor(bond(r), delivery_date(r.last_trading.year, r.last_trading.month),
                                  CONTRACTS[r.product]["notional_coupon"]) == r.eurex_cf for r in d.itertuples())
    print(f"Conversion factors equal to Eurex       {cf_ok} / {len(d)}")

    p = query("SELECT isin, coupon, maturity, clean, dirty, yield_, settle FROM prices",
              date_columns=("maturity", "settle"))
    ai_err = [abs(accrued_interest(bond(r), r.settle) - (r.dirty - r.clean)) for r in p.itertuples()]
    px_err = [abs(dirty_price(bond(r), r.settle, r.yield_) - r.dirty) for r in p.itertuples()]
    p = p.assign(ai_err=ai_err, px_err=px_err)
    bad = p.loc[p["ai_err"] > 1e-5, "isin"].nunique()
    print(f"Bonds with Bundesbank accrued interest  {p['isin'].nunique() - bad} / {p['isin'].nunique()}")
    print(f"Prices rebuilt from the yield (<1e-5)   {(p['px_err'] < 1e-5).sum()} / {len(p)}")

    c = compare_with_deliveries()
    ok = c[c["delivered_in_basket"]]
    print(f"CTD = bond delivered                    {ok['match'].sum()} / {len(ok)}"
          f"  (left out, bond outside basket: {', '.join(c.loc[~c['delivered_in_basket'], 'contract'])})")

    f = query("SELECT product, year, month, in_range FROM futures")
    by = f.groupby(["product", "year", "month"])["in_range"].all()
    print(f"Expiries with every close in range      {by.sum()} / {len(by)}")
    print(by[~by].reset_index().groupby("product")["year"].agg(["count", "min", "max"])
          .rename(columns={"count": "failed", "min": "from", "max": "to"}).to_string())


if __name__ == "__main__":
    main()
