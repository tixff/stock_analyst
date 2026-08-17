"""Fixture financial data for offline / golden demos (贵州茅台-like stylized numbers)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any


KNOWN_COMPANIES: dict[str, dict[str, Any]] = {
    "600519.SH": {
        "name": "贵州茅台",
        "exchange": "SH",
        "industry": "白酒",
        "industry_code": "baijiu",
        "list_status": "L",
        "is_financial": False,
    },
    "000858.SZ": {
        "name": "五粮液",
        "exchange": "SZ",
        "industry": "白酒",
        "industry_code": "baijiu",
        "list_status": "L",
        "is_financial": False,
    },
    "000568.SZ": {
        "name": "泸州老窖",
        "exchange": "SZ",
        "industry": "白酒",
        "industry_code": "baijiu",
        "list_status": "L",
        "is_financial": False,
    },
    "002304.SZ": {
        "name": "洋河股份",
        "exchange": "SZ",
        "industry": "白酒",
        "industry_code": "baijiu",
        "list_status": "L",
        "is_financial": False,
    },
    "601318.SH": {
        "name": "中国平安",
        "exchange": "SH",
        "industry": "保险",
        "industry_code": "insurance",
        "list_status": "L",
        "is_financial": True,
    },
    "603288.SH": {
        "name": "海天味业",
        "exchange": "SH",
        "industry": "调味发酵品",
        "industry_code": "condiment",
        "list_status": "L",
        "is_financial": False,
    },
    "600872.SH": {
        "name": "中炬高新",
        "exchange": "SH",
        "industry": "调味发酵品",
        "industry_code": "condiment",
        "list_status": "L",
        "is_financial": False,
    },
    "603027.SH": {
        "name": "千禾味业",
        "exchange": "SH",
        "industry": "调味发酵品",
        "industry_code": "condiment",
        "list_status": "L",
        "is_financial": False,
    },
    "600305.SH": {
        "name": "恒顺醋业",
        "exchange": "SH",
        "industry": "调味发酵品",
        "industry_code": "condiment",
        "list_status": "L",
        "is_financial": False,
    },
    "603317.SH": {
        "name": "天味食品",
        "exchange": "SH",
        "industry": "调味发酵品",
        "industry_code": "condiment",
        "list_status": "L",
        "is_financial": False,
    },
    "002507.SZ": {
        "name": "涪陵榨菜",
        "exchange": "SZ",
        "industry": "调味发酵品",
        "industry_code": "condiment",
        "list_status": "L",
        "is_financial": False,
    },
    "603696.SH": {
        "name": "安记食品",
        "exchange": "SH",
        "industry": "调味发酵品",
        "industry_code": "condiment",
        "list_status": "L",
        "is_financial": False,
    },
    "00700.HK": {
        "name": "腾讯控股",
        "exchange": "HK",
        "industry": "互联网",
        "industry_code": "hk_internet",
        "list_status": "L",
        "is_financial": False,
        "market": "HK",
    },
    "09988.HK": {
        "name": "阿里巴巴-W",
        "exchange": "HK",
        "industry": "互联网",
        "industry_code": "hk_internet",
        "list_status": "L",
        "is_financial": False,
        "market": "HK",
    },
    "03690.HK": {
        "name": "美团-W",
        "exchange": "HK",
        "industry": "互联网",
        "industry_code": "hk_internet",
        "list_status": "L",
        "is_financial": False,
        "market": "HK",
    },
    "09999.HK": {
        "name": "网易-S",
        "exchange": "HK",
        "industry": "互联网",
        "industry_code": "hk_internet",
        "list_status": "L",
        "is_financial": False,
        "market": "HK",
    },
    "NTES.US": {
        "name": "网易",
        "exchange": "US",
        "industry": "互联网",
        "industry_code": "us_internet",
        "list_status": "L",
        "is_financial": False,
        "market": "US",
    },
    "AAPL.US": {
        "name": "Apple",
        "exchange": "US",
        "industry": "消费电子",
        "industry_code": "us_tech_hw",
        "list_status": "L",
        "is_financial": False,
        "market": "US",
    },
    "MSFT.US": {
        "name": "Microsoft",
        "exchange": "US",
        "industry": "软件",
        "industry_code": "us_tech_sw",
        "list_status": "L",
        "is_financial": False,
        "market": "US",
    },
    "NVDA.US": {
        "name": "NVIDIA",
        "exchange": "US",
        "industry": "半导体",
        "industry_code": "us_semis",
        "list_status": "L",
        "is_financial": False,
        "market": "US",
    },
    "GOOGL.US": {
        "name": "Alphabet",
        "exchange": "US",
        "industry": "互联网",
        "industry_code": "us_internet",
        "list_status": "L",
        "is_financial": False,
        "market": "US",
    },
    "AMZN.US": {
        "name": "Amazon",
        "exchange": "US",
        "industry": "互联网",
        "industry_code": "us_internet",
        "list_status": "L",
        "is_financial": False,
        "market": "US",
    },
}


# Chinese / English names that listed short names don't contain (Yahoo rejects CJK search).
NAME_ALIASES: dict[str, list[str]] = {
    "网易": ["09999.HK", "NTES.US"],
    "netease": ["09999.HK", "NTES.US"],
    "京东": ["09618.HK", "JD.US"],
    "jd": ["09618.HK", "JD.US"],
    "百度": ["09888.HK", "BIDU.US"],
    "baidu": ["09888.HK", "BIDU.US"],
    "快手": ["01024.HK"],
    "哔哩哔哩": ["09626.HK", "BILI.US"],
    "b站": ["09626.HK", "BILI.US"],
    "bilibili": ["09626.HK", "BILI.US"],
}


# Stylized but internally consistent annual statements (万元 scale → use yuan)
FIXTURE_STATEMENTS: dict[str, list[dict[str, Any]]] = {
    "600519.SH": [
        {
            "fiscal_year": 2020,
            "revenue": 97_993_000_000,
            "operating_cost": 8_100_000_000,
            "operating_profit": 64_000_000_000,
            "net_profit_parent": 46_697_000_000,
            "ocf": 51_670_000_000,
            "capex": 2_500_000_000,
            "total_assets": 214_000_000_000,
            "total_liabilities": 45_000_000_000,
            "interest_bearing_debt": 0,
            "cash": 130_000_000_000,
            "equity_parent": 160_000_000_000,
            "current_assets": 180_000_000_000,
            "current_liabilities": 35_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
        },
        {
            "fiscal_year": 2021,
            "revenue": 109_462_000_000,
            "operating_cost": 9_000_000_000,
            "operating_profit": 72_000_000_000,
            "net_profit_parent": 52_460_000_000,
            "ocf": 64_030_000_000,
            "capex": 3_000_000_000,
            "total_assets": 255_000_000_000,
            "total_liabilities": 52_000_000_000,
            "interest_bearing_debt": 0,
            "cash": 150_000_000_000,
            "equity_parent": 190_000_000_000,
            "current_assets": 210_000_000_000,
            "current_liabilities": 40_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
        },
        {
            "fiscal_year": 2022,
            "revenue": 127_560_000_000,
            "operating_cost": 10_500_000_000,
            "operating_profit": 83_000_000_000,
            "net_profit_parent": 62_716_000_000,
            "ocf": 36_690_000_000,
            "capex": 3_500_000_000,
            "total_assets": 273_000_000_000,
            "total_liabilities": 55_000_000_000,
            "interest_bearing_debt": 0,
            "cash": 155_000_000_000,
            "equity_parent": 210_000_000_000,
            "current_assets": 225_000_000_000,
            "current_liabilities": 42_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
        },
        {
            "fiscal_year": 2023,
            "revenue": 150_560_000_000,
            "operating_cost": 12_000_000_000,
            "operating_profit": 97_000_000_000,
            "net_profit_parent": 74_734_000_000,
            "ocf": 66_640_000_000,
            "capex": 4_000_000_000,
            "total_assets": 298_000_000_000,
            "total_liabilities": 58_000_000_000,
            "interest_bearing_debt": 0,
            "cash": 165_000_000_000,
            "equity_parent": 230_000_000_000,
            "current_assets": 245_000_000_000,
            "current_liabilities": 45_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
        },
        {
            "fiscal_year": 2024,
            "revenue": 174_144_000_000,
            "operating_cost": 13_800_000_000,
            "operating_profit": 112_000_000_000,
            "net_profit_parent": 86_228_000_000,
            "ocf": 80_000_000_000,
            "capex": 4_500_000_000,
            "total_assets": 330_000_000_000,
            "total_liabilities": 62_000_000_000,
            "interest_bearing_debt": 0,
            "cash": 180_000_000_000,
            "equity_parent": 255_000_000_000,
            "current_assets": 270_000_000_000,
            "current_liabilities": 48_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
        },
    ],
    "000858.SZ": [
        {
            "fiscal_year": y,
            "revenue": 50_000_000_000 * (1.08 ** (y - 2020)),
            "operating_cost": 15_000_000_000 * (1.06 ** (y - 2020)),
            "operating_profit": 25_000_000_000 * (1.07 ** (y - 2020)),
            "net_profit_parent": 20_000_000_000 * (1.07 ** (y - 2020)),
            "ocf": 22_000_000_000 * (1.06 ** (y - 2020)),
            "capex": 2_000_000_000,
            "total_assets": 120_000_000_000 * (1.05 ** (y - 2020)),
            "total_liabilities": 30_000_000_000,
            "interest_bearing_debt": 5_000_000_000,
            "cash": 40_000_000_000,
            "equity_parent": 80_000_000_000 * (1.06 ** (y - 2020)),
            "current_assets": 70_000_000_000,
            "current_liabilities": 25_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
        }
        for y in range(2020, 2025)
    ],
    "000568.SZ": [
        {
            "fiscal_year": y,
            "revenue": 25_000_000_000 * (1.09 ** (y - 2020)),
            "operating_cost": 8_000_000_000 * (1.05 ** (y - 2020)),
            "operating_profit": 12_000_000_000 * (1.08 ** (y - 2020)),
            "net_profit_parent": 10_000_000_000 * (1.08 ** (y - 2020)),
            "ocf": 11_000_000_000 * (1.07 ** (y - 2020)),
            "capex": 1_200_000_000,
            "total_assets": 60_000_000_000 * (1.05 ** (y - 2020)),
            "total_liabilities": 18_000_000_000,
            "interest_bearing_debt": 2_000_000_000,
            "cash": 20_000_000_000,
            "equity_parent": 40_000_000_000 * (1.06 ** (y - 2020)),
            "current_assets": 35_000_000_000,
            "current_liabilities": 14_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
        }
        for y in range(2020, 2025)
    ],
    "002304.SZ": [
        {
            "fiscal_year": y,
            "revenue": 30_000_000_000 * (1.05 ** (y - 2020)),
            "operating_cost": 12_000_000_000 * (1.04 ** (y - 2020)),
            "operating_profit": 12_000_000_000 * (1.04 ** (y - 2020)),
            "net_profit_parent": 9_000_000_000 * (1.04 ** (y - 2020)),
            "ocf": 9_500_000_000 * (1.03 ** (y - 2020)),
            "capex": 1_500_000_000,
            "total_assets": 70_000_000_000 * (1.04 ** (y - 2020)),
            "total_liabilities": 22_000_000_000,
            "interest_bearing_debt": 3_000_000_000,
            "cash": 15_000_000_000,
            "equity_parent": 45_000_000_000 * (1.04 ** (y - 2020)),
            "current_assets": 40_000_000_000,
            "current_liabilities": 18_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
        }
        for y in range(2020, 2025)
    ],
}

# HK demo (stylized HKD figures)
HK_FIXTURE_STATEMENTS: dict[str, list[dict[str, Any]]] = {
    "00700.HK": [
        {
            "fiscal_year": y,
            "revenue": 480_000_000_000 * (1.08 ** (y - 2020)),
            "operating_cost": 240_000_000_000 * (1.07 ** (y - 2020)),
            "operating_profit": 120_000_000_000 * (1.09 ** (y - 2020)),
            "net_profit_parent": 100_000_000_000 * (1.08 ** (y - 2020)),
            "ocf": 130_000_000_000 * (1.07 ** (y - 2020)),
            "capex": 30_000_000_000,
            "total_assets": 1_500_000_000_000 * (1.06 ** (y - 2020)),
            "total_liabilities": 600_000_000_000,
            "interest_bearing_debt": 200_000_000_000,
            "cash": 250_000_000_000,
            "equity_parent": 800_000_000_000 * (1.07 ** (y - 2020)),
            "current_assets": 400_000_000_000,
            "current_liabilities": 300_000_000_000,
            "short_term_debt": 0,
            "depreciation": 1_200_000_000,
            "depreciation": 20_000_000_000,
        }
        for y in range(2020, 2025)
    ],
}

HK_FIXTURE_MARKET: dict[str, dict[str, Any]] = {
    "00700.HK": {
        "as_of": date.today().isoformat(),
        "close": 380.0,
        "pe_ttm": 22.0,
        "pb": 3.5,
        "eps": 17.0,
        "bps": 110.0,
        "market_cap": 3.6e12,
        "total_shares": 9.5e9,
        "pe_history": [{"date": f"{y}-12-31", "value": v} for y, v in [
            (2019, 35.0), (2020, 40.0), (2021, 28.0), (2022, 20.0), (2023, 18.0), (2024, 22.0)
        ]],
        "pb_history": [{"date": f"{y}-12-31", "value": v} for y, v in [
            (2019, 6.0), (2020, 7.0), (2021, 5.0), (2022, 3.2), (2023, 3.0), (2024, 3.5)
        ]],
    },
}


REQUIRED_FIELDS = [
    "revenue",
    "operating_cost",
    "operating_profit",
    "net_profit_parent",
    "ocf",
    "capex",
    "total_assets",
    "total_liabilities",
    "equity_parent",
]


_SMART_QUOTES = dict.fromkeys(map(ord, "‘’‚‛“”„‟'`´′″"), None)
_EDGE_PUNCT = re.compile(r"^[\s\.,;:!?，。、；：！？（）()【】\[\]<>《》]+|[\s\.,;:!?，。、；：！？（）()【】\[\]<>《》]+$")


def _clean_symbol_text(raw: str) -> str:
    """Strip copy-paste quotes / surrounding punctuation; keep ticker characters."""
    s = unicodedata.normalize("NFKC", (raw or "")).translate(_SMART_QUOTES).strip()
    s = _EDGE_PUNCT.sub("", s).strip()
    return s


def _ascii_letters(s: str) -> str:
    return "".join(ch for ch in s if "A" <= ch <= "Z")


def _known_name_symbol(query: str) -> str | None:
    """Map a company name to a known symbol; avoid treating names as US tickers."""
    q = query.strip()
    if len(q) < 2:
        return None
    ql = q.lower()
    exact: list[str] = []
    contains: list[str] = []
    for sym, meta in KNOWN_COMPANIES.items():
        name = str(meta.get("name") or "").strip()
        if not name:
            continue
        nl = name.lower()
        if nl == ql:
            exact.append(sym)
        elif not q.isascii() and q in name:
            contains.append(sym)
        elif q.isascii() and len(ql) >= 4 and ql in nl:
            contains.append(sym)
    if len(exact) == 1:
        return exact[0]
    if not exact and len(contains) == 1:
        return contains[0]
    return None


def normalize_symbol(raw: str) -> str:
    q = _clean_symbol_text(raw)
    s = q.upper().replace(" ", "")
    if s.endswith(".HK"):
        code = "".join(ch for ch in s[:-3] if ch.isdigit()).zfill(5)[-5:]
        return f"{code}.HK"
    if s.endswith((".SH", ".SZ", ".BJ", ".US")):
        return s
    digits = "".join(ch for ch in s if ch.isdigit())
    ascii_letters = _ascii_letters(s)
    if len(digits) == 6 and not ascii_letters:
        if digits.startswith(("5", "6", "9")):
            return f"{digits}.SH"
        if digits.startswith(("4", "8")):
            return f"{digits}.BJ"
        return f"{digits}.SZ"
    if digits and not ascii_letters and 1 <= len(digits) <= 5:
        return f"{digits.zfill(5)}.HK"
    alias = NAME_ALIASES.get(q.lower()) or NAME_ALIASES.get(q)
    if alias:
        return alias[0]
    named = _known_name_symbol(q)
    if named:
        return named
    if ascii_letters and not digits and 1 <= len(ascii_letters) <= 5 and ascii_letters == s:
        return f"{ascii_letters}.US"
    if "-" in s and ascii_letters and 1 <= len(s) <= 8:
        return f"{s}.US"
    return s


def search_companies(q: str) -> list[dict[str, Any]]:
    q = q.strip()
    if not q:
        return []
    hits: list[dict[str, Any]] = []
    nq = normalize_symbol(q)
    for sym, meta in KNOWN_COMPANIES.items():
        if (
            q in sym
            or q in meta["name"]
            or nq == sym
            or q.replace(".SH", "").replace(".SZ", "") in sym
        ):
            hits.append({"symbol": sym, **meta})
    return hits


def fixture_bundle(symbol: str) -> dict[str, Any] | None:
    sym = normalize_symbol(symbol)
    meta = KNOWN_COMPANIES.get(sym)
    statements = FIXTURE_STATEMENTS.get(sym)
    if not meta or not statements:
        return None
    missing: list[str] = []
    return {
        "symbol": sym,
        "meta": meta,
        "as_of": date.today().isoformat(),
        "sources": ["fixture"],
        "statements": statements,
        "missing_fields": missing,
        "provider": "fixture",
    }
