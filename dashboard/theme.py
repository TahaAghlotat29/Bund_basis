from __future__ import annotations

import plotly.graph_objects as go

# surfaces
BG = "#F5F7F4"
SURFACE = "#FFFFFF"
CARD = "#FFFFFF"
BORDER = "#E3E8E4"
GRID = "#EEF2EF"

# text
TEXT = "#14201B"
MUTED = "#6B7A73"

# series, fixed order (validated for CVD on white)
GREEN = "#0E9F6E"
AMBER = "#C77A0A"
BLUE = "#2F6FE0"
PINK = "#C2408F"
SERIES = [GREEN, AMBER, BLUE, PINK]

# status (reserved)
UP = GREEN
DOWN = "#D9362B"

# diverging: backwardation (amber) <- neutral -> contango (blue)
DIVERGING = [[0.0, "#B86E08"], [0.5, "#F1F3F1"], [1.0, "#2F6FE0"]]
# sequential green, dark = recent
SEQUENTIAL = [[0.0, "#B9E6CF"], [1.0, "#08664A"]]

FONT = "Inter, Segoe UI, system-ui, sans-serif"
MONO = "JetBrains Mono, Consolas, monospace"


def rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def style(fig: go.Figure, title: str = "", height: int = 360, unified: bool = True) -> go.Figure:
    """Shared chart layout."""
    axis = {
        "gridcolor": GRID, "gridwidth": 1, "zeroline": False,
        "linecolor": BORDER, "tickcolor": BORDER, "ticks": "",
        "tickfont": {"color": MUTED, "size": 10, "family": MONO},
        "title_font": {"color": MUTED, "size": 10},
        "showspikes": True, "spikemode": "across", "spikesnap": "cursor",
        "spikedash": "dot", "spikecolor": MUTED, "spikethickness": 1,
    }
    fig.update_layout(
        height=height,
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        font={"family": FONT, "color": TEXT, "size": 11},
        title={"text": f"<b>{title}</b>" if title else "", "x": 0.012, "xanchor": "left",
               "y": 0.975, "yanchor": "top", "font": {"size": 12, "color": TEXT}},
        hovermode="x unified" if unified else "closest",
        hoverlabel={"bgcolor": CARD, "bordercolor": BORDER, "font": {"family": MONO, "color": TEXT, "size": 11}},
        legend={"orientation": "h", "x": 0.012, "xanchor": "left", "y": 1.0, "yanchor": "bottom",
                "bgcolor": "rgba(0,0,0,0)", "font": {"color": TEXT, "size": 10}},
        margin={"l": 52, "r": 18, "t": 62 if title else 28, "b": 36},
        bargap=0.25,
    )
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    return fig


def range_buttons(fig: go.Figure, short: bool = False) -> go.Figure:
    """Lookback buttons on the top time axis (shared axes follow)."""
    spans = [(1, "1M", "month"), (3, "3M", "month"), (6, "6M", "month"), (1, "1Y", "year")]
    if not short:
        spans = [(1, "1Y", "year"), (3, "3Y", "year"), (5, "5Y", "year"), (10, "10Y", "year")]
    buttons = [{"count": c, "label": lbl, "step": s, "stepmode": "backward"} for c, lbl, s in spans]
    fig.layout.xaxis.rangeselector = {
        "buttons": [*buttons, {"step": "all", "label": "ALL"}],
        "bgcolor": CARD, "activecolor": rgba(GREEN, 0.35), "bordercolor": BORDER, "borderwidth": 1,
        "font": {"color": TEXT, "size": 10}, "x": 1, "xanchor": "right", "y": 1.0, "yanchor": "bottom",
    }
    return fig


CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap');

html, body, [data-testid="stAppViewContainer"] {{
  background: radial-gradient(1100px 520px at 90% -12%, {rgba(GREEN, 0.10)}, transparent 62%),
              radial-gradient(900px 480px at -8% 4%, {rgba(BLUE, 0.07)}, transparent 60%), {BG};
  font-family: {FONT};
}}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 1.6rem; padding-bottom: 2rem; max-width: 1500px; }}
[data-testid="stSidebar"] {{ background: rgba(255,255,255,.75); backdrop-filter: blur(8px); border-right: 1px solid {BORDER}; }}
[data-testid="stSidebar"] h3 {{ font-size: .72rem; letter-spacing: .14em; color: {MUTED}; font-weight: 600; }}

/* header */
.hdr {{ display:flex; align-items:center; justify-content:space-between; margin-bottom: 1.4rem; }}
.hdr .brand {{ font-size: 1.4rem; font-weight: 700; letter-spacing: .02em; color: {TEXT}; }}
.hdr .brand span {{ color: {GREEN}; }}

/* KPIs: plain figures, no frame */
.kpis {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1.2rem; margin-bottom: 1.4rem; }}
.kpi .lbl {{ font-size: .68rem; letter-spacing: .12em; text-transform: uppercase; color: {MUTED}; font-weight: 600; }}
.kpi .val {{ font-family: {MONO}; font-size: 1.55rem; font-weight: 600; color: {TEXT}; margin-top: .1rem; white-space: nowrap; }}
.kpi .sub {{ font-family: {MONO}; font-size: .74rem; color: {MUTED}; margin-top: .05rem; white-space: nowrap; }}
.kpi .up, .kpi .ok {{ color: {UP}; }} .kpi .down, .kpi .no {{ color: {DOWN}; }}

/* tabs */
.stTabs [data-baseweb="tab-list"] {{ gap: .35rem; border-bottom: 1px solid {BORDER}; }}
.stTabs [data-baseweb="tab"] {{ background: transparent; border-radius: 8px 8px 0 0; padding: .45rem 1rem;
                                color: {MUTED}; font-weight: 600; font-size: .8rem; letter-spacing: .06em; }}
.stTabs [aria-selected="true"] {{ color: {TEXT}; background: {rgba(GREEN, 0.08)}; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: {GREEN}; }}

/* chart containers: white cards with a soft shadow */
[data-testid="stPlotlyChart"] {{ border: 1px solid {BORDER}; border-radius: 14px; overflow: hidden; background: {SURFACE};
                                 box-shadow: 0 1px 2px rgba(16,40,30,.04), 0 8px 24px rgba(16,40,30,.06); }}
[data-testid="stDataFrame"] {{ border: 1px solid {BORDER}; border-radius: 14px; }}
</style>
"""


def kpi(label: str, value: str, sub: str = "", tone: str = "") -> str:
    """One KPI. tone: 'up'/'down' (arrow) or 'ok'/'no' (signal dot)."""
    arrow = {"up": "▲ ", "down": "▼ ", "ok": "● ", "no": "● "}.get(tone, "")
    sub_html = f'<div class="sub {tone}">{arrow}{sub}</div>' if sub else ""
    return f'<div class="kpi"><div class="lbl">{label}</div><div class="val">{value}</div>{sub_html}</div>'


def kpi_row(cards: list[str]) -> str:
    return f'<div class="kpis">{"".join(cards)}</div>'
