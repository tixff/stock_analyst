"""Configurable multi-provider failover for financial + market bundles."""

from __future__ import annotations

import logging
from typing import Any, Callable

from app.ingest.adapters.akshare_em import fetch_akshare_em
from app.ingest.adapters.akshare_market_em import fetch_akshare_market_em
from app.ingest.adapters.akshare_market_hist import fetch_akshare_market_hist
from app.ingest.adapters.akshare_sina import fetch_akshare_sina
from app.ingest.adapters.canonical import empty_market_shell, parse_chain
from app.ingest.adapters.tushare_fin import fetch_tushare_financial
from app.ingest.adapters.tushare_mkt import fetch_tushare_market
from app.config import get_settings
from app.ingest.fixtures import fixture_bundle, normalize_symbol

logger = logging.getLogger(__name__)

Attempt = dict[str, Any]


def _attempt(name: str, ok: bool, error: str | None = None) -> Attempt:
    return {"name": name, "ok": ok, "error": error}


def _attach_attempts(bundle: dict[str, Any], attempts: list[Attempt]) -> dict[str, Any]:
    out = dict(bundle)
    out["provider_attempts"] = attempts
    return out


def load_financial_bundle(
    symbol: str,
    *,
    use_fixture: bool = False,
    allow_fixture_fallback: bool = True,
    chain: list[str] | None = None,
    tushare_token: str | None = None,
    fetchers: dict[str, Callable[..., dict[str, Any] | None]] | None = None,
) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    settings = get_settings()
    token = tushare_token if tushare_token is not None else settings.tushare_token
    names = chain if chain is not None else parse_chain(settings.financial_provider_chain)

    if use_fixture:
        bundle = fixture_bundle(sym)
        if bundle:
            return _attach_attempts(bundle, [_attempt("fixture", True)])
        raise ValueError(f"No fixture for symbol {sym}")

    attempts: list[Attempt] = []

    default_fetchers: dict[str, Callable[[], dict[str, Any] | None]] = {
        "akshare_sina": lambda: fetch_akshare_sina(sym),
        "akshare_em": lambda: fetch_akshare_em(sym),
        "tushare": lambda: fetch_tushare_financial(sym, token),
    }
    if fetchers:
        # allow tests to inject callables keyed by name: (symbol) -> bundle|None
        for k, fn in fetchers.items():
            default_fetchers[k] = (lambda f=fn: f(sym))

    for name in names:
        if name not in default_fetchers:
            attempts.append(_attempt(name, False, "unknown_provider"))
            continue
        if name == "tushare" and not token:
            attempts.append(_attempt(name, False, "skipped_no_token"))
            continue
        try:
            live = default_fetchers[name]()
        except Exception as exc:  # noqa: BLE001
            logger.warning("financial provider %s error for %s: %s", name, sym, exc)
            attempts.append(_attempt(name, False, str(exc)[:200]))
            continue
        if live and live.get("statements"):
            attempts.append(_attempt(name, True))
            return _attach_attempts(live, attempts)
        attempts.append(_attempt(name, False, "empty_or_insufficient"))

    if allow_fixture_fallback:
        bundle = fixture_bundle(sym)
        if bundle:
            logger.warning("financial fallback to fixture for %s", sym)
            bundle = dict(bundle)
            bundle["sources"] = ["fixture_fallback"]
            bundle["provider"] = "fixture_fallback"
            attempts.append(_attempt("fixture_fallback", True))
            return _attach_attempts(bundle, attempts)
        attempts.append(_attempt("fixture_fallback", False, "no_fixture"))

    detail = "; ".join(f"{a['name']}={a.get('error') or ('ok' if a['ok'] else 'fail')}" for a in attempts)
    raise ValueError(f"DATA_INSUFFICIENT: live fetch failed for {sym} ({detail})")


def load_market_bundle(
    symbol: str,
    *,
    use_fixture: bool = False,
    allow_fixture_fallback: bool = True,
    chain: list[str] | None = None,
    tushare_token: str | None = None,
    fetchers: dict[str, Callable[..., dict[str, Any] | None]] | None = None,
) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    settings = get_settings()
    token = tushare_token if tushare_token is not None else settings.tushare_token
    names = chain if chain is not None else parse_chain(settings.market_provider_chain)

    if use_fixture:
        from app.ingest.market import fixture_market

        m = fixture_market(sym)
        if m:
            return _attach_attempts(m, [_attempt("fixture", True)])
        raise ValueError(f"No market fixture for {sym}")

    attempts: list[Attempt] = []

    default_fetchers: dict[str, Callable[[], dict[str, Any] | None]] = {
        "akshare_em": lambda: fetch_akshare_market_em(sym),
        "akshare_hist": lambda: fetch_akshare_market_hist(sym),
        "tushare": lambda: fetch_tushare_market(sym, token),
    }
    if fetchers:
        for k, fn in fetchers.items():
            default_fetchers[k] = (lambda f=fn: f(sym))

    for name in names:
        if name not in default_fetchers:
            attempts.append(_attempt(name, False, "unknown_provider"))
            continue
        if name == "tushare" and not token:
            attempts.append(_attempt(name, False, "skipped_no_token"))
            continue
        try:
            live = default_fetchers[name]()
        except Exception as exc:  # noqa: BLE001
            logger.warning("market provider %s error for %s: %s", name, sym, exc)
            attempts.append(_attempt(name, False, str(exc)[:200]))
            continue
        if live and live.get("close") is not None:
            attempts.append(_attempt(name, True))
            return _attach_attempts(live, attempts)
        attempts.append(_attempt(name, False, "empty_or_no_close"))

    if allow_fixture_fallback:
        from app.ingest.market import fixture_market

        m = fixture_market(sym)
        if m:
            logger.warning("market fallback to fixture for %s", sym)
            m = dict(m)
            m["sources"] = ["fixture_fallback"]
            m["provider"] = "fixture_fallback"
            attempts.append(_attempt("fixture_fallback", True))
            return _attach_attempts(m, attempts)
        attempts.append(_attempt("fixture_fallback", False, "no_fixture"))

    shell = empty_market_shell()
    shell["provider_attempts"] = attempts
    return shell
