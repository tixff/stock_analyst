"""AkShare → Sina annual three statements."""

from __future__ import annotations

import logging
from typing import Any

from app.ingest.adapters.canonical import (
    col,
    finalize_financial,
    sina_paper_code,
)
from app.ingest.fixtures import normalize_symbol

logger = logging.getLogger(__name__)


def _annual_rows_by_year(df) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    if df is None or getattr(df, "empty", True):
        return out
    if "报告日" not in df.columns:
        logger.warning("unexpected financial df columns: %s", list(df.columns)[:8])
        return out

    for _, series in df.iterrows():
        report = str(series.get("报告日", "")).strip()
        digits = "".join(ch for ch in report if ch.isdigit())
        if len(digits) < 8:
            continue
        if not digits.endswith("1231"):
            continue
        year = int(digits[:4])
        out[year] = {str(k): series[k] for k in df.columns}
    return out


def _build_statement(year: int, inc: dict, bal: dict, cf: dict) -> dict[str, Any]:
    item: dict[str, Any] = {
        "fiscal_year": year,
        "revenue": col(inc, "营业总收入", "营业收入"),
        "operating_cost": col(inc, "营业成本"),
        "operating_profit": col(inc, "营业利润"),
        "net_profit_parent": col(inc, "归属于母公司所有者的净利润", "归属于母公司股东的净利润"),
        "ocf": col(cf, "经营活动产生的现金流量净额"),
        "capex": col(cf, "购建固定资产、无形资产和其他长期资产所支付的现金"),
        "total_assets": col(bal, "资产总计"),
        "total_liabilities": col(bal, "负债合计"),
        "interest_bearing_debt": None,
        "cash": col(bal, "货币资金"),
        "equity_parent": col(
            bal,
            "归属于母公司股东权益合计",
            "归属于母公司所有者权益合计",
            "所有者权益(或股东权益)合计",
        ),
        "current_assets": col(bal, "流动资产合计"),
        "current_liabilities": col(bal, "流动负债合计"),
        "short_term_debt": col(bal, "短期借款"),
        "depreciation": None,
    }
    da_parts = [
        col(cf, "固定资产折旧、油气资产折耗、生产性生物资产折旧"),
        col(cf, "固定资产折旧"),
        col(cf, "无形资产摊销"),
        col(cf, "长期待摊费用摊销"),
        col(cf, "使用权资产折旧"),
    ]
    if da_parts[0] is not None:
        item["depreciation"] = float(da_parts[0]) + sum(
            float(x) for x in da_parts[2:] if x is not None
        )
    else:
        da_vals = [p for p in da_parts if p is not None]
        if da_vals:
            item["depreciation"] = sum(float(x) for x in da_vals)

    ib_parts = [
        col(bal, "短期借款"),
        col(bal, "长期借款"),
        col(bal, "一年内到期的非流动负债"),
        col(bal, "应付债券"),
    ]
    if any(p is not None for p in ib_parts):
        item["interest_bearing_debt"] = sum(p or 0.0 for p in ib_parts)
    return item


def fetch_akshare_sina(symbol: str) -> dict[str, Any] | None:
    try:
        import akshare as ak
    except ImportError:
        logger.warning("akshare not installed; skip sina ingest")
        return None

    sym = normalize_symbol(symbol)
    paper = sina_paper_code(sym)
    # Also try bare code — some AkShare versions accept it
    codes_try = [paper, sym.split(".")[0]]

    income = balance = cashflow = None
    last_exc: Exception | None = None
    for code in codes_try:
        try:
            income = ak.stock_financial_report_sina(stock=code, symbol="利润表")
            balance = ak.stock_financial_report_sina(stock=code, symbol="资产负债表")
            cashflow = ak.stock_financial_report_sina(stock=code, symbol="现金流量表")
            if income is not None and not getattr(income, "empty", True):
                break
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            income = balance = cashflow = None
    if income is None or balance is None or cashflow is None:
        logger.warning("akshare_sina fetch failed for %s: %s", sym, last_exc)
        return None

    income_y = _annual_rows_by_year(income)
    balance_y = _annual_rows_by_year(balance)
    cash_y = _annual_rows_by_year(cashflow)
    years = sorted(set(income_y) | set(balance_y) | set(cash_y))[-10:]
    if len(years) < 3:
        logger.warning("akshare_sina insufficient annual years for %s: %s", sym, years)
        return None

    statements = [
        _build_statement(y, income_y.get(y, {}), balance_y.get(y, {}), cash_y.get(y, {}))
        for y in years
    ]
    return finalize_financial(
        sym,
        statements,
        provider="akshare_sina",
        sources=["akshare", "sina"],
    )
