from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from stock_engines.decision import (
    revise_observation_for_expected_return,
    revise_observation_for_falsifiers,
)
from stock_engines.history import revise_observation_for_history
from stock_engines.market_context import revise_observation_for_market
from stock_engines.policy_risk import revise_observation_for_policy


VERDICT_TEXTS: dict[str, str] = {
    "avoid_until_cleared": "回避直至风险解除",
    "data_insufficient": "数据不足，不给出倾向性结论",
    "partial_assessment": "仅完成财务评估，完整顾问建议暂缺",
    "watch_for_entry": "可纳入观察并等待买点确认",
    "wait_better_price": "等待更好价格",
    "deep_research": "值得深入研究（高不确定性）",
    "neutral_monitor": "持续跟踪，暂不给出倾向性结论",
}

# Directional / entry-oriented codes — require advisor_ready
_DIRECTIONAL_CODES = frozenset(
    {
        "watch_for_entry",
        "wait_better_price",
        "deep_research",
        "neutral_monitor",
    }
)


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


def _confidence_for(code: str, *, advisor_ready: bool) -> str:
    if code in ("data_insufficient", "partial_assessment"):
        return "insufficient_data"
    if code == "avoid_until_cleared":
        return "high"
    if advisor_ready:
        return "medium"
    return "low"


def map_observation(
    *,
    quality_overall: float | None,
    safety_margin_base: float | None,
    pe_percentile: float | None,
    risk_level: str | None,
    veto: bool = False,
    missing_critical: bool = False,
    financial_or_leverage_red: bool = False,
    advisor_ready: bool = False,
    readiness_gaps: list[dict[str, str]] | None = None,
    safety_margin_threshold: float = 0.15,
) -> ObservationVerdict:
    """Rule table aligned with product outline §14 + U0 advisor gate (deterministic, no LLM)."""
    sm_floor = float(safety_margin_threshold)
    inputs = {
        "quality_overall": quality_overall,
        "safety_margin_base": safety_margin_base,
        "safety_margin_threshold": sm_floor,
        "pe_percentile": pe_percentile,
        "risk_level": risk_level,
        "veto": veto,
        "missing_critical": missing_critical,
        "financial_or_leverage_red": financial_or_leverage_red,
        "advisor_ready": advisor_ready,
        "readiness_gap_codes": [g.get("code") for g in (readiness_gaps or []) if g.get("code")],
    }

    gated = False
    if veto or (risk_level == "high" and financial_or_leverage_red):
        code = "avoid_until_cleared"
    elif missing_critical or quality_overall is None:
        code = "data_insufficient"
    elif not advisor_ready:
        code = "partial_assessment"
        gated = True
    elif (
        quality_overall >= 80
        and safety_margin_base is not None
        and safety_margin_base >= sm_floor
        and risk_level != "high"
    ):
        code = "watch_for_entry"
    elif quality_overall >= 80 and (
        safety_margin_base is None or safety_margin_base < sm_floor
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

    # Safety: never emit directional codes without advisor_ready
    if code in _DIRECTIONAL_CODES and not advisor_ready:
        code = "partial_assessment"
        gated = True

    text = VERDICT_TEXTS[code]
    conf = _confidence_for(code, advisor_ready=advisor_ready)
    claim = ClaimDraft(
        claim_id=f"obs.verdict.{code}",
        text=f"观察结论：{text}（非投资建议）",
        confidence=conf,
        section="observation",
        dashboard_slot="verdict",
        evidence_kind="calc",
        evidence_payload={
            "verdict_code": code,
            "gated_by_readiness": gated,
            "readiness_gaps": readiness_gaps or [],
            **inputs,
        },
        calc_trace={
            "formula": "observation_rules_u0",
            "inputs": inputs,
            "outputs": {"verdict_code": code, "text": text, "gated_by_readiness": gated},
        },
    )
    return ObservationVerdict(
        verdict_code=code,
        text=text,
        confidence=conf,
        reason_trace={
            "inputs": inputs,
            "matched": code,
            "gated_by_readiness": gated,
            "readiness_gaps": readiness_gaps or [],
        },
        claims=[claim],
    )


def apply_market_context_revision(
    obs: ObservationVerdict,
    *,
    light: str,
    rate_trend: str | None = None,
    index_pe_percentile: float | None = None,
    advisor_ready: bool = False,
) -> ObservationVerdict:
    """Apply U2 market downgrade; never upgrades."""
    new_code, reasons = revise_observation_for_market(
        obs.verdict_code,
        light=light,
        rate_trend=rate_trend,
        index_pe_percentile=index_pe_percentile,
    )
    if not reasons and new_code == obs.verdict_code:
        # Still attach a note claim when market is elevated but no code change
        if light in ("yellow", "red") and obs.verdict_code in _DIRECTIONAL_CODES:
            note = ClaimDraft(
                claim_id="obs.market.context_note",
                text=f"市场情景灯色 {light}，未进一步降级当前观察结论",
                confidence="medium",
                section="observation",
                dashboard_slot="verdict",
                evidence_kind="calc",
                evidence_payload={"light": light, "verdict_code": obs.verdict_code},
            )
            return replace(
                obs,
                reason_trace={**obs.reason_trace, "market_revision": {"applied": False, "light": light}},
                claims=[*obs.claims, note],
            )
        return replace(
            obs,
            reason_trace={**obs.reason_trace, "market_revision": {"applied": False, "light": light}},
        )

    text = VERDICT_TEXTS[new_code]
    conf = _confidence_for(new_code, advisor_ready=advisor_ready)
    rev_claim = ClaimDraft(
        claim_id=f"obs.market.downgrade.{new_code}",
        text=f"市场情景降级：{obs.verdict_code} → {new_code}（{', '.join(reasons)}）；结论：{text}",
        confidence=conf,
        section="observation",
        dashboard_slot="verdict",
        evidence_kind="calc",
        evidence_payload={
            "from": obs.verdict_code,
            "to": new_code,
            "reasons": reasons,
            "light": light,
            "rate_trend": rate_trend,
            "index_pe_percentile": index_pe_percentile,
        },
        calc_trace={
            "formula": "market_revision_downgrade_only",
            "inputs": {
                "from": obs.verdict_code,
                "light": light,
                "rate_trend": rate_trend,
                "index_pe_percentile": index_pe_percentile,
            },
            "outputs": {"to": new_code, "reasons": reasons},
        },
    )
    return ObservationVerdict(
        verdict_code=new_code,
        text=text,
        confidence=conf,
        reason_trace={
            **obs.reason_trace,
            "market_revision": {
                "applied": True,
                "from": obs.verdict_code,
                "to": new_code,
                "reasons": reasons,
                "light": light,
            },
        },
        claims=[*obs.claims, rev_claim],
    )


def apply_policy_risk_revision(
    obs: ObservationVerdict,
    *,
    light: str,
    advisor_ready: bool = False,
) -> ObservationVerdict:
    """Apply U3 policy downgrade; never upgrades. Red may force avoid."""
    new_code, reasons = revise_observation_for_policy(obs.verdict_code, light=light)
    if not reasons and new_code == obs.verdict_code:
        if light in ("yellow", "red") and obs.verdict_code in _DIRECTIONAL_CODES:
            note = ClaimDraft(
                claim_id="obs.policy.context_note",
                text=f"政策风险灯色 {light}，未进一步改写当前观察结论码",
                confidence="medium",
                section="observation",
                dashboard_slot="verdict",
                evidence_kind="calc",
                evidence_payload={"light": light, "verdict_code": obs.verdict_code},
            )
            return replace(
                obs,
                reason_trace={**obs.reason_trace, "policy_revision": {"applied": False, "light": light}},
                claims=[*obs.claims, note],
            )
        return replace(
            obs,
            reason_trace={**obs.reason_trace, "policy_revision": {"applied": False, "light": light}},
        )

    text = VERDICT_TEXTS.get(new_code, new_code)
    conf = _confidence_for(new_code, advisor_ready=advisor_ready)
    rev_claim = ClaimDraft(
        claim_id=f"obs.policy.downgrade.{new_code}",
        text=f"政策风险修订：{obs.verdict_code} → {new_code}（{', '.join(reasons)}）；结论：{text}",
        confidence=conf,
        section="observation",
        dashboard_slot="verdict",
        evidence_kind="calc",
        evidence_payload={
            "from": obs.verdict_code,
            "to": new_code,
            "reasons": reasons,
            "light": light,
        },
        calc_trace={
            "formula": "policy_revision_downgrade_only",
            "inputs": {"from": obs.verdict_code, "light": light},
            "outputs": {"to": new_code, "reasons": reasons},
        },
    )
    return ObservationVerdict(
        verdict_code=new_code,
        text=text,
        confidence=conf,
        reason_trace={
            **obs.reason_trace,
            "policy_revision": {
                "applied": True,
                "from": obs.verdict_code,
                "to": new_code,
                "reasons": reasons,
                "light": light,
            },
        },
        claims=[*obs.claims, rev_claim],
    )


def apply_history_revision(
    obs: ObservationVerdict,
    *,
    earnings_down_unconfirmed: bool,
    value_trap_flag: bool = False,
    advisor_ready: bool = False,
) -> ObservationVerdict:
    """Apply U4 history downgrade; never upgrades."""
    new_code, reasons = revise_observation_for_history(
        obs.verdict_code,
        earnings_down_unconfirmed=earnings_down_unconfirmed,
        value_trap_flag=value_trap_flag,
    )
    if not reasons and new_code == obs.verdict_code:
        return replace(
            obs,
            reason_trace={
                **obs.reason_trace,
                "history_revision": {
                    "applied": False,
                    "earnings_down_unconfirmed": earnings_down_unconfirmed,
                    "value_trap_flag": value_trap_flag,
                },
            },
        )

    # note-only reason without code change
    if new_code == obs.verdict_code and reasons:
        note = ClaimDraft(
            claim_id="obs.history.note",
            text=f"历史约束提示：{', '.join(reasons)}（结论码未改）",
            confidence="medium",
            section="observation",
            dashboard_slot="verdict",
            evidence_kind="calc",
            evidence_payload={"reasons": reasons, "verdict_code": obs.verdict_code},
        )
        return replace(
            obs,
            reason_trace={
                **obs.reason_trace,
                "history_revision": {"applied": False, "reasons": reasons},
            },
            claims=[*obs.claims, note],
        )

    text = VERDICT_TEXTS.get(new_code, new_code)
    conf = _confidence_for(new_code, advisor_ready=advisor_ready)
    rev_claim = ClaimDraft(
        claim_id=f"obs.history.downgrade.{new_code}",
        text=f"历史约束修订：{obs.verdict_code} → {new_code}（{', '.join(reasons)}）；结论：{text}",
        confidence=conf,
        section="observation",
        dashboard_slot="verdict",
        evidence_kind="calc",
        evidence_payload={
            "from": obs.verdict_code,
            "to": new_code,
            "reasons": reasons,
            "earnings_down_unconfirmed": earnings_down_unconfirmed,
            "value_trap_flag": value_trap_flag,
        },
        calc_trace={
            "formula": "history_revision_downgrade_only",
            "inputs": {
                "from": obs.verdict_code,
                "earnings_down_unconfirmed": earnings_down_unconfirmed,
                "value_trap_flag": value_trap_flag,
            },
            "outputs": {"to": new_code, "reasons": reasons},
        },
    )
    return ObservationVerdict(
        verdict_code=new_code,
        text=text,
        confidence=conf,
        reason_trace={
            **obs.reason_trace,
            "history_revision": {
                "applied": True,
                "from": obs.verdict_code,
                "to": new_code,
                "reasons": reasons,
            },
        },
        claims=[*obs.claims, rev_claim],
    )


def apply_expected_return_revision(
    obs: ObservationVerdict,
    *,
    meets_base_hurdle: bool | None,
    advisor_ready: bool = False,
) -> ObservationVerdict:
    new_code, reasons = revise_observation_for_expected_return(
        obs.verdict_code, meets_base_hurdle=meets_base_hurdle
    )
    if not reasons:
        return replace(
            obs,
            reason_trace={
                **obs.reason_trace,
                "expected_return_revision": {
                    "applied": False,
                    "meets_base_hurdle": meets_base_hurdle,
                },
            },
        )
    text = VERDICT_TEXTS.get(new_code, new_code)
    conf = _confidence_for(new_code, advisor_ready=advisor_ready)
    rev_claim = ClaimDraft(
        claim_id=f"obs.return.downgrade.{new_code}",
        text=f"期望回报修订：{obs.verdict_code} → {new_code}（{', '.join(reasons)}）",
        confidence=conf,
        section="observation",
        dashboard_slot="verdict",
        evidence_kind="calc",
        evidence_payload={
            "from": obs.verdict_code,
            "to": new_code,
            "reasons": reasons,
            "meets_base_hurdle": meets_base_hurdle,
        },
    )
    return ObservationVerdict(
        verdict_code=new_code,
        text=text,
        confidence=conf,
        reason_trace={
            **obs.reason_trace,
            "expected_return_revision": {
                "applied": True,
                "from": obs.verdict_code,
                "to": new_code,
                "reasons": reasons,
            },
        },
        claims=[*obs.claims, rev_claim],
    )


def apply_falsifier_revision(
    obs: ObservationVerdict,
    *,
    fired_rule_ids: list[str],
    advisor_ready: bool = False,
) -> ObservationVerdict:
    new_code, reasons = revise_observation_for_falsifiers(
        obs.verdict_code, fired_rule_ids=fired_rule_ids
    )
    if not reasons:
        return replace(
            obs,
            reason_trace={
                **obs.reason_trace,
                "falsifier_revision": {"applied": False, "fired": fired_rule_ids},
            },
        )
    text = VERDICT_TEXTS.get(new_code, new_code)
    conf = _confidence_for(new_code, advisor_ready=advisor_ready)
    rev_claim = ClaimDraft(
        claim_id=f"obs.falsifier.downgrade.{new_code}",
        text=f"证伪规则修订：{obs.verdict_code} → {new_code}（{', '.join(reasons)}）",
        confidence=conf,
        section="observation",
        dashboard_slot="verdict",
        evidence_kind="calc",
        evidence_payload={
            "from": obs.verdict_code,
            "to": new_code,
            "reasons": reasons,
            "fired_rule_ids": fired_rule_ids,
        },
    )
    return ObservationVerdict(
        verdict_code=new_code,
        text=text,
        confidence=conf,
        reason_trace={
            **obs.reason_trace,
            "falsifier_revision": {
                "applied": True,
                "from": obs.verdict_code,
                "to": new_code,
                "reasons": reasons,
                "fired": fired_rule_ids,
            },
        },
        claims=[*obs.claims, rev_claim],
    )


class ObservationRulesEngine:
    def compute(self, **kwargs) -> ObservationVerdict:
        return map_observation(**kwargs)
