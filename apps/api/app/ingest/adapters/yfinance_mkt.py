"""Yahoo Finance quotes / valuation snapshot — HK/US."""

from __future__ import annotations

import logging
import threading
from datetime import date
from typing import Any

import httpx

from app.ingest.adapters.canonical import to_float
from app.ingest.adapters.price_history import bars_from_yahoo_chart
from app.ingest.fixtures import normalize_symbol
from app.ingest.tickers import yahoo_ticker

logger = logging.getLogger(__name__)

_YAHOO_UA = {"User-Agent": "Mozilla/5.0 stock-analyst-research"}
_CRUMB_LOCK = threading.Lock()
_CRUMB: str | None = None
_CRUMB_COOKIES: httpx.Cookies | None = None


def _yahoo_crumb_client() -> tuple[httpx.Client, str]:
    """Yahoo quoteSummary requires a session crumb; chart JSON does not."""
    global _CRUMB, _CRUMB_COOKIES
    with _CRUMB_LOCK:
        client = httpx.Client(timeout=20.0, follow_redirects=True, headers=_YAHOO_UA)
        if _CRUMB and _CRUMB_COOKIES is not None:
            client.cookies.update(_CRUMB_COOKIES)
            return client, _CRUMB
        client.get("https://fc.yahoo.com")
        resp = client.get("https://query1.finance.yahoo.com/v1/test/getcrumb")
        resp.raise_for_status()
        crumb = (resp.text or "").strip()
        if not crumb or "<" in crumb:
            raise RuntimeError("yahoo crumb empty")
        _CRUMB = crumb
        _CRUMB_COOKIES = httpx.Cookies()
        _CRUMB_COOKIES.update(client.cookies)
        return client, crumb


def _chart_quote(ysym: str) -> dict[str, Any] | None:
    """Yahoo chart JSON: last price + 2y daily bars (one request)."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ysym}"
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(
                url,
                params={"range": "2y", "interval": "1d", "includePrePost": "false"},
                headers=_YAHOO_UA,
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.debug("yahoo chart %s: %s", ysym, exc)
        return None
    try:
        close, shares, bars = bars_from_yahoo_chart(payload)
        if close is None:
            return None
        as_of = bars[-1]["date"] if bars else date.today().isoformat()
        result = ((payload.get("chart") or {}).get("result") or [None])[0] or {}
        meta = result.get("meta") or {}
        return {
            "close": close,
            "shares": shares or to_float(meta.get("sharesOutstanding")),
            "price_history": bars,
            "as_of": as_of,
            "pe": to_float(meta.get("trailingPE")),
            "eps": to_float(meta.get("epsTrailingTwelveMonths") or meta.get("trailingEps")),
            "pb": to_float(meta.get("priceToBook")),
        }
    except Exception as exc:  # noqa: BLE001
        logger.debug("yahoo chart parse %s: %s", ysym, exc)
        return None


def _raw_number(block: dict[str, Any] | None, *keys: str) -> float | None:
    if not block:
        return None
    for key in keys:
        node = block.get(key)
        if isinstance(node, dict):
            val = to_float(node.get("raw"))
        else:
            val = to_float(node)
        if val is not None:
            return val
    return None


def stats_from_quote_summary(payload: dict[str, Any]) -> dict[str, Any]:
    """Parse Yahoo quoteSummary JSON (no network)."""
    result = ((payload.get("quoteSummary") or {}).get("result") or [None])[0] or {}
    ks = result.get("defaultKeyStatistics") or {}
    fd = result.get("financialData") or {}
    sd = result.get("summaryDetail") or {}
    return {
        "pe": _raw_number(sd, "trailingPE") or _raw_number(ks, "trailingPE", "forwardPE"),
        "pb": _raw_number(sd, "priceToBook") or _raw_number(ks, "priceToBook"),
        "eps": _raw_number(ks, "trailingEps") or _raw_number(sd, "trailingEps"),
        "bps": _raw_number(ks, "bookValue"),
        "shares": _raw_number(ks, "sharesOutstanding"),
        "market_cap": _raw_number(sd, "marketCap") or _raw_number(fd, "marketCap"),
    }


def _quote_stats(ysym: str) -> dict[str, Any]:
    url = f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{ysym}"
    client = None
    try:
        client, crumb = _yahoo_crumb_client()
        resp = client.get(
            url,
            params={"modules": "defaultKeyStatistics,financialData,summaryDetail", "crumb": crumb},
        )
        if resp.status_code in {401, 403}:
            global _CRUMB, _CRUMB_COOKIES
            with _CRUMB_LOCK:
                _CRUMB = None
                _CRUMB_COOKIES = None
            client.close()
            client, crumb = _yahoo_crumb_client()
            resp = client.get(
                url,
                params={"modules": "defaultKeyStatistics,financialData,summaryDetail", "crumb": crumb},
            )
        resp.raise_for_status()
        return stats_from_quote_summary(resp.json())
    except Exception as exc:  # noqa: BLE001
        logger.debug("yahoo quoteSummary %s: %s", ysym, exc)
        return {}
    finally:
        if client is not None:
            client.close()


def fetch_yfinance_market(symbol: str) -> dict[str, Any] | None:
    try:
        import yfinance as yf
    except ImportError:
        yf = None  # type: ignore[assignment]
    ysym = yahoo_ticker(symbol)
    close = pe = pb = eps = bps = market_cap = shares = None
    price_history: list[dict[str, Any]] = []
    as_of = date.today().isoformat()
    chart = _chart_quote(ysym)
    if chart:
        close = chart["close"]
        shares = chart.get("shares")
        price_history = list(chart.get("price_history") or [])
        as_of = str(chart.get("as_of") or as_of)
        pe = chart.get("pe")
        pb = chart.get("pb")
        eps = chart.get("eps")
    stats = _quote_stats(ysym) if close is not None else {}
    pe = pe or stats.get("pe")
    pb = pb or stats.get("pb")
    eps = eps or stats.get("eps")
    bps = stats.get("bps")
    market_cap = stats.get("market_cap")
    shares = shares or stats.get("shares")
    need_info = yf is not None and (close is None or pe is None or shares is None or eps is None)
    if need_info:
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
            market_cap = market_cap or to_float(info.get("marketCap"))
            shares = shares or to_float(info.get("sharesOutstanding"))
            pe = pe or to_float(info.get("trailingPE") or info.get("forwardPE"))
            pb = pb or to_float(info.get("priceToBook"))
            eps = eps or to_float(info.get("trailingEps"))
            bps = bps or to_float(info.get("bookValue"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("yfinance market %s: %s", ysym, exc)

    if close is None:
        return None
    if pe is None and eps is not None and eps > 0:
        cand = float(close) / float(eps)
        if 1 <= cand <= 80:
            pe = cand
    if market_cap is None and shares is not None and close is not None:
        market_cap = float(shares) * float(close)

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
        "as_of": as_of,
        "close": close,
        "pe_ttm": pe,
        "pb": pb,
        "eps": eps,
        "bps": bps,
        "market_cap": market_cap,
        "total_shares": shares,
        "pe_history": pe_history,
        "pb_history": pb_history,
        "price_history": price_history,
        "provider": "yfinance",
        "sources": ["yfinance"],
        "missing_fields": missing,
    }


def empty_if_none(symbol: str) -> dict[str, Any]:
    from app.ingest.adapters.canonical import empty_market_shell

    _ = normalize_symbol(symbol)
    return empty_market_shell()
