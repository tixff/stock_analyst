"""Tushare Pro financial statements."""

from __future__ import annotations

import logging
from typing import Any

from app.ingest.adapters.canonical import finalize_financial, to_float
from app.ingest.fixtures import normalize_symbol

logger = logging.getLogger(__name__)


def _pro(token: str):
    import tushare as ts

    return ts.pro_api(token)


def _df_rows(df) -> list[dict[str, Any]]:
    if df is None or getattr(df, "empty", True):
        return []
    return [{str(k): row[k] for k in df.columns} for _, row in df.iterrows()]


def _by_year_end(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    for row in rows:
        end = str(row.get("end_date") or "")
        digits = "".join(ch for ch in end if ch.isdigit())
        if len(digits) < 8 or not digits.endswith("1231"):
            continue
        # prefer consolidated report_type = '1' when present
        rpt = str(row.get("report_type") or "1")
        year = int(digits[:4])
        prev = out.get(year)
        if prev is None or rpt == "1":
            out[year] = row
    return out


def fetch_tushare_financial(symbol: str, token: str) -> dict[str, Any] | None:
    if not token:
        return None
    try:
        pro = _pro(token)
    except Exception as exc:  # noqa: BLE001
        logger.warning("tushare init failed: %s", exc)
        return None

    sym = normalize_symbol(symbol)
    try:
        income = pro.income(ts_code=sym, report_type="1")
        balance = pro.balancesheet(ts_code=sym, report_type="1")
        cashflow = pro.cashflow(ts_code=sym, report_type="1")
    except Exception as exc:  # noqa: BLE001
        logger.warning("tushare financial fetch failed for %s: %s", sym, exc)
        return None

    income_y = _by_year_end(_df_rows(income))
    balance_y = _by_year_end(_df_rows(balance))
    cash_y = _by_year_end(_df_rows(cashflow))
    years = sorted(set(income_y) | set(balance_y) | set(cash_y))[-10:]
    if len(years) < 3:
        logger.warning("tushare insufficient annual years for %s: %s", sym, years)
        return None

    statements: list[dict[str, Any]] = []
    for y in years:
        inc, bal, cf = income_y.get(y, {}), balance_y.get(y, {}), cash_y.get(y, {})
        ib_parts = [
            to_float(bal.get("st_borr")),
            to_float(bal.get("lt_borr")),
            to_float(bal.get("bond_payable")),
            to_float(bal.get("non_cur_liab_due_1y")),
            to_float(bal.get("lease_liab")),
        ]
        ib = sum(p or 0.0 for p in ib_parts) if any(p is not None for p in ib_parts) else None
        statements.append(
            {
                "fiscal_year": y,
                "revenue": to_float(inc.get("total_revenue")) or to_float(inc.get("revenue")),
                "operating_cost": to_float(inc.get("oper_cost")),
                "operating_profit": to_float(inc.get("operate_profit")),
                "net_profit_parent": to_float(inc.get("n_income_attr_p")),
                "ocf": to_float(cf.get("n_cashflow_act")),
                "capex": to_float(cf.get("c_pay_acq_const_fiolta")),
                "total_assets": to_float(bal.get("total_assets")),
                "total_liabilities": to_float(bal.get("total_liab")),
                "interest_bearing_debt": ib,
                "cash": to_float(bal.get("money_cap")),
                "equity_parent": to_float(bal.get("total_hldr_eqy_exc_min_int")),
                "current_assets": to_float(bal.get("total_cur_assets")),
                "current_liabilities": to_float(bal.get("total_cur_liab")),
                "short_term_debt": to_float(bal.get("st_borr")),
                "depreciation": to_float(cf.get("depr_fa_coga_dpba")),
            }
        )

    return finalize_financial(
        sym,
        statements,
        provider="tushare",
        sources=["tushare"],
    )
