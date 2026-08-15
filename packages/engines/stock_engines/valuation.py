from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ScenarioAssumption:
    name: str  # bear | base | bull
    growth: float
    exit_pe_mode: str  # percentile_25 | median | percentile_75 | fixed
    exit_pe_fixed: float | None = None


@dataclass
class AssumptionSet:
    assumption_set_id: str
    label: str
    scenarios: list[ScenarioAssumption]
    notes: str = ""


DEFAULT_ASSUMPTION_SET = AssumptionSet(
    assumption_set_id="default_v1",
    label="默认简化情景（前瞻 EPS × 退出 PE）",
    notes="前瞻 EPS = 最近 EPS × (1+增速)；退出 PE 取历史分位。非完整 DCF。",
    scenarios=[
        ScenarioAssumption("bear", growth=-0.05, exit_pe_mode="percentile_25"),
        ScenarioAssumption("base", growth=0.08, exit_pe_mode="median"),
        ScenarioAssumption("bull", growth=0.15, exit_pe_mode="percentile_75"),
    ],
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
class ScenarioValue:
    name: str
    growth: float
    exit_pe: float | None
    forward_eps: float | None
    value: float | None
    upside_vs_price: float | None  # (value - price) / price


@dataclass
class ValuationResult:
    assumption_set_id: str
    price: float | None
    current_pe: float | None
    current_pb: float | None
    pe_percentile: float | None  # 0-100
    pb_percentile: float | None
    pe_band: str | None  # low | mid | high
    pb_band: str | None
    scenarios: list[ScenarioValue]
    safety_margin_base: float | None  # (base - price) / base
    valuation_score: float | None
    confidence: str
    claims: list[ClaimDraft] = field(default_factory=list)
    calc_trace: dict[str, Any] = field(default_factory=dict)


def _percentile_rank(series: list[float], value: float) -> float:
    """Percent of historical points strictly below value (0-100)."""
    if not series:
        return 50.0
    below = sum(1 for x in series if x < value)
    return 100.0 * below / len(series)


def _band(pct: float | None) -> str | None:
    if pct is None:
        return None
    if pct < 33:
        return "low"
    if pct < 67:
        return "mid"
    return "high"


def _hist_values(history: list[dict[str, Any]] | list[float]) -> list[float]:
    out: list[float] = []
    for item in history:
        if isinstance(item, dict):
            v = item.get("value")
        else:
            v = item
        if v is None:
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f == f and f > 0:
            out.append(f)
    return out


def _quantile(sorted_vals: list[float], q: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    w = pos - lo
    return sorted_vals[lo] * (1 - w) + sorted_vals[hi] * w


def _resolve_exit_pe(mode: str, pe_hist: list[float], fixed: float | None) -> float | None:
    if mode == "fixed":
        return fixed
    if not pe_hist:
        return fixed
    s = sorted(pe_hist)
    if mode == "percentile_25":
        return _quantile(s, 0.25)
    if mode == "median":
        return _quantile(s, 0.5)
    if mode == "percentile_75":
        return _quantile(s, 0.75)
    return _quantile(s, 0.5)


def compute_valuation(
    *,
    price: float | None,
    eps: float | None,
    current_pe: float | None,
    current_pb: float | None,
    pe_history: list[dict[str, Any]] | list[float],
    pb_history: list[dict[str, Any]] | list[float],
    assumption_set: AssumptionSet | None = None,
) -> ValuationResult:
    aset = assumption_set or DEFAULT_ASSUMPTION_SET
    pe_hist = _hist_values(pe_history)
    pb_hist = _hist_values(pb_history)
    claims: list[ClaimDraft] = []

    pe = current_pe
    if pe is None and price is not None and eps is not None and eps > 0:
        pe = price / eps

    pe_pct = _percentile_rank(pe_hist, pe) if pe is not None and pe_hist else None
    pb_pct = (
        _percentile_rank(pb_hist, current_pb) if current_pb is not None and pb_hist else None
    )
    pe_band = _band(pe_pct)
    pb_band = _band(pb_pct)

    if price is None:
        claims.append(
            ClaimDraft(
                claim_id="val.price.insufficient",
                text="缺少现价，无法计算情景价值与安全边际",
                confidence="insufficient_data",
                section="valuation",
                dashboard_slot="valuation",
                evidence_kind="market_point",
                evidence_payload={"reason": "missing_close"},
            )
        )
        return ValuationResult(
            assumption_set_id=aset.assumption_set_id,
            price=None,
            current_pe=pe,
            current_pb=current_pb,
            pe_percentile=pe_pct,
            pb_percentile=pb_pct,
            pe_band=pe_band,
            pb_band=pb_band,
            scenarios=[],
            safety_margin_base=None,
            valuation_score=None,
            confidence="insufficient_data",
            claims=claims,
            calc_trace={"reason": "missing_price"},
        )

    if eps is None or eps <= 0:
        claims.append(
            ClaimDraft(
                claim_id="val.eps.insufficient",
                text="缺少有效 EPS，简化情景（前瞻收益×退出PE）无法计算",
                confidence="insufficient_data",
                section="valuation",
                dashboard_slot="valuation",
                evidence_kind="market_point",
                evidence_payload={"reason": "missing_eps"},
            )
        )
        # still score relative PE if possible
        score = None
        if pe_pct is not None:
            score = max(0.0, min(100.0, 100.0 - pe_pct))
        return ValuationResult(
            assumption_set_id=aset.assumption_set_id,
            price=price,
            current_pe=pe,
            current_pb=current_pb,
            pe_percentile=pe_pct,
            pb_percentile=pb_pct,
            pe_band=pe_band,
            pb_band=pb_band,
            scenarios=[],
            safety_margin_base=None,
            valuation_score=score,
            confidence="insufficient_data",
            claims=claims,
            calc_trace={"price": price, "pe": pe, "pe_percentile": pe_pct},
        )

    scenarios: list[ScenarioValue] = []
    for sc in aset.scenarios:
        exit_pe = _resolve_exit_pe(sc.exit_pe_mode, pe_hist, sc.exit_pe_fixed)
        fwd = eps * (1.0 + sc.growth)
        value = fwd * exit_pe if exit_pe is not None else None
        upside = (value - price) / price if value is not None and price else None
        scenarios.append(
            ScenarioValue(
                name=sc.name,
                growth=sc.growth,
                exit_pe=exit_pe,
                forward_eps=fwd,
                value=value,
                upside_vs_price=upside,
            )
        )

    by_name = {s.name: s for s in scenarios}
    base = by_name.get("base")
    safety = None
    if base and base.value is not None and base.value != 0:
        safety = (base.value - price) / base.value

    # valuation score: high PE percentile → lower score
    score = None
    if pe_pct is not None:
        score = max(0.0, min(100.0, 100.0 - pe_pct))
        if safety is not None:
            # blend mild safety signal
            safety_component = max(0.0, min(100.0, 50.0 + safety * 100.0))
            score = 0.7 * score + 0.3 * safety_component

    if pe_pct is not None:
        claims.append(
            ClaimDraft(
                claim_id="val.pe.percentile",
                text=f"当前 PE {pe:.1f} 处于历史约 {pe_pct:.0f} 分位（{pe_band}）",
                confidence="high" if pe_hist else "medium",
                section="valuation",
                dashboard_slot="valuation",
                evidence_kind="calc",
                evidence_payload={
                    "pe": pe,
                    "percentile": pe_pct,
                    "band": pe_band,
                    "history_n": len(pe_hist),
                },
                calc_trace={
                    "formula": "percentile_rank(pe_history, current_pe)",
                    "inputs": {"current_pe": pe, "n": len(pe_hist)},
                    "outputs": {"percentile": pe_pct, "band": pe_band},
                },
                metric_id="pe_percentile",
            )
        )
    if pb_pct is not None and current_pb is not None:
        claims.append(
            ClaimDraft(
                claim_id="val.pb.percentile",
                text=f"当前 PB {current_pb:.2f} 处于历史约 {pb_pct:.0f} 分位（{pb_band}）",
                confidence="high" if pb_hist else "medium",
                section="valuation",
                dashboard_slot="valuation",
                evidence_kind="calc",
                evidence_payload={
                    "pb": current_pb,
                    "percentile": pb_pct,
                    "band": pb_band,
                    "history_n": len(pb_hist),
                },
                calc_trace={
                    "formula": "percentile_rank(pb_history, current_pb)",
                    "inputs": {"current_pb": current_pb, "n": len(pb_hist)},
                    "outputs": {"percentile": pb_pct, "band": pb_band},
                },
                metric_id="pb_percentile",
            )
        )

    if base and base.value is not None:
        claims.append(
            ClaimDraft(
                claim_id="val.scenario.base",
                text=(
                    f"Base 情景价值约 {base.value:.2f}，"
                    f"安全边际 {(safety or 0) * 100:.1f}%（相对 Base）"
                ),
                confidence="high" if pe_hist else "medium",
                section="valuation",
                dashboard_slot="valuation",
                evidence_kind="calc",
                evidence_payload={
                    "base_value": base.value,
                    "price": price,
                    "safety_margin_base": safety,
                    "growth": base.growth,
                    "exit_pe": base.exit_pe,
                    "forward_eps": base.forward_eps,
                },
                calc_trace={
                    "formula": "forward_eps × exit_pe; safety=(Base−price)/Base",
                    "inputs": {
                        "eps": eps,
                        "growth": base.growth,
                        "exit_pe": base.exit_pe,
                        "price": price,
                    },
                    "outputs": {"base_value": base.value, "safety_margin_base": safety},
                },
                metric_id="scenario_base",
            )
        )

    conf = "high"
    if not pe_hist:
        conf = "medium"
    if any(c.confidence == "insufficient_data" for c in claims):
        conf = "insufficient_data" if score is None else "medium"

    return ValuationResult(
        assumption_set_id=aset.assumption_set_id,
        price=price,
        current_pe=pe,
        current_pb=current_pb,
        pe_percentile=pe_pct,
        pb_percentile=pb_pct,
        pe_band=pe_band,
        pb_band=pb_band,
        scenarios=scenarios,
        safety_margin_base=safety,
        valuation_score=score,
        confidence=conf,
        claims=claims,
        calc_trace={
            "assumption_set_id": aset.assumption_set_id,
            "eps": eps,
            "price": price,
            "pe_history_n": len(pe_hist),
            "scenarios": [
                {
                    "name": s.name,
                    "growth": s.growth,
                    "exit_pe": s.exit_pe,
                    "forward_eps": s.forward_eps,
                    "value": s.value,
                    "upside_vs_price": s.upside_vs_price,
                }
                for s in scenarios
            ],
        },
    )


class ValuationEngine:
    def compute(self, **kwargs) -> ValuationResult:
        return compute_valuation(**kwargs)
