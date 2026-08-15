from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_engines.financial import MetricSeries
from stock_engines.valuation import ValuationResult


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
class RadarItem:
    dimension: str
    level: str  # green | yellow | red | unknown
    score: float | None
    summary: str
    confidence: str


@dataclass
class RiskResult:
    risk_level: str  # low | medium | high | unknown
    veto: bool
    radar: list[RadarItem]
    top3: list[dict[str, Any]]
    claims: list[ClaimDraft] = field(default_factory=list)


def _avg_last(series: MetricSeries | None, n: int = 5) -> float | None:
    if series is None:
        return None
    vals = [p.value for p in series.points if p.value is not None][-n:]
    if not vals:
        return None
    return sum(vals) / len(vals)


def _level_from_severity(sev: int) -> str:
    if sev >= 2:
        return "red"
    if sev == 1:
        return "yellow"
    return "green"


def compute_risk(
    metrics: list[MetricSeries],
    valuation: ValuationResult | None = None,
) -> RiskResult:
    by_id = {m.metric_id: m for m in metrics}
    claims: list[ClaimDraft] = []
    radar: list[RadarItem] = []
    veto = False

    # --- 财务 / 盈利稳定性 ---
    roe = _avg_last(by_id.get("roe"))
    fin_sev = 0
    if roe is None:
        radar.append(
            RadarItem(
                "财务",
                "unknown",
                None,
                "ROE 数据不足",
                "insufficient_data",
            )
        )
        claims.append(
            ClaimDraft(
                claim_id="risk.financial.insufficient",
                text="财务风险维度：ROE 等关键指标不足",
                confidence="insufficient_data",
                section="risk",
                dashboard_slot="risk",
                evidence_kind="raw_field",
                evidence_payload={"reason": "missing_roe"},
            )
        )
    else:
        if roe < 0.05:
            fin_sev = 2
        elif roe < 0.10:
            fin_sev = 1
        level = _level_from_severity(fin_sev)
        radar.append(
            RadarItem("财务", level, max(0, 100 - fin_sev * 40), f"近五年平均 ROE {roe:.1%}", "high")
        )
        claims.append(
            ClaimDraft(
                claim_id="risk.financial.roe",
                text=f"财务风险：近五年平均 ROE {roe:.1%}（{level}）",
                confidence="high",
                section="risk",
                dashboard_slot="risk",
                evidence_kind="calc",
                evidence_payload={"roe_avg": roe, "level": level},
                calc_trace=by_id["roe"].calc_trace.__dict__ if "roe" in by_id else None,
                metric_id="roe",
            )
        )

    # --- 现金流 ---
    ocf = by_id.get("ocf_to_ni")
    ratios = [p.value for p in ocf.points if p.value is not None][-5:] if ocf else []
    cf_sev = 0
    if not ratios:
        radar.append(RadarItem("现金流", "unknown", None, "OCF/净利润不足", "insufficient_data"))
        claims.append(
            ClaimDraft(
                claim_id="risk.cashflow.insufficient",
                text="现金流风险维度数据不足",
                confidence="insufficient_data",
                section="risk",
                dashboard_slot="risk",
                evidence_kind="raw_field",
                evidence_payload={"reason": "missing_ocf_to_ni"},
            )
        )
    else:
        weak = sum(1 for r in ratios if r < 0.8)
        if weak >= 3 or (sum(ratios) / len(ratios) < 0.6):
            cf_sev = 2
        elif weak >= 1 or (sum(ratios) / len(ratios) < 0.9):
            cf_sev = 1
        level = _level_from_severity(cf_sev)
        avg = sum(ratios) / len(ratios)
        radar.append(
            RadarItem(
                "现金流",
                level,
                max(0, 100 - cf_sev * 40),
                f"近{len(ratios)}年 OCF/净利润均值 {avg:.0%}",
                "high",
            )
        )
        claims.append(
            ClaimDraft(
                claim_id="risk.cashflow.ocf",
                text=f"现金流风险：OCF/净利润均值 {avg:.0%}（{level}）",
                confidence="high",
                section="risk",
                dashboard_slot="risk",
                evidence_kind="calc",
                evidence_payload={"ratios": ratios, "avg": avg, "level": level},
                calc_trace=ocf.calc_trace.__dict__ if ocf else None,
                metric_id="ocf_to_ni",
            )
        )

    # --- 资产负债 / 杠杆 ---
    debt = _avg_last(by_id.get("debt_ratio"))
    ib = _avg_last(by_id.get("interest_bearing_debt_ratio"))
    lev_sev = 0
    if debt is None:
        radar.append(RadarItem("资产负债", "unknown", None, "资产负债率不足", "insufficient_data"))
    else:
        if debt > 0.75 or (ib is not None and ib > 0.45):
            lev_sev = 2
            if ib is not None and ib > 0.55:
                veto = True
        elif debt > 0.60 or (ib is not None and ib > 0.30):
            lev_sev = 1
        level = _level_from_severity(lev_sev)
        summary = f"资产负债率均值 {debt:.1%}"
        if ib is not None:
            summary += f"，有息负债率 {ib:.1%}"
        radar.append(RadarItem("资产负债", level, max(0, 100 - lev_sev * 40), summary, "high"))
        claims.append(
            ClaimDraft(
                claim_id="risk.leverage.debt",
                text=f"杠杆风险：{summary}（{level}）"
                + ("；触发强降权/否决标记" if veto else ""),
                confidence="high",
                section="risk",
                dashboard_slot="risk",
                evidence_kind="calc",
                evidence_payload={"debt_ratio": debt, "ib_ratio": ib, "level": level, "veto": veto},
                calc_trace=by_id["debt_ratio"].calc_trace.__dict__
                if "debt_ratio" in by_id
                else None,
                metric_id="debt_ratio",
            )
        )

    # --- 估值 ---
    val_sev = 0
    if valuation is None or valuation.pe_percentile is None:
        radar.append(RadarItem("估值", "unknown", None, "估值分位不足", "insufficient_data"))
        claims.append(
            ClaimDraft(
                claim_id="risk.valuation.insufficient",
                text="估值风险维度：缺少 PE 历史分位",
                confidence="insufficient_data",
                section="risk",
                dashboard_slot="risk",
                evidence_kind="raw_field",
                evidence_payload={"reason": "missing_pe_percentile"},
            )
        )
    else:
        pct = valuation.pe_percentile
        if pct >= 90:
            val_sev = 2
        elif pct >= 70:
            val_sev = 1
        level = _level_from_severity(val_sev)
        radar.append(
            RadarItem(
                "估值",
                level,
                max(0, 100 - val_sev * 40),
                f"PE 历史分位 {pct:.0f}",
                valuation.confidence,
            )
        )
        claims.append(
            ClaimDraft(
                claim_id="risk.valuation.pe_pct",
                text=f"估值风险：PE 处于历史 {pct:.0f} 分位（{level}）",
                confidence="high",
                section="risk",
                dashboard_slot="risk",
                evidence_kind="calc",
                evidence_payload={"pe_percentile": pct, "level": level},
                calc_trace={"formula": "from valuation_engine pe_percentile", "outputs": {"pct": pct}},
                metric_id="pe_percentile",
            )
        )

    # --- 成长波动 ---
    rev = by_id.get("revenue_cagr_5y")
    cagr = rev.points[-1].value if rev and rev.points else None
    growth_sev = 0
    if cagr is None:
        radar.append(RadarItem("成长", "unknown", None, "收入 CAGR 不足", "insufficient_data"))
    else:
        if cagr < -0.05:
            growth_sev = 2
        elif cagr < 0.02:
            growth_sev = 1
        level = _level_from_severity(growth_sev)
        radar.append(
            RadarItem("成长", level, max(0, 100 - growth_sev * 40), f"收入约五年 CAGR {cagr:.1%}", "high")
        )
        claims.append(
            ClaimDraft(
                claim_id="risk.growth.cagr",
                text=f"成长风险：收入 CAGR {cagr:.1%}（{level}）",
                confidence="high",
                section="risk",
                dashboard_slot="risk",
                evidence_kind="calc",
                evidence_payload={"cagr": cagr, "level": level},
                calc_trace=rev.calc_trace.__dict__ if rev else None,
                metric_id="revenue_cagr_5y",
            )
        )

    # soft dims without data
    for dim in ("政策", "竞争", "管理层", "宏观"):
        radar.append(
            RadarItem(dim, "unknown", None, "M2 暂无结构化输入", "insufficient_data")
        )

    # Top3: prefer red then yellow
    ranked = sorted(
        [r for r in radar if r.level in ("red", "yellow")],
        key=lambda r: (0 if r.level == "red" else 1, r.dimension),
    )
    top3 = [
        {"dimension": r.dimension, "level": r.level, "summary": r.summary}
        for r in ranked[:3]
    ]
    if not top3:
        # pick unknowns / greens as informational
        top3 = [
            {"dimension": r.dimension, "level": r.level, "summary": r.summary}
            for r in radar
            if r.level != "unknown"
        ][:3]

    reds = sum(1 for r in radar if r.level == "red")
    yellows = sum(1 for r in radar if r.level == "yellow")
    if veto or reds >= 2:
        risk_level = "high"
    elif reds >= 1 or yellows >= 2:
        risk_level = "medium"
    elif yellows >= 1:
        risk_level = "medium"
    elif any(r.level == "green" for r in radar):
        risk_level = "low"
    else:
        risk_level = "unknown"

    return RiskResult(
        risk_level=risk_level,
        veto=veto,
        radar=radar,
        top3=top3,
        claims=claims,
    )


class RiskEngine:
    def compute(
        self, metrics: list[MetricSeries], valuation: ValuationResult | None = None
    ) -> RiskResult:
        return compute_risk(metrics, valuation)
