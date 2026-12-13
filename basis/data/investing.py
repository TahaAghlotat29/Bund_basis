"""Daily futures prices downloaded from Investing.com.

Two kinds of files:
- data/raw/investing/FGBS_2026-12.csv: one contract, named in the file name.
- data/raw/investing_continuous/FGBS_continuous.csv: a continuous series, cut into
  contracts here.

The continuous series follows the most active contract, so it rolls in the week
before the last trading day. A contract is kept from the day after the previous
last trading day to ROLL_BUFFER exchange days before its own.

Quality flag: on some days the close lies outside the day's high-low range, so it
belongs to another contract. Flagged in `in_range`; history drops those expiries.
"""
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ..contracts import DELIVERY_MONTHS
from ..dates import is_exchange_day, last_trading_date

ROOT = Path(__file__).resolve().parents[2]
INVESTING = ROOT / "data" / "raw" / "investing"
CONTINUOUS = ROOT / "data" / "raw" / "investing_continuous"
ROLL_BUFFER = 6  # exchange days dropped before the last trading day


def _volume(text) -> float:
    """'1.66M' -> 1660000.0, '929.05K' -> 929050.0"""
    if pd.isna(text):
        return 0.0
    text = str(text).strip()
    multipliers = {"K": 1e3, "M": 1e6, "B": 1e9}
    if text[-1] in multipliers:
        return float(text[:-1]) * multipliers[text[-1]]
    return float(text)


def first_safe_day(year: int, month: int) -> date:
    """First exchange day after the previous contract's last trading day."""
    prev_year, prev_month = (year, month - 3) if month > 3 else (year - 1, month + 9)
    d = last_trading_date(prev_year, prev_month) + timedelta(days=1)
    while not is_exchange_day(d):
        d += timedelta(days=1)
    return d


def last_safe_day(year: int, month: int) -> date:
    """ROLL_BUFFER exchange days before the last trading day."""
    d, steps = last_trading_date(year, month), 0
    while steps < ROLL_BUFFER:
        d -= timedelta(days=1)
        steps += is_exchange_day(d)
    return d


def _read(path: Path) -> pd.DataFrame:
    """One Investing CSV as one row per exchange day (holiday placeholders dropped)."""
    raw = pd.read_csv(path, encoding="utf-8-sig", thousands=",")
    df = pd.DataFrame({
        "date": pd.to_datetime(raw["Date"], format="%m/%d/%Y").dt.date,
        "close": raw["Price"].astype(float),
        "open": raw["Open"].astype(float),
        "high": raw["High"].astype(float),
        "low": raw["Low"].astype(float),
        "volume": raw["Vol."].map(_volume),
    })
    df["in_range"] = df["close"].between(df["low"] - 1e-9, df["high"] + 1e-9)
    open_days = df["date"].map(is_exchange_day)
    return df[open_days].sort_values("date").reset_index(drop=True)


def load_futures_file(path: Path) -> pd.DataFrame:
    """One contract, named in the file name: FGBS_2026-12.csv."""
    product, expiry = path.stem.split("_")
    year, month = (int(x) for x in expiry.split("-"))
    df = _read(path)
    df = df[df["date"] >= first_safe_day(year, month)]
    return df.assign(product=product, year=year, month=month)


def load_continuous_file(path: Path) -> pd.DataFrame:
    """A continuous series, cut into contracts on the safe windows."""
    product = path.stem.split("_")[0]
    df = _read(path)
    parts = []
    for year in range(df["date"].min().year, df["date"].max().year + 2):
        for month in DELIVERY_MONTHS:
            window = df["date"].between(first_safe_day(year, month), last_safe_day(year, month))
            if window.any():
                parts.append(df[window].assign(product=product, year=year, month=month))
    return pd.concat(parts, ignore_index=True)


def load_futures_prices() -> pd.DataFrame:
    """Single-contract files first (they win on duplicates), then continuous series."""
    frames = [load_futures_file(f) for f in sorted(INVESTING.glob("*.csv"))]
    frames += [load_continuous_file(f) for f in sorted(CONTINUOUS.glob("*.csv"))]
    df = pd.concat(frames, ignore_index=True)
    columns = ["date", "product", "year", "month", "close", "open", "high", "low", "volume", "in_range"]
    return df[columns].drop_duplicates(["date", "product", "year", "month"]).reset_index(drop=True)
