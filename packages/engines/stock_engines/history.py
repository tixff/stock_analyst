"""U4: Company cycle position, valuation regime bands, analogy cards, downgrade-only revise."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_engines.financial import MetricSeries
from stock_engines.score import ClaimDraft


def _series_pairs(metrics: list[MetricSeries], metric_id: str) -> list[tuple[int, float]]:
    by = {m.metric_id: m for m in metrics}
    s = by.get(metric_id)
    if not s:
        return []
    out: list[tuple[int, float]] = []
    for p in s.points:
        if p.value is not None:
            out.append((int(p.fiscal_year), float(p.value)))
    return sorted(out, key=lambda x: x[0])


def _max_drawdown(values: list[float]) -> float | None:
    """Peak-to-trough drawdown as negative fraction (e.g. -0.35)."""
    if len(values) < 2:
        return None
    peak = values[0]
    worst = 0.0
    for v in values:
        peak = max(peak, v)
        if peak > 0:
            dd = (v - peak) / peak
            worst = min(worst, dd)
        elif peak < 0 and v < peak:
            # both negative: deeper loss
            dd = (v - peak) / abs(peak)
            worst = min(worst, dd)
    return worst if worst < 0 else 0.0


def _detect_cycle(pairs: list[tuple[int, float]]) -> tuple[str, dict[str, Any]]:
    """
    Label latest phase using last 4–6 points:
    expansion | pullback | recovery | unclear
    """
    trace: dict[str, Any] = {"n": len(pairs)}
    if len(pairs) < 4:
        return "unclear", {**trace, "reason": "need_ge_4_years"}
    window = pairs[-6:]
    vals = [v for _, v in window]
    years = [y for y, _ in window]
    # recent YoY changes
    changes: list[float] = []
    for i in range(1, len(vals)):
        prev = vals[i - 1]
        if prev == 0:
            continue
        changes.append((vals[i] - prev) / abs(prev))
    trace["changes"] = changes
    trace["years"] = years
    if len(changes) < 2:
        return "unclear", {**trace, "reason": "short_changes"}

    last2 = changes[-2:]
    peak_idx = max(range(len(vals)), key=lambda i: vals[i])
    trough_after_peak = None
    if peak_idx < len(vals) - 1:
        trough_after_peak = min(range(peak_idx, len(vals)), key=lambda i: vals[i])

    # pullback: recent declines and off peak
    if last2[-1] < -0.05 and (vals[-1] < max(vals) * 0.95):
        # not yet recovering
        if len(last2) >= 2 and last2[-1] < 0 and last2[-2] < 0:
            return "pullback", {**trace, "peak_year": years[peak_idx]}
        return "pullback", {**trace, "peak_year": years[peak_idx]}

    # recovery: was down from peak, latest change positive
    if (
        trough_after_peak is not None
        and trough_after_peak < len(vals) - 1
        and last2[-1] > 0.03
        and vals[-1] < max(vals) * 0.98
    ):
        return "recovery", {
            **trace,
            "peak_year": years[peak_idx],
            "trough_year": years[trough_after_peak],
        }

    # expansion: mostly positive growth recently and near highs
    if sum(1 for c in last2 if c > 0) >= 1 and vals[-1] >= max(vals) * 0.9:
        if last2[-1] >= -0.02:
            return "expansion", {**trace, "near_high": True}

    return "unclear", trace


def _percentile(series: list[float], value: float) -> float | None:
    if not series:
        return None
    n = sum(1 for x in series if x <= value)
    return 100.0 * n / len(series)


def _hist_floats(history: list[dict[str, Any]] | list[float] | None) -> list[float]:
    if not history:
        return []
    out: list[float] = []
    for item in history:
        if isinstance(item, (int, float)):
            if float(item) > 0:
                out.append(float(item))
        elif isinstance(item, dict) and item.get("value") is not None:
            try:
                v = float(item["value"])
            except (TypeError, ValueError):
                continue
            if v > 0:
                out.append(v)
    return out


@dataclass
class HistoryResult:
    cycle_phase: str  # expansion | pullback | recovery | unclear
    cycle_metric: str | None
    earnings_down_unconfirmed: bool
    max_drawdown_profit: float | None
    max_drawdown_roe: float | None
    pe_percentile: float | None
    pe_percentile_high_rate: float | None
    pe_percentile_low_rate: float | None
    value_trap_flag: bool
    analogies: list[dict[str, Any]]
    claims: list[ClaimDraft] = field(default_factory=list)
    calc_trace: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cycle_phase": self.cycle_phase,
            "cycle_metric": self.cycle_metric,
            "earnings_down_unconfirmed": self.earnings_down_unconfirmed,
            "max_drawdown_profit": self.max_drawdown_profit,
            "max_drawdown_roe": self.max_drawdown_roe,
            "pe_percentile": self.pe_percentile,
            "pe_percentile_high_rate": self.pe_percentile_high_rate,
            "pe_percentile_low_rate": self.pe_percentile_low_rate,
            "value_trap_flag": self.value_trap_flag,
            "analogies": self.analogies,
            "calc_trace": self.calc_trace,
        }


def compute_history(
    metrics: list[MetricSeries],
    *,
    profit_level_series: list[tuple[int, float]] | None = None,
    pe_history: list[dict[str, Any]] | list[float] | None = None,
    current_pe: float | None = None,
    pe_percentile: float | None = None,
    bond_yield_history: list[dict[str, Any]] | list[float] | None = None,
    bond_yield_10y: float | None = None,
    analogies: list[dict[str, Any]] | None = None,
    industry_code: str | None = None,
) -> HistoryResult:
    claims: list[ClaimDraft] = []

    by_id = {m.metric_id: m for m in metrics}
    roe_pairs = _series_pairs(metrics, "roe")
    nm_pairs = _series_pairs(metrics, "net_margin")
    fcf_pairs = _series_pairs(metrics, "fcf") if "fcf" in by_id else _series_pairs(metrics, "fcf_margin")

    # Prefer absolute profit levels when provided (from statements)
    if profit_level_series and len(profit_level_series) >= 4:
        cycle_metric = "net_profit_parent"
        cycle_pairs = sorted(profit_level_series, key=lambda x: x[0])
    else:
        cycle_metric = "roe"
        cycle_pairs = roe_pairs
        if len(nm_pairs) >= len(cycle_pairs):
            cycle_metric = "net_margin"
            cycle_pairs = nm_pairs

    phase, phase_trace = _detect_cycle(cycle_pairs)
    earnings_down = phase == "pullback"

    claims.append(
        ClaimDraft(
            claim_id="hist.cycle",
            text=f"历史周期位置（基于 {cycle_metric}）：{phase}",
            confidence="medium" if phase != "unclear" else "insufficient_data",
            section="history",
            dashboard_slot="history",
            evidence_kind="calc",
            evidence_payload={"phase": phase, "metric": cycle_metric, **phase_trace},
            calc_trace={"formula": "cycle_phase_v1", "inputs": phase_trace, "outputs": {"phase": phase}},
        )
    )
    if earnings_down:
        claims.append(
            ClaimDraft(
                claim_id="hist.earnings_down",
                text="盈利/回报指标处于回撤且未见确认见底：不得自动给出「高质量等买点」导向",
                confidence="medium",
                section="history",
                dashboard_slot="history",
                evidence_kind="calc",
                evidence_payload={"phase": phase, "metric": cycle_metric},
            )
        )

    profit_vals = [v for _, v in cycle_pairs]
    roe_vals = [v for _, v in roe_pairs]
    dd_profit = _max_drawdown(profit_vals) if profit_vals else None
    dd_roe = _max_drawdown(roe_vals) if roe_vals else None
    if dd_profit is not None:
        claims.append(
            ClaimDraft(
                claim_id="hist.drawdown.fundamental",
                text=f"基本面序列（{cycle_metric}）最大回撤约 {dd_profit * 100:.1f}%",
                confidence="medium",
                section="history",
                dashboard_slot="history",
                evidence_kind="calc",
                evidence_payload={"max_drawdown": dd_profit, "n": len(profit_vals), "metric": cycle_metric},
            )
        )
    if dd_roe is not None:
        claims.append(
            ClaimDraft(
                claim_id="hist.drawdown.roe",
                text=f"ROE 序列最大回撤约 {dd_roe * 100:.1f}%",
                confidence="medium",
                section="history",
                dashboard_slot="history",
                evidence_kind="calc",
                evidence_payload={"max_drawdown": dd_roe, "n": len(roe_vals)},
            )
        )

    # PE regime split by rates
    pe_hist = _hist_floats(pe_history)
    pe_pct = pe_percentile
    if pe_pct is None and current_pe is not None and pe_hist:
        pe_pct = _percentile(pe_hist, float(current_pe))

    y_hist = _hist_floats(bond_yield_history)
    pe_high_rate: float | None = None
    pe_low_rate: float | None = None
    if pe_hist and y_hist and current_pe is not None:
        # align by index if same length; else use yield median split on yield hist only as regime
        # and apply same pe_hist split by terciles of paired series when lengths match
        n = min(len(pe_hist), len(y_hist))
        if n >= 8:
            pairs_py = list(zip(pe_hist[-n:], y_hist[-n:]))
            y_sorted = sorted(y for _, y in pairs_py)
            mid = y_sorted[len(y_sorted) // 2]
            high_pe = [p for p, y in pairs_py if y >= mid]
            low_pe = [p for p, y in pairs_py if y < mid]
            pe_high_rate = _percentile(high_pe, float(current_pe)) if high_pe else None
            pe_low_rate = _percentile(low_pe, float(current_pe)) if low_pe else None
            claims.append(
                ClaimDraft(
                    claim_id="hist.pe.regime",
                    text=(
                        f"估值分位：全样本 {pe_pct:.0f}"
                        if pe_pct is not None
                        else "估值分位：全样本不足"
                    )
                    + (
                        f"；高利率阶段 {pe_high_rate:.0f}"
                        if pe_high_rate is not None
                        else "；高利率阶段不足"
                    )
                    + (
                        f"；低利率阶段 {pe_low_rate:.0f}"
                        if pe_low_rate is not None
                        else "；低利率阶段不足"
                    ),
                    confidence="medium",
                    section="history",
                    dashboard_slot="history",
                    evidence_kind="calc",
                    evidence_payload={
                        "pe_percentile": pe_pct,
                        "pe_percentile_high_rate": pe_high_rate,
                        "pe_percentile_low_rate": pe_low_rate,
                        "yield_median_split": mid,
                        "n": n,
                    },
                )
            )
    elif pe_pct is not None:
        claims.append(
            ClaimDraft(
                claim_id="hist.pe.overall",
                text=f"自身 PE 历史分位约 {pe_pct:.0f}",
                confidence="medium",
                section="history",
                dashboard_slot="history",
                evidence_kind="calc",
                evidence_payload={"pe_percentile": pe_pct},
            )
        )

    # Value trap: cheap vs own history but expensive vs high-rate / post-shock band
    value_trap = False
    if (
        pe_pct is not None
        and pe_pct <= 35
        and pe_high_rate is not None
        and pe_high_rate >= 55
    ):
        value_trap = True
        claims.append(
            ClaimDraft(
                claim_id="hist.value_trap",
                text=(
                    "价值陷阱提示：现价相对自身全样本历史偏低，"
                    "但相对高利率阶段历史带并不便宜"
                ),
                confidence="medium",
                section="history",
                dashboard_slot="history",
                evidence_kind="calc",
                evidence_payload={
                    "pe_percentile": pe_pct,
                    "pe_percentile_high_rate": pe_high_rate,
                },
            )
        )

    # Analogies — only keep cards with required fields; no fabricated numbers
    safe_analogies: list[dict[str, Any]] = []
    for card in analogies or []:
        if not isinstance(card, dict):
            continue
        if not card.get("title"):
            continue
        # If numeric fields missing, still show qualitative with insufficient note
        entry = {
            "id": card.get("id"),
            "title": card.get("title"),
            "similarities": card.get("similarities") or [],
            "differences": card.get("differences") or [],
            "do_not_extrapolate": card.get("do_not_extrapolate") or [],
            "median_drawdown": card.get("median_drawdown"),
            "median_recovery_years": card.get("median_recovery_years"),
            "source_uri": card.get("source_uri"),
            "industry_code": card.get("industry_code") or industry_code,
        }
        nums_ok = entry["median_drawdown"] is not None or entry["median_recovery_years"] is not None
        if not nums_ok:
            entry["numbers_insufficient"] = True
        safe_analogies.append(entry)
        claims.append(
            ClaimDraft(
                claim_id=f"hist.analogy.{entry.get('id') or 'card'}",
                text=(
                    f"历史类比：{entry['title']}"
                    + (
                        "（无可靠回撤/修复样本数字，仅列相似点）"
                        if entry.get("numbers_insufficient")
                        else ""
                    )
                ),
                confidence="low" if entry.get("numbers_insufficient") else "medium",
                section="history",
                dashboard_slot="history",
                evidence_kind="document" if entry.get("source_uri") else "raw_field",
                evidence_payload=entry,
            )
        )
    if not safe_analogies:
        claims.append(
            ClaimDraft(
                claim_id="hist.analogy.none",
                text="无可用历史类比卡片（不编造回撤数字）",
                confidence="insufficient_data",
                section="history",
                dashboard_slot="history",
                evidence_kind="raw_field",
                evidence_payload={"industry_code": industry_code},
            )
        )

    return HistoryResult(
        cycle_phase=phase,
        cycle_metric=cycle_metric,
        earnings_down_unconfirmed=earnings_down,
        max_drawdown_profit=dd_profit,
        max_drawdown_roe=dd_roe,
        pe_percentile=pe_pct,
        pe_percentile_high_rate=pe_high_rate,
        pe_percentile_low_rate=pe_low_rate,
        value_trap_flag=value_trap,
        analogies=safe_analogies,
        claims=claims,
        calc_trace={
            "phase": phase,
            "cycle_metric": cycle_metric,
            "bond_yield_10y": bond_yield_10y,
            "fcf_points": len(fcf_pairs),
        },
    )


def revise_observation_for_history(
    verdict_code: str,
    *,
    earnings_down_unconfirmed: bool,
    value_trap_flag: bool = False,
) -> tuple[str, list[str]]:
    """Downgrade-only historical constraints."""
    reasons: list[str] = []
    code = verdict_code
    if earnings_down_unconfirmed and code == "watch_for_entry":
        return "wait_better_price", ["history_earnings_pullback"]
    if value_trap_flag and code == "watch_for_entry":
        return "deep_research", ["history_value_trap"]
    if value_trap_flag and code == "wait_better_price":
        # keep wait but flag — no upgrade path; optional soften to neutral if desired
        reasons.append("history_value_trap_note")
        return code, reasons
    return code, reasons


class HistoryEngine:
    def compute(self, metrics: list[MetricSeries], **kwargs: Any) -> HistoryResult:
        return compute_history(metrics, **kwargs)
