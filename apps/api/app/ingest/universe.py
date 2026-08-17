"""A-share code/name universe for search — cached, refreshed from AkShare when possible."""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from app.ingest.fixtures import KNOWN_COMPANIES, NAME_ALIASES, _clean_symbol_text, normalize_symbol

logger = logging.getLogger(__name__)

_CACHE_PATH = Path(__file__).resolve().parent / "data" / "a_share_universe.json"
_LOCK = threading.Lock()
_CACHE: list[dict[str, Any]] | None = None
_CACHE_TS: float = 0.0
_TTL_SEC = 24 * 3600


def _code_to_symbol(code: str) -> str:
    code = "".join(ch for ch in str(code) if ch.isdigit()).zfill(6)[-6:]
    if code.startswith(("5", "6", "9")):
        return f"{code}.SH"
    if code.startswith(("4", "8")):
        return f"{code}.BJ"
    return f"{code}.SZ"


def _from_known() -> list[dict[str, Any]]:
    return [
        {
            "symbol": sym,
            "name": meta["name"],
            "exchange": meta.get("exchange"),
            "industry": meta.get("industry"),
        }
        for sym, meta in KNOWN_COMPANIES.items()
    ]


def _load_disk() -> list[dict[str, Any]]:
    if not _CACHE_PATH.exists():
        return []
    try:
        data = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        return data.get("items", [])
    except Exception as exc:  # noqa: BLE001
        logger.warning("universe disk load failed: %s", exc)
        return []


def _save_disk(items: list[dict[str, Any]]) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(
            json.dumps({"updated_at": time.time(), "items": items}, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("universe disk save failed: %s", exc)


def _fetch_live() -> list[dict[str, Any]]:
    """Pull SH (+ SZ if available) name/code lists via AkShare."""
    try:
        import akshare as ak
    except ImportError:
        return []

    rows: dict[str, dict[str, Any]] = {}

    # Shanghai boards
    for board in ("主板A股", "科创板"):
        try:
            df = ak.stock_info_sh_name_code(symbol=board)
            code_col = "证券代码" if "证券代码" in df.columns else df.columns[0]
            name_col = "证券简称" if "证券简称" in df.columns else df.columns[1]
            for _, r in df.iterrows():
                code = str(r[code_col]).zfill(6)
                sym = f"{code}.SH"
                rows[sym] = {
                    "symbol": sym,
                    "name": str(r[name_col]).strip(),
                    "exchange": "SH",
                    "industry": None,
                }
            logger.info("universe SH %s: %s", board, len(df))
        except Exception as exc:  # noqa: BLE001
            logger.warning("universe SH %s failed: %s", board, exc)

    # Shenzhen A-share list (often flaky)
    try:
        df = ak.stock_info_sz_name_code(symbol="A股列表")
        # columns vary: A股代码 / 证券代码, A股简称 / 证券简称
        code_col = next((c for c in df.columns if "代码" in str(c)), df.columns[0])
        name_col = next((c for c in df.columns if "简称" in str(c) or "名称" in str(c)), df.columns[1])
        for _, r in df.iterrows():
            code = "".join(ch for ch in str(r[code_col]) if ch.isdigit()).zfill(6)[-6:]
            if not code:
                continue
            sym = f"{code}.SZ"
            rows[sym] = {
                "symbol": sym,
                "name": str(r[name_col]).strip(),
                "exchange": "SZ",
                "industry": None,
            }
        logger.info("universe SZ: %s", len(df))
    except Exception as exc:  # noqa: BLE001
        logger.warning("universe SZ failed: %s", exc)

    # Beijing — optional, often slow; skip for M1 search warm path
    # (codes 4/8 still resolve via normalize_symbol + financial ingest)

    return list(rows.values())


# Popular SZ names as bootstrap when SZ exchange download fails
_SEED_EXTRA: list[dict[str, Any]] = [
    {"symbol": "000333.SZ", "name": "美的集团", "exchange": "SZ", "industry": "家电"},
    {"symbol": "000651.SZ", "name": "格力电器", "exchange": "SZ", "industry": "家电"},
    {"symbol": "000002.SZ", "name": "万科A", "exchange": "SZ", "industry": "地产"},
    {"symbol": "000001.SZ", "name": "平安银行", "exchange": "SZ", "industry": "银行"},
    {"symbol": "002415.SZ", "name": "海康威视", "exchange": "SZ", "industry": "安防"},
    {"symbol": "002594.SZ", "name": "比亚迪", "exchange": "SZ", "industry": "汽车"},
    {"symbol": "300750.SZ", "name": "宁德时代", "exchange": "SZ", "industry": "电池"},
    {"symbol": "000858.SZ", "name": "五粮液", "exchange": "SZ", "industry": "白酒"},
    {"symbol": "002304.SZ", "name": "洋河股份", "exchange": "SZ", "industry": "白酒"},
    {"symbol": "000568.SZ", "name": "泸州老窖", "exchange": "SZ", "industry": "白酒"},
    {"symbol": "002714.SZ", "name": "牧原股份", "exchange": "SZ", "industry": "养殖"},
    {"symbol": "000063.SZ", "name": "中兴通讯", "exchange": "SZ", "industry": "通信"},
    {"symbol": "002475.SZ", "name": "立讯精密", "exchange": "SZ", "industry": "电子"},
    {"symbol": "300059.SZ", "name": "东方财富", "exchange": "SZ", "industry": "证券"},
    {"symbol": "002230.SZ", "name": "科大讯飞", "exchange": "SZ", "industry": "软件"},
    {"symbol": "00700.HK", "name": "腾讯控股", "exchange": "HK", "industry": "互联网"},
    {"symbol": "09988.HK", "name": "阿里巴巴-W", "exchange": "HK", "industry": "互联网"},
    {"symbol": "03690.HK", "name": "美团-W", "exchange": "HK", "industry": "互联网"},
    {"symbol": "01810.HK", "name": "小米集团-W", "exchange": "HK", "industry": "消费电子"},
    {"symbol": "09999.HK", "name": "网易-S", "exchange": "HK", "industry": "互联网"},
    {"symbol": "09618.HK", "name": "京东集团-SW", "exchange": "HK", "industry": "互联网"},
    {"symbol": "09888.HK", "name": "百度集团-SW", "exchange": "HK", "industry": "互联网"},
    {"symbol": "01024.HK", "name": "快手-W", "exchange": "HK", "industry": "互联网"},
    {"symbol": "09626.HK", "name": "哔哩哔哩-W", "exchange": "HK", "industry": "互联网"},
    {"symbol": "AAPL.US", "name": "Apple", "exchange": "US", "industry": "消费电子"},
    {"symbol": "HPQ.US", "name": "HP", "exchange": "US", "industry": "消费电子"},
    {"symbol": "DELL.US", "name": "Dell", "exchange": "US", "industry": "消费电子"},
    {"symbol": "MSFT.US", "name": "Microsoft", "exchange": "US", "industry": "软件"},
    {"symbol": "NVDA.US", "name": "NVIDIA", "exchange": "US", "industry": "半导体"},
    {"symbol": "AMD.US", "name": "AMD", "exchange": "US", "industry": "半导体"},
    {"symbol": "GOOGL.US", "name": "Alphabet", "exchange": "US", "industry": "互联网"},
    {"symbol": "AMZN.US", "name": "Amazon", "exchange": "US", "industry": "互联网"},
    {"symbol": "META.US", "name": "Meta", "exchange": "US", "industry": "互联网"},
    {"symbol": "TSLA.US", "name": "Tesla", "exchange": "US", "industry": "汽车"},
    {"symbol": "NTES.US", "name": "网易", "exchange": "US", "industry": "互联网"},
    {"symbol": "JD.US", "name": "京东", "exchange": "US", "industry": "互联网"},
    {"symbol": "BIDU.US", "name": "百度", "exchange": "US", "industry": "互联网"},
    {"symbol": "BILI.US", "name": "哔哩哔哩", "exchange": "US", "industry": "互联网"},
]


def _merge(*lists: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_sym: dict[str, dict[str, Any]] = {}
    for lst in lists:
        for item in lst:
            sym = item["symbol"]
            prev = by_sym.get(sym)
            if prev is None:
                by_sym[sym] = dict(item)
            else:
                # prefer non-empty industry / nicer name
                if not prev.get("industry") and item.get("industry"):
                    prev["industry"] = item["industry"]
                if item.get("name") and (
                    not prev.get("name") or prev["name"] == sym.split(".")[0]
                ):
                    prev["name"] = item["name"]
    return sorted(by_sym.values(), key=lambda x: x["symbol"])


def get_universe(force_refresh: bool = False) -> list[dict[str, Any]]:
    global _CACHE, _CACHE_TS
    with _LOCK:
        now = time.time()
        if (
            not force_refresh
            and _CACHE is not None
            and (now - _CACHE_TS) < _TTL_SEC
        ):
            return _CACHE

        disk = _load_disk()
        known = _from_known()
        seed = _SEED_EXTRA

        live: list[dict[str, Any]] = []
        if force_refresh or not disk or (now - _CACHE_TS) >= _TTL_SEC:
            # Prefer refresh when empty or stale; don't block forever on SZ
            try:
                live = _fetch_live()
            except Exception as exc:  # noqa: BLE001
                logger.warning("universe live fetch failed: %s", exc)

        merged = _merge(known, seed, disk, live)
        if live or not disk:
            _save_disk(merged)
        _CACHE = merged
        _CACHE_TS = now
        return merged


def _looks_like_us_ticker(q: str, nq: str) -> bool:
    """Unknown US codes like IBM are OK; words/punctuation must not become APPLE.US."""
    if not nq.endswith(".US"):
        return False
    code = nq[:-3]
    cleaned = _clean_symbol_text(q).upper().replace(" ", "")
    if cleaned not in {code, nq}:
        return False
    return code.isascii() and code.isalpha() and 1 <= len(code) <= 5


def search_universe(q: str, limit: int = 20) -> list[dict[str, Any]]:
    q = _clean_symbol_text(q)
    if not q:
        return []

    items = get_universe()
    nq = normalize_symbol(q)
    q_upper = q.upper()
    q_lower = q.lower()
    digits = "".join(ch for ch in q if ch.isdigit())

    scored: list[tuple[int, dict[str, Any]]] = []
    for item in items:
        sym = item["symbol"]
        name = item.get("name") or ""
        name_l = name.lower()
        code = sym.split(".")[0]
        score = 0
        if nq == sym or q_upper == sym:
            score = 100
        elif digits and code == digits.zfill(6):
            score = 95
        elif digits and code.lstrip("0") == digits.lstrip("0") and digits:
            score = 88
        elif digits and code.startswith(digits):
            score = 80
        elif q_upper.replace(".US", "") == code and (sym.endswith(".US") or nq.endswith(".US")):
            score = 100
        elif q_lower == name_l:
            score = 90
        elif len(q_lower) >= 2 and q_lower in name_l:
            score = 70
        elif name_l.startswith(q_lower):
            score = 75
        elif q_upper in sym:
            score = 60
        else:
            continue
        scored.append((score, item))

    alias_syms = NAME_ALIASES.get(q_lower) or NAME_ALIASES.get(q) or []
    if alias_syms:
        by_sym = {it["symbol"]: it for it in items}
        seed_by = {it["symbol"]: it for it in _SEED_EXTRA}
        known_by = {it["symbol"]: it for it in _from_known()}
        for i, sym in enumerate(alias_syms):
            row = by_sym.get(sym) or seed_by.get(sym) or known_by.get(sym)
            if row:
                scored.append((99 - i, row))

    scored.sort(key=lambda x: (-x[0], x[1]["symbol"]))
    # dedupe by symbol keeping best
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for _, item in scored:
        if item["symbol"] in seen:
            continue
        seen.add(item["symbol"])
        out.append(item)
        if len(out) >= limit:
            break
    if not out and _looks_like_us_ticker(q, nq):
        out.append(
            {
                "symbol": nq,
                "name": nq.split(".")[0],
                "exchange": "US",
                "industry": None,
            }
        )
    if not out and nq.endswith(".HK") and nq[:5].isdigit():
        out.append(
            {
                "symbol": nq,
                "name": nq.split(".")[0],
                "exchange": "HK",
                "industry": None,
            }
        )
    return out


def lookup_symbol(symbol: str) -> dict[str, Any] | None:
    sym = normalize_symbol(symbol)
    for item in get_universe():
        if item["symbol"] == sym:
            return item
    if _looks_like_us_ticker(sym, sym):
        return {"symbol": sym, "name": sym.split(".")[0], "exchange": "US", "industry": None}
    if sym.endswith(".HK") and "".join(ch for ch in sym.split(".")[0] if ch.isdigit()):
        return {"symbol": sym, "name": sym.split(".")[0], "exchange": "HK", "industry": None}
    # allow bare code even if not in universe yet
    if len(sym) >= 6:
        code = sym.split(".")[0]
        if code.isdigit():
            return {
                "symbol": _code_to_symbol(code) if "." not in symbol else sym,
                "name": code,
                "exchange": sym.split(".")[-1] if "." in sym else None,
                "industry": None,
            }
    return None


def warm_universe_async() -> None:
    def _run() -> None:
        try:
            get_universe(force_refresh=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("universe warm failed: %s", exc)

    threading.Thread(target=_run, name="universe-warm", daemon=True).start()
