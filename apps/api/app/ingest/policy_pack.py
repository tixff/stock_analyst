"""Load curated policy pack and match events to symbol / industry."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.ingest.fixtures import normalize_symbol
from app.ingest.tickers import market_of

logger = logging.getLogger(__name__)

_PACK_PATH = Path(__file__).resolve().parent / "data" / "policy_pack.json"


@lru_cache(maxsize=1)
def _load_pack() -> dict[str, Any]:
    try:
        return json.loads(_PACK_PATH.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("policy pack load failed: %s", exc)
        return {
            "version": 0,
            "sensitive_industry_codes": [],
            "industry_assessed": {},
            "events": [],
        }


def reload_policy_pack() -> None:
    _load_pack.cache_clear()


def sensitive_industry_codes() -> set[str]:
    pack = _load_pack()
    return {str(x) for x in (pack.get("sensitive_industry_codes") or [])}


def industry_is_assessed(industry_code: str | None) -> bool:
    if not industry_code:
        return False
    pack = _load_pack()
    assessed = pack.get("industry_assessed") or {}
    return bool(assessed.get(industry_code))


def is_sensitive_industry(industry_code: str | None) -> bool:
    if not industry_code:
        return False
    return industry_code in sensitive_industry_codes()


def match_policy_events(
    *,
    symbol: str | None,
    industry_code: str | None,
) -> list[dict[str, Any]]:
    pack = _load_pack()
    sym = normalize_symbol(symbol) if symbol else None
    code = industry_code
    out: list[dict[str, Any]] = []
    for ev in pack.get("events") or []:
        if not isinstance(ev, dict):
            continue
        scope = str(ev.get("scope") or "industry")
        keys = [str(k) for k in (ev.get("scope_keys") or [])]
        if scope == "symbol" and sym and sym in keys:
            out.append(ev)
        elif scope in ("industry", "theme") and code and code in keys:
            out.append(ev)
        elif scope == "market":
            out.append(ev)
    return out


def load_policy_context(
    *,
    symbol: str,
    industry_code: str | None,
    industry: str | None = None,
) -> dict[str, Any]:
    """Bundle for PolicyRiskEngine."""
    sym = normalize_symbol(symbol)
    non_a = market_of(sym) != "A"
    events = [] if non_a else match_policy_events(symbol=sym, industry_code=industry_code)
    return {
        "symbol": sym,
        "industry": industry,
        "industry_code": industry_code,
        "events": events,
        "industry_assessed": False if non_a else industry_is_assessed(industry_code),
        "sensitive_industry": False if non_a else is_sensitive_industry(industry_code),
        "pack_version": _load_pack().get("version"),
        "pack_path": str(_PACK_PATH),
    }
