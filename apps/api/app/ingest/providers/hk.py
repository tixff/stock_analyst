"""Hong Kong thin provider — fixture-first with optional live later."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from app.ingest.fixtures import HK_FIXTURE_MARKET, HK_FIXTURE_STATEMENTS, KNOWN_COMPANIES, normalize_symbol

logger = logging.getLogger(__name__)


def load_hk_company_bundle(symbol: str, use_fixture: bool = False) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    if not sym.endswith(".HK"):
        raise ValueError(f"not an HK symbol: {sym}")
    meta = KNOWN_COMPANIES.get(sym) or {
        "name": sym,
        "exchange": "HK",
        "industry": None,
        "list_status": "L",
        "is_financial": False,
        "market": "HK",
    }
    stmts = HK_FIXTURE_STATEMENTS.get(sym)
    if not stmts:
        raise ValueError(f"DATA_INSUFFICIENT: no HK fixture for {sym}")
    return {
        "symbol": sym,
        "meta": {**meta, "market": "HK"},
        "as_of": date.today().isoformat(),
        "sources": ["fixture_hk"],
        "statements": [dict(s) for s in stmts],
        "missing_fields": [],
        "provider": "fixture_hk",
    }


def load_hk_market_bundle(symbol: str, use_fixture: bool = False) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    m = HK_FIXTURE_MARKET.get(sym)
    if not m:
        return {
            "symbol": sym,
            "as_of": date.today().isoformat(),
            "close": None,
            "pe_ttm": None,
            "pb": None,
            "eps": None,
            "bps": None,
            "market_cap": None,
            "total_shares": None,
            "pe_history": [],
            "pb_history": [],
            "missing_fields": ["close", "pe_history"],
            "sources": [],
            "provider": "none",
        }
    return {
        "symbol": sym,
        "as_of": m.get("as_of") or date.today().isoformat(),
        "close": m.get("close"),
        "pe_ttm": m.get("pe_ttm"),
        "pb": m.get("pb"),
        "eps": m.get("eps"),
        "bps": m.get("bps"),
        "market_cap": m.get("market_cap"),
        "total_shares": m.get("total_shares"),
        "pe_history": list(m.get("pe_history") or []),
        "pb_history": list(m.get("pb_history") or []),
        "missing_fields": [],
        "sources": ["fixture_hk"],
        "provider": "fixture_hk",
    }
