"""Industry classification map + peer set resolution."""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from app.ingest.fixtures import KNOWN_COMPANIES, normalize_symbol

logger = logging.getLogger(__name__)

_CACHE_PATH = Path(__file__).resolve().parent / "data" / "industry_map.json"
_LOCK = threading.Lock()
_CACHE: dict[str, dict[str, Any]] | None = None
_CACHE_TS: float = 0.0
_TTL_SEC = 24 * 3600

# Offline / demo seed — enough for 白酒 peer compare
SEED_INDUSTRY: dict[str, dict[str, str]] = {
    "600519.SH": {"industry": "白酒", "industry_code": "baijiu"},
    "000858.SZ": {"industry": "白酒", "industry_code": "baijiu"},
    "000568.SZ": {"industry": "白酒", "industry_code": "baijiu"},
    "002304.SZ": {"industry": "白酒", "industry_code": "baijiu"},
    "000333.SZ": {"industry": "家电", "industry_code": "appliance"},
    "000651.SZ": {"industry": "家电", "industry_code": "appliance"},
    "601318.SH": {"industry": "保险", "industry_code": "insurance"},
}


def _from_known() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for sym, meta in KNOWN_COMPANIES.items():
        ind = meta.get("industry")
        if not ind:
            continue
        code = meta.get("industry_code") or SEED_INDUSTRY.get(sym, {}).get("industry_code") or ind
        out[sym] = {"industry": ind, "industry_code": code, "name": meta.get("name")}
    for sym, row in SEED_INDUSTRY.items():
        if sym not in out:
            out[sym] = {**row, "name": None}
        else:
            out[sym].setdefault("industry_code", row["industry_code"])
            out[sym].setdefault("industry", row["industry"])
    return out


def _load_disk() -> dict[str, dict[str, Any]]:
    if not _CACHE_PATH.exists():
        return {}
    try:
        data = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        items = data.get("items") if isinstance(data, dict) else data
        if isinstance(items, dict):
            return items
        if isinstance(items, list):
            return {r["symbol"]: r for r in items if r.get("symbol")}
    except Exception as exc:  # noqa: BLE001
        logger.warning("industry disk load failed: %s", exc)
    return {}


def _save_disk(mapping: dict[str, dict[str, Any]]) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(
            json.dumps({"updated_at": time.time(), "items": mapping}, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("industry disk save failed: %s", exc)


def _fetch_board_peers(board_name: str, industry_code: str) -> dict[str, dict[str, Any]]:
    """Pull eastmoney industry board constituents when AkShare is available."""
    try:
        import akshare as ak
    except ImportError:
        return {}

    out: dict[str, dict[str, Any]] = {}
    try:
        df = ak.stock_board_industry_cons_em(symbol=board_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("industry board %s failed: %s", board_name, exc)
        return {}

    code_col = next((c for c in df.columns if "代码" in str(c)), None)
    name_col = next((c for c in df.columns if "名称" in str(c)), None)
    if code_col is None:
        return {}
    for _, r in df.iterrows():
        code = "".join(ch for ch in str(r[code_col]) if ch.isdigit()).zfill(6)[-6:]
        if not code:
            continue
        if code.startswith(("5", "6", "9")):
            sym = f"{code}.SH"
        elif code.startswith(("4", "8")):
            sym = f"{code}.BJ"
        else:
            sym = f"{code}.SZ"
        out[sym] = {
            "industry": board_name,
            "industry_code": industry_code,
            "name": str(r[name_col]).strip() if name_col else None,
        }
    logger.info("industry board %s: %s names", board_name, len(out))
    return out


def _fetch_live() -> dict[str, dict[str, Any]]:
    # Limited boards — full SW sync is heavy; seed + these boards cover M4 demo
    boards = (
        ("白酒", "baijiu"),
        ("白色家电", "appliance"),
        ("电池", "battery"),
    )
    merged: dict[str, dict[str, Any]] = {}
    for name, code in boards:
        merged.update(_fetch_board_peers(name, code))
    return merged


def get_industry_map(force_refresh: bool = False) -> dict[str, dict[str, Any]]:
    global _CACHE, _CACHE_TS
    with _LOCK:
        now = time.time()
        if (
            not force_refresh
            and _CACHE is not None
            and (now - _CACHE_TS) < _TTL_SEC
        ):
            return _CACHE

        known = _from_known()
        disk = _load_disk()
        live: dict[str, dict[str, Any]] = {}
        # Live board pull only on explicit sync — avoids blocking analysis on flaky EM CDN
        if force_refresh:
            try:
                live = _fetch_live()
            except Exception as exc:  # noqa: BLE001
                logger.warning("industry live fetch failed: %s", exc)

        merged = {**disk, **live, **known}  # known/seed wins for demos
        if force_refresh or not disk:
            _save_disk(merged)
        _CACHE = merged
        _CACHE_TS = now
        return merged


def lookup_industry(symbol: str) -> dict[str, Any] | None:
    sym = normalize_symbol(symbol)
    row = get_industry_map().get(sym)
    if row:
        return {"symbol": sym, **row}
    seed = SEED_INDUSTRY.get(sym)
    if seed:
        return {"symbol": sym, **seed}
    return None


def peers_for(symbol: str, limit: int = 8) -> list[str]:
    """Same industry_code (else industry string), self first, max `limit`."""
    sym = normalize_symbol(symbol)
    mapping = get_industry_map()
    me = mapping.get(sym) or SEED_INDUSTRY.get(sym)
    if not me:
        return [sym]

    code = me.get("industry_code")
    industry = me.get("industry")
    peers: list[str] = []
    for s, row in mapping.items():
        if code and row.get("industry_code") == code:
            peers.append(s)
        elif not code and industry and row.get("industry") == industry:
            peers.append(s)

    # ensure self
    if sym not in peers:
        peers.insert(0, sym)
    else:
        peers = [sym] + [p for p in peers if p != sym]

    return peers[: max(1, limit)]


def sync_industry_map(force_refresh: bool = True) -> dict[str, dict[str, Any]]:
    return get_industry_map(force_refresh=force_refresh)


def list_document_meta(symbol: str) -> list[dict[str, Any]]:
    """Thin document metadata — AkShare cninfo list when available; else empty."""
    sym = normalize_symbol(symbol)
    code = sym.split(".")[0]
    try:
        import akshare as ak

        df = ak.stock_notice_report(symbol=code, date="20240101")
        if df is None or df.empty:
            return []
        rows: list[dict[str, Any]] = []
        title_col = next((c for c in df.columns if "标题" in str(c) or "公告" in str(c)), df.columns[0])
        date_col = next((c for c in df.columns if "日期" in str(c)), None)
        for _, r in df.head(5).iterrows():
            rows.append(
                {
                    "doc_type": "notice",
                    "title": str(r[title_col])[:200],
                    "source_uri": None,
                    "as_of": str(r[date_col])[:10] if date_col else None,
                    "excerpt": None,
                }
            )
        return rows
    except Exception as exc:  # noqa: BLE001
        logger.debug("document meta skip for %s: %s", sym, exc)
        return []
