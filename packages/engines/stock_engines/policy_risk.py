"""U3: Policy / political risk — pack-driven, evidence URI required, downgrade-only."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from stock_engines.score import ClaimDraft


SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
_DOWNGRADEABLE = frozenset(
    {
        "watch_for_entry",
        "wait_better_price",
        "deep_research",
        "neutral_monitor",
    }
)


def _parse_day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _is_active(event: dict[str, Any], *, today: date) -> bool:
    status = str(event.get("status") or "")
    if status == "expired":
        return False
    exp = _parse_day(event.get("expires_at"))
    if exp is not None and exp < today:
        return False
    return True


def _is_rumor(event: dict[str, Any]) -> bool:
    return str(event.get("status") or "") in ("draft_rumor", "rumor", "draft")


def _is_actionable(event: dict[str, Any]) -> bool:
    """Official / effective policies can move the light; rumors cannot."""
    return str(event.get("status") or "") in ("official", "effective")


@dataclass
class PolicyRiskResult:
    light: str  # green | yellow | red | unevaluated
    confidence: str
    industry_code: str | None
    industry: str | None
    assessed: bool
    active_events: list[dict[str, Any]] = field(default_factory=list)
    rumor_events: list[dict[str, Any]] = field(default_factory=list)
    watch_only: list[dict[str, Any]] = field(default_factory=list)
    claims: list[ClaimDraft] = field(default_factory=list)
    calc_trace: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "light": self.light,
            "confidence": self.confidence,
            "industry_code": self.industry_code,
            "industry": self.industry,
            "assessed": self.assessed,
            "active_events": self.active_events,
            "rumor_events": self.rumor_events,
            "watch_only": self.watch_only,
            "calc_trace": self.calc_trace,
        }


def compute_policy_risk(
    *,
    industry_code: str | None,
    industry: str | None = None,
    symbol: str | None = None,
    events: list[dict[str, Any]] | None = None,
    industry_assessed: bool = False,
    sensitive_industry: bool = False,
    as_of: date | None = None,
) -> PolicyRiskResult:
    today = as_of or date.today()
    claims: list[ClaimDraft] = []
    matched = list(events or [])

    active_official: list[dict[str, Any]] = []
    rumors: list[dict[str, Any]] = []
    for ev in matched:
        if not ev.get("source_uri"):
            # Hard rule: no URI → ignore for light (still note)
            claims.append(
                ClaimDraft(
                    claim_id=f"policy.skip.no_uri.{ev.get('id', 'unknown')}",
                    text=f"政策条目缺少 source_uri，已忽略不计灯：{ev.get('title') or ev.get('id')}",
                    confidence="insufficient_data",
                    section="policy",
                    dashboard_slot="policy",
                    evidence_kind="raw_field",
                    evidence_payload={"event_id": ev.get("id")},
                )
            )
            continue
        if not _is_active(ev, today=today):
            continue
        row = {
            "id": ev.get("id"),
            "title": ev.get("title"),
            "published_at": ev.get("published_at"),
            "source_uri": ev.get("source_uri"),
            "source_type": ev.get("source_type"),
            "severity": ev.get("severity"),
            "direction": ev.get("direction"),
            "status": ev.get("status"),
            "summary": ev.get("summary"),
            "scope": ev.get("scope"),
        }
        if _is_rumor(ev):
            rumors.append(row)
        elif _is_actionable(ev):
            active_official.append(row)
        else:
            # unknown status → watch only
            rumors.append(row)

    # Determine light
    if sensitive_industry and not industry_assessed and not matched:
        light = "unevaluated"
        conf = "insufficient_data"
        claims.append(
            ClaimDraft(
                claim_id="policy.unevaluated.sensitive",
                text=(
                    f"敏感行业 {industry or industry_code or '—'} 政策包未评估，"
                    "暂不给出完整顾问建议（非时评补全）"
                ),
                confidence="insufficient_data",
                section="policy",
                dashboard_slot="policy",
                evidence_kind="raw_field",
                evidence_payload={
                    "industry_code": industry_code,
                    "sensitive": True,
                    "assessed": False,
                },
            )
        )
    else:
        neg = [
            e
            for e in active_official
            if str(e.get("direction")) == "negative"
        ]
        max_sev = 0
        for e in neg:
            max_sev = max(max_sev, SEVERITY_RANK.get(str(e.get("severity")), 0))
        if max_sev >= 3:
            light = "red"
            conf = "high"
        elif max_sev >= 2:
            light = "yellow"
            conf = "medium"
        else:
            light = "green"
            conf = "medium" if industry_assessed or active_official or not sensitive_industry else "low"

        claims.append(
            ClaimDraft(
                claim_id="policy.light",
                text=(
                    f"政策风险灯色 {light}（行业 {industry or industry_code or '—'}；"
                    f"有效官方/落地事件 {len(active_official)}，传闻 {len(rumors)}）"
                ),
                confidence=conf,
                section="policy",
                dashboard_slot="policy",
                evidence_kind="calc",
                evidence_payload={
                    "light": light,
                    "active_n": len(active_official),
                    "rumor_n": len(rumors),
                    "industry_code": industry_code,
                    "symbol": symbol,
                },
                calc_trace={
                    "formula": "policy_light_v1",
                    "inputs": {"max_negative_severity": max_sev, "assessed": industry_assessed},
                    "outputs": {"light": light},
                },
            )
        )

    for e in active_official:
        claims.append(
            ClaimDraft(
                claim_id=f"policy.event.{e.get('id')}",
                text=(
                    f"[{e.get('status')}/{e.get('severity')}] {e.get('title')} "
                    f"（{e.get('direction')}）"
                ),
                confidence="high" if e.get("status") == "effective" else "medium",
                section="policy",
                dashboard_slot="policy",
                evidence_kind="document",
                evidence_payload=e,
            )
        )
    for e in rumors:
        claims.append(
            ClaimDraft(
                claim_id=f"policy.rumor.{e.get('id')}",
                text=f"[传闻/草案·仅观察] {e.get('title')}（不单独否决评分）",
                confidence="low",
                section="policy",
                dashboard_slot="policy",
                evidence_kind="document",
                evidence_payload=e,
            )
        )

    return PolicyRiskResult(
        light=light,
        confidence=conf,
        industry_code=industry_code,
        industry=industry,
        assessed=bool(industry_assessed or matched),
        active_events=active_official,
        rumor_events=rumors,
        watch_only=list(rumors),
        claims=claims,
        calc_trace={
            "matched_n": len(matched),
            "active_official_n": len(active_official),
            "rumor_n": len(rumors),
            "sensitive": sensitive_industry,
            "assessed": industry_assessed,
            "as_of": today.isoformat(),
        },
    )


def revise_observation_for_policy(
    verdict_code: str,
    *,
    light: str,
) -> tuple[str, list[str]]:
    """Downgrade-only. Red negative policy → avoid; yellow blocks entry."""
    reasons: list[str] = []
    if light == "unevaluated":
        # Caller/readiness should already gate; if still directional, soften
        if verdict_code in ("watch_for_entry", "wait_better_price", "deep_research"):
            return "partial_assessment", ["policy_unevaluated"]
        return verdict_code, reasons

    if light == "red":
        if verdict_code in _DOWNGRADEABLE or verdict_code == "partial_assessment":
            return "avoid_until_cleared", ["policy_red"]
        return verdict_code, reasons

    if light == "yellow":
        if verdict_code == "watch_for_entry":
            return "wait_better_price", ["policy_yellow_block_entry"]
        if verdict_code == "deep_research":
            return "neutral_monitor", ["policy_yellow_soften"]
        return verdict_code, reasons

    return verdict_code, reasons


class PolicyRiskEngine:
    def compute(self, **kwargs: Any) -> PolicyRiskResult:
        return compute_policy_risk(**kwargs)
