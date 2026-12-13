from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from basis.contracts import PRODUCTS
from dashboard.theme import BLUE, DOWN, GREEN, MUTED, PINK, SERIES, SURFACE, TEXT, UP, range_buttons, rgba, style

RING = {"color": SURFACE, "width": 2}  # surface ring on overlapping markers
PTS = "Points per 100"
PRODUCT_COLOR = dict(zip(PRODUCTS, SERIES, strict=True))  # colour follows the contract
GREEN_PREFIX = "DE0001030"  # Green Bunds: twins of a conventional bond, same coupon and maturity


def bond_label(coupon: float, maturity, isin: str = "") -> str:
    """Trader label for a German govie: '2.70% Sep-28', 'G' for a green twin."""
    return f"{coupon:.2f}% {maturity:%b-%y}" + (" G" if isin.startswith(GREEN_PREFIX) else "")


def _bar_colors(values) -> list[str]:
    return [UP if v >= 0 else DOWN for v in values]


def _zero(fig: go.Figure, **kw) -> None:
    fig.add_hline(y=0, line={"color": MUTED, "width": 1}, **kw)


def _iqr_band(fig: go.Figure, conv: pd.DataFrame, color: str, name: str = "") -> None:
    """P25-P75 band, drawn per contiguous run of days so data gaps stay empty."""
    ok = conv["p25"].notna()
    for k, (_, seg) in enumerate(conv[ok].groupby((~ok).cumsum()[ok])):
        fig.add_trace(go.Scatter(x=seg.index, y=seg["p75"], mode="lines", line={"width": 0},
                                 showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=seg.index, y=seg["p25"], mode="lines", line={"width": 0}, fill="tonexty",
                                 fillcolor=rgba(color, 0.16), name=name, legendgroup="band",
                                 showlegend=bool(name) and k == 0, hoverinfo="skip"))


# ------------------------------------------------------------------ overview

def specialness_bars(board: pd.DataFrame) -> go.Figure:
    """Which CTD do futures price special? Implied specialness per contract, with its noise band."""
    fig = go.Figure(go.Bar(
        x=board["name"], y=board["spec"],
        error_y={"type": "data", "array": board["band_bp"], "color": MUTED, "thickness": 1.5, "width": 8},
        marker={"color": _bar_colors(board["spec"]), "line": RING, "cornerradius": 4},
        customdata=np.column_stack([board["band_bp"], board["status"], board["ctd"]]),
        hovertemplate="%{x} %{customdata[2]}<br>%{y:+.0f} bp  ±%{customdata[0]:.0f}  %{customdata[1]}"
                      "<extra></extra>",
    ))
    _zero(fig)
    fig.update_yaxes(title_text="Repo - implied repo, bp")
    fig.update_xaxes(showspikes=False)
    fig.update_layout(showlegend=False)
    return style(fig, "CTD IMPLIED SPECIALNESS", 380, unified=False)


def specialness_vs_history(refs: dict[str, pd.Series], today: dict[str, float]) -> go.Figure:
    """Is today's specialness unusual? Against past expiries at the same days to delivery."""
    fig = make_subplots(rows=1, cols=len(refs), subplot_titles=[PRODUCTS[p] for p in refs], horizontal_spacing=0.07)
    for i, (product, ref) in enumerate(refs.items(), start=1):
        color = PRODUCT_COLOR[product]
        fig.add_trace(go.Box(y=ref, name=PRODUCTS[product], boxpoints=False, marker={"color": color},
                             line={"color": color, "width": 1.2}, fillcolor=rgba(color, 0.18),
                             hovertemplate="%{y:+.0f} bp<extra></extra>"), row=1, col=i)
        fig.add_trace(go.Scatter(x=[PRODUCTS[product]], y=[today[product]], mode="markers",
                                 marker={"symbol": "diamond", "size": 14, "color": PINK, "line": RING},
                                 hovertemplate="Today %{y:+.0f} bp<extra></extra>"), row=1, col=i)
        fig.add_hline(y=0, line={"color": MUTED, "width": 1}, row=1, col=i)
    fig.update_xaxes(showticklabels=False, showspikes=False)
    fig.update_yaxes(showspikes=False)
    fig.update_yaxes(title_text="bp", row=1, col=1)
    fig.update_annotations(font={"color": MUTED, "size": 10})
    fig.update_layout(showlegend=False)
    return style(fig, "SPECIALNESS VS PAST EXPIRIES, SAME DAYS TO DELIVERY", 380, unified=False)


def funding_spreads(estr_dfr: pd.Series, gc_spread: pd.Series) -> go.Figure:
    """Is cash or collateral scarce? €STR vs the deposit rate (daily) and German GC vs €STR (per period)."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=estr_dfr.index, y=estr_dfr, name="€STR - DFR", line={"color": BLUE, "width": 2},
                             hovertemplate="€STR - DFR %{y:+.1f} bp<extra></extra>"))
    fig.add_trace(go.Scatter(x=gc_spread.index, y=gc_spread, name="GC DE S/N - €STR", line_shape="vh",
                             line={"color": GREEN, "width": 2.5}, mode="lines",
                             hovertemplate="GC - €STR %{y:+.1f} bp<extra></extra>"))
    _zero(fig)
    fig.update_yaxes(title_text="bp")
    return style(range_buttons(fig), "FUNDING SPREADS", 400)


def live_float(board: pd.DataFrame, alert: float) -> go.Figure:
    """Which live CTD is at squeeze risk? Share of its issue already delivered into past expiries."""
    fig = go.Figure(go.Bar(
        x=board["name"], y=board["drained"],
        marker={"color": [PRODUCT_COLOR[p] for p in board["product"]], "line": RING, "cornerradius": 4},
        text=[f"{v:.1%}" for v in board["drained"]], textposition="outside", textfont={"color": TEXT, "size": 11},
        customdata=np.column_stack([board["ctd"], board["issue_bn"]]),
        hovertemplate="%{x} %{customdata[0]}<br>%{y:.1%} of €%{customdata[1]:.1f}bn delivered<extra></extra>",
    ))
    fig.add_hline(y=alert, line={"color": DOWN, "width": 1.5, "dash": "dot"},
                  annotation_text=f"Alert {alert:.0%}", annotation_position="top left",
                  annotation_font={"color": TEXT, "size": 10})
    fig.update_yaxes(title_text="Share of issue delivered", tickformat=".0%",
                     range=[0, max(board["drained"].max(), alert) * 1.25])
    fig.update_xaxes(showspikes=False)
    fig.update_layout(showlegend=False)
    return style(fig, "LIVE CTD: FLOAT ALREADY DELIVERED", 400, unified=False)



# ------------------------------------------------------------------ ctd

def implied_repo(ctd: pd.DataFrame, band_bp: float) -> go.Figure:
    """Is the specialness real or noise? CTD implied repo, 5-day average and noise band, against GC and €STR."""
    avg, band = ctd["implied_repo_avg"], band_bp / 1e4
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=ctd.index, y=avg + band, mode="lines", line={"width": 0}, showlegend=False,
                             hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=ctd.index, y=avg - band, mode="lines", line={"width": 0}, fill="tonexty",
                             fillcolor=rgba(GREEN, 0.10), name="Noise band", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=ctd.index, y=ctd["implied_repo"], name="Daily", mode="markers",
                             marker={"size": 8, "color": rgba(MUTED, 0.6), "line": RING},
                             hovertemplate="Daily %{y:.2%}<extra></extra>"))
    fig.add_trace(go.Scatter(x=ctd.index, y=avg, name="Implied repo 5D", line={"color": GREEN, "width": 2.5},
                             hovertemplate="Implied 5D %{y:.2%}<extra></extra>"))
    fig.add_trace(go.Scatter(x=ctd.index, y=ctd["repo"], name="Repo (GC DE)",
                             line={"color": BLUE, "width": 2, "dash": "dash"},
                             hovertemplate="Repo %{y:.2%}<extra></extra>"))
    fig.add_trace(go.Scatter(x=ctd.index, y=ctd["estr"], name="€STR",
                             line={"color": MUTED, "width": 1.5, "dash": "dot"},
                             hovertemplate="€STR %{y:.2%}<extra></extra>"))
    fig.update_yaxes(tickformat=".2%")
    return style(fig, "CTD IMPLIED REPO VS GC", 400)


def convergence(conv: pd.DataFrame, path: pd.DataFrame) -> go.Figure:
    """Where is specialness heading? The live path against past expiries into delivery."""
    fig = go.Figure()
    _iqr_band(fig, conv, MUTED, "Past P25-P75")
    fig.add_trace(go.Scatter(x=conv.index, y=conv["median"], name="Past median",
                             line={"color": MUTED, "width": 1.5, "dash": "dash"},
                             hovertemplate="Median %{y:+.0f} bp<extra></extra>"))
    live = path[path["days_to_delivery"] >= conv.index.min()]
    fig.add_trace(go.Scatter(x=live["days_to_delivery"], y=live["specialness_bp_avg"], name="Live 5D",
                             mode="lines+markers", line={"color": GREEN, "width": 2.5},
                             marker={"size": 8, "color": GREEN, "line": RING},
                             hovertemplate="Live %{y:+.0f} bp<extra></extra>"))
    _zero(fig)
    fig.update_xaxes(title_text="Days to delivery", autorange="reversed")
    fig.update_yaxes(title_text="Implied specialness, bp")
    return style(fig, "SPECIALNESS INTO DELIVERY", 400)


def option_payoff(payoff: pd.Series, premium: float, be: tuple[int | None, int | None]) -> go.Figure:
    """Is the delivery option worth its price? Long CTD basis payoff at delivery against the net basis paid."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=payoff.index, y=payoff - premium, name="P&L at delivery", mode="lines",
                             line={"width": 0}, fill="tozeroy", fillcolor=rgba(BLUE, 0.10), hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=payoff.index, y=payoff, name="Switch payoff", line={"color": GREEN, "width": 2.5},
                             customdata=payoff - premium,
                             hovertemplate="%{x:+d} bp  payoff %{y:.3f}  P&L %{customdata:+.3f}<extra></extra>"))
    fig.add_hline(y=premium, line={"color": PINK, "width": 1.5, "dash": "dot"},
                  annotation_text=f"Net basis paid {premium:+.3f}", annotation_position="top left",
                  annotation_font={"color": TEXT, "size": 10})
    for x in be:
        if x:
            fig.add_vline(x=x, line={"color": MUTED, "width": 1, "dash": "dot"},
                          annotation_text=f"{x:+d} bp", annotation_position="bottom right",
                          annotation_font={"color": MUTED, "size": 10})
    _zero(fig)
    fig.update_xaxes(title_text="Parallel yield shift to delivery, bp")
    fig.update_yaxes(title_text=PTS)
    return style(fig, "DELIVERY OPTION: PAYOFF VS PREMIUM", 400)


def basket_spread(basket: pd.DataFrame) -> go.Figure:
    """How safe is the CTD? Implied repo of each deliverable minus the CTD, free of timing noise."""
    b = basket.assign(label=[bond_label(c, m, i) for c, m, i in
                             zip(basket["coupon"], basket["maturity"], basket["isin"], strict=True)])
    irr = b.pivot(index="date", columns="label", values="implied_repo")
    gap = irr.sub(irr.max(axis=1), axis=0) * 1e4
    order = [lbl for lbl in b.drop_duplicates("label").sort_values("maturity")["label"]
             if gap[lbl].mean() < 0][:len(SERIES)]  # the CTD itself sits at 0
    fig = go.Figure()
    for label, color in zip(order, SERIES, strict=False):
        fig.add_trace(go.Scatter(x=gap.index, y=gap[label], name=label, line={"color": color, "width": 2},
                                 hovertemplate=f"{label} %{{y:+.0f}} bp<extra></extra>"))
    _zero(fig)
    fig.update_yaxes(title_text="bp vs CTD")
    return style(fig, "BASKET: IMPLIED REPO VS CTD", 400)



# ------------------------------------------------------------------ regime

def gc_curve(curve: pd.DataFrame) -> go.Figure:
    """Where on the curve is collateral cheapest? German GC by tenor vs €STR: last period, previous, a year ago."""
    last = curve.index[-1]
    year_ago = curve.index[curve.index <= last - pd.Timedelta(days=365)].max()
    lines = [(last, GREEN, "solid"), (curve.index[-2], BLUE, "dot"), (year_ago, MUTED, "dash")]
    fig = go.Figure()
    for day, color, dash in lines:
        fig.add_trace(go.Scatter(x=curve.columns, y=curve.loc[day], name=f"{day:%d %b %y}", mode="lines+markers",
                                 line={"color": color, "width": 2, "dash": dash},
                                 marker={"size": 8, "color": color, "line": RING},
                                 hovertemplate=f"{day:%d %b %y}  %{{x}} %{{y:+.1f}} bp<extra></extra>"))
    _zero(fig)
    fig.update_xaxes(type="category", showspikes=False)
    fig.update_yaxes(title_text="GC DE - period €STR, bp")
    return style(fig, "GERMAN GC CURVE VS €STR", 400, unified=False)


def regime_vs_specialness(summary: pd.DataFrame) -> go.Figure:
    """Does scarce collateral make CTDs special? Realised GC - €STR against CTD specialness, per expiry."""
    s = summary.dropna(subset=["specialness_bp"])
    fig = go.Figure()
    for product in PRODUCTS:
        d = s[s["product"] == product]
        fig.add_trace(go.Scatter(x=d["gc_spread_bp"], y=d["specialness_bp"], name=PRODUCTS[product], mode="markers",
                                 marker={"size": 10, "color": PRODUCT_COLOR[product], "line": RING},
                                 customdata=d["expiry"],
                                 hovertemplate=f"{PRODUCTS[product]} %{{customdata}}<br>GC - €STR %{{x:+.0f}} bp  "
                                               "specialness %{y:+.0f} bp<extra></extra>"))
    _zero(fig)
    fig.add_vline(x=0, line={"color": MUTED, "width": 1})
    fig.update_xaxes(title_text="GC DE - €STR realised to delivery, bp")
    fig.update_yaxes(title_text="CTD implied specialness, bp")
    return style(fig, "COLLATERAL REGIME VS CTD SPECIALNESS", 420, unified=False)


def specialness_by_expiry(summary: pd.DataFrame) -> go.Figure:
    """How special did CTDs trade, and in which regime? Median per expiry against realised GC - €STR."""
    s = summary.dropna(subset=["specialness_bp"])
    fig = go.Figure()
    for product in PRODUCTS:
        d = s[s["product"] == product]
        fig.add_trace(go.Scatter(x=d["expiry"], y=d["specialness_bp"], name=PRODUCTS[product],
                                 mode="lines+markers", line={"color": PRODUCT_COLOR[product], "width": 2},
                                 marker={"size": 8, "color": PRODUCT_COLOR[product], "line": RING},
                                 hovertemplate=f"{PRODUCTS[product]} %{{y:+.0f}} bp<extra></extra>"))
    gc = s.groupby("expiry")["gc_spread_bp"].mean()
    fig.add_trace(go.Scatter(x=gc.index, y=gc, name="GC DE - €STR", mode="lines",
                             line={"color": MUTED, "width": 2, "dash": "dash"},
                             hovertemplate="GC - €STR %{y:+.0f} bp<extra></extra>"))
    _zero(fig)
    fig.update_xaxes(type="category", categoryorder="category ascending", showspikes=False)
    fig.update_yaxes(title_text="bp")
    return style(fig, "CTD SPECIALNESS BY EXPIRY", 420)



# ------------------------------------------------------------------ deliveries

def delivered_share(p: pd.DataFrame) -> go.Figure:
    """How much of the CTD issue usually goes through delivery? Main delivered bond, expiry by expiry."""
    main = p.groupby(["product", "expiry"])["share"].max().reset_index()
    fig = go.Figure()
    for product, name in PRODUCTS.items():
        d = main[main["product"] == product]
        fig.add_trace(go.Scatter(x=d["expiry"], y=d["share"], name=name, mode="lines+markers",
                                 line={"color": PRODUCT_COLOR[product], "width": 2},
                                 marker={"size": 8, "color": PRODUCT_COLOR[product], "line": RING},
                                 hovertemplate=f"{name} %{{y:.1%}}<extra></extra>"))
    fig.update_xaxes(type="category", categoryorder="category ascending", showspikes=False)
    fig.update_yaxes(title_text="Share of issue delivered", tickformat=".0%")
    return style(fig, "DELIVERED SHARE OF THE CTD ISSUE", 400)


def repeat_ctds(b: pd.DataFrame, live: set[str], n: int = 10) -> go.Figure:
    """Whose float is already drained? Cumulative share delivered; live CTDs ringed."""
    top = b.head(n).iloc[::-1]  # largest on top
    labels = [f"{PRODUCTS[p]} {bond_label(c, m, i)}"
              for p, c, m, i in zip(top["product"], top["coupon"], top["maturity"], top["isin"], strict=True)]
    tag = np.where(top["isin"].isin(live), "live CTD", "")
    fig = go.Figure(go.Bar(
        x=top["cumulative"], y=labels, orientation="h",
        marker={"color": [PRODUCT_COLOR[p] for p in top["product"]], "line": RING, "cornerradius": 4},
        text=tag, textposition="outside", textfont={"color": PINK, "size": 10},
        customdata=np.column_stack([top["expiries"], top["isin"]]),
        hovertemplate="%{y}  %{customdata[1]}<br>%{x:.1%} over %{customdata[0]} expiries<extra></extra>",
    ))
    fig.update_xaxes(title_text="Cumulative share of issue", tickformat=".0%", showspikes=False,
                     range=[0, top["cumulative"].max() * 1.18])
    fig.update_yaxes(showspikes=False, tickfont={"size": 10}, automargin=True)
    fig.update_layout(showlegend=False)
    return style(fig, "REPEAT CTDS", 400, unified=False)


def pressure_vs_basis(d: pd.DataFrame, product: str) -> go.Figure:
    """Does delivery pressure move the basis? Delivered share against net basis into delivery."""
    color = PRODUCT_COLOR[product]
    fig = go.Figure(go.Scatter(
        x=d["share"], y=d["net_late"], mode="markers+text", text=d["expiry"], textposition="top center",
        textfont={"color": MUTED, "size": 9},
        marker={"size": 11, "color": color, "line": RING},
        hovertemplate="%{text}<br>delivered %{x:.1%}  net basis %{y:+.3f}<extra></extra>",
    ))
    _zero(fig)
    fig.update_xaxes(title_text="Share of issue delivered", tickformat=".0%")
    fig.update_yaxes(title_text="Net basis, last 3 weeks (pts)")
    fig.update_layout(showlegend=False)
    return style(fig, f"{PRODUCTS[product].upper()}: DELIVERY PRESSURE VS NET BASIS", 400, unified=False)
