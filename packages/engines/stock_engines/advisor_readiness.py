"""U0: Advisor readiness gate — when false, only L1 financial assessment is allowed."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# Tunable thresholds (U0). Market/policy flags reserved for U2/U3.
MIN_FISCAL_YEARS = 5
MIN_BUSINESS_SIX_Q_HITS = 3
MIN_MOAT_DOC_EVIDENCE = 1
MIN_INVESTMENT_COVERED_WEIGHT = 70.0
REQUIRE_MARKET_CONTEXT = False
REQUIRE_POLICY_STATE = False


@dataclass
class ReadinessGap:
    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


@dataclass
class AdvisorReadiness:
    ready: bool
    gaps: list[ReadinessGap] = field(default_factory=list)
    checks: dict[str, Any] = field(default_factory=dict)

    @property
    def layer(self) -> str:
        """financial = L1 only; advisor = L2 allowed."""
        return "advisor" if self.ready else "financial"

    def to_dict(self) -> dict[str, Any]:
        return {
            "advisor_ready": self.ready,
            "layer": self.layer,
            "gaps": [g.to_dict() for g in self.gaps],
            "checks": self.checks,
        }


def count_moat_doc_evidence(moat_claims: list[Any] | None) -> int:
    """Document-backed moat claims (not insufficient placeholders)."""
    n = 0
    for c in moat_claims or []:
        kind = getattr(c, "evidence_kind", None) or (c.get("evidence_kind") if isinstance(c, dict) else None)
        conf = getattr(c, "confidence", None) or (c.get("confidence") if isinstance(c, dict) else None)
        if kind == "document" and conf not in (None, "insufficient_data"):
            n += 1
    return n


def business_has_document_uri(business_claims: list[Any] | None) -> bool:
    for c in business_claims or []:
        payload = getattr(c, "evidence_payload", None)
        if payload is None and isinstance(c, dict):
            payload = c.get("evidence_payload") or {}
        if not isinstance(payload, dict):
            continue
        uri = payload.get("source_uri")
        if uri:
            return True
        # checklist summary may not carry uri; any doc hit claim does
        if payload.get("quote") and payload.get("keyword"):
            return True
    return False


def evaluate_advisor_readiness(
    *,
    fiscal_year_count: int,
    quality_overall: float | None,
    valuation_confidence: str | None,
    business_six_q_hits: int,
    business_has_doc_evidence: bool,
    moat_doc_evidence_count: int,
    veto: bool = False,
    market_context_ok: bool | None = None,
    policy_state_ok: bool | None = None,
    min_fiscal_years: int = MIN_FISCAL_YEARS,
    min_business_six_q_hits: int = MIN_BUSINESS_SIX_Q_HITS,
    min_moat_doc_evidence: int = MIN_MOAT_DOC_EVIDENCE,
    require_market_context: bool = REQUIRE_MARKET_CONTEXT,
    require_policy_state: bool = REQUIRE_POLICY_STATE,
) -> AdvisorReadiness:
    """Return whether L2 advisor verdict / Investment Score display is allowed."""
    gaps: list[ReadinessGap] = []
    checks: dict[str, Any] = {
        "fiscal_year_count": fiscal_year_count,
        "min_fiscal_years": min_fiscal_years,
        "quality_overall": quality_overall,
        "valuation_confidence": valuation_confidence,
        "business_six_q_hits": business_six_q_hits,
        "min_business_six_q_hits": min_business_six_q_hits,
        "business_has_doc_evidence": business_has_doc_evidence,
        "moat_doc_evidence_count": moat_doc_evidence_count,
        "min_moat_doc_evidence": min_moat_doc_evidence,
        "veto": veto,
        "require_market_context": require_market_context,
        "require_policy_state": require_policy_state,
        "market_context_ok": market_context_ok,
        "policy_state_ok": policy_state_ok,
    }

    if fiscal_year_count < min_fiscal_years:
        gaps.append(
            ReadinessGap(
                code="fiscal_years",
                message=f"财务年报年数不足（{fiscal_year_count}/{min_fiscal_years}）",
            )
        )
    if quality_overall is None:
        gaps.append(ReadinessGap(code="quality_overall", message="财务质量综合分缺失"))
    if valuation_confidence == "insufficient_data" or valuation_confidence is None:
        gaps.append(
            ReadinessGap(
                code="valuation",
                message="估值数据不足或未完成（degraded/insufficient 时不给出顾问建议）",
            )
        )
    if business_six_q_hits < min_business_six_q_hits:
        gaps.append(
            ReadinessGap(
                code="business_six_q",
                message=f"商业六问证据不足（命中 {business_six_q_hits}/{min_business_six_q_hits}）",
            )
        )
    if not business_has_doc_evidence:
        gaps.append(
            ReadinessGap(
                code="business_doc",
                message="商业模式缺少可引用年报文档证据",
            )
        )
    if moat_doc_evidence_count < min_moat_doc_evidence:
        gaps.append(
            ReadinessGap(
                code="moat_doc",
                message=f"护城河缺少年报文档证据（{moat_doc_evidence_count}/{min_moat_doc_evidence}）",
            )
        )
    if veto:
        gaps.append(ReadinessGap(code="veto", message="存在风险一票否决，顾问评估未就绪"))

    if require_market_context and not market_context_ok:
        gaps.append(ReadinessGap(code="market_context", message="市场情景未评估（U2）"))
    if require_policy_state and not policy_state_ok:
        gaps.append(ReadinessGap(code="policy_state", message="政策风险状态未评估（U3）"))

    return AdvisorReadiness(ready=len(gaps) == 0, gaps=gaps, checks=checks)


def gate_investment_score_display(
    *,
    overall: float | None,
    covered_weight: float,
    advisor_ready: bool,
    min_covered_weight: float = MIN_INVESTMENT_COVERED_WEIGHT,
) -> dict[str, Any]:
    """Suppress Investment Score overall when advisor layer is not ready or coverage thin."""
    suppressed = False
    reason: str | None = None
    display = overall
    if not advisor_ready:
        suppressed = True
        reason = "advisor_not_ready"
        display = None
    elif covered_weight < min_covered_weight:
        suppressed = True
        reason = "covered_weight_below_min"
        display = None
    return {
        "overall": display,
        "overall_raw": overall,
        "display_suppressed": suppressed,
        "suppress_reason": reason,
        "min_covered_weight": min_covered_weight,
    }
