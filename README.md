# Bund Basis

Analytics on Eurex German bond futures (Schatz, Bobl, Bund, Buxl) through the repo market. It finds the cheapest-to-deliver bond and the repo rate its futures price, measures that against German GC repo, puts the funding regime around it, values the delivery option and tracks delivery pressure. Everything comes from free public data, with an interactive Streamlit dashboard.

The core metric is **implied specialness** = GC repo − CTD implied repo: how far below GC the futures price the CTD's financing, to be compared with the rate at which the CTD actually trades in repo.

## Method

The implied repo is the financing rate at which buying a deliverable, holding it and delivering it into the futures breaks even. The bond with the highest implied repo is the CTD. Subtracting it from German GC repo gives the implied specialness. GC is €STR plus the spot-next German GC spread from the ECB money market statistics: flat to delivery for the live contract, realised for past expiries. Bonds are priced at noon and futures at 17:15, so levels are read on 5-day averages and a signal must clear its noise band.

## Findings

**The collateral regime has turned.** German GC traded 30 to 41 bp below €STR through 2022, when collateral was scarce. It now trades about 5 bp above €STR, its highest level since 2019: as quantitative tightening drains reserves, cash is no longer chasing German paper.

**CTD specialness follows that regime.** In 2022 and early 2023, futures priced the Schatz CTD 30 to 52 bp special and the Buxl CTD 25 to 290 bp special. Since mid-2023 the Schatz CTD has traded around GC. Across 18 expiries, the scarcer the collateral, the more special the CTD: rank correlation −0.74 for the Schatz and −0.71 for the Buxl. Bund and Bobl have too few clean expiries to test.

**One live contract stands out.** On 30 September 2026, 71 days before the December delivery, the Schatz, Bobl and Bund CTDs are priced at GC, within their noise. The Buxl CTD, the 2.50% Aug-54, is priced 344 bp special, higher than 95% of past expiries at the same point. It is also the only live CTD with more than 15% of its issue already delivered (17%): its float is draining, which is consistent with a bond that has become hard to borrow.

**Delivery pressure moves the basis.** On the Schatz, expiries with a larger share of the CTD delivered had a lower net basis into delivery. On the Buxl it is the reverse: heavy deliveries came with a richer basis.

## Data

Free public sources only: Bundesbank daily bond prices (noon fixing, two months per quarter since 2022), Investing.com futures settlements, Eurex deliverables, conversion factors and delivery history, and the ECB for €STR, the deposit rate and German GC repo (one value per reserve maintenance period). Bund and Bobl futures before June 2025 mix contracts on Investing.com, so those expiries are left out.

## Project layout

```
basis/                 core library
├── contracts.py       Eurex specs, live contract
├── dates.py           delivery and last trading days
├── bonds.py           accrued interest, price-yield, conversion factor, DV01
├── futures.py         carry model, implied repo
├── baskets.py         deliverable baskets rebuilt from Eurex rules
├── rates.py           €STR, German GC periods, repo live and realised, collateral regime
├── ctd.py             live basket, CTD, specialness, noise band, futures risk, delivery option
├── history.py         past expiries, bond by bond: convergence, percentiles
├── deliveries.py      CTD vs delivered bond, delivery pressure
├── database.py        SQLite build and query
└── data/              Bundesbank, Eurex, Investing and ECB loaders
dashboard/
├── theme.py           palette, Plotly layout, CSS (shared with the WTI project)
├── charts.py          Plotly figures
└── data.py            cached computations
scripts/
├── update_data.py     ECB download, database and history rebuild
├── validate.py        every check behind the numbers
├── basis_study.py     specialness, regime and delivery pressure from the CLI
└── infer_issue_dates.py  issue dates of new bonds from accrued interest
tests/                 pricing and repo logic (pure), data validation
app.py                 Streamlit entry point
```

## Dashboard

Link: https://bundbasisdashboard.streamlit.app/

```bash
uv run streamlit run app.py
```
