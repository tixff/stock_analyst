"""Structured falsification rules for tracking alerts (M5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FalsifierRule:
    rule_id: str
    metric_id: str
    op: str  # lt | gt | lte | gte | eq | is_true
    threshold: float | bool | None
    window: str  # last | last_n_avg | delta
    message: str
    claim_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "metric_id": self.metric_id,
            "op": self.op,
            "threshold": self.threshold,
            "window": self.window,
            "message": self.message,
            "claim_ids": self.claim_ids,
        }


@dataclass
class FiredAlert:
    rule_id: str
    message: str
    metric_id: str
    observed: float | bool | None
    threshold: float | bool | None
    claim_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "message": self.message,
            "metric_id": self.metric_id,
            "observed": self.observed,
            "threshold": self.threshold,
            "claim_ids": self.claim_ids,
        }


def _cmp(op: str, observed: float | bool | None, threshold: float | bool | None) -> bool:
    if observed is None or threshold is None:
        return False
    if op == "is_true":
        return bool(observed) is True
    try:
        o = float(observed)  # type: ignore[arg-type]
        t = float(threshold)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    if op == "lt":
        return o < t
    if op == "lte":
        return o <= t
    if op == "gt":
        return o > t
    if op == "gte":
        return o >= t
    if op == "eq":
        return abs(o - t) < 1e-9
    return False


def build_falsifiers(
    *,
    roe_last: float | None = None,
    roe_prev: float | None = None,
    ocf_to_ni: float | None = None,
    safety_margin_base: float | None = None,
    pe_percentile: float | None = None,
    veto: bool = False,
    risk_level: str | None = None,
) -> list[FalsifierRule]:
    """Default tracking rules derived from latest analysis snapshot."""
    rules: list[FalsifierRule] = []

    if roe_last is not None and roe_prev is not None:
        # fire if ROE drops more than 3pp YoY
        rules.append(
            FalsifierRule(
                rule_id="roe_drop_3pp",
                metric_id="roe",
                op="lt",
                threshold=-0.03,
                window="delta",
                message="ROE 同比下滑超过 3 个百分点（证伪：盈利能力走弱）",
                claim_ids=["fin.roe.level"] if False else [],
            )
        )
    if ocf_to_ni is not None:
        rules.append(
            FalsifierRule(
                rule_id="ocf_ni_below_0_8",
                metric_id="ocf_to_ni",
                op="lt",
                threshold=0.8,
                window="last",
                message="OCF/净利润低于 0.8（证伪：现金流质量恶化）",
            )
        )
    if safety_margin_base is not None:
        rules.append(
            FalsifierRule(
                rule_id="safety_margin_negative",
                metric_id="safety_margin_base",
                op="lt",
                threshold=0.0,
                window="last",
                message="相对 Base 安全边际转负（证伪：价格相对价值转贵）",
            )
        )
    if pe_percentile is not None:
        rules.append(
            FalsifierRule(
                rule_id="pe_percentile_above_90",
                metric_id="pe_percentile",
                op="gt",
                threshold=90.0,
                window="last",
                message="PE 历史分位高于 90（证伪：估值极端偏贵）",
            )
        )
    rules.append(
        FalsifierRule(
            rule_id="risk_veto",
            metric_id="veto",
            op="is_true",
            threshold=True,
            window="last",
            message="风险一票否决触发（证伪：高风险未解除）",
        )
    )
    if risk_level is not None:
        rules.append(
            FalsifierRule(
                rule_id="risk_level_high",
                metric_id="risk_level_high",
                op="is_true",
                threshold=True,
                window="last",
                message="风险等级升至 high（证伪：风险升温）",
            )
        )
    return rules


def evaluate_falsifiers(
    rules: list[FalsifierRule] | list[dict[str, Any]],
    snapshot: dict[str, Any],
) -> list[FiredAlert]:
    """Evaluate rules against a flat snapshot of metric values."""
    fired: list[FiredAlert] = []
    for raw in rules:
        rule = raw if isinstance(raw, FalsifierRule) else FalsifierRule(
            rule_id=raw["rule_id"],
            metric_id=raw["metric_id"],
            op=raw["op"],
            threshold=raw.get("threshold"),
            window=raw.get("window", "last"),
            message=raw.get("message", ""),
            claim_ids=list(raw.get("claim_ids") or []),
        )

        observed: float | bool | None
        if rule.rule_id == "roe_drop_3pp":
            last = snapshot.get("roe_last")
            prev = snapshot.get("roe_prev")
            if last is None or prev is None:
                continue
            observed = float(last) - float(prev)
        elif rule.metric_id == "veto":
            observed = bool(snapshot.get("veto"))
        elif rule.metric_id == "risk_level_high":
            observed = snapshot.get("risk_level") == "high"
        else:
            observed = snapshot.get(rule.metric_id)
            if observed is None and rule.metric_id == "ocf_to_ni":
                observed = snapshot.get("ocf_to_ni")
            if observed is None and rule.metric_id == "safety_margin_base":
                observed = snapshot.get("safety_margin_base")
            if observed is None and rule.metric_id == "pe_percentile":
                observed = snapshot.get("pe_percentile")

        if _cmp(rule.op, observed, rule.threshold):
            fired.append(
                FiredAlert(
                    rule_id=rule.rule_id,
                    message=rule.message,
                    metric_id=rule.metric_id,
                    observed=observed if not isinstance(observed, bool) else observed,
                    threshold=rule.threshold,
                    claim_ids=rule.claim_ids,
                )
            )
    return fired
