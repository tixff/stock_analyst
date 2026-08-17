"""US provider — SEC XBRL financials + Yahoo quotes."""

from __future__ import annotations

import logging
from typing import Any

from app.config import get_settings
from app.ingest.adapters.sec_edgar import fetch_sec_financial
from app.ingest.adapters.yfinance_fin import fetch_yfinance_financial
from app.ingest.adapters.yfinance_mkt import fetch_yfinance_market
from app.ingest.fixtures import normalize_symbol
from app.ingest.tickers import currency_of

logger = logging.getLogger(__name__)


def load_us_company_bundle(
    symbol: str,
    use_fixture: bool = False,
    allow_fixture_fallback: bool | None = None,
) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    if not sym.endswith(".US"):
        raise ValueError(f"not a US symbol: {sym}")
    settings = get_settings()
    _ = allow_fixture_fallback
    if use_fixture or settings.use_fixture_data:
        raise ValueError(f"DATA_INSUFFICIENT: no US fixture for {sym}")

    attempts: list[dict[str, Any]] = []
    incomplete: tuple[str, dict[str, Any]] | None = None
    for name, fn in (("sec_edgar", fetch_sec_financial), ("yfinance", fetch_yfinance_financial)):
        try:
            live = fn(sym)
        except Exception as exc:  # noqa: BLE001
            logger.warning("US financial %s %s: %s", name, sym, exc)
            attempts.append({"name": name, "ok": False, "error": str(exc)[:200]})
            continue
        if not live or not live.get("statements"):
            attempts.append({"name": name, "ok": False, "error": "empty_or_insufficient"})
            continue
        live = dict(live)
        live.setdefault("currency", "USD")
        meta = dict(live.get("meta") or {})
        meta["market"] = "US"
        meta["currency"] = "USD"
        live["meta"] = meta
        if not live.get("missing_fields"):
            live["provider_attempts"] = attempts + [{"name": name, "ok": True}]
            return live
        if incomplete is None:
            incomplete = (name, live)
        miss = ",".join(live.get("missing_fields") or [])
        attempts.append({"name": name, "ok": False, "error": f"missing:{miss}"[:200]})

    if incomplete is not None:
        name, live = incomplete
        live["provider_attempts"] = attempts + [{"name": name, "ok": True, "degraded": True}]
        return live

    detail = "; ".join(f"{a['name']}={a.get('error')}" for a in attempts)
    raise ValueError(f"DATA_INSUFFICIENT: live fetch failed for {sym} ({detail})")


def load_us_market_bundle(
    symbol: str,
    use_fixture: bool = False,
    allow_fixture_fallback: bool | None = None,
) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    settings = get_settings()
    _ = allow_fixture_fallback
    if use_fixture or settings.use_fixture_data:
        from app.ingest.adapters.canonical import empty_market_shell

        return empty_market_shell()
    live = None
    try:
        live = fetch_yfinance_market(sym)
    except Exception as exc:  # noqa: BLE001
        logger.warning("US yfinance market %s: %s", sym, exc)
    if live and live.get("close") is not None:
        live = dict(live)
        live["currency"] = currency_of(sym)
        live["provider_attempts"] = [{"name": "yfinance", "ok": True}]
        return live
    from app.ingest.adapters.canonical import empty_market_shell

    shell = empty_market_shell()
    shell["provider_attempts"] = [{"name": "yfinance", "ok": False, "error": "empty_or_no_close"}]
    return shell
