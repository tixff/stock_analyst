"""Normalize / downsample OHLCV bars used by market snapshots and the quotes API."""

from __future__ import annotations

import hashlib
import random
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.ingest.adapters.canonical import to_float

RANGE_DAYS = {
    "1mo": 32,
    "3mo": 95,
    "6mo": 190,
    "1y": 370,
    "2y": 740,
    "5y": 365 * 5 + 20,
    "10y": 365 * 10 + 40,
    "max": 365 * 40,
}

YAHOO_RANGE = {
    "1mo": ("1mo", "1d"),
    "3mo": ("3mo", "1d"),
    "6mo": ("6mo", "1d"),
    "1y": ("1y", "1d"),
    "2y": ("2y", "1d"),
    "5y": ("5y", "1wk"),
    "10y": ("10y", "1wk"),
    "max": ("max", "1mo"),
}


def normalize_bar(raw: dict[str, Any]) -> dict[str, Any] | None:
    d = str(raw.get("date") or "")[:10]
    close = to_float(raw.get("close"))
    if len(d) < 10 or close is None:
        return None
    bar: dict[str, Any] = {"date": d, "close": round(close, 6)}
    for key in ("open", "high", "low"):
        val = to_float(raw.get(key))
        if val is not None:
            bar[key] = round(val, 6)
    vol = to_float(raw.get("volume"))
    if vol is not None:
        bar["volume"] = vol
    return bar


def downsample_bars(bars: list[dict[str, Any]], max_n: int = 520) -> list[dict[str, Any]]:
    if len(bars) <= max_n:
        return bars
    n = len(bars)
    idxs = sorted({round(i * (n - 1) / (max_n - 1)) for i in range(max_n)})
    return [bars[i] for i in idxs]


def bars_from_pairs(
    dates: list[Any],
    closes: list[Any],
    *,
    opens: list[Any] | None = None,
    highs: list[Any] | None = None,
    lows: list[Any] | None = None,
    volumes: list[Any] | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, raw_d in enumerate(dates):
        d = _as_iso_date(raw_d)
        close = to_float(closes[i] if i < len(closes) else None)
        if not d or close is None:
            continue
        bar: dict[str, Any] = {"date": d, "close": close}
        if opens is not None and i < len(opens):
            v = to_float(opens[i])
            if v is not None:
                bar["open"] = v
        if highs is not None and i < len(highs):
            v = to_float(highs[i])
            if v is not None:
                bar["high"] = v
        if lows is not None and i < len(lows):
            v = to_float(lows[i])
            if v is not None:
                bar["low"] = v
        if volumes is not None and i < len(volumes):
            v = to_float(volumes[i])
            if v is not None:
                bar["volume"] = v
        nb = normalize_bar(bar)
        if nb:
            out.append(nb)
    return downsample_bars(out)


def bars_from_yahoo_chart(payload: dict[str, Any]) -> tuple[float | None, float | None, list[dict[str, Any]]]:
    """Parse Yahoo v8 chart JSON → (last_close, shares, bars)."""
    result = ((payload.get("chart") or {}).get("result") or [None])[0]
    if not result:
        return None, None, []
    meta = result.get("meta") or {}
    close = to_float(meta.get("regularMarketPrice") or meta.get("previousClose"))
    shares = to_float(meta.get("sharesOutstanding"))
    ts = result.get("timestamp") or []
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    gmtoff = int(meta.get("gmtoffset") or 0)
    tz = timezone(timedelta(seconds=gmtoff))
    dates: list[str] = []
    for t in ts:
        try:
            dates.append(datetime.fromtimestamp(int(t), tz=tz).date().isoformat())
        except (TypeError, ValueError, OSError, OverflowError):
            dates.append("")
    bars = bars_from_pairs(
        dates,
        quote.get("close") or [],
        opens=quote.get("open"),
        highs=quote.get("high"),
        lows=quote.get("low"),
        volumes=quote.get("volume"),
    )
    if close is None and bars:
        close = bars[-1]["close"]
    return close, shares, bars


def synthetic_price_history(
    close: float,
    *,
    as_of: str | None = None,
    n: int = 520,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Deterministic weekday walk ending at `close` — fixtures / tests only."""
    rng = random.Random(seed)
    end = date.fromisoformat(as_of[:10]) if as_of else date.today()
    prices = [float(close)]
    for _ in range(n - 1):
        ret = rng.gauss(0.0004, 0.011)
        prev = prices[-1] / (1 + ret)
        prices.append(max(prev, float(close) * 0.35))
    prices.reverse()
    days: list[date] = []
    cur = end
    while len(days) < n:
        if cur.weekday() < 5:
            days.append(cur)
        cur -= timedelta(days=1)
    days.reverse()
    out: list[dict[str, Any]] = []
    for i, d in enumerate(days):
        c = prices[i]
        amplitude = abs(rng.gauss(0, 0.008)) * c
        o = c * (1 + rng.gauss(0, 0.004))
        high = max(o, c) + amplitude
        low = min(o, c) - amplitude
        out.append(
            {
                "date": d.isoformat(),
                "open": round(o, 4),
                "high": round(high, 4),
                "low": round(max(low, 0.01), 4),
                "close": round(c, 4),
                "volume": float(int(rng.uniform(8e5, 4e6))),
            }
        )
    out[-1]["close"] = round(float(close), 4)
    return out


def seed_for_symbol(symbol: str) -> int:
    return int(hashlib.md5(symbol.encode("utf-8")).hexdigest()[:8], 16)


def attach_synthetic_history(market: dict[str, Any], symbol: str) -> dict[str, Any]:
    out = dict(market)
    if out.get("price_history"):
        return out
    close = to_float(out.get("close"))
    if close is None:
        out["price_history"] = []
        return out
    out["price_history"] = synthetic_price_history(
        close,
        as_of=str(out.get("as_of") or date.today().isoformat()),
        seed=seed_for_symbol(symbol),
    )
    return out


def bars_from_em_df(df: Any) -> list[dict[str, Any]]:
    if df is None or getattr(df, "empty", True):
        return []
    date_col = "数据日期" if "数据日期" in df.columns else df.columns[0]
    close_col = "当日收盘价" if "当日收盘价" in df.columns else None
    if close_col is None:
        return []
    dates: list[str] = []
    closes: list[Any] = []
    for _, row in df.iterrows():
        d = _as_iso_date(row[date_col])
        c = to_float(row[close_col])
        if not d or c is None:
            continue
        dates.append(d)
        closes.append(c)
    return bars_from_pairs(dates, closes)


def bars_from_tushare_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    dates: list[str] = []
    closes: list[Any] = []
    for row in rows:
        d = _as_iso_date(row.get("trade_date"))
        c = to_float(row.get("close"))
        if not d or c is None:
            continue
        dates.append(d)
        closes.append(c)
    return bars_from_pairs(dates, closes)


def bars_from_ak_hist_df(df: Any) -> list[dict[str, Any]]:
    if df is None or getattr(df, "empty", True):
        return []
    date_col = "日期" if "日期" in df.columns else ("date" if "date" in df.columns else df.columns[0])
    close_col = "收盘" if "收盘" in df.columns else ("close" if "close" in df.columns else None)
    if close_col is None:
        return []
    dates = [row[date_col] for _, row in df.iterrows()]
    closes = [row[close_col] for _, row in df.iterrows()]

    def _col(name_cn: str, name_en: str) -> list[Any] | None:
        col = name_cn if name_cn in df.columns else (name_en if name_en in df.columns else None)
        if col is None:
            return None
        return [row[col] for _, row in df.iterrows()]

    return bars_from_pairs(
        dates,
        closes,
        opens=_col("开盘", "open"),
        highs=_col("最高", "high"),
        lows=_col("最低", "low"),
        volumes=_col("成交量", "volume"),
    )


def _as_iso_date(raw: Any) -> str | None:
    if raw is None:
        return None
    if hasattr(raw, "strftime"):
        try:
            return raw.strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            return None
    s = str(raw).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    digits = "".join(ch for ch in s if ch.isdigit())
    if len(digits) >= 8:
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"
    return None
