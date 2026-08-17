"""Hong Kong provider — Eastmoney/AkShare financials, Yahoo quotes."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from app.config import get_settings
from app.ingest.adapters.akshare_hk import fetch_akshare_hk_financial
from app.ingest.adapters.yfinance_fin import fetch_yfinance_financial
from app.ingest.adapters.yfinance_mkt import fetch_yfinance_market
from app.ingest.adapters.price_history import attach_synthetic_history
from app.ingest.fixtures import HK_FIXTURE_MARKET, HK_FIXTURE_STATEMENTS, KNOWN_COMPANIES, normalize_symbol
from app.ingest.tickers import currency_of

logger = logging.getLogger(__name__)


def load_hk_company_bundle(
    symbol: str,
    use_fixture: bool = False,
    allow_fixture_fallback: bool | None = None,
) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    if not sym.endswith(".HK"):
        raise ValueError(f"not an HK symbol: {sym}")
    settings = get_settings()
    want_fixture = use_fixture or settings.use_fixture_data
    fallback = settings.allow_fixture_fallback if allow_fixture_fallback is None else allow_fixture_fallback
    if not want_fixture:
        attempts: list[dict[str, Any]] = []
        for name, fn in (
            ("akshare_em_hk", fetch_akshare_hk_financial),
            ("yfinance", fetch_yfinance_financial),
        ):
            try:
                live = fn(sym)
            except Exception as exc:  # noqa: BLE001
                logger.warning("HK financial %s %s: %s", name, sym, exc)
                attempts.append({"name": name, "ok": False, "error": str(exc)[:200]})
                continue
            if live and live.get("statements"):
                live = dict(live)
                live["provider_attempts"] = attempts + [{"name": name, "ok": True}]
                live.setdefault("currency", "HKD")
                meta = dict(live.get("meta") or {})
                meta["market"] = "HK"
                meta["currency"] = "HKD"
                if not meta.get("name") or meta.get("name") == sym.split(".")[0]:
                    known = KNOWN_COMPANIES.get(sym)
                    if known:
                        meta["name"] = known["name"]
                live["meta"] = meta
                return live
            attempts.append({"name": name, "ok": False, "error": "empty_or_insufficient"})

        if not fallback:
            detail = "; ".join(f"{a['name']}={a.get('error')}" for a in attempts)
            raise ValueError(f"DATA_INSUFFICIENT: live fetch failed for {sym} ({detail})")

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
        "meta": {**meta, "market": "HK", "currency": "HKD"},
        "as_of": date.today().isoformat(),
        "sources": ["fixture_hk"],
        "statements": [dict(s) for s in stmts],
        "missing_fields": [],
        "provider": "fixture_hk",
        "currency": "HKD",
        "provider_attempts": [{"name": "fixture_hk", "ok": True}],
    }


def load_hk_market_bundle(
    symbol: str,
    use_fixture: bool = False,
    allow_fixture_fallback: bool | None = None,
) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    settings = get_settings()
    want_fixture = use_fixture or settings.use_fixture_data
    fallback = settings.allow_fixture_fallback if allow_fixture_fallback is None else allow_fixture_fallback
    if not want_fixture:
        live = None
        try:
            live = fetch_yfinance_market(sym)
        except Exception as exc:  # noqa: BLE001
            logger.warning("HK yfinance market %s: %s", sym, exc)
        if live and live.get("close") is not None:
            live = dict(live)
            live["currency"] = currency_of(sym)
            live["provider_attempts"] = [{"name": "yfinance", "ok": True}]
            return live
        if not fallback:
            from app.ingest.adapters.canonical import empty_market_shell

            shell = empty_market_shell()
            shell["provider_attempts"] = [{"name": "yfinance", "ok": False, "error": "empty_or_no_close"}]
            return shell

    m = HK_FIXTURE_MARKET.get(sym)
    if not m:
        from app.ingest.adapters.canonical import empty_market_shell

        return empty_market_shell()
    return attach_synthetic_history(
        {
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
            "currency": "HKD",
            "provider_attempts": [{"name": "fixture_hk", "ok": True}],
        },
        sym,
    )
