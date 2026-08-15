"""U5: Expected return, position cap, decision package — downgrade-only revise."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_engines.score import ClaimDraft


DEFAULT_EQUITY_RISK_PREMIUM = 0.04  # on top of risk-free
DEFAULT_HORIZON_YEARS = 1.0

VERDICT_ACTIONS = {
    "avoid_until_cleared": "回避 / 不建仓，直至风险或政策约束解除",
    "data_insufficient": "数据不足，不执行倾向性动作",
    "partial_assessment": "仅财务评估，不据此开仓",
    "watch_for_entry": "可小仓跟踪，等待买点确认后再考虑加仓",
    "wait_better_price": "质量可跟踪，等待更好价格 / 更高安全边际",
    "deep_research": "值得深入研究，暂不作为标准开仓信号",
    "neutral_monitor": "持续跟踪，暂不给出倾向性仓位动作",
}


def _implied_return(price: float | None, value: float | None) -> float | None:
    if price is None or value is None or price <= 0:
        return None
    return (float(value) / float(price)) - 1.0


def required_return(
    *,
    risk_free: float | None,
    equity_risk_premium: float = DEFAULT_EQUITY_RISK_PREMIUM,
) -> float | None:
    if risk_free is None:
        return None
    return float(risk_free) + float(equity_risk_premium)


def compute_position_cap_pct(
    *,
    verdict_code: str,
    advisor_ready: bool,
    market_light: str | None = None,
    policy_light: str | None = None,
    risk_level: str | None = None,
    safety_margin_base: float | None = None,
) -> float:
    """Suggested single-name max weight (0–1). Personal discipline helper, not advice."""
    if not advisor_ready or verdict_code in ("partial_assessment", "data_insufficient"):
        return 0.0
    if verdict_code == "avoid_until_cleared" or policy_light == "red":
        return 0.0
    if risk_level == "high" or market_light == "red":
        return 0.02

    if verdict_code == "watch_for_entry":
        cap = 0.08
        if safety_margin_base is not None and safety_margin_base >= 0.25:
            cap = 0.12
        if market_light == "yellow" or policy_light == "yellow":
            cap = min(cap, 0.05)
        return cap
    if verdict_code == "wait_better_price":
        return 0.03
    if verdict_code == "deep_research":
        return 0.02
    if verdict_code == "neutral_monitor":
        return 0.0
    return 0.0


def falsifier_verdict_suggestion(rule_id: str) -> str:
    """Map fired falsifier → suggested observation downgrade."""
    if rule_id in ("risk_veto", "risk_level_high"):
        return "avoid_until_cleared"
    if rule_id in ("safety_margin_negative", "pe_percentile_above_90"):
        return "wait_better_price"
    if rule_id in ("roe_drop_3pp", "ocf_ni_below_0_8"):
        return "neutral_monitor"
    return "neutral_monitor"


@dataclass
class DecisionResult:
    action: str
    verdict_code: str
    expected_return_base: float | None
    expected_return_bear: float | None
    expected_return_bull: float | None
    risk_free: float | None
    required_return: float | None
    meets_base_hurdle: bool | None
    position_cap_pct: float
    horizon_years: float
    equity_risk_premium: float
    assumption_set_id: str | None
    dcf_assumption_set_id: str | None
    falsifiers_fired: list[dict[str, Any]] = field(default_factory=list)
    confidence: str = "medium"
    claims: list[ClaimDraft] = field(default_factory=list)
    calc_trace: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "verdict_code": self.verdict_code,
            "expected_return_base": self.expected_return_base,
            "expected_return_bear": self.expected_return_bear,
            "expected_return_bull": self.expected_return_bull,
            "risk_free": self.risk_free,
            "required_return": self.required_return,
            "meets_base_hurdle": self.meets_base_hurdle,
            "position_cap_pct": self.position_cap_pct,
            "horizon_years": self.horizon_years,
            "equity_risk_premium": self.equity_risk_premium,
            "assumption_set_id": self.assumption_set_id,
            "dcf_assumption_set_id": self.dcf_assumption_set_id,
            "falsifiers_fired": self.falsifiers_fired,
            "confidence": self.confidence,
            "calc_trace": self.calc_trace,
        }


def compute_decision(
    *,
    verdict_code: str,
    advisor_ready: bool,
    price: float | None,
    base_value: float | None,
    bear_value: float | None,
    bull_value: float | None,
    risk_free: float | None,
    market_light: str | None = None,
    policy_light: str | None = None,
    risk_level: str | None = None,
    safety_margin_base: float | None = None,
    equity_risk_premium: float = DEFAULT_EQUITY_RISK_PREMIUM,
    horizon_years: float = DEFAULT_HORIZON_YEARS,
    assumption_set_id: str | None = None,
    dcf_assumption_set_id: str | None = None,
    falsifiers_fired: list[dict[str, Any]] | None = None,
) -> DecisionResult:
    claims: list[ClaimDraft] = []
    ret_base = _implied_return(price, base_value)
    ret_bear = _implied_return(price, bear_value)
    ret_bull = _implied_return(price, bull_value)
    req = required_return(risk_free=risk_free, equity_risk_premium=equity_risk_premium)

    meets: bool | None = None
    if ret_base is not None and req is not None:
        meets = ret_base >= req

    action = VERDICT_ACTIONS.get(verdict_code, "持续跟踪（非投资建议）")
    cap = compute_position_cap_pct(
        verdict_code=verdict_code,
        advisor_ready=advisor_ready,
        market_light=market_light,
        policy_light=policy_light,
        risk_level=risk_level,
        safety_margin_base=safety_margin_base,
    )

    conf = "medium"
    if ret_base is None or req is None:
        conf = "insufficient_data"
    elif not advisor_ready:
        conf = "low"

    claims.append(
        ClaimDraft(
            claim_id="decision.action",
            text=f"决策动作（规则）：{action}",
            confidence=conf,
            section="decision",
            dashboard_slot="decision",
            evidence_kind="calc",
            evidence_payload={"verdict_code": verdict_code, "action": action},
        )
    )
    if ret_base is not None:
        claims.append(
            ClaimDraft(
                claim_id="decision.expected_return.base",
                text=(
                    f"相对 Base 情景隐含回报约 {ret_base * 100:.1f}%"
                    f"（口径：价值/现价−1，示意 horizon≈{horizon_years:.0f}y，非承诺收益）"
                ),
                confidence=conf,
                section="decision",
                dashboard_slot="decision",
                evidence_kind="calc",
                evidence_payload={
                    "price": price,
                    "base_value": base_value,
                    "implied_return": ret_base,
                    "horizon_years": horizon_years,
                },
                calc_trace={
                    "formula": "base_value/price - 1",
                    "inputs": {"price": price, "base_value": base_value},
                    "outputs": {"implied_return": ret_base},
                },
            )
        )
    if req is not None:
        claims.append(
            ClaimDraft(
                claim_id="decision.hurdle",
                text=(
                    f"机会成本门槛约 {req * 100:.1f}% = 无风险 "
                    f"{(risk_free or 0) * 100:.2f}% + 风险溢价 {equity_risk_premium * 100:.1f}%"
                    + (
                        "；Base 隐含回报达标"
                        if meets
                        else "；Base 隐含回报未达门槛" if meets is False else ""
                    )
                ),
                confidence="medium" if risk_free is not None else "insufficient_data",
                section="decision",
                dashboard_slot="decision",
                evidence_kind="calc",
                evidence_payload={
                    "risk_free": risk_free,
                    "equity_risk_premium": equity_risk_premium,
                    "required_return": req,
                    "meets_base_hurdle": meets,
                },
            )
        )
    claims.append(
        ClaimDraft(
            claim_id="decision.position_cap",
            text=f"单票建议仓位上限 {cap * 100:.0f}%（纪律辅助，非投资建议）",
            confidence=conf,
            section="decision",
            dashboard_slot="decision",
            evidence_kind="calc",
            evidence_payload={
                "position_cap_pct": cap,
                "market_light": market_light,
                "policy_light": policy_light,
                "risk_level": risk_level,
                "safety_margin_base": safety_margin_base,
            },
        )
    )
    if assumption_set_id or dcf_assumption_set_id:
        claims.append(
            ClaimDraft(
                claim_id="decision.assumptions",
                text=(
                    f"本结论绑定假设集 exit_pe={assumption_set_id or '—'} / "
                    f"dcf={dcf_assumption_set_id or '—'}；改假设需重跑分析"
                ),
                confidence="high",
                section="decision",
                dashboard_slot="decision",
                evidence_kind="raw_field",
                evidence_payload={
                    "assumption_set_id": assumption_set_id,
                    "dcf_assumption_set_id": dcf_assumption_set_id,
                },
            )
        )
    fired = list(falsifiers_fired or [])
    if fired:
        claims.append(
            ClaimDraft(
                claim_id="decision.falsifiers.fired",
                text=f"当前快照已触发 {len(fired)} 条证伪规则（详见跟踪告警）",
                confidence="high",
                section="decision",
                dashboard_slot="decision",
                evidence_kind="calc",
                evidence_payload={"fired": fired},
            )
        )

    return DecisionResult(
        action=action,
        verdict_code=verdict_code,
        expected_return_base=ret_base,
        expected_return_bear=ret_bear,
        expected_return_bull=ret_bull,
        risk_free=risk_free,
        required_return=req,
        meets_base_hurdle=meets,
        position_cap_pct=cap,
        horizon_years=horizon_years,
        equity_risk_premium=equity_risk_premium,
        assumption_set_id=assumption_set_id,
        dcf_assumption_set_id=dcf_assumption_set_id,
        falsifiers_fired=fired,
        confidence=conf,
        claims=claims,
        calc_trace={
            "ret_base": ret_base,
            "req": req,
            "meets": meets,
            "cap": cap,
        },
    )


def revise_observation_for_expected_return(
    verdict_code: str,
    *,
    meets_base_hurdle: bool | None,
) -> tuple[str, list[str]]:
    """If Base implied return fails hurdle, block entry-oriented verdict."""
    if meets_base_hurdle is False and verdict_code == "watch_for_entry":
        return "wait_better_price", ["expected_return_below_hurdle"]
    return verdict_code, []


def revise_observation_for_falsifiers(
    verdict_code: str,
    *,
    fired_rule_ids: list[str],
) -> tuple[str, list[str]]:
    """Downgrade from currently fired falsifiers (strongest wins)."""
    if not fired_rule_ids:
        return verdict_code, []
    suggestions = [falsifier_verdict_suggestion(r) for r in fired_rule_ids]
    rank = {
        "avoid_until_cleared": 4,
        "neutral_monitor": 3,
        "wait_better_price": 2,
        "deep_research": 1,
        "watch_for_entry": 0,
        "partial_assessment": 0,
        "data_insufficient": 0,
    }
    best = verdict_code
    best_score = rank.get(verdict_code, 0)
    reasons: list[str] = []
    for sug in suggestions:
        sc = rank.get(sug, 0)
        if sc > best_score:
            best = sug
            best_score = sc
            reasons = [f"falsifier_to_{sug}"]
        elif sc == best_score and sug != verdict_code:
            reasons.append(f"falsifier_to_{sug}")
    if best != verdict_code:
        return best, reasons or ["falsifier_downgrade"]
    return verdict_code, []


class DecisionEngine:
    def compute(self, **kwargs: Any) -> DecisionResult:
        return compute_decision(**kwargs)
