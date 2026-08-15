from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


VERDICT_TEXTS: dict[str, str] = {
    "avoid_until_cleared": "回避直至风险解除",
    "data_insufficient": "数据不足，不给出倾向性结论",
    "watch_for_entry": "可纳入观察并等待买点确认",
    "wait_better_price": "等待更好价格",
    "deep_research": "值得深入研究（高不确定性）",
    "neutral_monitor": "持续跟踪，暂不给出倾向性结论",
}


@dataclass
class ClaimDraft:
    claim_id: str
    text: str
    confidence: str
    section: str
    dashboard_slot: str | None
    evidence_kind: str
    evidence_payload: dict[str, Any]
    calc_trace: dict[str, Any] | None = None
    metric_id: str | None = None


@dataclass
class ObservationVerdict:
    verdict_code: str
    text: str
    confidence: str
    reason_trace: dict[str, Any] = field(default_factory=dict)
    claims: list[ClaimDraft] = field(default_factory=list)


def map_observation(
    *,
    quality_overall: float | None,
    safety_margin_base: float | None,
    pe_percentile: float | None,
    risk_level: str | None,
    veto: bool = False,
    missing_critical: bool = False,
    financial_or_leverage_red: bool = False,
) -> ObservationVerdict:
    """Rule table aligned with product outline §14 (deterministic, no LLM)."""
    inputs = {
        "quality_overall": quality_overall,
        "safety_margin_base": safety_margin_base,
        "pe_percentile": pe_percentile,
        "risk_level": risk_level,
        "veto": veto,
        "missing_critical": missing_critical,
        "financial_or_leverage_red": financial_or_leverage_red,
    }

    if veto or (risk_level == "high" and financial_or_leverage_red):
        code = "avoid_until_cleared"
    elif missing_critical or quality_overall is None:
        code = "data_insufficient"
    elif (
        quality_overall >= 80
        and safety_margin_base is not None
        and safety_margin_base >= 0.15
        and risk_level != "high"
    ):
        code = "watch_for_entry"
    elif quality_overall >= 80 and (
        safety_margin_base is None or safety_margin_base < 0.15
    ):
        code = "wait_better_price"
    elif (
        50 <= quality_overall < 80
        and pe_percentile is not None
        and pe_percentile <= 25
        and risk_level != "high"
    ):
        code = "deep_research"
    else:
        code = "neutral_monitor"

    text = VERDICT_TEXTS[code]
    conf = "insufficient_data" if code == "data_insufficient" else "high"
    claim = ClaimDraft(
        claim_id=f"obs.verdict.{code}",
        text=f"观察结论：{text}（非投资建议）",
        confidence=conf,
        section="observation",
        dashboard_slot="verdict",
        evidence_kind="calc",
        evidence_payload={"verdict_code": code, **inputs},
        calc_trace={
            "formula": "observation_rules_v1",
            "inputs": inputs,
            "outputs": {"verdict_code": code, "text": text},
        },
    )
    return ObservationVerdict(
        verdict_code=code,
        text=text,
        confidence=conf,
        reason_trace={"inputs": inputs, "matched": code},
        claims=[claim],
    )


class ObservationRulesEngine:
    def compute(self, **kwargs) -> ObservationVerdict:
        return map_observation(**kwargs)
