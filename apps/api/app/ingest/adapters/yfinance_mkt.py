"""Yahoo Finance quotes / valuation snapshot — HK/US."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

import httpx

from app.ingest.adapters.canonical import to_float
from app.ingest.fixtures import normalize_symbol
from app.ingest.tickers import yahoo_ticker

logger = logging.getLogger(__name__)


def _chart_quote(ysym: str) -> dict[str, Any] | None:
    """Lightweight Yahoo chart JSON — avoids yfinance's extra history calls."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ysym}"
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(
                url,
                params={"range": "5d", "interval": "1d"},
                headers={"User-Agent": "Mozilla/5.0 stock-analyst-research"},
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.debug("yahoo chart %s: %s", ysym, exc)
        return None
    try:
        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not result:
            return None
        meta = result.get("meta") or {}
        close = to_float(meta.get("regularMarketPrice") or meta.get("previousClose"))
        if close is None:
            quotes = ((result.get("indicators") or {}).get("quote") or [{}])[0]
            closes = [c for c in (quotes.get("close") or []) if c is not None]
            if closes:
                close = to_float(closes[-1])
        if close is None:
            return None
        return {
            "close": close,
            "shares": to_float(meta.get("sharesOutstanding")),
        }
    except Exception as exc:  # noqa: BLE001
        logger.debug("yahoo chart parse %s: %s", ysym, exc)
        return None


def fetch_yfinance_market(symbol: str) -> dict[str, Any] | None:
    try:
        import yfinance as yf
    except ImportError:
        yf = None  # type: ignore[assignment]
    ysym = yahoo_ticker(symbol)
    close = pe = pb = eps = bps = market_cap = shares = None
    chart = _chart_quote(ysym)
    if chart:
        close = chart["close"]
        shares = chart.get("shares")
    if close is None and yf is not None:
        try:
            t = yf.Ticker(ysym)
            info: dict[str, Any] = {}
            try:
                info = t.info or {}
            except Exception as exc:  # noqa: BLE001
                logger.debug("yfinance info skip %s: %s", ysym, exc)
            if close is None:
                close = to_float(
                    info.get("currentPrice")
                    or info.get("regularMarketPrice")
                    or info.get("previousClose")
                    or info.get("regularMarketPreviousClose")
                )
            market_cap = to_float(info.get("marketCap"))
            shares = shares or to_float(info.get("sharesOutstanding"))
            pe = to_float(info.get("trailingPE") or info.get("forwardPE"))
            pb = to_float(info.get("priceToBook"))
            eps = to_float(info.get("trailingEps"))
            bps = to_float(info.get("bookValue"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("yfinance market %s: %s", ysym, exc)

    if close is None:
        return None

    pe_history: list[dict[str, Any]] = []
    pb_history: list[dict[str, Any]] = []
    if pe is not None:
        pe_history = [{"date": date.today().isoformat(), "value": pe}]
    if pb is not None:
        pb_history = [{"date": date.today().isoformat(), "value": pb}]

    missing: list[str] = []
    if pe is None:
        missing.append("pe_ttm")
    if not pe_history or len(pe_history) < 3:
        missing.append("pe_history")

    return {
        "as_of": date.today().isoformat(),
        "close": close,
        "pe_ttm": pe,
        "pb": pb,
        "eps": eps,
        "bps": bps,
        "market_cap": market_cap,
        "total_shares": shares,
        "pe_history": pe_history,
        "pb_history": pb_history,
        "provider": "yfinance",
        "sources": ["yfinance"],
        "missing_fields": missing,
    }


def empty_if_none(symbol: str) -> dict[str, Any]:
    from app.ingest.adapters.canonical import empty_market_shell

    _ = normalize_symbol(symbol)
    return empty_market_shell()
