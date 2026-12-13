"""German bond futures basis through the repo market: CTD implied specialness against German GC.

    uv run streamlit run app.py
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from basis.contracts import LIVE, PRODUCTS
from basis.deliveries import DRAINED_ALERT, spearman
from dashboard import charts, data
from dashboard.charts import bond_label
from dashboard.theme import CSS, kpi, kpi_row

st.set_page_config(page_title="Bund Basis", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

PLOT = {"config": {"displayModeBar": False, "scrollZoom": False}, "theme": None, "width": "stretch"}
EXPIRY = pd.Timestamp(*LIVE, 1).strftime("%b-%y")
MIN_EXPIRIES = 10  # below this a rank correlation over expiries proves nothing


def show(fig) -> None:
    st.plotly_chart(fig, **PLOT)


def switch_text(sw: dict) -> str:
    parts = [f"{sw[k]:+d}" for k in ("down_bp", "up_bp") if sw[k] is not None]
    return " / ".join(parts) + " bp" if parts else "none"


def breakeven_text(be: tuple) -> str:
    if be == (0, 0):
        return "free"
    parts = [f"{x:+d}" for x in be if x is not None]
    return " / ".join(parts) + " bp" if parts else "beyond ±150 bp"


# ------------------------------------------------------------------ sidebar

st.session_state.setdefault("product", "FGBS")
with st.sidebar:
    st.markdown(f"### CONTRACT {EXPIRY.upper()}")
    for code, label in PRODUCTS.items():
        active = st.session_state.product == code
        if st.button(label, key=f"pick_{code}", type="primary" if active else "secondary", width="stretch"):
            st.session_state.product = code
            st.rerun()  # repaint the buttons with the new active one
product = st.session_state.product

data.database()
L = data.live(product)
R = data.regime()
last, name = L["last"], PRODUCTS[product]
D = data.drained(last["isin"], L["asof"])
gc_last = R["gc_spread"].iloc[-1]

# ------------------------------------------------------------------ header + KPIs

st.markdown('<div class="hdr"><div class="brand">BUND <span>·</span> BASIS</div></div>', unsafe_allow_html=True)

st.markdown(kpi_row([
    kpi("CTD", bond_label(last["coupon"], last["maturity"], last["isin"]), f"{name} {EXPIRY}, {L['days']}d"),
    kpi("Implied repo 5D", f"{last['implied_repo_avg']:.2%}", f"GC DE {last['gc']:.2%}, €STR {last['estr']:.2%}"),
    kpi("Specialness 5D", f"{L['spec']:+.0f} bp",
        f"{L['status']} ±{L['band_bp']:.0f}, P{L['pct'] * 100:.0f}" if L["n_exp"] else L["status"],
        "up" if L["status"] == "SPECIAL" else "down" if L["status"] == "ABOVE GC" else ""),
    kpi("CTD switch", switch_text(L["switch"]), "parallel shift, ±150 bp"),
    kpi("CTD delivered", f"{D['share']:.1%}", f"of €{D['issue_bn']:.1f}bn issue",
        "no" if D["share"] > DRAINED_ALERT else ""),
    kpi("Collateral", R["label"], f"GC - €STR {gc_last:+.0f} bp, P{R['pct'] * 100:.0f}",
        {"SCARCE": "no", "ABUNDANT": "ok"}.get(R["label"], "")),
]), unsafe_allow_html=True)

tab_over, tab_ctd, tab_regime, tab_deliv = st.tabs(["OVERVIEW", "CTD", "REGIME", "DELIVERIES"])

# ------------------------------------------------------------------ overview

with tab_over:
    rows, refs, today = [], {}, {}
    for p in PRODUCTS:
        x = data.live(p)
        c = x["last"]
        dr = data.drained(c["isin"], x["asof"])
        refs[p], today[p] = x["reference"], x["spec"]
        rows.append({
            "product": p, "name": PRODUCTS[p], "ctd": bond_label(c["coupon"], c["maturity"], c["isin"]),
            "irr": c["implied_repo_avg"], "spec": x["spec"], "band_bp": x["band_bp"], "status": x["status"],
            "pct": x["pct"], "net_basis": x["premium"], "switch": switch_text(x["switch"]),
            "breakeven": breakeven_text(x["breakeven"]), "drained": dr["share"], "issue_bn": dr["issue_bn"],
            "dv01": x["risk"]["dv01_eur"],
        })
    board = pd.DataFrame(rows)

    left, right = st.columns([2, 3])
    with left:
        show(charts.specialness_bars(board))
    with right:
        show(charts.specialness_vs_history(refs, today))
    left, right = st.columns([3, 2])
    with left:
        show(charts.funding_spreads(R["estr_dfr"], R["gc_spread"]))
    with right:
        show(charts.live_float(board, DRAINED_ALERT))

    table = board.drop(columns=["product", "issue_bn"]).assign(
        irr=board["irr"] * 100, pct=board["pct"] * 100, drained=board["drained"] * 100)
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "name": "Contract", "ctd": "CTD",
        "irr": st.column_config.NumberColumn("Implied repo 5D", format="%.2f%%"),
        "spec": st.column_config.NumberColumn("Specialness, bp", format="%+.0f"),
        "band_bp": st.column_config.NumberColumn("Band ±bp", format="%.0f"),
        "status": "Status",
        "pct": st.column_config.NumberColumn("Percentile", format="P%.0f"),
        "net_basis": st.column_config.NumberColumn("Net basis 5D", format="%+.3f"),
        "switch": "CTD switch", "breakeven": "Option breakeven",
        "drained": st.column_config.NumberColumn("Issue delivered", format="%.1f%%"),
        "dv01": st.column_config.NumberColumn("DV01 €/contract", format="%.0f"),
    })

# ------------------------------------------------------------------ ctd

with tab_ctd:
    left, right = st.columns(2)
    with left:
        show(charts.implied_repo(L["ctd"], L["band_bp"]))
    with right:
        show(charts.convergence(L["convergence"], L["path"]))

    left, right = st.columns(2)
    with left:
        show(charts.option_payoff(L["payoff"], L["premium"], L["breakeven"]))
    with right:
        show(charts.basket_spread(L["basket"]))

    t = L["latest"]
    t = t.assign(bond=[bond_label(c, m, i) for c, m, i in zip(t["coupon"], t["maturity"], t["isin"], strict=True)])
    cols = ["bond", "isin", "cf", "gross_basis", "carry", "net_basis", "implied_repo", "specialness_bp"]
    st.dataframe(t[cols], hide_index=True, width="stretch", column_config={
        "bond": "Bond", "isin": "ISIN", "cf": st.column_config.NumberColumn("CF", format="%.6f"),
        "gross_basis": st.column_config.NumberColumn("Gross basis", format="%+.3f"),
        "carry": st.column_config.NumberColumn("Carry at repo", format="%+.3f"),
        "net_basis": st.column_config.NumberColumn("Net basis", format="%+.3f"),
        "implied_repo": st.column_config.NumberColumn("Implied repo", format="percent"),
        "specialness_bp": st.column_config.NumberColumn("Repo - implied, bp", format="%+.0f"),
    })

# ------------------------------------------------------------------ regime

with tab_regime:
    s = data.summary()
    stats = []
    for p in PRODUCTS:
        d = s[s["product"] == p].dropna(subset=["specialness_bp"])
        rho, crit, n = spearman(d["gc_spread_bp"], d["specialness_bp"])
        ok = n >= MIN_EXPIRIES
        stats.append(kpi(f"{PRODUCTS[p]}: regime vs specialness", f"{rho:+.2f}" if ok else "n/a",
                         f"significant above ±{crit:.2f}, n={n}" if ok else f"n={n}, too few expiries",
                         ("ok" if abs(rho) > crit else "no") if ok else ""))
    st.markdown(kpi_row(stats), unsafe_allow_html=True)

    left, right = st.columns([2, 3])
    with left:
        show(charts.gc_curve(R["curve"]))
    with right:
        show(charts.regime_vs_specialness(s))
    show(charts.specialness_by_expiry(s))

# ------------------------------------------------------------------ deliveries

with tab_deliv:
    dv = data.deliveries()
    pressure, repeat = dv["pressure"], dv["repeat"]
    live_ctds = {data.live(p)["last"]["isin"] for p in PRODUCTS}
    hist = pressure[pressure["product"] == product]
    top = hist.loc[hist["share"].idxmax()]

    late = data.summary().query("product == @product")
    d = late.join(pressure.groupby("contract")["share"].max(), on="contract").dropna(subset=["share", "net_late"])
    rho, crit, n = spearman(d["net_late"], d["share"])

    st.markdown(kpi_row([
        kpi("Live CTD issue", f"€{D['issue_bn']:.1f}bn", bond_label(last["coupon"], last["maturity"], last["isin"])),
        kpi("Already delivered", f"{D['share']:.1%}", f"of the issue, {D['expiries']} past expiries",
            "no" if D["share"] > DRAINED_ALERT else ""),
        kpi(f"{name} max delivered", f"{top['share']:.1%}", f"{top['expiry']}, one expiry"),
        kpi("Pressure vs net basis", f"{rho:+.2f}" if n >= 4 else "n/a",
            f"significant above ±{crit:.2f}, n={n}" if n >= 4 else f"n={n}",
            ("ok" if abs(rho) > crit else "no") if n >= 4 else ""),
    ]), unsafe_allow_html=True)

    show(charts.delivered_share(pressure))
    left, right = st.columns(2)
    with left:
        show(charts.repeat_ctds(repeat, live_ctds))
    with right:
        show(charts.pressure_vs_basis(d, product))
