"""Yahoo Finance (yfinance) annual statements — HK/US, no API key."""

from __future__ import annotations

import logging
from typing import Any

from app.ingest.adapters.canonical import finalize_financial, to_float
from app.ingest.fixtures import normalize_symbol
from app.ingest.tickers import currency_of, market_of, yahoo_ticker

logger = logging.getLogger(__name__)


def _year(col: Any) -> int | None:
    if hasattr(col, "year"):
        try:
            return int(col.year)
        except Exception:  # noqa: BLE001
            return None
    s = str(col)
    digits = "".join(ch for ch in s if ch.isdigit())
    if len(digits) >= 4:
        return int(digits[:4])
    return None


def _row_val(df, year_col: Any, names: tuple[str, ...]) -> float | None:
    if df is None or getattr(df, "empty", True):
        return None
    idx = {str(i).strip().lower(): i for i in df.index}
    for name in names:
        key = name.lower()
        if key in idx:
            return to_float(df.loc[idx[key], year_col])
    for name in names:
        key = name.lower()
        for label, orig in idx.items():
            if key in label:
                return to_float(df.loc[orig, year_col])
    return None


def statements_from_yahoo_frames(income, balance, cashflow) -> list[dict[str, Any]]:
    years: dict[int, Any] = {}
    for df in (income, balance, cashflow):
        if df is None or getattr(df, "empty", True):
            continue
        for col in df.columns:
            y = _year(col)
            if y:
                years[y] = col
    out: list[dict[str, Any]] = []
    for y in sorted(years):
        col = years[y]
        capex = _row_val(cashflow, col, ("capital expenditure", "purchase of ppe", "capital expenditures"))
        out.append(
            {
                "fiscal_year": y,
                "revenue": _row_val(income, col, ("total revenue", "operating revenue", "revenue")),
                "operating_cost": _row_val(income, col, ("cost of revenue", "reconciled cost of revenue")),
                "operating_profit": _row_val(income, col, ("operating income", "operating income loss")),
                "net_profit_parent": _row_val(
                    income,
                    col,
                    ("net income common stockholders", "net income", "net income attributable to parent"),
                ),
                "ocf": _row_val(
                    cashflow,
                    col,
                    ("operating cash flow", "cash flow from continuing operating activities"),
                ),
                "capex": abs(capex) if capex is not None else None,
                "total_assets": _row_val(balance, col, ("total assets",)),
                "total_liabilities": _row_val(
                    balance,
                    col,
                    ("total liabilities net minority interest", "total liabilities"),
                ),
                "equity_parent": _row_val(
                    balance,
                    col,
                    ("stockholders equity", "common stock equity", "total equity gross minority interest"),
                ),
                "cash": _row_val(balance, col, ("cash and cash equivalents", "cash cash equivalents and short term investments", "cash")),
                "current_assets": _row_val(balance, col, ("current assets",)),
                "current_liabilities": _row_val(balance, col, ("current liabilities",)),
                "interest_bearing_debt": None,
                "short_term_debt": _row_val(balance, col, ("current debt", "short long term debt")),
                "depreciation": _row_val(cashflow, col, ("depreciation and amortization", "depreciation")),
            }
        )
    return out


def fetch_yfinance_financial(symbol: str) -> dict[str, Any] | None:
    try:
        import yfinance as yf
    except ImportError:
        logger.info("yfinance not installed")
        return None
    sym = normalize_symbol(symbol)
    ysym = yahoo_ticker(sym)
    try:
        t = yf.Ticker(ysym)
        income = t.income_stmt
        balance = t.balance_sheet
        cashflow = t.cashflow
    except Exception as exc:  # noqa: BLE001
        logger.warning("yfinance financials %s: %s", ysym, exc)
        return None
    stmts = statements_from_yahoo_frames(income, balance, cashflow)
    mkt = market_of(sym)
    extra: dict[str, Any] = {"exchange": mkt if mkt != "A" else None, "market": mkt}
    return finalize_financial(
        sym,
        stmts,
        provider="yfinance",
        sources=["yfinance"],
        extra_meta=extra,
        currency=currency_of(sym),
    )
