from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


BANNED_PHRASES = (
    "买入",
    "卖出",
    "强烈推荐",
    "强烈建议买入",
    "增持",
    "减持评级",
    "目标价保证",
    "保证收益",
)


@dataclass
class NarrativeBullet:
    text: str
    claim_ids: list[str] = field(default_factory=list)


@dataclass
class NarrativeBundle:
    why_track: list[NarrativeBullet]
    why_wait: list[NarrativeBullet]
    path_conclusion: str
    thesis: dict[str, list[NarrativeBullet]]
    source: str  # template | llm
    degraded: bool = False
    claims: list[Any] = field(default_factory=list)


def scrub_banned(text: str) -> str:
    out = text
    for p in BANNED_PHRASES:
        if p in out:
            out = out.replace(p, "关注")
    return out


def _pick_claims(claims: list[Any], prefixes: tuple[str, ...], limit: int = 3) -> list[Any]:
    out = []
    for c in claims:
        cid = getattr(c, "claim_id", "") or ""
        if any(cid.startswith(p) or p in cid for p in prefixes):
            out.append(c)
        if len(out) >= limit:
            break
    return out


def build_narrative_templates(
    *,
    company_name: str,
    observation_text: str,
    observation_code: str,
    quality_overall: float | None,
    valuation_score: float | None,
    safety_margin_base: float | None,
    pe_percentile: float | None,
    risk_level: str | None,
    source_claims: list[Any],
) -> NarrativeBundle:
    """Deterministic dashboard + thesis copy bound to existing claim ids."""
    fin = _pick_claims(source_claims, ("fin.",), 4)
    val = _pick_claims(source_claims, ("val.",), 3)
    risk = _pick_claims(source_claims, ("risk.",), 3)

    why_track: list[NarrativeBullet] = []
    for c in fin[:3]:
        why_track.append(
            NarrativeBullet(
                text=scrub_banned(getattr(c, "text", "")),
                claim_ids=[getattr(c, "claim_id", "")],
            )
        )
    if not why_track:
        q = f"{quality_overall:.0f}" if quality_overall is not None else "—"
        why_track.append(
            NarrativeBullet(
                text=scrub_banned(f"{company_name}财务质量综合约 {q}，值得纳入研究跟踪名单。"),
                claim_ids=[],
            )
        )

    why_wait: list[NarrativeBullet] = []
    for c in val[:3]:
        why_wait.append(
            NarrativeBullet(
                text=scrub_banned(getattr(c, "text", "")),
                claim_ids=[getattr(c, "claim_id", "")],
            )
        )
    if safety_margin_base is not None and safety_margin_base < 0.15:
        why_wait.append(
            NarrativeBullet(
                text=scrub_banned(
                    f"相对 Base 的安全边际约 {safety_margin_base * 100:.1f}%，价格保护不足。"
                ),
                claim_ids=[getattr(c, "claim_id", "") for c in val[:1]],
            )
        )
    if observation_code == "partial_assessment":
        why_wait.insert(
            0,
            NarrativeBullet(
                text=scrub_banned(
                    "顾问评估尚未就绪：商业/护城河文档证据或估值完整性不足，当前仅为财务评估。"
                ),
                claim_ids=[],
            ),
        )
    if not why_wait:
        why_wait.append(
            NarrativeBullet(
                text=scrub_banned("估值或不确定性仍需进一步确认，暂不宜将叙事当作结论。"),
                claim_ids=[],
            )
        )

    q_label = "优" if (quality_overall or 0) >= 80 else ("中" if (quality_overall or 0) >= 50 else "弱")
    if pe_percentile is not None and pe_percentile >= 70:
        v_label = "估值偏贵"
    elif pe_percentile is not None and pe_percentile <= 30:
        v_label = "估值偏低"
    else:
        v_label = "估值中性"
    r_label = risk_level or "未知"
    path = scrub_banned(
        f"质量{q_label} → 财务可跟踪 → {v_label} → 风险{r_label} → {observation_text}"
    )

    bull: list[NarrativeBullet] = []
    for c in fin[:2]:
        bull.append(
            NarrativeBullet(
                text=scrub_banned(f"上行逻辑：{getattr(c, 'text', '')}"),
                claim_ids=[getattr(c, "claim_id", "")],
            )
        )
    if valuation_score is not None and valuation_score >= 60:
        bull.append(
            NarrativeBullet(
                text=scrub_banned(f"估值子分约 {valuation_score:.0f}，相对历史并不极端昂贵。"),
                claim_ids=[getattr(c, "claim_id", "") for c in val[:1]],
            )
        )
    if not bull:
        bull.append(NarrativeBullet(text=scrub_banned("上行逻辑证据不足，需补充财务或成长数据。"), claim_ids=[]))

    bear: list[NarrativeBullet] = []
    for c in [*val[:2], *risk[:2]][:3]:
        bear.append(
            NarrativeBullet(
                text=scrub_banned(f"下行风险：{getattr(c, 'text', '')}"),
                claim_ids=[getattr(c, "claim_id", "")],
            )
        )
    if not bear:
        bear.append(NarrativeBullet(text=scrub_banned("主要下行风险尚未结构化，需继续监测。"), claim_ids=[]))

    must_right: list[NarrativeBullet] = [
        NarrativeBullet(
            text=scrub_banned("兑现 Base/Bull 需利润与现金流趋势不显著恶化。"),
            claim_ids=[getattr(c, "claim_id", "") for c in fin[:1]],
        ),
        NarrativeBullet(
            text=scrub_banned("估值情景依赖退出倍数假设成立，且不出现治理/财务一票否决事件。"),
            claim_ids=[getattr(c, "claim_id", "") for c in val[:1]],
        ),
    ]

    change_mind: list[NarrativeBullet] = [
        NarrativeBullet(
            text=scrub_banned("若 ROE 或 OCF/净利润连续显著走弱，将下调质量判断。"),
            claim_ids=[getattr(c, "claim_id", "") for c in fin[:1]],
        ),
        NarrativeBullet(
            text=scrub_banned("若安全边际升至充足且风险未转红，观察结论可切向等待买点确认。"),
            claim_ids=[],
        ),
        NarrativeBullet(
            text=scrub_banned(f"当前规则映射结论为「{observation_text}」（code={observation_code}）。"),
            claim_ids=[],
        ),
    ]

    return NarrativeBundle(
        why_track=why_track,
        why_wait=why_wait,
        path_conclusion=path,
        thesis={
            "bull": bull,
            "bear": bear,
            "what_must_go_right": must_right,
            "what_would_change_my_mind": change_mind,
        },
        source="template",
        degraded=False,
    )


def narrative_to_payload(bundle: NarrativeBundle) -> dict[str, Any]:
    def bullets(items: list[NarrativeBullet]) -> list[dict[str, Any]]:
        return [{"text": scrub_banned(b.text), "claim_ids": list(b.claim_ids)} for b in items]

    return {
        "why_track": bullets(bundle.why_track),
        "why_wait": bullets(bundle.why_wait),
        "path_conclusion": scrub_banned(bundle.path_conclusion),
        "thesis": {k: bullets(v) for k, v in bundle.thesis.items()},
        "source": bundle.source,
        "degraded": bundle.degraded,
    }
