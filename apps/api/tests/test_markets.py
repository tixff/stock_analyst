"""HK/US symbol routing and SEC statement mapping (no network)."""

from __future__ import annotations

import pytest

from app.ingest.adapters.sec_edgar import statements_from_companyfacts
from app.ingest.adapters.yfinance_fin import statements_from_yahoo_frames
from app.ingest.fixtures import normalize_symbol
from app.ingest.providers import detect_market
from app.ingest.tickers import currency_of, yahoo_ticker


def test_normalize_us_and_hk():
    assert normalize_symbol("AAPL") == "AAPL.US"
    assert normalize_symbol("aapl.us") == "AAPL.US"
    assert normalize_symbol("00700.HK") == "00700.HK"
    assert normalize_symbol("0700.HK") == "00700.HK"
    assert normalize_symbol("700") == "00700.HK"
    assert normalize_symbol("600519") == "600519.SH"
    assert normalize_symbol("000333") == "000333.SZ"
    assert normalize_symbol("apple") == "AAPL.US"
    assert normalize_symbol("Apple") == "AAPL.US"
    assert normalize_symbol("apple\u2018") == "AAPL.US"
    assert normalize_symbol("腾讯") == "00700.HK"
    assert normalize_symbol("网易") == "09999.HK"
    assert normalize_symbol("IBM") == "IBM.US"


def test_detect_market_and_yahoo_ticker():
    assert detect_market("AAPL") == "US"
    assert detect_market("00700.HK") == "HK"
    assert detect_market("600519.SH") == "A"
    assert yahoo_ticker("AAPL.US") == "AAPL"
    assert yahoo_ticker("00700.HK") == "0700.HK"
    assert currency_of("AAPL") == "USD"
    assert currency_of("00700.HK") == "HKD"


def test_sec_companyfacts_mapping():
    facts = {
        "entityName": "Apple Inc.",
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {"fy": 2022, "fp": "FY", "form": "10-K", "val": 394328000000},
                            {"fy": 2023, "fp": "FY", "form": "10-K", "val": 383285000000},
                            {"fy": 2024, "fp": "FY", "form": "10-K", "val": 391035000000},
                            {"fy": 2024, "fp": "Q2", "form": "10-Q", "val": 1},
                        ]
                    }
                },
                "NetIncomeLoss": {
                    "units": {"USD": [{"fy": y, "fp": "FY", "form": "10-K", "val": 100 + y} for y in (2022, 2023, 2024)]}
                },
                "OperatingIncomeLoss": {
                    "units": {"USD": [{"fy": y, "fp": "FY", "form": "10-K", "val": 50} for y in (2022, 2023, 2024)]}
                },
                "Assets": {
                    "units": {"USD": [{"fy": y, "fp": "FY", "form": "10-K", "val": 350} for y in (2022, 2023, 2024)]}
                },
                "Liabilities": {
                    "units": {"USD": [{"fy": y, "fp": "FY", "form": "10-K", "val": 200} for y in (2022, 2023, 2024)]}
                },
                "StockholdersEquity": {
                    "units": {"USD": [{"fy": y, "fp": "FY", "form": "10-K", "val": 150} for y in (2022, 2023, 2024)]}
                },
                "NetCashProvidedByUsedInOperatingActivities": {
                    "units": {"USD": [{"fy": y, "fp": "FY", "form": "10-K", "val": 110} for y in (2022, 2023, 2024)]}
                },
                "PaymentsToAcquirePropertyPlantAndEquipment": {
                    "units": {"USD": [{"fy": y, "fp": "FY", "form": "10-K", "val": 10} for y in (2022, 2023, 2024)]}
                },
            }
        },
    }
    stmts = statements_from_companyfacts(facts)
    years = {s["fiscal_year"]: s for s in stmts}
    assert 2024 in years
    assert years[2024]["revenue"] == 391035000000
    assert years[2024]["net_profit_parent"] == 2124
    assert years[2024]["capex"] == 10
    assert 1 not in {s["revenue"] for s in stmts}  # quarterly ignored


def test_yahoo_frames_mapping():
    pd = pytest.importorskip("pandas")

    cols = [pd.Timestamp("2022-12-31"), pd.Timestamp("2023-12-31"), pd.Timestamp("2024-12-31")]
    income = pd.DataFrame(
        {
            cols[0]: [100.0, 40.0, 30.0, 20.0],
            cols[1]: [110.0, 42.0, 32.0, 22.0],
            cols[2]: [120.0, 44.0, 34.0, 24.0],
        },
        index=["Total Revenue", "Cost Of Revenue", "Operating Income", "Net Income"],
    )
    balance = pd.DataFrame(
        {
            cols[0]: [500.0, 200.0, 300.0],
            cols[1]: [520.0, 210.0, 310.0],
            cols[2]: [540.0, 220.0, 320.0],
        },
        index=["Total Assets", "Total Liabilities Net Minority Interest", "Stockholders Equity"],
    )
    cashflow = pd.DataFrame(
        {
            cols[0]: [40.0, -8.0],
            cols[1]: [42.0, -9.0],
            cols[2]: [44.0, -10.0],
        },
        index=["Operating Cash Flow", "Capital Expenditure"],
    )
    stmts = statements_from_yahoo_frames(income, balance, cashflow)
    by = {s["fiscal_year"]: s for s in stmts}
    assert by[2024]["revenue"] == 120.0
    assert by[2024]["ocf"] == 44.0
    assert by[2024]["capex"] == 10.0
    assert by[2024]["equity_parent"] == 320.0


def test_em_hk_mapping():
    pd = pytest.importorskip("pandas")
    from app.ingest.adapters.akshare_hk import statements_from_em_hk

    income = pd.DataFrame(
        {
            "REPORT_DATE": ["2024-12-31", "2024-12-31", "2023-12-31", "2023-12-31", "2022-12-31"],
            "DATE_TYPE_CODE": ["001"] * 5,
            "STD_ITEM_NAME": ["营业额", "股东应占溢利", "营业额", "股东应占溢利", "营业额"],
            "AMOUNT": [100.0, 20.0, 90.0, 18.0, 80.0],
        }
    )
    balance = pd.DataFrame(
        {
            "REPORT_DATE": ["2024-12-31", "2023-12-31", "2022-12-31"],
            "DATE_TYPE_CODE": ["001"] * 3,
            "STD_ITEM_NAME": ["总资产", "总资产", "总资产"],
            "AMOUNT": [500.0, 480.0, 460.0],
        }
    )
    cashflow = pd.DataFrame(
        {
            "REPORT_DATE": ["2024-12-31", "2024-12-31"],
            "DATE_TYPE_CODE": ["001", "001"],
            "STD_ITEM_NAME": ["经营业务现金净额", "购建固定资产"],
            "AMOUNT": [30.0, -12.0],
        }
    )
    stmts = statements_from_em_hk(income, balance, cashflow)
    by = {s["fiscal_year"]: s for s in stmts}
    assert by[2024]["revenue"] == 100.0
    assert by[2024]["net_profit_parent"] == 20.0
    assert by[2024]["ocf"] == 30.0
    assert by[2024]["capex"] == 12.0
    assert by[2024]["total_assets"] == 500.0


def test_finalize_drops_incomplete_years():
    from app.ingest.adapters.canonical import finalize_financial

    stmts = [
        {"fiscal_year": 2016, "revenue": None, "operating_cost": 1, "operating_profit": 1, "net_profit_parent": 1, "ocf": None, "capex": 1, "total_assets": 1, "total_liabilities": 1, "equity_parent": 1},
        {"fiscal_year": 2022, "revenue": 10, "operating_cost": 1, "operating_profit": 1, "net_profit_parent": 2, "ocf": 3, "capex": 1, "total_assets": 9, "total_liabilities": 4, "equity_parent": 5},
        {"fiscal_year": 2023, "revenue": 11, "operating_cost": 1, "operating_profit": 1, "net_profit_parent": 2, "ocf": 3, "capex": 1, "total_assets": 9, "total_liabilities": 4, "equity_parent": 5},
        {"fiscal_year": 2024, "revenue": 12, "operating_cost": 1, "operating_profit": 1, "net_profit_parent": 2, "ocf": 3, "capex": 1, "total_assets": 9, "total_liabilities": 4, "equity_parent": 5},
    ]
    out = finalize_financial("AAPL.US", stmts, provider="sec_edgar", sources=["t"], currency="USD")
    assert out is not None
    years = [s["fiscal_year"] for s in out["statements"]]
    assert 2016 not in years
    assert years == [2022, 2023, 2024]
    assert out["missing_fields"] == []


def test_hk_us_peers_stay_same_market():
    from app.ingest.industry import peers_for

    hk = peers_for("00700.HK", limit=8, allow_live=False)
    assert hk[0] == "00700.HK"
    assert "09988.HK" in hk
    assert all(p.endswith(".HK") for p in hk)

    us = peers_for("AAPL.US", limit=8, allow_live=False)
    assert us[0] == "AAPL.US"
    assert "HPQ.US" in us or "DELL.US" in us
    assert all(p.endswith(".US") for p in us)
    assert "01810.HK" not in us


def test_search_finds_us_and_hk(monkeypatch):
    from app.ingest import universe as u

    monkeypatch.setattr(u, "get_universe", lambda force_refresh=False: list(u._SEED_EXTRA))
    aapl = u.search_universe("AAPL")
    assert aapl and aapl[0]["symbol"] == "AAPL.US"
    tencent = u.search_universe("腾讯")
    assert any(x["symbol"] == "00700.HK" for x in tencent)
    by_code = u.search_universe("700")
    assert any(x["symbol"] == "00700.HK" for x in by_code)
    apple = u.search_universe("apple\u2018")
    assert apple and apple[0]["symbol"] == "AAPL.US"
    assert all(x["symbol"] != "APPLE.US" for x in apple)
    ibm = u.search_universe("IBM")
    assert ibm and ibm[0]["symbol"] == "IBM.US"
    netease = u.search_universe("网易")
    assert any(x["symbol"] == "09999.HK" for x in netease)
    assert any(x["symbol"] == "NTES.US" for x in netease)
    assert netease[0]["symbol"] in {"09999.HK", "NTES.US"}


def test_price_bars_downsample_and_yahoo_parse():
    from app.ingest.adapters.price_history import (
        bars_from_yahoo_chart,
        downsample_bars,
        synthetic_price_history,
    )
    from app.ingest.market import fixture_market

    bars = [{"date": f"2024-01-{(i % 28) + 1:02d}", "close": float(i)} for i in range(800)]
    slim = downsample_bars(bars, 100)
    assert len(slim) <= 100
    assert slim[0]["close"] == 0
    assert slim[-1]["close"] == 799

    payload = {
        "chart": {
            "result": [
                {
                    "meta": {
                        "regularMarketPrice": 12.5,
                        "sharesOutstanding": 1000,
                        "gmtoffset": 0,
                    },
                    "timestamp": [1704067200, 1704153600, 1704240000],
                    "indicators": {
                        "quote": [
                            {
                                "close": [10.0, 11.0, 12.5],
                                "open": [9.5, 10.5, 11.5],
                                "high": [10.2, 11.4, 12.8],
                                "low": [9.4, 10.4, 11.4],
                                "volume": [1e6, 1.1e6, 1.2e6],
                            }
                        ]
                    },
                }
            ]
        }
    }
    close, shares, parsed = bars_from_yahoo_chart(payload)
    assert close == 12.5
    assert shares == 1000
    assert len(parsed) == 3
    assert parsed[-1]["close"] == 12.5
    assert parsed[0]["open"] == 9.5

    syn = synthetic_price_history(100.0, as_of="2026-08-17", seed=1)
    assert len(syn) >= 200
    assert syn[-1]["close"] == 100.0
    assert syn[0]["date"] < syn[-1]["date"]

    fx = fixture_market("600519.SH")
    assert fx is not None
    assert len(fx.get("price_history") or []) >= 200
    assert fx["price_history"][-1]["close"] == fx["close"]


def test_quotes_falls_back_to_fixture(monkeypatch):
    from app.ingest import quotes as q

    monkeypatch.setattr(q, "_ashare_bars", lambda *_a, **_k: ([], None))
    monkeypatch.setattr(q, "_yahoo_bars", lambda *_a, **_k: ([], None))
    out = q.fetch_price_quotes("600519.SH", "1y")
    assert out["points"]
    assert out["points"][-1]["close"] == 1420.0
    assert out["provider"] == "fixture"


def _fy_usd(tag: str, rows: list[dict]) -> dict:
    return {tag: {"units": {"USD": rows}}}


def test_sec_companyfacts_uses_period_end_and_merges_ni_tags():
    """ADR 20-F: comparatives share filing fy; NetIncomeLoss often stops while ProfitLoss continues."""
    facts = {
        "entityName": "NetEase, Inc.",
        "facts": {
            "us-gaap": {
                **_fy_usd(
                    "RevenueFromContractWithCustomerExcludingAssessedTax",
                    [
                        {"fy": 2025, "fp": "FY", "form": "20-F", "end": "2023-12-31", "filed": "2026-04-15", "val": 100},
                        {"fy": 2025, "fp": "FY", "form": "20-F", "end": "2024-12-31", "filed": "2026-04-15", "val": 110},
                        {"fy": 2025, "fp": "FY", "form": "20-F", "end": "2025-12-31", "filed": "2026-04-15", "val": 120},
                    ],
                ),
                **_fy_usd(
                    "NetIncomeLoss",
                    [{"fy": 2016, "fp": "FY", "form": "20-F", "end": "2016-12-31", "filed": "2017-04-21", "val": 9}],
                ),
                **_fy_usd(
                    "ProfitLoss",
                    [
                        {"fy": 2025, "fp": "FY", "form": "20-F", "end": "2023-12-31", "filed": "2026-04-15", "val": 20},
                        {"fy": 2025, "fp": "FY", "form": "20-F", "end": "2024-12-31", "filed": "2026-04-15", "val": 22},
                        {"fy": 2025, "fp": "FY", "form": "20-F", "end": "2025-12-31", "filed": "2026-04-15", "val": 24},
                    ],
                ),
                **_fy_usd(
                    "OperatingIncomeLoss",
                    [{"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 15} for y in (2023, 2024, 2025)],
                ),
                **_fy_usd(
                    "CostOfGoodsAndServicesSold",
                    [{"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 40} for y in (2023, 2024, 2025)],
                ),
                **_fy_usd(
                    "Assets",
                    [{"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 300} for y in (2023, 2024, 2025)],
                ),
                **_fy_usd(
                    "Liabilities",
                    [{"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 100} for y in (2023, 2024, 2025)],
                ),
                **_fy_usd(
                    "StockholdersEquity",
                    [{"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 200} for y in (2023, 2024, 2025)],
                ),
                **_fy_usd(
                    "NetCashProvidedByUsedInOperatingActivities",
                    [{"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 30} for y in (2023, 2024, 2025)],
                ),
                **_fy_usd(
                    "PaymentsToAcquirePropertyPlantAndEquipment",
                    [{"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 5} for y in (2023, 2024, 2025)],
                ),
                **_fy_usd(
                    "EarningsPerShareDiluted",
                    [{"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 1.0 + (y - 2023) * 0.1} for y in (2023, 2024, 2025)],
                ),
            }
        },
    }
    # EPS unit is USD/shares in live EDGAR; mapping also accepts keys containing USD
    facts["facts"]["us-gaap"]["EarningsPerShareDiluted"] = {
        "units": {
            "USD/shares": [
                {"fy": y, "fp": "FY", "form": "20-F", "end": f"{y}-12-31", "val": 1.0 + (y - 2023) * 0.1}
                for y in (2023, 2024, 2025)
            ]
        }
    }
    stmts = statements_from_companyfacts(facts)
    years = {s["fiscal_year"]: s for s in stmts}
    assert set(years) >= {2016, 2023, 2024, 2025}
    assert years[2016]["net_profit_parent"] == 9
    assert years[2025]["net_profit_parent"] == 24
    assert years[2024]["net_profit_parent"] == 22
    assert years[2023]["revenue"] == 100
    assert years[2025]["revenue"] == 120
    # comparatives must not collapse onto the filing fy only
    assert years[2025]["revenue"] != years[2024]["revenue"]


def test_yahoo_quote_summary_stats():
    from app.ingest.adapters.yfinance_mkt import stats_from_quote_summary

    payload = {
        "quoteSummary": {
            "result": [
                {
                    "defaultKeyStatistics": {
                        "trailingEps": {"raw": 7.5},
                        "bookValue": {"raw": 20.0},
                        "sharesOutstanding": {"raw": 1.2e9},
                    },
                    "summaryDetail": {"trailingPE": {"raw": 18.4}, "priceToBook": {"raw": 6.2}, "marketCap": {"raw": 90e9}},
                    "financialData": {},
                }
            ]
        }
    }
    stats = stats_from_quote_summary(payload)
    assert stats["pe"] == 18.4
    assert stats["pb"] == 6.2
    assert stats["eps"] == 7.5
    assert stats["shares"] == 1.2e9


def test_enrich_market_builds_pe_history_from_annual_eps():
    from app.ingest.adapters.canonical import enrich_market_from_financials

    market = {
        "close": 120.0,
        "eps": None,
        "pe_ttm": None,
        "pe_history": [],
        "missing_fields": ["pe_ttm", "pe_history"],
        "price_history": [
            {"date": "2023-12-29", "close": 90.0},
            {"date": "2024-12-31", "close": 100.0},
            {"date": "2025-12-30", "close": 110.0},
        ],
        "as_of": "2026-08-17",
    }
    bundle = {
        "statements": [
            {"fiscal_year": 2023, "eps": 10.0},
            {"fiscal_year": 2024, "eps": 10.0},
            {"fiscal_year": 2025, "eps": 10.0},
        ]
    }
    enrich_market_from_financials(market, bundle)
    assert market["eps"] == 10.0
    assert market["pe_ttm"] == 12.0
    assert [round(p["value"]) for p in market["pe_history"]] == [9, 10, 11]
    assert "pe_ttm" not in market["missing_fields"]
    assert "pe_history" not in market["missing_fields"]


def test_enrich_market_skips_adr_ordinary_share_eps():
    from app.ingest.adapters.canonical import enrich_market_from_financials

    market = {
        "close": 125.12,
        "eps": None,
        "pe_ttm": 17.5,
        "pe_history": [{"date": "2026-08-17", "value": 17.5}],
        "missing_fields": ["pe_history"],
        "price_history": [{"date": "2025-12-31", "close": 120.0}],
        "as_of": "2026-08-17",
    }
    bundle = {"statements": [{"fiscal_year": 2025, "eps": 1.5}]}
    enrich_market_from_financials(market, bundle)
    assert market["eps"] is None
    assert market["pe_ttm"] == 17.5
    assert len(market["pe_history"]) == 1
    assert market["pe_history"][0]["value"] == 17.5


def test_enrich_market_pe_from_ni_and_listed_shares():
    from app.ingest.adapters.canonical import enrich_market_from_financials

    market = {
        "close": 125.12,
        "eps": None,
        "pe_ttm": None,
        "total_shares": 640_250_196.0,
        "pe_history": [],
        "missing_fields": ["pe_ttm", "pe_history"],
        "price_history": [],
        "as_of": "2026-08-17",
    }
    bundle = {"statements": [{"fiscal_year": 2025, "eps": 1.5, "net_profit_parent": 4_827_586_000.0}]}
    enrich_market_from_financials(market, bundle)
    assert market["pe_ttm"] is not None
    assert 12 <= market["pe_ttm"] <= 20
    assert "pe_ttm" not in market["missing_fields"]


def test_enrich_market_pe_history_from_ttm_eps():
    from app.ingest.adapters.canonical import enrich_market_from_financials

    market = {
        "close": 80.0,
        "eps": 4.0,
        "pe_ttm": 20.0,
        "pe_history": [{"date": "2026-08-17", "value": 20.0}],
        "missing_fields": ["pe_history"],
        "price_history": [
            {"date": "2025-06-30", "close": 60.0},
            {"date": "2025-07-31", "close": 70.0},
            {"date": "2025-08-29", "close": 80.0},
        ],
        "as_of": "2026-08-17",
    }
    enrich_market_from_financials(market, {"statements": []})
    assert len(market["pe_history"]) >= 3
    assert "pe_history" not in market["missing_fields"]


def test_index_snapshot_from_yahoo_chart():
    from app.ingest.indices import snapshot_from_yahoo_chart

    payload = {
        "chart": {
            "result": [
                {
                    "meta": {
                        "regularMarketPrice": 5100.5,
                        "chartPreviousClose": 5000.0,
                        "gmtoffset": 0,
                    },
                    "timestamp": [1704067200, 1704153600],
                    "indicators": {"quote": [{"close": [5000.0, 5100.5]}]},
                }
            ]
        }
    }
    snap = snapshot_from_yahoo_chart(payload)
    assert snap is not None
    assert snap["last"] == 5100.5
    assert snap["prev_close"] == 5000.0
    assert snap["change_pct"] == pytest.approx(0.0201, rel=1e-3)
    assert snap["points"]
    assert snap["points"][-1]["close"] == 5100.5
    assert snap["points"][0]["close"] == 5000.0


def test_quote_ranges_include_10y_and_max():
    from app.ingest.adapters.price_history import RANGE_DAYS, YAHOO_RANGE
    from app.ingest.quotes import VALID_RANGES, _filter_range

    assert "10y" in RANGE_DAYS
    assert "max" in RANGE_DAYS
    assert "10y" in VALID_RANGES
    assert "max" in VALID_RANGES
    assert YAHOO_RANGE["10y"] == ("10y", "1wk")
    assert YAHOO_RANGE["max"] == ("max", "1mo")
    bars = [{"date": f"{y}-01-15", "close": float(y)} for y in range(2000, 2027)]
    assert len(_filter_range(bars, "max")) == len(bars)
    ten = _filter_range(bars, "10y")
    assert ten[0]["date"] >= "2015-01-01"
    assert ten[-1]["date"] == "2026-01-15"


def test_html_20f_extract_skips_scripts():
    from app.ingest.documents import extract_html_chunks

    html = b"""<html><head><script>ignore()</script></head>
    <body>
    <div>0001110646 ntes:ShareRepurchasePrograms2022Member dei:AdrMember 2025-01-01</div>
    <h1>Item 4. Information on the Company</h1>
    <p>NetEase 20-F. Revenue was strong across online games.</p>
    </body></html>"""
    chunks = extract_html_chunks(html)
    blob = " ".join(c["text"] for c in chunks)
    assert "NetEase 20-F" in blob
    assert "Revenue was strong" in blob
    assert "ignore()" not in blob
    assert "ShareRepurchasePrograms2022Member" not in blob


def test_prefer_document_keeps_successful_extract():
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.ingest.documents import _prefer_document

    failed = SimpleNamespace(
        id="a",
        extract_status="failed",
        excerpt=None,
        text_preview=None,
        created_at=datetime(2026, 4, 15, tzinfo=timezone.utc),
    )
    ok = SimpleNamespace(
        id="b",
        extract_status="ok",
        excerpt="Item 4",
        text_preview="Item 4",
        created_at=datetime(2026, 4, 16, tzinfo=timezone.utc),
    )
    assert _prefer_document([failed, ok]).id == "b"


def test_fred_dgs10_csv_monthly():
    from app.ingest.market_context import parse_fred_dgs10_csv

    csv = """DATE,DGS10
2024-01-02,4.00
2024-01-31,4.20
2024-02-15,4.30
2024-02-29,.
2024-03-01,4.10
"""
    rows = parse_fred_dgs10_csv(csv)
    assert [r["date"] for r in rows] == ["2024-01-31", "2024-02-15", "2024-03-01"]
    assert rows[0]["value"] == pytest.approx(0.042)
    assert rows[1]["value"] == pytest.approx(0.043)


def test_us_financial_prefers_complete_yahoo_over_sparse_sec(monkeypatch):
    from types import SimpleNamespace

    from app.ingest.providers import us as us_mod

    sparse = {
        "statements": [{"fiscal_year": 2024, "revenue": 1, "net_profit_parent": None}],
        "missing_fields": ["net_profit_parent"],
        "provider": "sec_edgar",
        "meta": {},
    }
    complete = {
        "statements": [
            {
                "fiscal_year": y,
                "revenue": 10,
                "operating_cost": 1,
                "operating_profit": 2,
                "net_profit_parent": 3,
                "ocf": 4,
                "capex": 1,
                "total_assets": 9,
                "total_liabilities": 4,
                "equity_parent": 5,
            }
            for y in (2022, 2023, 2024)
        ],
        "missing_fields": [],
        "provider": "yfinance",
        "meta": {},
    }
    monkeypatch.setattr(us_mod, "get_settings", lambda: SimpleNamespace(use_fixture_data=False))
    monkeypatch.setattr(us_mod, "fetch_sec_financial", lambda _s: sparse)
    monkeypatch.setattr(us_mod, "fetch_yfinance_financial", lambda _s: complete)
    out = us_mod.load_us_company_bundle("NTES.US")
    assert out["provider"] == "yfinance"
    assert out["missing_fields"] == []
    assert out["provider_attempts"][0]["ok"] is False

