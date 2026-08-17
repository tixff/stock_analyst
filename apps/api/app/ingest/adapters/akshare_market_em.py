"""AkShare Eastmoney valuation series (close + PE/PB history)."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from app.ingest.adapters.canonical import to_float
from app.ingest.adapters.price_history import bars_from_em_df
from app.ingest.fixtures import normalize_symbol

logger = logging.getLogger(__name__)


def _month_end_series(df, value_col: str, min_points: int = 24) -> list[dict[str, Any]]:
    if df is None or getattr(df, "empty", True) or value_col not in df.columns:
        return []
    date_col = "数据日期" if "数据日期" in df.columns else df.columns[0]
    buckets: dict[str, dict[str, Any]] = {}
    for _, row in df.iterrows():
        d = str(row[date_col])[:10]
        val = to_float(row[value_col])
        if val is None or val <= 0:
            continue
        key = d[:7]
        buckets[key] = {"date": d, "value": val}
    series = [buckets[k] for k in sorted(buckets)]
    if len(series) < min_points:
        series = []
        step = max(1, len(df) // 60)
        for i in range(0, len(df), step):
            row = df.iloc[i]
            d = str(row[date_col])[:10]
            val = to_float(row[value_col])
            if val is not None and val > 0:
                series.append({"date": d, "value": val})
        last = df.iloc[-1]
        ld, lv = str(last[date_col])[:10], to_float(last[value_col])
        if lv and (not series or series[-1]["date"] != ld):
            series.append({"date": ld, "value": lv})
    return series[-120:]


def fetch_akshare_market_em(symbol: str) -> dict[str, Any] | None:
    try:
        import akshare as ak
    except ImportError:
        return None

    sym = normalize_symbol(symbol)
    code = sym.split(".")[0]
    try:
        df = ak.stock_value_em(symbol=code)
    except Exception as exc:  # noqa: BLE001
        logger.warning("stock_value_em failed for %s: %s", sym, exc)
        return None

    if df is None or getattr(df, "empty", True):
        return None

    last = df.iloc[-1]
    close = to_float(last.get("当日收盘价"))
    pe = to_float(last.get("PE(TTM)")) or to_float(last.get("PE(静)"))
    pb = to_float(last.get("市净率"))
    mcap = to_float(last.get("总市值"))
    shares = to_float(last.get("总股本"))
    as_of = str(last.get("数据日期", date.today().isoformat()))[:10]

    eps = close / pe if close is not None and pe is not None and pe > 0 else None
    bps = close / pb if close is not None and pb is not None and pb > 0 else None

    pe_hist = _month_end_series(df, "PE(TTM)")
    if len(pe_hist) < 12:
        pe_hist = _month_end_series(df, "PE(静)")
    pb_hist = _month_end_series(df, "市净率")

    missing: list[str] = []
    for k, v in [
        ("close", close),
        ("pe_ttm", pe),
        ("pb", pb),
        ("pe_history", pe_hist if len(pe_hist) >= 12 else None),
        ("pb_history", pb_hist if len(pb_hist) >= 12 else None),
    ]:
        if v is None:
            missing.append(k)

    if close is None:
        return None

    return {
        "as_of": as_of,
        "close": close,
        "pe_ttm": pe,
        "pb": pb,
        "eps": eps,
        "bps": bps,
        "market_cap": mcap,
        "total_shares": shares,
        "pe_history": pe_hist,
        "pb_history": pb_hist,
        "price_history": bars_from_em_df(df),
        "provider": "akshare_em",
        "sources": ["akshare", "eastmoney_value"],
        "missing_fields": missing,
    }
