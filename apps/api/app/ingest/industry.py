"""Industry classification map + peer set resolution.

Peers come from (in order):
1. Offline seed / known companies
2. Disk cache (`industry_map.json`)
3. Optional live Eastmoney: individual industry → industry board constituents
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any

from app.ingest.fixtures import KNOWN_COMPANIES, normalize_symbol
from app.ingest.tickers import market_of

logger = logging.getLogger(__name__)

_CACHE_PATH = Path(__file__).resolve().parent / "data" / "industry_map.json"
_LOCK = threading.Lock()
_CACHE: dict[str, dict[str, Any]] | None = None
_CACHE_TS: float = 0.0
_TTL_SEC = 24 * 3600
_BOARD_NAME_CACHE: list[str] | None = None

# Offline seed — peer compare without waiting for live board sync
SEED_INDUSTRY: dict[str, dict[str, str]] = {
    "600519.SH": {"industry": "白酒", "industry_code": "baijiu"},
    "000858.SZ": {"industry": "白酒", "industry_code": "baijiu"},
    "000568.SZ": {"industry": "白酒", "industry_code": "baijiu"},
    "002304.SZ": {"industry": "白酒", "industry_code": "baijiu"},
    "000333.SZ": {"industry": "家电", "industry_code": "appliance"},
    "000651.SZ": {"industry": "家电", "industry_code": "appliance"},
    "601318.SH": {"industry": "保险", "industry_code": "insurance"},
    # 调味发酵品（东财板块名）；无 sync / live 时也能做同业对比
    "603288.SH": {"industry": "调味发酵品", "industry_code": "condiment"},
    "600872.SH": {"industry": "调味发酵品", "industry_code": "condiment"},
    "603027.SH": {"industry": "调味发酵品", "industry_code": "condiment"},
    "600305.SH": {"industry": "调味发酵品", "industry_code": "condiment"},
    "603317.SH": {"industry": "调味发酵品", "industry_code": "condiment"},
    "002507.SZ": {"industry": "调味发酵品", "industry_code": "condiment"},
    "603696.SH": {"industry": "调味发酵品", "industry_code": "condiment"},
    # 光学光电子（面板等）；TCL科技等同业离线兜底
    "000100.SZ": {"industry": "光学光电子", "industry_code": "optical_oe"},
    "000725.SZ": {"industry": "光学光电子", "industry_code": "optical_oe"},
    "000050.SZ": {"industry": "光学光电子", "industry_code": "optical_oe"},
    "002387.SZ": {"industry": "光学光电子", "industry_code": "optical_oe"},
    "688538.SH": {"industry": "光学光电子", "industry_code": "optical_oe"},
    "300088.SZ": {"industry": "光学光电子", "industry_code": "optical_oe"},
    "002456.SZ": {"industry": "光学光电子", "industry_code": "optical_oe"},
    "00700.HK": {"industry": "互联网", "industry_code": "hk_internet"},
    "09988.HK": {"industry": "互联网", "industry_code": "hk_internet"},
    "03690.HK": {"industry": "互联网", "industry_code": "hk_internet"},
    "09999.HK": {"industry": "互联网", "industry_code": "hk_internet"},
    "01810.HK": {"industry": "消费电子", "industry_code": "hk_consumer_elec"},
    "AAPL.US": {"industry": "消费电子", "industry_code": "us_tech_hw"},
    "HPQ.US": {"industry": "消费电子", "industry_code": "us_tech_hw"},
    "DELL.US": {"industry": "消费电子", "industry_code": "us_tech_hw"},
    "MSFT.US": {"industry": "软件", "industry_code": "us_tech_sw"},
    "NVDA.US": {"industry": "半导体", "industry_code": "us_semis"},
    "AMD.US": {"industry": "半导体", "industry_code": "us_semis"},
    "GOOGL.US": {"industry": "互联网", "industry_code": "us_internet"},
    "AMZN.US": {"industry": "互联网", "industry_code": "us_internet"},
    "META.US": {"industry": "互联网", "industry_code": "us_internet"},
    "NTES.US": {"industry": "互联网", "industry_code": "us_internet"},
}

# Eastmoney industry boards pulled on force_refresh / admin sync (whitelist mode)
LIVE_INDUSTRY_BOARDS: tuple[tuple[str, str], ...] = (
    ("白酒", "baijiu"),
    ("白色家电", "appliance"),
    ("电池", "battery"),
    ("调味发酵品", "condiment"),
    ("光学光电子", "optical_oe"),
)


def industry_code_for_name(industry: str) -> str:
    """Map display industry / board name to a stable industry_code."""
    name = (industry or "").strip()
    if not name:
        return "unknown"
    for board, code in LIVE_INDUSTRY_BOARDS:
        if name == board or name in board or board in name:
            return code
    # Keep Chinese/alnum; fall back to short hash-like slug for map equality
    slug = re.sub(r"\s+", "", name)
    return f"em_{slug}"[:48]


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


def _merge_into_cache(extra: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Merge rows into in-memory + disk map (extra wins over disk, seed still wins)."""
    global _CACHE, _CACHE_TS
    with _LOCK:
        known = _from_known()
        disk = _load_disk()
        base = dict(_CACHE) if _CACHE is not None else {**disk}
        merged = {**base, **extra, **known}
        _save_disk(merged)
        _CACHE = merged
        _CACHE_TS = time.time()
        return merged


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

    if df is None or getattr(df, "empty", True):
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


def _list_em_board_names() -> list[str]:
    global _BOARD_NAME_CACHE
    if _BOARD_NAME_CACHE is not None:
        return _BOARD_NAME_CACHE
    try:
        import akshare as ak

        df = ak.stock_board_industry_name_em()
    except Exception as exc:  # noqa: BLE001
        logger.warning("stock_board_industry_name_em failed: %s", exc)
        return [b for b, _ in LIVE_INDUSTRY_BOARDS]

    if df is None or getattr(df, "empty", True):
        return [b for b, _ in LIVE_INDUSTRY_BOARDS]

    name_col = next((c for c in df.columns if "板块名称" in str(c) or str(c) == "名称"), None)
    if name_col is None:
        name_col = df.columns[1] if len(df.columns) > 1 else df.columns[0]
    names = [str(x).strip() for x in df[name_col].tolist() if str(x).strip()]
    _BOARD_NAME_CACHE = names
    return names


def match_industry_board(industry: str) -> str | None:
    """Map 个股所属行业 string → Eastmoney industry board name."""
    name = (industry or "").strip()
    if not name:
        return None
    boards = _list_em_board_names()
    if name in boards:
        return name
    # Prefer longest board name that contains / is contained by industry label
    candidates = [b for b in boards if name in b or b in name]
    if not candidates:
        return None
    candidates.sort(key=len, reverse=True)
    return candidates[0]


def _fetch_em_stock_industry(symbol: str) -> dict[str, str] | None:
    """Return {industry, name} from Eastmoney individual info."""
    try:
        import akshare as ak
    except ImportError:
        return None

    sym = normalize_symbol(symbol)
    code = sym.split(".")[0]
    try:
        df = ak.stock_individual_info_em(symbol=code)
    except Exception as exc:  # noqa: BLE001
        logger.warning("stock_individual_info_em failed for %s: %s", sym, exc)
        return None

    if df is None or getattr(df, "empty", True):
        return None

    items = {str(r.get("item")): r.get("value") for _, r in df.iterrows()}
    industry = items.get("行业")
    stock_name = items.get("股票简称") or items.get("名称")
    if industry is None or str(industry).strip() in ("", "-", "None"):
        return None
    return {
        "industry": str(industry).strip(),
        "name": str(stock_name).strip() if stock_name else "",
    }


def resolve_peers_live(symbol: str) -> dict[str, dict[str, Any]]:
    """
    Auto path: 个股行业 → 匹配东财行业板块 → 拉取成分股，写入 map。
    Returns newly fetched peer rows (may be empty on failure).
    """
    sym = normalize_symbol(symbol)
    info = _fetch_em_stock_industry(sym)
    if not info:
        return {}

    board = match_industry_board(info["industry"]) or info["industry"]
    code = industry_code_for_name(board)
    peers = _fetch_board_peers(board, code)
    if not peers:
        # At least register self so UI shows industry
        peers = {
            sym: {
                "industry": info["industry"],
                "industry_code": code,
                "name": info.get("name") or None,
            }
        }
    elif sym not in peers:
        peers[sym] = {
            "industry": board,
            "industry_code": code,
            "name": info.get("name") or None,
        }
    else:
        if info.get("name"):
            peers[sym]["name"] = info["name"]

    _merge_into_cache(peers)
    logger.info(
        "live peer resolve %s industry=%s board=%s peers=%s",
        sym,
        info["industry"],
        board,
        len(peers),
    )
    return peers


def _fetch_live(*, all_boards: bool = False) -> dict[str, dict[str, Any]]:
    """Whitelist boards by default; all_boards pulls every EM industry board (slow)."""
    merged: dict[str, dict[str, Any]] = {}
    if all_boards:
        for name in _list_em_board_names():
            merged.update(_fetch_board_peers(name, industry_code_for_name(name)))
        return merged
    for name, code in LIVE_INDUSTRY_BOARDS:
        merged.update(_fetch_board_peers(name, code))
    return merged


def get_industry_map(force_refresh: bool = False, *, all_boards: bool = False) -> dict[str, dict[str, Any]]:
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
                live = _fetch_live(all_boards=all_boards)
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


def _peers_from_mapping(
    sym: str, mapping: dict[str, dict[str, Any]], limit: int
) -> list[str]:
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

    if sym not in peers:
        peers.insert(0, sym)
    else:
        peers = [sym] + [p for p in peers if p != sym]

    mkt = market_of(sym)
    peers = [p for p in peers if p == sym or market_of(p) == mkt]
    return peers[: max(1, limit)]


def peers_for(symbol: str, limit: int = 8, *, allow_live: bool = True) -> list[str]:
    """Same industry_code (else industry string), self first, max `limit`.

    When the local map has fewer than 2 names, optionally auto-pull Eastmoney
    board constituents for this stock's industry.
    """
    sym = normalize_symbol(symbol)
    mapping = get_industry_map()
    peers = _peers_from_mapping(sym, mapping, limit)
    if market_of(sym) != "A":
        return peers
    if len(peers) >= 2 or not allow_live:
        return peers

    try:
        resolve_peers_live(sym)
    except Exception as exc:  # noqa: BLE001
        logger.warning("live peer resolve failed for %s: %s", sym, exc)
        return peers

    mapping = get_industry_map()
    return _peers_from_mapping(sym, mapping, limit)


def sync_industry_map(force_refresh: bool = True, *, all_boards: bool = False) -> dict[str, dict[str, Any]]:
    return get_industry_map(force_refresh=force_refresh, all_boards=all_boards)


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
