"""ECB Data Portal (free API, no key): €STR, deposit facility rate, German collateral repo (MMSR).

Downloads are saved as raw files like every other source; the database is rebuilt from them.

MMSR German collateral: wholesale secured rates on repos backed by German government
collateral, borrowing and lending cash, ON to 1M. One value per reserve maintenance
period (about six weeks), dated on the last day of the period.
"""
from pathlib import Path

import pandas as pd
import requests

ECB = Path(__file__).resolve().parents[2] / "data" / "raw" / "ecb"
API = "https://data-api.ecb.europa.eu/service/data"
SERIES = {
    "estr": "EST/B.EU000A2X2A25.WT",
    "dfr": "FM/D.U2.EUR.4F.KR.DFR.LEV",
    "gc_de": "MMSR/B.U2._X.DE.S1ZV._Z.T.BO+LE.WR._X.MA+KT+KS+TA+TC._Z._Z.EUR._Z",
}
TENORS = {"MA": "ON", "KT": "TN", "KS": "SN", "TA": "1W", "TC": "1M"}  # MMSR maturity codes


def download(name: str, start: str = "2018-01-01") -> Path:
    """Fetch one series set since start and save it as raw CSV."""
    response = requests.get(f"{API}/{SERIES[name]}", params={"format": "csvdata", "startPeriod": start}, timeout=60)
    response.raise_for_status()
    path = ECB / f"{name}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(response.text, encoding="utf-8")
    return path


def _daily(name: str) -> pd.DataFrame:
    raw = pd.read_csv(ECB / f"{name}.csv")
    return pd.DataFrame({"date": pd.to_datetime(raw["TIME_PERIOD"]).dt.date,
                         name: raw["OBS_VALUE"].astype(float) / 100})


def load_estr() -> pd.DataFrame:
    """One row per fixing date, rate as a decimal (0.0193 for 1.93%)."""
    return _daily("estr")


def load_dfr() -> pd.DataFrame:
    """Deposit facility rate per calendar day, as a decimal."""
    return _daily("dfr")


def load_gc_de() -> pd.DataFrame:
    """German collateral repo per maintenance period end: tenor, cash side, rate as a decimal."""
    raw = pd.read_csv(ECB / "gc_de.csv")
    return pd.DataFrame({
        "period_end": pd.to_datetime(raw["TIME_PERIOD"]).dt.date,
        "tenor": raw["MATURITY"].map(TENORS),
        "side": raw["TRANS_TYPE_MMSR"].map({"BO": "borrow", "LE": "lend"}),
        "rate": raw["OBS_VALUE"].astype(float) / 100,
    }).sort_values(["period_end", "tenor", "side"]).reset_index(drop=True)
