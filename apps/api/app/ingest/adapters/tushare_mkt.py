"""Tushare Pro market snapshot + compressed PE/PB history."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from app.ingest.adapters.canonical import to_float
from app.ingest.adapters.price_history import bars_from_tushare_rows
from app.ingest.fixtures import normalize_symbol

logger = logging.getLogger(__name__)


def _month_end(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}
    for row in rows:
        d = str(row.get("trade_date") or "")
        if len(d) == 8:
            d = f"{d[:4]}-{d[4:6]}-{d[6:8]}"
        val = to_float(row.get(key))
        if not d or val is None or val <= 0:
            continue
        buckets[d[:7]] = {"date": d, "value": val}
    return [buckets[k] for k in sorted(buckets)][-120:]


def fetch_tushare_market(symbol: str, token: str) -> dict[str, Any] | None:
    if not token:
        return None
    try:
        import tushare as ts

        pro = ts.pro_api(token)
    except Exception as exc:  # noqa: BLE001
        logger.warning("tushare init failed: %s", exc)
        return None

    sym = normalize_symbol(symbol)
    end = date.today()
    start = end - timedelta(days=365 * 6)
    start_s, end_s = start.strftime("%Y%m%d"), end.strftime("%Y%m%d")
    try:
        basic = pro.daily_basic(
            ts_code=sym,
            start_date=start_s,
            end_date=end_s,
            fields="ts_code,trade_date,close,pe_ttm,pb,total_mv,total_share",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("tushare daily_basic failed for %s: %s", sym, exc)
        return None

    if basic is None or getattr(basic, "empty", True):
        return None

    basic = basic.sort_values("trade_date")
    last = basic.iloc[-1]
    close = to_float(last.get("close"))
    if close is None:
        return None
    pe = to_float(last.get("pe_ttm"))
    pb = to_float(last.get("pb"))
    # Tushare total_mv is 万元; total_share is 万股
    mcap = to_float(last.get("total_mv"))
    if mcap is not None:
        mcap = mcap * 10_000
    shares = to_float(last.get("total_share"))
    if shares is not None:
        shares = shares * 10_000
    td = str(last.get("trade_date"))
    as_of = f"{td[:4]}-{td[4:6]}-{td[6:8]}" if len(td) == 8 else date.today().isoformat()

    rows = [{str(k): row[k] for k in basic.columns} for _, row in basic.iterrows()]
    pe_hist = _month_end(rows, "pe_ttm")
    pb_hist = _month_end(rows, "pb")

    eps = close / pe if pe is not None and pe > 0 else None
    bps = close / pb if pb is not None and pb > 0 else None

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
        "price_history": bars_from_tushare_rows(rows),
        "provider": "tushare",
        "sources": ["tushare", "daily_basic"],
        "missing_fields": missing,
    }
