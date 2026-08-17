"""Market ticker helpers: Yahoo / SEC / currency."""

from __future__ import annotations

from app.ingest.fixtures import normalize_symbol


def market_of(symbol: str) -> str:
    sym = normalize_symbol(symbol)
    if sym.endswith(".HK"):
        return "HK"
    if sym.endswith(".US"):
        return "US"
    if sym.endswith((".SH", ".SZ", ".BJ")):
        return "A"
    return "A"


def currency_of(symbol: str) -> str:
    m = market_of(symbol)
    if m == "HK":
        return "HKD"
    if m == "US":
        return "USD"
    return "CNY"


def yahoo_ticker(symbol: str) -> str:
    """Internal 00700.HK / AAPL.US → Yahoo 0700.HK / AAPL."""
    sym = normalize_symbol(symbol)
    if sym.endswith(".US"):
        return sym[:-3]
    if sym.endswith(".HK"):
        code = "".join(ch for ch in sym[:-3] if ch.isdigit()).lstrip("0") or "0"
        return f"{code.zfill(4)}.HK"
    if sym.endswith(".SH"):
        return f"{sym.split('.')[0]}.SS"
    if sym.endswith(".SZ"):
        return f"{sym.split('.')[0]}.SZ"
    return sym


def money_prefix(market: str | None, currency: str | None = None) -> str:
    cur = (currency or "").upper()
    m = (market or "").upper()
    if cur == "USD" or m == "US":
        return "$"
    if cur == "HKD" or m == "HK":
        return "HK$"
    return "¥"
