"""Company financial bundle loaders (facade over provider failover chain)."""

from __future__ import annotations

from typing import Any

from app.ingest.adapters.akshare_sina import fetch_akshare_sina
from app.ingest.adapters.chain import load_financial_bundle
from app.ingest.fixtures import normalize_symbol

# Backward-compatible alias used by documents / cninfo / peers
__all__ = [
    "normalize_symbol",
    "fetch_akshare_bundle",
    "load_company_bundle",
]


def fetch_akshare_bundle(symbol: str) -> dict[str, Any] | None:
    """Legacy name — Sina path only."""
    return fetch_akshare_sina(symbol)


def load_company_bundle(
    symbol: str,
    use_fixture: bool = False,
    *,
    allow_fixture_fallback: bool = True,
) -> dict[str, Any]:
    return load_financial_bundle(
        symbol,
        use_fixture=use_fixture,
        allow_fixture_fallback=allow_fixture_fallback,
    )
