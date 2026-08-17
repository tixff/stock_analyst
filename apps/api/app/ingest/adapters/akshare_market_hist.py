"""AkShare daily hist — close price fallback (PE history usually empty → valuation degraded)."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from app.ingest.adapters.canonical import to_float
from app.ingest.adapters.price_history import bars_from_ak_hist_df
from app.ingest.fixtures import normalize_symbol

logger = logging.getLogger(__name__)


def fetch_akshare_market_hist(symbol: str) -> dict[str, Any] | None:
    try:
        import akshare as ak
    except ImportError:
        return None

    sym = normalize_symbol(symbol)
    code = sym.split(".")[0]
    end = date.today()
    start = end - timedelta(days=740)
    try:
        df = ak.stock_zh_a_hist(
            symbol=code,
            period="daily",
            start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"),
            adjust="qfq",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("stock_zh_a_hist failed for %s: %s", sym, exc)
        return None

    if df is None or getattr(df, "empty", True):
        return None

    last = df.iloc[-1]
    close = to_float(last.get("收盘")) or to_float(last.get("close"))
    if close is None:
        return None
    as_of = str(last.get("日期", last.get("date", date.today().isoformat())))[:10]

    return {
        "as_of": as_of,
        "close": close,
        "pe_ttm": None,
        "pb": None,
        "eps": None,
        "bps": None,
        "market_cap": None,
        "total_shares": None,
        "pe_history": [],
        "pb_history": [],
        "price_history": bars_from_ak_hist_df(df),
        "provider": "akshare_hist",
        "sources": ["akshare", "eastmoney_hist"],
        "missing_fields": ["pe_ttm", "pb", "pe_history", "pb_history"],
    }
