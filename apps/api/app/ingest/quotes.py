"""Live price bars for the dashboard chart (A-share AkShare hist / HK-US Yahoo chart)."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

import httpx

from app.ingest.adapters.price_history import (
    RANGE_DAYS,
    YAHOO_RANGE,
    attach_synthetic_history,
    bars_from_ak_hist_df,
    bars_from_yahoo_chart,
    normalize_bar,
)
from app.ingest.fixtures import normalize_symbol
from app.ingest.tickers import currency_of, market_of, yahoo_ticker

logger = logging.getLogger(__name__)

VALID_RANGES = tuple(RANGE_DAYS.keys())


def fetch_price_quotes(symbol: str, range_key: str = "2y") -> dict[str, Any]:
    """Return `{symbol, range, as_of, currency, provider, points}` (points may be empty)."""
    sym = normalize_symbol(symbol)
    key = range_key if range_key in RANGE_DAYS else "2y"
    market = market_of(sym)
    currency = currency_of(sym)
    bars: list[dict[str, Any]] = []
    provider: str | None = None
    if market in ("HK", "US"):
        bars, provider = _yahoo_bars(sym, key)
    else:
        bars, provider = _ashare_bars(sym, key)
        if not bars:
            bars, y_provider = _yahoo_bars(sym, key)
            if bars:
                provider = y_provider
    if not bars:
        from app.ingest.market import fixture_market

        fx = fixture_market(sym)
        if fx and fx.get("price_history"):
            bars = [b for b in fx["price_history"] if normalize_bar(b)]
            bars = _filter_range(bars, key)
            provider = fx.get("provider") or "fixture"
        else:
            from app.ingest.fixtures import HK_FIXTURE_MARKET

            hk = HK_FIXTURE_MARKET.get(sym)
            if hk and hk.get("close"):
                wrapped = attach_synthetic_history(dict(hk), sym)
                bars = _filter_range(list(wrapped.get("price_history") or []), key)
                provider = "fixture_hk"
    points = [normalize_bar(b) for b in (bars or [])]
    points = [p for p in points if p]
    as_of = points[-1]["date"] if points else date.today().isoformat()
    return {
        "symbol": sym,
        "range": key,
        "as_of": as_of,
        "currency": currency,
        "market": market,
        "provider": provider,
        "points": points,
    }


def _filter_range(bars: list[dict[str, Any]], range_key: str) -> list[dict[str, Any]]:
    if not bars:
        return []
    if range_key == "max":
        return bars
    days = RANGE_DAYS.get(range_key, RANGE_DAYS["2y"])
    last = bars[-1].get("date") or date.today().isoformat()
    try:
        end = date.fromisoformat(str(last)[:10])
    except ValueError:
        end = date.today()
    start = end - timedelta(days=days)
    return [b for b in bars if str(b.get("date") or "")[:10] >= start.isoformat()]


def _ashare_bars(symbol: str, range_key: str) -> tuple[list[dict[str, Any]], str | None]:
    try:
        import akshare as ak
    except ImportError:
        return [], None
    code = symbol.split(".")[0]
    end = date.today()
    if range_key == "max":
        start = date(1990, 1, 1)
        period = "weekly"
    else:
        start = end - timedelta(days=RANGE_DAYS.get(range_key, 740))
        period = "weekly" if range_key in {"5y", "10y"} else "daily"
    try:
        df = ak.stock_zh_a_hist(
            symbol=code,
            period=period,
            start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"),
            adjust="qfq",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("stock_zh_a_hist quotes %s: %s", symbol, exc)
        return [], None
    bars = bars_from_ak_hist_df(df)
    return bars, "akshare_hist" if bars else None


def _yahoo_bars(symbol: str, range_key: str) -> tuple[list[dict[str, Any]], str | None]:
    ysym = yahoo_ticker(symbol)
    y_range, interval = YAHOO_RANGE.get(range_key, ("2y", "1d"))
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ysym}"
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(
                url,
                params={"range": y_range, "interval": interval, "includePrePost": "false"},
                headers={"User-Agent": "Mozilla/5.0 stock-analyst-research"},
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.debug("yahoo quotes %s: %s", ysym, exc)
        return [], None
    _close, _shares, bars = bars_from_yahoo_chart(payload)
    return bars, "yfinance" if bars else None
