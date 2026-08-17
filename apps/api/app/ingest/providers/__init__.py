"""Market provider registry (M5)."""

from __future__ import annotations

from typing import Any

from app.ingest.fixtures import normalize_symbol
from app.ingest.market import load_market_bundle as ashare_market
from app.ingest.provider import load_company_bundle as ashare_company
from app.ingest.providers.hk import load_hk_company_bundle, load_hk_market_bundle
from app.ingest.providers.us import load_us_company_bundle, load_us_market_bundle
from app.ingest.tickers import market_of


class UnsupportedMarketError(ValueError):
    def __init__(self, symbol: str, market: str):
        self.symbol = symbol
        self.market = market
        super().__init__(f"UNSUPPORTED_MARKET: {market} not supported for {symbol}")


def detect_market(symbol: str) -> str:
    return market_of(symbol)


def load_bundles(
    symbol: str,
    *,
    use_fixture: bool,
    allow_fixture_fallback: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    sym = normalize_symbol(symbol)
    market = detect_market(sym)
    if market == "US":
        company = load_us_company_bundle(
            sym, use_fixture=use_fixture, allow_fixture_fallback=allow_fixture_fallback
        )
        market_b = load_us_market_bundle(
            sym, use_fixture=use_fixture, allow_fixture_fallback=allow_fixture_fallback
        )
        return company, market_b
    if market == "HK":
        company = load_hk_company_bundle(
            sym, use_fixture=use_fixture, allow_fixture_fallback=allow_fixture_fallback
        )
        market_b = load_hk_market_bundle(
            sym, use_fixture=use_fixture, allow_fixture_fallback=allow_fixture_fallback
        )
        return company, market_b
    return (
        ashare_company(sym, use_fixture=use_fixture, allow_fixture_fallback=allow_fixture_fallback),
        ashare_market(sym, use_fixture=use_fixture, allow_fixture_fallback=allow_fixture_fallback),
    )
