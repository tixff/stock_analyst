"""Optional OpenAI-compatible narrative enrichment with strict validation."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from stock_engines.narrative_templates import (
    NarrativeBullet,
    NarrativeBundle,
    build_narrative_templates,
    narrative_to_payload,
    scrub_banned,
)

logger = logging.getLogger(__name__)

_NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")


def _allowed_numbers(structured: dict[str, Any]) -> set[str]:
    blob = json.dumps(structured, ensure_ascii=False)
    return set(_NUM_RE.findall(blob))


def _validate_text(text: str, allowed_nums: set[str]) -> str | None:
    text = scrub_banned(text)
    for n in _NUM_RE.findall(text):
        if n not in allowed_nums:
            return None
    return text


def try_llm_narrative(
    *,
    settings,
    company_name: str,
    observation_text: str,
    observation_code: str,
    quality_overall: float | None,
    valuation_score: float | None,
    safety_margin_base: float | None,
    pe_percentile: float | None,
    risk_level: str | None,
    source_claims: list[Any],
    structured_snapshot: dict[str, Any],
) -> NarrativeBundle:
    """Return template always; upgrade from LLM when key present and validation passes."""
    base = build_narrative_templates(
        company_name=company_name,
        observation_text=observation_text,
        observation_code=observation_code,
        quality_overall=quality_overall,
        valuation_score=valuation_score,
        safety_margin_base=safety_margin_base,
        pe_percentile=pe_percentile,
        risk_level=risk_level,
        source_claims=source_claims,
    )

    api_key = getattr(settings, "openai_api_key", None) or ""
    if not api_key:
        base.degraded = True
        base.source = "template"
        return base

    try:
        import httpx
    except ImportError:
        base.degraded = True
        return base

    allowed = _allowed_numbers(structured_snapshot)
    claim_ids = [getattr(c, "claim_id", "") for c in source_claims]
    claim_texts = [
        {"claim_id": getattr(c, "claim_id", ""), "text": getattr(c, "text", "")}
        for c in source_claims[:20]
    ]
    base_url = (getattr(settings, "openai_base_url", None) or "https://api.openai.com/v1").rstrip(
        "/"
    )
    model = getattr(settings, "openai_model", None) or "gpt-4o-mini"

    system = (
        "你是投研叙事助手。只能解释已给结构化结果与 claim，禁止新数字，"
        "禁止买入/卖出/强烈推荐等荐股词。输出 JSON："
        '{"why_track":[{"text":"","claim_ids":[]}],'
        '"why_wait":[{"text":"","claim_ids":[]}],'
        '"path_conclusion":"",'
        '"thesis":{"bull":[],"bear":[],"what_must_go_right":[],"what_would_change_my_mind":[]}}'
    )
    user = json.dumps(
        {
            "company": company_name,
            "observation": observation_text,
            "snapshot": structured_snapshot,
            "claims": claim_texts,
        },
        ensure_ascii=False,
    )

    try:
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            data = json.loads(content)
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM narrative failed: %s", exc)
        base.degraded = True
        return base

    def parse_bullets(raw_list: Any) -> list[NarrativeBullet] | None:
        if not isinstance(raw_list, list):
            return None
        out: list[NarrativeBullet] = []
        for item in raw_list:
            if not isinstance(item, dict):
                return None
            text = _validate_text(str(item.get("text") or ""), allowed)
            if not text:
                return None
            ids = [i for i in (item.get("claim_ids") or []) if i in claim_ids]
            out.append(NarrativeBullet(text=text, claim_ids=ids))
        return out

    wt = parse_bullets(data.get("why_track"))
    ww = parse_bullets(data.get("why_wait"))
    path = _validate_text(str(data.get("path_conclusion") or ""), allowed)
    thesis_raw = data.get("thesis") or {}
    if not wt or not ww or not path or not isinstance(thesis_raw, dict):
        base.degraded = True
        return base

    thesis: dict[str, list[NarrativeBullet]] = {}
    for key in ("bull", "bear", "what_must_go_right", "what_would_change_my_mind"):
        parsed = parse_bullets(thesis_raw.get(key))
        if not parsed:
            base.degraded = True
            return base
        thesis[key] = parsed

    return NarrativeBundle(
        why_track=wt,
        why_wait=ww,
        path_conclusion=path,
        thesis=thesis,
        source="llm",
        degraded=False,
    )


__all__ = ["try_llm_narrative", "narrative_to_payload", "build_narrative_templates"]
