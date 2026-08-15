"""Load industry history analogy cards (no fabricated numbers beyond pack)."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_PACK_PATH = Path(__file__).resolve().parent / "data" / "history_analogy_pack.json"


@lru_cache(maxsize=1)
def _load() -> dict[str, Any]:
    try:
        return json.loads(_PACK_PATH.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("history analogy pack load failed: %s", exc)
        return {"version": 0, "cards": []}


def load_analogy_cards(*, industry_code: str | None) -> list[dict[str, Any]]:
    pack = _load()
    cards = pack.get("cards") or []
    if not industry_code:
        return []
    return [c for c in cards if isinstance(c, dict) and c.get("industry_code") == industry_code]
