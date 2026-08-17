"""Market data ingest facade (+ fixture) over provider failover chain."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.ingest.adapters.chain import load_market_bundle as chain_load_market
from app.ingest.adapters.price_history import attach_synthetic_history
from app.ingest.fixtures import normalize_symbol

FIXTURE_MARKET: dict[str, dict[str, Any]] = {
    "600519.SH": {
        "close": 1420.0,
        "pe_ttm": 28.5,
        "pb": 8.2,
        "eps": 49.8,
        "bps": 173.2,
        "market_cap": 1.78e12,
        "total_shares": 1.256e9,
        "pe_history": [
            {"date": f"{y}-12-31", "value": v}
            for y, v in [
                (2019, 35.0),
                (2020, 48.0),
                (2021, 52.0),
                (2022, 38.0),
                (2023, 32.0),
                (2024, 30.0),
                (2025, 28.5),
            ]
        ],
        "pb_history": [
            {"date": f"{y}-12-31", "value": v}
            for y, v in [
                (2019, 10.0),
                (2020, 14.0),
                (2021, 15.0),
                (2022, 11.0),
                (2023, 9.5),
                (2024, 8.8),
                (2025, 8.2),
            ]
        ],
    },
}


def fixture_market(symbol: str) -> dict[str, Any] | None:
    sym = normalize_symbol(symbol)
    base = FIXTURE_MARKET.get(sym)
    if not base:
        return None
    return attach_synthetic_history(
        {
            **base,
            "as_of": date.today().isoformat(),
            "provider": "fixture",
            "sources": ["fixture"],
            "missing_fields": [],
        },
        sym,
    )


def fetch_akshare_market(symbol: str) -> dict[str, Any] | None:
    from app.ingest.adapters.akshare_market_em import fetch_akshare_market_em

    return fetch_akshare_market_em(symbol)


def load_market_bundle(
    symbol: str,
    use_fixture: bool = False,
    *,
    allow_fixture_fallback: bool = True,
) -> dict[str, Any]:
    return chain_load_market(
        symbol,
        use_fixture=use_fixture,
        allow_fixture_fallback=allow_fixture_fallback,
    )
