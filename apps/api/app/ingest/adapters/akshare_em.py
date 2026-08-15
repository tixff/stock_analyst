"""AkShare → Eastmoney annual three statements."""

from __future__ import annotations

import logging
from typing import Any

from app.ingest.adapters.canonical import col, em_code, finalize_financial
from app.ingest.fixtures import normalize_symbol

logger = logging.getLogger(__name__)


def _rows_by_year(df) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    if df is None or getattr(df, "empty", True):
        return out
    date_col = "REPORT_DATE" if "REPORT_DATE" in df.columns else None
    if date_col is None:
        for c in df.columns:
            if "DATE" in str(c).upper() or "报告" in str(c):
                date_col = c
                break
    if date_col is None:
        logger.warning("em financial missing date col: %s", list(df.columns)[:10])
        return out

    for _, series in df.iterrows():
        report = str(series.get(date_col, "")).strip()
        digits = "".join(ch for ch in report if ch.isdigit())
        if len(digits) < 8:
            continue
        # yearly APIs should already be annual; still prefer YYYY-12-31
        if len(digits) >= 8 and not digits[4:8].startswith("1231") and "1231" not in digits:
            # some rows may be YYYY-12-31 already filtered by API
            if digits[4:6] not in ("12",) and not digits.endswith("1231"):
                # keep if API is yearly — accept any year end-ish
                pass
        year = int(digits[:4])
        out[year] = {str(k): series[k] for k in df.columns}
    return out


def _build_statement(year: int, inc: dict, bal: dict, cf: dict) -> dict[str, Any]:
    item: dict[str, Any] = {
        "fiscal_year": year,
        "revenue": col(inc, "TOTAL_OPERATE_INCOME", "OPERATE_INCOME", "营业总收入", "营业收入"),
        "operating_cost": col(inc, "OPERATE_COST", "TOTAL_OPERATE_COST", "营业成本"),
        "operating_profit": col(inc, "OPERATE_PROFIT", "营业利润"),
        "net_profit_parent": col(
            inc,
            "PARENT_NETPROFIT",
            "NETPROFIT_PARENT",
            "归属于母公司所有者的净利润",
            "归属母公司净利润",
        ),
        "ocf": col(cf, "NETCASH_OPERATE", "NETCASH_OPERATE_A", "经营活动产生的现金流量净额"),
        "capex": col(
            cf,
            "CONSTRUCT_LONG_ASSET",
            "CASH_PAY_ACQ_CONST_FIOLTA",
            "购建固定资产、无形资产和其他长期资产支付的现金",
            "购建固定资产、无形资产和其他长期资产所支付的现金",
        ),
        "total_assets": col(bal, "TOTAL_ASSETS", "资产总计"),
        "total_liabilities": col(bal, "TOTAL_LIABILITIES", "TOTAL_LIAB", "负债合计"),
        "interest_bearing_debt": None,
        "cash": col(bal, "MONETARYFUNDS", "货币资金"),
        "equity_parent": col(
            bal,
            "TOTAL_PARENT_EQUITY",
            "TOTAL_EQUITY_ATE_PARENT",
            "PARENT_EQUITY",
            "归属于母公司股东权益合计",
            "归属于母公司所有者权益合计",
        ),
        "current_assets": col(bal, "TOTAL_CURRENT_ASSETS", "流动资产合计"),
        "current_liabilities": col(bal, "TOTAL_CURRENT_LIABILITIES", "流动负债合计"),
        "short_term_debt": col(bal, "SHORT_LOAN", "短期借款"),
        "depreciation": col(
            cf,
            "FIXED_ASSET_DEPR",
            "FA_OILGAS_BIOLOGY_DEPR",
            "固定资产折旧、油气资产折耗、生产性生物资产折旧",
        ),
    }
    ib_parts = [
        col(bal, "SHORT_LOAN", "短期借款"),
        col(bal, "LONG_LOAN", "长期借款"),
        col(bal, "NONCURRENT_LIAB_1YEAR", "NONCURRENT_LIABILITY_1YEAR", "一年内到期的非流动负债"),
        col(bal, "BOND_PAYABLE", "应付债券"),
        col(bal, "LEASE_LIAB", "租赁负债"),
    ]
    if any(p is not None for p in ib_parts):
        item["interest_bearing_debt"] = sum(p or 0.0 for p in ib_parts)
    return item


def fetch_akshare_em(symbol: str) -> dict[str, Any] | None:
    try:
        import akshare as ak
    except ImportError:
        logger.warning("akshare not installed; skip em financial ingest")
        return None

    sym = normalize_symbol(symbol)
    code = em_code(sym)
    try:
        income = ak.stock_profit_sheet_by_yearly_em(symbol=code)
        balance = ak.stock_balance_sheet_by_yearly_em(symbol=code)
        cashflow = ak.stock_cash_flow_sheet_by_yearly_em(symbol=code)
    except Exception as exc:  # noqa: BLE001
        logger.warning("akshare_em fetch failed for %s: %s", sym, exc)
        return None

    income_y = _rows_by_year(income)
    balance_y = _rows_by_year(balance)
    cash_y = _rows_by_year(cashflow)
    years = sorted(set(income_y) | set(balance_y) | set(cash_y))[-10:]
    if len(years) < 3:
        logger.warning("akshare_em insufficient annual years for %s: %s", sym, years)
        return None

    statements = [
        _build_statement(y, income_y.get(y, {}), balance_y.get(y, {}), cash_y.get(y, {}))
        for y in years
    ]
    # Drop years with no revenue AND no assets (empty join)
    statements = [
        s
        for s in statements
        if s.get("revenue") is not None or s.get("total_assets") is not None
    ]
    return finalize_financial(
        sym,
        statements,
        provider="akshare_em",
        sources=["akshare", "eastmoney"],
    )
