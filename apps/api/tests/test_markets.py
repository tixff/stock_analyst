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
