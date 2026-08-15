"""Unit tests for provider failover chain (mocked; no network)."""

from __future__ import annotations

import pytest

from app.config import get_settings
from app.ingest.adapters.chain import load_financial_bundle, load_market_bundle


def _fin_ok(provider: str = "akshare_em"):
    def _fn(_sym: str):
        return {
            "symbol": "600519.SH",
            "meta": {"name": "贵州茅台", "exchange": "SH", "is_financial": False},
            "as_of": "2026-08-15",
            "sources": [provider],
            "statements": [
                {"fiscal_year": y, "revenue": 1e9, "operating_cost": 1e8, "operating_profit": 5e8,
                 "net_profit_parent": 4e8, "ocf": 5e8, "capex": 1e7, "total_assets": 2e9,
                 "total_liabilities": 5e8, "equity_parent": 1.5e9}
                for y in (2022, 2023, 2024)
            ],
            "missing_fields": [],
            "provider": provider,
        }

    return _fn


def _fin_fail(_sym: str):
    return None


def _mkt_ok(provider: str = "akshare_em"):
    def _fn(_sym: str):
        return {
            "as_of": "2026-08-15",
            "close": 1400.0,
            "pe_ttm": 28.0,
            "pb": 8.0,
            "eps": 50.0,
            "bps": 175.0,
            "market_cap": 1e12,
            "total_shares": 1e9,
            "pe_history": [{"date": f"{y}-12-31", "value": 30.0} for y in range(2019, 2026)],
            "pb_history": [{"date": f"{y}-12-31", "value": 9.0} for y in range(2019, 2026)],
            "provider": provider,
            "sources": [provider],
            "missing_fields": [],
        }

    return _fn


@pytest.fixture(autouse=True)
def _clear_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_financial_failover_to_second_provider():
    bundle = load_financial_bundle(
        "600519",
        use_fixture=False,
        allow_fixture_fallback=False,
        chain=["akshare_sina", "akshare_em", "tushare"],
        tushare_token="",
        fetchers={
            "akshare_sina": _fin_fail,
            "akshare_em": _fin_ok("akshare_em"),
            "tushare": _fin_fail,
        },
    )
    assert bundle["provider"] == "akshare_em"
    attempts = bundle["provider_attempts"]
    assert attempts[0] == {"name": "akshare_sina", "ok": False, "error": "empty_or_insufficient"}
    assert attempts[1]["ok"] is True
    assert attempts[1]["name"] == "akshare_em"
    # tushare not attempted after success
    assert not any(a["name"] == "tushare" for a in attempts)


def test_tushare_skipped_without_token():
    with pytest.raises(ValueError, match="DATA_INSUFFICIENT") as ei:
        load_financial_bundle(
            "600519",
            use_fixture=False,
            allow_fixture_fallback=False,
            chain=["tushare", "akshare_sina"],
            tushare_token="",
            fetchers={
                "tushare": _fin_ok("tushare"),
                "akshare_sina": _fin_fail,
            },
        )
    assert "skipped_no_token" in str(ei.value)


def test_tushare_used_with_token_when_first():
    bundle = load_financial_bundle(
        "600519",
        use_fixture=False,
        allow_fixture_fallback=False,
        chain=["tushare"],
        tushare_token="dummy",
        fetchers={"tushare": _fin_ok("tushare")},
    )
    assert bundle["provider"] == "tushare"
    assert bundle["provider_attempts"][0]["ok"] is True


def test_fixture_fallback_when_allowed():
    bundle = load_financial_bundle(
        "600519",
        use_fixture=False,
        allow_fixture_fallback=True,
        chain=["akshare_sina"],
        tushare_token="",
        fetchers={"akshare_sina": _fin_fail},
    )
    assert bundle["provider"] == "fixture_fallback"
    assert any(a["name"] == "fixture_fallback" and a["ok"] for a in bundle["provider_attempts"])


def test_no_fixture_raises_when_disabled():
    with pytest.raises(ValueError, match="DATA_INSUFFICIENT"):
        load_financial_bundle(
            "600519",
            use_fixture=False,
            allow_fixture_fallback=False,
            chain=["akshare_sina"],
            tushare_token="",
            fetchers={"akshare_sina": _fin_fail},
        )


def test_market_failover_and_empty_shell():
    m = load_market_bundle(
        "600519",
        use_fixture=False,
        allow_fixture_fallback=False,
        chain=["akshare_em", "akshare_hist"],
        tushare_token="",
        fetchers={
            "akshare_em": lambda _s: None,
            "akshare_hist": _mkt_ok("akshare_hist"),
        },
    )
    assert m["provider"] == "akshare_hist"
    assert m["close"] == 1400.0

    empty = load_market_bundle(
        "600519",
        use_fixture=False,
        allow_fixture_fallback=False,
        chain=["akshare_em"],
        tushare_token="",
        fetchers={"akshare_em": lambda _s: None},
    )
    assert empty["close"] is None
    assert empty["provider"] is None
    assert empty["provider_attempts"]
