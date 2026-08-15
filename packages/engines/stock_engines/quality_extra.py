"""M4/V2 quality extras: moat / business / governance (document-aware).

U1: financial persistence is NOT moat. Moat score requires document evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import pstdev
from typing import Any

from stock_engines.doc_rules import (
    QUESTION_LABELS,
    SOFT_LABELS,
    chunks_from_dicts,
    find_market_share_quote,
    match_business_checklist,
    match_soft_moats,
)
from stock_engines.financial import MetricSeries
from stock_engines.score import ClaimDraft

# Business six-Q: without these, dimension does not enter Investment Score
CRITICAL_BUSINESS_QUESTIONS = ("how_earns", "customers")


def _clamp(score: float) -> float:
    return max(0.0, min(100.0, score))


def _avg_last_n(series: MetricSeries | None, n: int = 5) -> float | None:
    if series is None:
        return None
    vals = [p.value for p in series.points if p.value is not None][-n:]
    if not vals:
        return None
    return sum(vals) / len(vals)


def _vals(series: MetricSeries | None, n: int = 5) -> list[float]:
    if series is None:
        return []
    return [float(p.value) for p in series.points if p.value is not None][-n:]


def _stability_score(vals: list[float]) -> float | None:
    if len(vals) < 2:
        return None
    mean = sum(vals) / len(vals)
    if mean == 0:
        return 50.0
    cv = pstdev(vals) / abs(mean)
    return _clamp(100 - cv * 200)


def _trend_score(vals: list[float]) -> float | None:
    if len(vals) < 2:
        return None
    delta = vals[-1] - vals[0]
    return _clamp(55 + delta * 250)


@dataclass
class DimScore:
    score: float | None
    confidence: str
    claims: list[ClaimDraft] = field(default_factory=list)
    subscores: dict[str, float | None] = field(default_factory=dict)


def compute_moat(
    metrics: list[MetricSeries],
    *,
    peer_gross_margins: list[float] | None = None,
    peer_net_margins: list[float] | None = None,
    document_chunks: list[dict[str, Any]] | None = None,
) -> DimScore:
    """Moat score = document-backed only. Financial proxies → economic_persistence."""
    by_id = {m.metric_id: m for m in metrics}
    claims: list[ClaimDraft] = []
    persistence_parts: list[float] = []
    moat_parts: list[float] = []
    subs: dict[str, float | None] = {
        "economic_persistence": None,
        "margin_stability": None,
        "roe_persistence": None,
        "peer_relative_margin": None,
        "margin_trend": None,
        "brand": None,
        "network_effects": None,
        "switching_costs": None,
        "scarce_assets": None,
        "doc_evidence_count": 0.0,
    }

    # --- Economic profit persistence (NOT moat) ---
    gm_vals = _vals(by_id.get("gross_margin"))
    stab = _stability_score(gm_vals)
    if stab is not None:
        subs["margin_stability"] = stab
        persistence_parts.append(stab)
        claims.append(
            ClaimDraft(
                claim_id="persist.margin_stability",
                text=f"经济利润持续性·毛利率稳定 {stab:.0f}（近{len(gm_vals)}年；非护城河）",
                confidence="high",
                section="persistence",
                dashboard_slot="moat",
                evidence_kind="calc",
                evidence_payload={"values": gm_vals, "score": stab, "role": "persistence_not_moat"},
                metric_id="gross_margin",
            )
        )

    roe_vals = _vals(by_id.get("roe"))
    roe_stab = _stability_score(roe_vals)
    roe_avg = _avg_last_n(by_id.get("roe"))
    if roe_stab is not None and roe_avg is not None:
        level = _clamp(40 + roe_avg * 200)
        persist = (roe_stab + level) / 2
        subs["roe_persistence"] = persist
        persistence_parts.append(persist)
        claims.append(
            ClaimDraft(
                claim_id="persist.roe_persistence",
                text=f"经济利润持续性·ROE {persist:.0f}（均值 {roe_avg:.1%}；非护城河）",
                confidence="high",
                section="persistence",
                dashboard_slot="moat",
                evidence_kind="calc",
                evidence_payload={
                    "roe_avg": roe_avg,
                    "stability": roe_stab,
                    "role": "persistence_not_moat",
                },
                metric_id="roe",
            )
        )

    own_gm = _avg_last_n(by_id.get("gross_margin"))
    own_nm = _avg_last_n(by_id.get("net_margin"))
    peer_gm = [g for g in (peer_gross_margins or []) if g is not None]
    peer_nm = [n for n in (peer_net_margins or []) if n is not None]
    if own_gm is not None and len(peer_gm) >= 1:
        peer_mean = sum(peer_gm) / len(peer_gm)
        premium = own_gm - peer_mean
        rel = _clamp(50 + premium * 200)
        subs["peer_relative_margin"] = rel
        persistence_parts.append(rel)
        claims.append(
            ClaimDraft(
                claim_id="persist.peer_relative_gm",
                text=(
                    f"经济利润持续性·毛利率相对同业 {rel:.0f}"
                    f"（自身 {own_gm:.1%} vs 同业均值 {peer_mean:.1%}；非护城河）"
                ),
                confidence="medium",
                section="persistence",
                dashboard_slot="moat",
                evidence_kind="peer",
                evidence_payload={
                    "own": own_gm,
                    "peer_mean": peer_mean,
                    "peer_n": len(peer_gm),
                    "own_nm": own_nm,
                    "peer_nm_mean": sum(peer_nm) / len(peer_nm) if peer_nm else None,
                    "role": "persistence_not_moat",
                },
                metric_id="gross_margin",
            )
        )
    elif own_gm is not None:
        claims.append(
            ClaimDraft(
                claim_id="persist.peer_relative.skipped",
                text="同业毛利率样本不足，持续性未计入相对同业项",
                confidence="insufficient_data",
                section="persistence",
                dashboard_slot="moat",
                evidence_kind="raw_field",
                evidence_payload={"reason": "no_peer_margins"},
            )
        )

    trend = _trend_score(gm_vals)
    if trend is not None:
        subs["margin_trend"] = trend
        persistence_parts.append(trend)
        claims.append(
            ClaimDraft(
                claim_id="persist.margin_trend",
                text=f"经济利润持续性·毛利率趋势 {trend:.0f}（非护城河）",
                confidence="medium",
                section="persistence",
                dashboard_slot="moat",
                evidence_kind="calc",
                evidence_payload={"values": gm_vals, "score": trend, "role": "persistence_not_moat"},
                metric_id="gross_margin",
            )
        )

    if persistence_parts:
        subs["economic_persistence"] = sum(persistence_parts) / len(persistence_parts)
        claims.insert(
            0,
            ClaimDraft(
                claim_id="persist.summary",
                text=(
                    f"经济利润持续性综合 {subs['economic_persistence']:.0f}"
                    "（财务代理，不计入护城河 Investment Score 维）"
                ),
                confidence="medium",
                section="persistence",
                dashboard_slot="moat",
                evidence_kind="calc",
                evidence_payload={
                    "economic_persistence": subs["economic_persistence"],
                    "n_parts": len(persistence_parts),
                },
            ),
        )

    # --- Document-backed moat only ---
    chunks = chunks_from_dicts(document_chunks)
    soft_hits = match_soft_moats(chunks) if chunks else {k: None for k in SOFT_LABELS}
    for soft, label in SOFT_LABELS.items():
        hit = soft_hits.get(soft)
        if hit:
            soft_score = 62.0
            subs[soft] = soft_score
            moat_parts.append(soft_score)
            claims.append(
                ClaimDraft(
                    claim_id=f"moat.{soft}.doc",
                    text=f"护城河·{label}：年报摘录命中「{hit['keyword']}」（低置信，须引用原文）",
                    confidence="low",
                    section="moat",
                    dashboard_slot="moat",
                    evidence_kind="document",
                    evidence_payload={
                        "dimension": soft,
                        "keyword": hit["keyword"],
                        "quote": hit["quote"],
                        "page": hit.get("page"),
                        "source_uri": hit.get("source_uri"),
                    },
                )
            )
        else:
            claims.append(
                ClaimDraft(
                    claim_id=f"moat.{soft}.insufficient",
                    text=f"护城河·{label} 无年报可引用摘录，不打印象分",
                    confidence="insufficient_data",
                    section="moat",
                    dashboard_slot="moat",
                    evidence_kind="raw_field",
                    evidence_payload={"dimension": soft},
                )
            )

    share = find_market_share_quote(chunks) if chunks else None
    if share:
        claims.append(
            ClaimDraft(
                claim_id="moat.market_share.quoted",
                text=f"年报出现可引用份额表述约 {share['value_pct']:.1f}%（需人工核验口径）",
                confidence="medium",
                section="moat",
                dashboard_slot="moat",
                evidence_kind="document",
                evidence_payload={
                    "quote": share["quote"],
                    "value_pct": share["value_pct"],
                    "page": share.get("page"),
                    "source_uri": share.get("source_uri"),
                },
            )
        )
    else:
        claims.append(
            ClaimDraft(
                claim_id="moat.market_share.missing",
                text="未找到可验证份额数据，不编造市占条形图",
                confidence="insufficient_data",
                section="moat",
                dashboard_slot="moat",
                evidence_kind="raw_field",
                evidence_payload={"reason": "no_share_quote"},
            )
        )

    doc_evidence = sum(
        1
        for c in claims
        if c.evidence_kind == "document" and c.confidence != "insufficient_data"
    )
    subs["doc_evidence_count"] = float(doc_evidence)

    if not moat_parts:
        persist_note = ""
        if subs.get("economic_persistence") is not None:
            persist_note = f"；经济利润持续性={subs['economic_persistence']:.0f}"
        claims.append(
            ClaimDraft(
                claim_id="moat.score.suppressed",
                text=(
                    "护城河维无文档证据，得分置空（不把毛利/ROE 持续性当作护城河）"
                    + persist_note
                ),
                confidence="insufficient_data",
                section="moat",
                dashboard_slot="moat",
                evidence_kind="calc",
                evidence_payload={
                    "moat_score": None,
                    "economic_persistence": subs.get("economic_persistence"),
                    "doc_evidence_count": doc_evidence,
                },
            )
        )
        return DimScore(score=None, confidence="insufficient_data", claims=claims, subscores=subs)

    score = sum(moat_parts) / len(moat_parts)
    conf = "medium" if len(moat_parts) >= 2 else "low"
    claims.insert(
        0 if not persistence_parts else 1,
        ClaimDraft(
            claim_id="moat.score.summary",
            text=f"护城河（仅文档证据）{score:.0f}，证据条数 {doc_evidence}",
            confidence=conf,
            section="moat",
            dashboard_slot="moat",
            evidence_kind="calc",
            evidence_payload={
                "score": score,
                "doc_evidence_count": doc_evidence,
                "n_parts": len(moat_parts),
            },
        ),
    )
    return DimScore(score=score, confidence=conf, claims=claims, subscores=subs)


def compute_business(
    *,
    has_document_excerpt: bool = False,
    document_count: int = 0,
    revenue_avg: float | None = None,
    document_chunks: list[dict[str, Any]] | None = None,
) -> DimScore:
    claims: list[ClaimDraft] = []
    chunks = chunks_from_dicts(document_chunks)
    checklist = {qid: False for qid in QUESTION_LABELS}

    if chunks:
        hits = match_business_checklist(chunks)
        for qid, hit in hits.items():
            if hit:
                checklist[qid] = True
                claims.append(
                    ClaimDraft(
                        claim_id=f"biz.{qid}",
                        text=f"商业六问·{QUESTION_LABELS[qid]}：命中「{hit['keyword']}」",
                        confidence="medium",
                        section="business",
                        dashboard_slot="business",
                        evidence_kind="document",
                        evidence_payload={
                            "question": qid,
                            "keyword": hit["keyword"],
                            "quote": hit["quote"],
                            "page": hit.get("page"),
                            "source_uri": hit.get("source_uri"),
                            "checklist": checklist,
                        },
                    )
                )
            else:
                claims.append(
                    ClaimDraft(
                        claim_id=f"biz.{qid}.missing",
                        text=f"商业六问·{QUESTION_LABELS[qid]}：年报摘录未命中关键词",
                        confidence="insufficient_data",
                        section="business",
                        dashboard_slot="business",
                        evidence_kind="document",
                        evidence_payload={"question": qid, "checklist": checklist},
                    )
                )
        covered = sum(1 for v in checklist.values() if v)
        completeness = _clamp(covered / len(checklist) * 100)
        critical_ok = all(checklist.get(q) for q in CRITICAL_BUSINESS_QUESTIONS)
        missing_critical = [q for q in CRITICAL_BUSINESS_QUESTIONS if not checklist.get(q)]

        if not critical_ok:
            conf = "insufficient_data"
            score = None
            claims.insert(
                0,
                ClaimDraft(
                    claim_id="biz.critical.missing",
                    text=(
                        "商业维不计入 Investment Score：缺少关键六问 "
                        f"{', '.join(QUESTION_LABELS[q] for q in missing_critical)}"
                        f"（完整度 {covered}/{len(checklist)}）"
                    ),
                    confidence="insufficient_data",
                    section="business",
                    dashboard_slot="business",
                    evidence_kind="document",
                    evidence_payload={
                        "checklist": checklist,
                        "missing_critical": missing_critical,
                        "covered": covered,
                    },
                ),
            )
        else:
            score = completeness
            conf = "medium" if covered >= 4 else "low"
            claims.insert(
                0,
                ClaimDraft(
                    claim_id="biz.checklist.summary",
                    text=f"商业模式完整度 {covered}/{len(checklist)}（规则关键词命中，非 LLM 编造）",
                    confidence=conf,
                    section="business",
                    dashboard_slot="business",
                    evidence_kind="document",
                    evidence_payload={
                        "checklist": checklist,
                        "document_count": document_count or 1,
                        "covered": covered,
                        "critical_ok": True,
                    },
                ),
            )
        return DimScore(
            score=score,
            confidence=conf,
            claims=claims,
            subscores={
                "completeness": completeness,
                "six_q_hits": float(covered),
                "six_q_total": float(len(checklist)),
                "critical_ok": 1.0 if critical_ok else 0.0,
            },
        )

    if has_document_excerpt:
        checklist["sells_what"] = True
        checklist["how_earns"] = True
        covered = sum(1 for v in checklist.values() if v)
        completeness = _clamp(covered / len(checklist) * 100)
        claims.append(
            ClaimDraft(
                claim_id="biz.checklist.partial",
                text=(
                    f"商业模式完整度 {covered}/{len(checklist)}（仅有摘录标记、无结构化六问命中；"
                    "不计入 Investment Score）"
                ),
                confidence="insufficient_data",
                section="business",
                dashboard_slot="business",
                evidence_kind="document",
                evidence_payload={"checklist": checklist, "document_count": document_count},
            )
        )
        return DimScore(
            score=None,
            confidence="insufficient_data",
            claims=claims,
            subscores={
                "completeness": completeness,
                "six_q_hits": float(covered),
                "six_q_total": float(len(checklist)),
                "critical_ok": 0.0,
            },
        )

    claims.append(
        ClaimDraft(
            claim_id="biz.annual_report.missing",
            text="缺年报正文，商业六问无法核验；商业维得分置空，不编造市占或 TAM",
            confidence="insufficient_data",
            section="business",
            dashboard_slot="business",
            evidence_kind="raw_field",
            evidence_payload={"document_count": document_count, "checklist": checklist},
        )
    )
    if revenue_avg is not None:
        claims.append(
            ClaimDraft(
                claim_id="biz.revenue.trackable",
                text=f"收入序列可跟踪（近五年均值约 {revenue_avg:,.0f}），但商业模式叙述仍缺文本证据",
                confidence="low",
                section="business",
                dashboard_slot="business",
                evidence_kind="calc",
                evidence_payload={"revenue_avg": revenue_avg},
                metric_id="revenue",
            )
        )
    return DimScore(
        score=None,
        confidence="insufficient_data",
        claims=claims,
        subscores={
            "completeness": None,
            "six_q_hits": 0.0,
            "six_q_total": float(len(checklist)),
            "critical_ok": 0.0,
        },
    )


def compute_governance(
    metrics: list[MetricSeries],
    *,
    veto: bool = False,
    risk_level: str | None = None,
    pledge_ratio: float | None = None,
    has_regulatory_flag: bool | None = None,
) -> DimScore:
    by_id = {m.metric_id: m for m in metrics}
    claims: list[ClaimDraft] = []
    parts: list[float] = []
    has_l3 = pledge_ratio is not None or has_regulatory_flag is not None

    debt = _avg_last_n(by_id.get("debt_ratio"))
    if debt is not None:
        lev = _clamp(100 - debt * 120)
        parts.append(lev)
        claims.append(
            ClaimDraft(
                claim_id="gov.leverage",
                text=f"杠杆纪律得分 {lev:.0f}（资产负债率均值 {debt:.1%}；财务代理非完整治理）",
                confidence="medium",
                section="governance",
                dashboard_slot="governance",
                evidence_kind="calc",
                evidence_payload={"debt_ratio": debt, "role": "financial_proxy"},
                metric_id="debt_ratio",
            )
        )

    ocf_ni = _avg_last_n(by_id.get("ocf_to_ni"))
    if ocf_ni is not None:
        cf = _clamp(ocf_ni * 80)
        parts.append(cf)
        claims.append(
            ClaimDraft(
                claim_id="gov.cash_quality",
                text=f"现金流质量代理得分 {cf:.0f}（OCF/净利润均值 {ocf_ni:.2f}）",
                confidence="medium",
                section="governance",
                dashboard_slot="governance",
                evidence_kind="calc",
                evidence_payload={"ocf_to_ni": ocf_ni, "role": "financial_proxy"},
                metric_id="ocf_to_ni",
            )
        )

    if not has_l3:
        claims.append(
            ClaimDraft(
                claim_id="gov.l3.insufficient",
                text="缺质押/立案等 L3 治理结构化字段：治理维不计入 Investment Score",
                confidence="insufficient_data",
                section="governance",
                dashboard_slot="governance",
                evidence_kind="raw_field",
                evidence_payload={"reason": "no_pledge_or_regulatory", "has_l3": False},
            )
        )
    elif pledge_ratio is not None:
        pscore = _clamp(100 - pledge_ratio * 200)
        parts.append(pscore)
        claims.append(
            ClaimDraft(
                claim_id="gov.pledge",
                text=f"质押相关得分 {pscore:.0f}（质押比例 {pledge_ratio:.1%}）",
                confidence="medium",
                section="governance",
                dashboard_slot="governance",
                evidence_kind="raw_field",
                evidence_payload={"pledge_ratio": pledge_ratio},
            )
        )
    if has_regulatory_flag is True:
        parts.append(20.0)
        claims.append(
            ClaimDraft(
                claim_id="gov.regulatory.flag",
                text="存在监管/立案类标记，治理分显著压低",
                confidence="high",
                section="governance",
                dashboard_slot="governance",
                evidence_kind="raw_field",
                evidence_payload={"has_regulatory_flag": True},
            )
        )

    if veto or risk_level == "high":
        claims.append(
            ClaimDraft(
                claim_id="gov.veto_link",
                text="风险一票否决或高等级风险联动，治理分强制压低",
                confidence="high",
                section="governance",
                dashboard_slot="governance",
                evidence_kind="calc",
                evidence_payload={"veto": veto, "risk_level": risk_level},
            )
        )
        score = min(parts) * 0.4 if parts else 15.0
        return DimScore(
            score=_clamp(score),
            confidence="high",
            claims=claims,
            subscores={"has_l3": 1.0 if has_l3 else 0.0},
        )

    if not has_l3:
        return DimScore(
            score=None,
            confidence="insufficient_data",
            claims=claims,
            subscores={
                "has_l3": 0.0,
                "financial_proxy_avg": (sum(parts) / len(parts)) if parts else None,
            },
        )

    if not parts:
        return DimScore(
            score=None,
            confidence="insufficient_data",
            claims=claims,
            subscores={"has_l3": 1.0},
        )

    return DimScore(
        score=sum(parts) / len(parts),
        confidence="medium",
        claims=claims,
        subscores={"has_l3": 1.0},
    )


def compute_competition(
    *,
    peer_count: int,
    self_ranks: dict[str, int | None] | None = None,
    industry: str | None = None,
) -> DimScore:
    """Competition dimension from peer ranks; null when peer sample insufficient."""
    claims: list[ClaimDraft] = []
    ranks = self_ranks or {}
    usable = {k: v for k, v in ranks.items() if v is not None}
    if peer_count < 2 or len(usable) < 2:
        claims.append(
            ClaimDraft(
                claim_id="competition.insufficient",
                text="同业样本不足，竞争格局维得分置空（不编造市占）",
                confidence="insufficient_data",
                section="competition",
                dashboard_slot="peers",
                evidence_kind="peer",
                evidence_payload={"peer_count": peer_count, "ranked_metrics": list(usable.keys())},
            )
        )
        return DimScore(
            score=None,
            confidence="insufficient_data",
            claims=claims,
            subscores={"peer_count": float(peer_count)},
        )

    scores: list[float] = []
    for _metric, rank in usable.items():
        n = max(peer_count, rank)
        s = _clamp(100.0 * (n - rank + 1) / n)
        scores.append(s)

    overall = sum(scores) / len(scores)
    conf = "medium" if peer_count >= 3 else "low"
    claims.append(
        ClaimDraft(
            claim_id="competition.peer_ranks",
            text=(
                f"竞争格局（同业相对位次）得分 {overall:.0f}"
                f"（样本 {peer_count}，行业 {industry or '—'}）"
            ),
            confidence=conf,
            section="competition",
            dashboard_slot="peers",
            evidence_kind="peer",
            evidence_payload={"ranks": ranks, "peer_count": peer_count, "score": overall},
        )
    )
    return DimScore(
        score=overall,
        confidence=conf,
        claims=claims,
        subscores={"peer_count": float(peer_count), "ranked_metric_n": float(len(usable))},
    )


class MoatEngine:
    def compute(
        self,
        metrics: list[MetricSeries],
        peer_gross_margins: list[float] | None = None,
        peer_net_margins: list[float] | None = None,
        document_chunks: list[dict[str, Any]] | None = None,
    ) -> DimScore:
        return compute_moat(
            metrics,
            peer_gross_margins=peer_gross_margins,
            peer_net_margins=peer_net_margins,
            document_chunks=document_chunks,
        )


class BusinessEngine:
    def compute(
        self,
        *,
        has_document_excerpt: bool = False,
        document_count: int = 0,
        revenue_avg: float | None = None,
        document_chunks: list[dict[str, Any]] | None = None,
    ) -> DimScore:
        return compute_business(
            has_document_excerpt=has_document_excerpt,
            document_count=document_count,
            revenue_avg=revenue_avg,
            document_chunks=document_chunks,
        )


class GovernanceEngine:
    def compute(
        self,
        metrics: list[MetricSeries],
        *,
        veto: bool = False,
        risk_level: str | None = None,
        pledge_ratio: float | None = None,
        has_regulatory_flag: bool | None = None,
    ) -> DimScore:
        return compute_governance(
            metrics,
            veto=veto,
            risk_level=risk_level,
            pledge_ratio=pledge_ratio,
            has_regulatory_flag=has_regulatory_flag,
        )


class CompetitionEngine:
    def compute(
        self,
        *,
        peer_count: int,
        self_ranks: dict[str, int | None] | None = None,
        industry: str | None = None,
    ) -> DimScore:
        return compute_competition(
            peer_count=peer_count,
            self_ranks=self_ranks,
            industry=industry,
        )
