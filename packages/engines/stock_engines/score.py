from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_engines.financial import MetricSeries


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
class FinancialQualityScores:
    profitability: float | None
    growth: float | None
    cashflow: float | None
    balance_sheet: float | None
    overall: float | None
    confidence: str
    claims: list[ClaimDraft] = field(default_factory=list)


def _avg_last_n(series: MetricSeries | None, n: int = 5) -> float | None:
    if series is None:
        return None
    vals = [p.value for p in series.points if p.value is not None][-n:]
    if not vals:
        return None
    return sum(vals) / len(vals)


def _clamp(score: float) -> float:
    return max(0.0, min(100.0, score))


def _score_profitability(metrics: dict[str, MetricSeries]) -> tuple[float | None, list[ClaimDraft]]:
    claims: list[ClaimDraft] = []
    gm = _avg_last_n(metrics.get("gross_margin"))
    nm = _avg_last_n(metrics.get("net_margin"))
    roe = _avg_last_n(metrics.get("roe"))
    parts: list[float] = []

    if gm is not None:
        # 0%→40, 50%→100 linear-ish
        parts.append(_clamp(40 + gm * 120))
        conf = "high" if gm >= 0.3 else "medium"
        claims.append(
            ClaimDraft(
                claim_id="fin.gross_margin.level",
                text=f"近五年平均毛利率约 {gm:.1%}",
                confidence=conf,
                section="financials",
                dashboard_slot="profitability",
                evidence_kind="calc",
                evidence_payload={"metric_id": "gross_margin", "avg": gm},
                calc_trace=metrics["gross_margin"].calc_trace.__dict__,
                metric_id="gross_margin",
            )
        )
    if nm is not None:
        parts.append(_clamp(40 + nm * 200))
        claims.append(
            ClaimDraft(
                claim_id="fin.net_margin.level",
                text=f"近五年平均净利率约 {nm:.1%}",
                confidence="high" if nm >= 0.1 else "medium",
                section="financials",
                dashboard_slot="profitability",
                evidence_kind="calc",
                evidence_payload={"metric_id": "net_margin", "avg": nm},
                calc_trace=metrics["net_margin"].calc_trace.__dict__,
                metric_id="net_margin",
            )
        )
    if roe is not None:
        parts.append(_clamp(roe * 400))  # 20% ROE → 80
        claims.append(
            ClaimDraft(
                claim_id="fin.roe.level",
                text=f"近五年平均 ROE 约 {roe:.1%}",
                confidence="high" if roe >= 0.15 else "medium",
                section="financials",
                dashboard_slot="profitability",
                evidence_kind="calc",
                evidence_payload={"metric_id": "roe", "avg": roe},
                calc_trace=metrics["roe"].calc_trace.__dict__,
                metric_id="roe",
            )
        )

    if not parts:
        claims.append(
            ClaimDraft(
                claim_id="fin.profitability.insufficient",
                text="盈利能力指标数据不足",
                confidence="insufficient_data",
                section="financials",
                dashboard_slot="profitability",
                evidence_kind="raw_field",
                evidence_payload={"reason": "missing_margins_or_roe"},
            )
        )
        return None, claims
    return sum(parts) / len(parts), claims


def _score_growth(metrics: dict[str, MetricSeries]) -> tuple[float | None, list[ClaimDraft]]:
    claims: list[ClaimDraft] = []
    rev = metrics.get("revenue_cagr_5y")
    ni = metrics.get("net_profit_cagr_5y")
    parts: list[float] = []

    rev_v = rev.points[-1].value if rev and rev.points else None
    ni_v = ni.points[-1].value if ni and ni.points else None

    if rev_v is not None:
        parts.append(_clamp(50 + rev_v * 250))
        claims.append(
            ClaimDraft(
                claim_id="fin.revenue_cagr",
                text=f"收入约五年 CAGR 为 {rev_v:.1%}",
                confidence="high",
                section="financials",
                dashboard_slot="growth",
                evidence_kind="calc",
                evidence_payload={"metric_id": "revenue_cagr_5y", "cagr": rev_v},
                calc_trace=rev.calc_trace.__dict__ if rev else None,
                metric_id="revenue_cagr_5y",
            )
        )
    if ni_v is not None:
        parts.append(_clamp(50 + ni_v * 250))
        claims.append(
            ClaimDraft(
                claim_id="fin.net_profit_cagr",
                text=f"归母净利润约五年 CAGR 为 {ni_v:.1%}",
                confidence="high",
                section="financials",
                dashboard_slot="growth",
                evidence_kind="calc",
                evidence_payload={"metric_id": "net_profit_cagr_5y", "cagr": ni_v},
                calc_trace=ni.calc_trace.__dict__ if ni else None,
                metric_id="net_profit_cagr_5y",
            )
        )

    if not parts:
        claims.append(
            ClaimDraft(
                claim_id="fin.growth.insufficient",
                text="成长性指标数据不足（需足够年份正收入/利润序列）",
                confidence="insufficient_data",
                section="financials",
                dashboard_slot="growth",
                evidence_kind="raw_field",
                evidence_payload={"reason": "missing_cagr"},
            )
        )
        return None, claims
    return sum(parts) / len(parts), claims


def _score_cashflow(metrics: dict[str, MetricSeries]) -> tuple[float | None, list[ClaimDraft]]:
    claims: list[ClaimDraft] = []
    ocf = metrics.get("ocf_to_ni")
    ratios = [p.value for p in ocf.points if p.value is not None][-5:] if ocf else []
    if not ratios:
        claims.append(
            ClaimDraft(
                claim_id="fin.ocf_to_ni.insufficient",
                text="经营现金流对净利润覆盖数据不足",
                confidence="insufficient_data",
                section="financials",
                dashboard_slot="cashflow",
                evidence_kind="raw_field",
                evidence_payload={"reason": "missing_ocf_or_ni"},
            )
        )
        # FCF may still be missing due to CapEx
        fcf_series = metrics.get("fcf")
        fcf_vals = (
            [p.value for p in fcf_series.points if p.value is not None][-5:] if fcf_series else []
        )
        if not fcf_vals:
            claims.append(
                ClaimDraft(
                    claim_id="fin.fcf.insufficient",
                    text="FCF 无法计算（缺少 OCF 或 CapEx）",
                    confidence="insufficient_data",
                    section="financials",
                    dashboard_slot="cashflow",
                    evidence_kind="raw_field",
                    evidence_payload={"reason": "missing_ocf_or_capex"},
                )
            )
        return None, claims

    avg_ratio = sum(ratios) / len(ratios)
    all_above_1 = all(r > 1.0 for r in ratios)
    score = _clamp(50 + avg_ratio * 40)
    if all_above_1:
        score = max(score, 90)
        text = f"近 {len(ratios)} 年 OCF/归母净利润均 >100%（均值 {avg_ratio:.0%}）"
        conf = "high"
    else:
        text = f"近 {len(ratios)} 年 OCF/归母净利润均值约 {avg_ratio:.0%}"
        conf = "medium"

    claims.append(
        ClaimDraft(
            claim_id="fin.ocf_to_ni.quality",
            text=text,
            confidence=conf,
            section="financials",
            dashboard_slot="cashflow",
            evidence_kind="calc",
            evidence_payload={"ratios": ratios, "avg": avg_ratio},
            calc_trace=ocf.calc_trace.__dict__ if ocf else None,
            metric_id="ocf_to_ni",
        )
    )

    fcf_series = metrics.get("fcf")
    fcf_vals = [p.value for p in fcf_series.points if p.value is not None][-5:] if fcf_series else []
    if fcf_vals:
        positive = sum(1 for v in fcf_vals if v > 0)
        claims.append(
            ClaimDraft(
                claim_id="fin.fcf.sign",
                text=f"近 {len(fcf_vals)} 年中有 {positive} 年 FCF 为正",
                confidence="high" if positive == len(fcf_vals) else "medium",
                section="financials",
                dashboard_slot="cashflow",
                evidence_kind="calc",
                evidence_payload={"fcf_values": fcf_vals},
                calc_trace=fcf_series.calc_trace.__dict__ if fcf_series else None,
                metric_id="fcf",
            )
        )
        if positive == len(fcf_vals):
            score = min(100.0, score + 5)
    else:
        claims.append(
            ClaimDraft(
                claim_id="fin.fcf.insufficient",
                text="FCF 无法计算（缺少 CapEx 等）",
                confidence="insufficient_data",
                section="financials",
                dashboard_slot="cashflow",
                evidence_kind="raw_field",
                evidence_payload={"reason": "missing_capex"},
            )
        )
        score = score * 0.9  # mild downgrade

    return score, claims


def _score_balance(metrics: dict[str, MetricSeries]) -> tuple[float | None, list[ClaimDraft]]:
    claims: list[ClaimDraft] = []
    debt = _avg_last_n(metrics.get("debt_ratio"))
    cr = _avg_last_n(metrics.get("current_ratio"))
    parts: list[float] = []

    if debt is not None:
        # lower better: 0% → 100, 80% → 20
        parts.append(_clamp(100 - debt * 100))
        claims.append(
            ClaimDraft(
                claim_id="fin.debt_ratio.level",
                text=f"近五年平均资产负债率约 {debt:.1%}",
                confidence="high",
                section="financials",
                dashboard_slot="balance_sheet",
                evidence_kind="calc",
                evidence_payload={"metric_id": "debt_ratio", "avg": debt},
                calc_trace=metrics["debt_ratio"].calc_trace.__dict__,
                metric_id="debt_ratio",
            )
        )
    if cr is not None:
        parts.append(_clamp(cr * 50))  # 2.0 → 100
        claims.append(
            ClaimDraft(
                claim_id="fin.current_ratio.level",
                text=f"近五年平均流动比率约 {cr:.2f}",
                confidence="high" if cr >= 1.0 else "medium",
                section="financials",
                dashboard_slot="balance_sheet",
                evidence_kind="calc",
                evidence_payload={"metric_id": "current_ratio", "avg": cr},
                calc_trace=metrics["current_ratio"].calc_trace.__dict__,
                metric_id="current_ratio",
            )
        )

    if not parts:
        claims.append(
            ClaimDraft(
                claim_id="fin.balance.insufficient",
                text="资产负债相关指标数据不足",
                confidence="insufficient_data",
                section="financials",
                dashboard_slot="balance_sheet",
                evidence_kind="raw_field",
                evidence_payload={"reason": "missing_balance_fields"},
            )
        )
        return None, claims
    return sum(parts) / len(parts), claims


def score_financial_quality(metric_series: list[MetricSeries]) -> FinancialQualityScores:
    by_id = {m.metric_id: m for m in metric_series}
    claims: list[ClaimDraft] = []

    profitability, c1 = _score_profitability(by_id)
    growth, c2 = _score_growth(by_id)
    cashflow, c3 = _score_cashflow(by_id)
    balance, c4 = _score_balance(by_id)
    claims.extend(c1 + c2 + c3 + c4)

    present = [s for s in (profitability, growth, cashflow, balance) if s is not None]
    overall = sum(present) / len(present) if present else None

    if overall is None:
        confidence = "insufficient_data"
    elif any(c.confidence == "insufficient_data" for c in claims):
        confidence = "medium"
    else:
        confidence = "high"

    return FinancialQualityScores(
        profitability=profitability,
        growth=growth,
        cashflow=cashflow,
        balance_sheet=balance,
        overall=overall,
        confidence=confidence,
        claims=claims,
    )


class FinancialQualityScoreEngine:
    def compute(self, metric_series: list[MetricSeries]) -> FinancialQualityScores:
        return score_financial_quality(metric_series)
