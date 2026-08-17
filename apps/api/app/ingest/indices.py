"""Fixed live index quotes for the company overview tape."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from typing import Any

import httpx

from app.ingest.adapters.canonical import to_float
from app.ingest.adapters.price_history import bars_from_yahoo_chart, downsample_bars

logger = logging.getLogger(__name__)

_YAHOO_UA = {"User-Agent": "Mozilla/5.0 stock-analyst-research"}

# 总览固定四条：标普500 / 纳斯达克100 / 沪深300 / 恒生指数
FIXED_INDICES: tuple[dict[str, str], ...] = (
    {"id": "spx", "name": "标普500", "yahoo": "^GSPC", "currency": "USD"},
    {"id": "ndx", "name": "纳斯达克100", "yahoo": "^NDX", "currency": "USD"},
    {"id": "csi300", "name": "沪深300", "yahoo": "000300.SS", "currency": "CNY"},
    {"id": "hsi", "name": "恒生指数", "yahoo": "^HSI", "currency": "HKD"},
)

_CSI_YAHOO_FALLBACKS = ("399300.SZ",)


def snapshot_from_yahoo_chart(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Last / previous close from Yahoo v8 chart JSON (no network)."""
    result = ((payload.get("chart") or {}).get("result") or [None])[0]
    if not result:
        return None
    meta = result.get("meta") or {}
    close, _shares, bars = bars_from_yahoo_chart(payload)
    if close is None and bars:
        close = to_float(bars[-1].get("close"))
    prev = to_float(meta.get("chartPreviousClose") or meta.get("previousClose"))
    if prev is None and len(bars) >= 2:
        prev = to_float(bars[-2].get("close"))
    if close is None:
        return None
    change = (close - prev) if prev is not None else None
    change_pct = (change / prev) if change is not None and prev else None
    as_of = bars[-1]["date"] if bars else date.today().isoformat()
    return {
        "last": close,
        "prev_close": prev,
        "change": change,
        "change_pct": change_pct,
        "as_of": as_of,
        "pe_ttm": to_float(meta.get("trailingPE")),
        "points": downsample_bars(bars, 420),
    }


def _yahoo_chart(ysym: str, *, range_: str = "max", interval: str = "1mo") -> dict[str, Any] | None:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ysym}"
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(
                url,
                params={"range": range_, "interval": interval, "includePrePost": "false"},
                headers=_YAHOO_UA,
            )
            resp.raise_for_status()
            return snapshot_from_yahoo_chart(resp.json())
    except Exception as exc:  # noqa: BLE001
        logger.debug("yahoo index %s: %s", ysym, exc)
        return None


def _akshare_csi300() -> dict[str, Any] | None:
    try:
        import akshare as ak
    except ImportError:
        return None
    fn = getattr(ak, "stock_zh_index_spot_em", None) or getattr(ak, "stock_zh_index_spot_sina", None)
    if fn is None:
        return None
    try:
        df = fn()
    except Exception as exc:  # noqa: BLE001
        logger.debug("akshare index spot: %s", exc)
        return None
    if df is None or getattr(df, "empty", True):
        return None
    name_col = None
    for c in df.columns:
        if str(c) in {"名称", "name", "指数名称"} or "名称" in str(c):
            name_col = c
            break
    if name_col is None:
        return None
    row = None
    for _, r in df.iterrows():
        if "沪深300" in str(r.get(name_col) or ""):
            row = r
            break
    if row is None:
        return None
    last = prev = None
    for c in df.columns:
        cs = str(c)
        if last is None and cs in {"最新价", "close", "收盘"}:
            last = to_float(row[c])
        if prev is None and cs in {"昨收", "previous", "前收盘"}:
            prev = to_float(row[c])
    if last is None:
        return None
    change = (last - prev) if prev is not None else to_float(row.get("涨跌额"))
    change_pct = None
    if prev:
        change_pct = change / prev if change is not None else None
    else:
        pct_pt = to_float(row.get("涨跌幅"))
        if pct_pt is not None:
            change_pct = pct_pt / 100.0 if abs(pct_pt) > 1 else pct_pt
    return {
        "last": last,
        "prev_close": prev,
        "change": change,
        "change_pct": change_pct,
        "as_of": date.today().isoformat(),
        "pe_ttm": None,
        "provider": "akshare",
        "points": [],
    }


def _one_index(spec: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": spec["id"],
        "name": spec["name"],
        "symbol": spec["yahoo"],
        "currency": spec["currency"],
        "last": None,
        "prev_close": None,
        "change": None,
        "change_pct": None,
        "pe_ttm": None,
        "as_of": None,
        "provider": None,
        "points": [],
    }
    symbols = (spec["yahoo"],) + (_CSI_YAHOO_FALLBACKS if spec["id"] == "csi300" else ())
    snap = None
    used = spec["yahoo"]
    for ysym in symbols:
        snap = _yahoo_chart(ysym)
        if snap:
            used = ysym
            break
    if snap is None and spec["id"] == "csi300":
        snap = _akshare_csi300()
        if snap:
            used = "000300"
    if not snap:
        return out
    out.update(snap)
    out["symbol"] = used
    out["provider"] = snap.get("provider") or "yfinance"
    if spec["id"] in {"spx", "ndx"} and out.get("pe_ttm") is None:
        etf = "SPY" if spec["id"] == "spx" else "QQQ"
        try:
            from app.ingest.adapters.yfinance_mkt import _quote_stats

            stats = _quote_stats(etf)
            out["pe_ttm"] = stats.get("pe")
        except Exception as exc:  # noqa: BLE001
            logger.debug("index PE %s: %s", etf, exc)
    return out


def fetch_fixed_indices() -> list[dict[str, Any]]:
    """S&P 500, Nasdaq 100, CSI 300, Hang Seng — live last/change."""
    by_id: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(_one_index, spec): spec["id"] for spec in FIXED_INDICES}
        for fut in as_completed(futs):
            idx = futs[fut]
            try:
                by_id[idx] = fut.result()
            except Exception as exc:  # noqa: BLE001
                logger.warning("index fetch %s: %s", idx, exc)
    ordered: list[dict[str, Any]] = []
    for spec in FIXED_INDICES:
        ordered.append(
            by_id.get(spec["id"])
            or {
                "id": spec["id"],
                "name": spec["name"],
                "symbol": spec["yahoo"],
                "currency": spec["currency"],
                "last": None,
                "prev_close": None,
                "change": None,
                "change_pct": None,
                "pe_ttm": None,
                "as_of": None,
                "provider": None,
                "points": [],
            }
        )
    return ordered
