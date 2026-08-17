"""AkShare Eastmoney HK annual statements → canonical bundle."""

from __future__ import annotations

import logging
from typing import Any

from app.ingest.adapters.canonical import finalize_financial, to_float
from app.ingest.fixtures import normalize_symbol

logger = logging.getLogger(__name__)

_INCOME_MAP = {
    "revenue": ("营业额", "营运收入"),
    "operating_cost": ("营运支出",),
    "operating_profit": ("经营溢利",),
    "net_profit_parent": ("股东应占溢利", "本公司拥有人应占溢利"),
    "eps": ("每股摊薄盈利", "每股基本盈利"),
}
_BALANCE_MAP = {
    "total_assets": ("总资产",),
    "total_liabilities": ("总负债",),
    "equity_parent": ("股东权益",),
    "cash": ("现金及等价物",),
    "current_assets": ("流动资产合计",),
    "current_liabilities": ("流动负债合计",),
}
_CASH_MAP = {
    "ocf": ("经营业务现金净额", "经营产生现金"),
    "capex": ("购建固定资产",),
    "depreciation": ("加:折旧及摊销",),
}


def _hk_code(symbol: str) -> str:
    sym = normalize_symbol(symbol)
    return "".join(ch for ch in sym.split(".")[0] if ch.isdigit()).zfill(5)


def _year_maps(df) -> dict[int, dict[str, float]]:
    out: dict[int, dict[str, float]] = {}
    if df is None or getattr(df, "empty", True):
        return out
    cols = {str(c): c for c in df.columns}
    date_col = cols.get("REPORT_DATE") or cols.get("STD_REPORT_DATE")
    name_col = cols.get("STD_ITEM_NAME")
    amt_col = cols.get("AMOUNT")
    type_col = cols.get("DATE_TYPE_CODE")
    if not date_col or not name_col or not amt_col:
        return out
    for _, row in df.iterrows():
        if type_col is not None:
            code = str(row[type_col] or "")
            if code and code not in ("001", "1", "年度"):
                continue
        raw_date = str(row[date_col] or "")
        digits = "".join(ch for ch in raw_date if ch.isdigit())
        if len(digits) < 4:
            continue
        year = int(digits[:4])
        name = str(row[name_col] or "").strip()
        val = to_float(row[amt_col])
        if not name or val is None:
            continue
        out.setdefault(year, {})[name] = val
    return out


def _pick(items: dict[str, float], names: tuple[str, ...]) -> float | None:
    for n in names:
        if n in items:
            return items[n]
    return None


def statements_from_em_hk(income, balance, cashflow) -> list[dict[str, Any]]:
    inc = _year_maps(income)
    bal = _year_maps(balance)
    cf = _year_maps(cashflow)
    years = sorted(set(inc) | set(bal) | set(cf))
    out: list[dict[str, Any]] = []
    for y in years:
        i, b, c = inc.get(y, {}), bal.get(y, {}), cf.get(y, {})
        capex = _pick(c, _CASH_MAP["capex"])
        out.append(
            {
                "fiscal_year": y,
                "revenue": _pick(i, _INCOME_MAP["revenue"]),
                "operating_cost": _pick(i, _INCOME_MAP["operating_cost"]),
                "operating_profit": _pick(i, _INCOME_MAP["operating_profit"]),
                "net_profit_parent": _pick(i, _INCOME_MAP["net_profit_parent"]),
                "ocf": _pick(c, _CASH_MAP["ocf"]),
                "capex": abs(capex) if capex is not None else None,
                "total_assets": _pick(b, _BALANCE_MAP["total_assets"]),
                "total_liabilities": _pick(b, _BALANCE_MAP["total_liabilities"]),
                "equity_parent": _pick(b, _BALANCE_MAP["equity_parent"]),
                "cash": _pick(b, _BALANCE_MAP["cash"]),
                "current_assets": _pick(b, _BALANCE_MAP["current_assets"]),
                "current_liabilities": _pick(b, _BALANCE_MAP["current_liabilities"]),
                "interest_bearing_debt": None,
                "short_term_debt": None,
                "depreciation": _pick(c, _CASH_MAP["depreciation"]),
                "eps": _pick(i, _INCOME_MAP["eps"]),
            }
        )
    return out


def fetch_akshare_hk_financial(symbol: str) -> dict[str, Any] | None:
    try:
        import akshare as ak
    except ImportError:
        logger.info("akshare not installed")
        return None
    code = _hk_code(symbol)
    try:
        income = ak.stock_financial_hk_report_em(stock=code, symbol="利润表", indicator="年度")
        balance = ak.stock_financial_hk_report_em(stock=code, symbol="资产负债表", indicator="年度")
        cashflow = ak.stock_financial_hk_report_em(stock=code, symbol="现金流量表", indicator="年度")
    except Exception as exc:  # noqa: BLE001
        logger.warning("akshare HK financials %s: %s", code, exc)
        return None
    stmts = statements_from_em_hk(income, balance, cashflow)
    name = None
    for df in (income, balance, cashflow):
        if df is None or getattr(df, "empty", True) or "SECURITY_NAME_ABBR" not in df.columns:
            continue
        try:
            name = str(df["SECURITY_NAME_ABBR"].iloc[0])
            break
        except Exception:  # noqa: BLE001
            continue
    return finalize_financial(
        symbol,
        stmts,
        provider="akshare_em_hk",
        sources=["akshare_em_hk"],
        extra_meta={"name": name, "exchange": "HK", "market": "HK"},
        currency="HKD",
    )
