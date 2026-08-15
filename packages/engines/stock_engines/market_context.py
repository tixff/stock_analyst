"""U2: Market context — rates, broad-index valuation, light, observation downgrade only."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_engines.score import ClaimDraft


BASE_SAFETY_MARGIN_THRESHOLD = 0.15
REF_BOND_YIELD = 0.025  # ~2.5% reference for A-share opportunity cost baseline

# Directional codes that may be downgraded by market context (never upgraded)
_DOWNGRADEABLE = frozenset(
    {
        "watch_for_entry",
        "wait_better_price",
        "deep_research",
        "neutral_monitor",
    }
)

_DOWNGRADE_MAP = {
    "watch_for_entry": "wait_better_price",
    "wait_better_price": "neutral_monitor",
    "deep_research": "neutral_monitor",
    "neutral_monitor": "neutral_monitor",
}


def _percentile_rank(series: list[float], value: float) -> float | None:
    if not series:
        return None
    n = sum(1 for x in series if x <= value)
    return 100.0 * n / len(series)


def _hist_values(history: list[dict[str, Any]] | list[float] | None) -> list[float]:
    if not history:
        return []
    out: list[float] = []
    for item in history:
        if isinstance(item, (int, float)):
            out.append(float(item))
        elif isinstance(item, dict) and item.get("value") is not None:
            try:
                out.append(float(item["value"]))
            except (TypeError, ValueError):
                continue
    return out


def safety_margin_threshold_for_rates(
    bond_yield_10y: float | None,
    *,
    base: float = BASE_SAFETY_MARGIN_THRESHOLD,
    ref_yield: float = REF_BOND_YIELD,
) -> float:
    """Raise required safety margin when opportunity cost (rates) is higher."""
    if bond_yield_10y is None:
        return base
    # +100bp vs ref → +2pp threshold (e.g. 3.5% → 0.17)
    return base + max(0.0, (float(bond_yield_10y) - ref_yield) * 2.0)


def _rate_trend(yield_hist: list[float], current: float | None) -> str | None:
    if current is None or len(yield_hist) < 4:
        return None
    # compare recent third vs earlier third
    k = max(2, len(yield_hist) // 3)
    early = sum(yield_hist[:k]) / k
    late = sum(yield_hist[-k:]) / k
    delta = late - early
    if delta >= 0.002:  # +20bp
        return "up"
    if delta <= -0.002:
        return "down"
    return "flat"


@dataclass
class MarketContextResult:
    light: str  # green | yellow | red | insufficient
    confidence: str
    bond_yield_10y: float | None
    rate_trend: str | None
    index_code: str | None
    index_name: str | None
    index_pe_ttm: float | None
    index_pe_percentile: float | None
    industry_pe_percentile: float | None
    stock_vs_index_pe_gap: float | None  # stock pe pct - index pe pct
    safety_margin_threshold: float
    provider: str | None
    as_of: str | None
    claims: list[ClaimDraft] = field(default_factory=list)
    calc_trace: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "light": self.light,
            "confidence": self.confidence,
            "bond_yield_10y": self.bond_yield_10y,
            "rate_trend": self.rate_trend,
            "index_code": self.index_code,
            "index_name": self.index_name,
            "index_pe_ttm": self.index_pe_ttm,
            "index_pe_percentile": self.index_pe_percentile,
            "industry_pe_percentile": self.industry_pe_percentile,
            "stock_vs_index_pe_gap": self.stock_vs_index_pe_gap,
            "safety_margin_threshold": self.safety_margin_threshold,
            "provider": self.provider,
            "as_of": self.as_of,
            "calc_trace": self.calc_trace,
        }


def compute_market_context(
    *,
    bond_yield_10y: float | None = None,
    bond_yield_history: list[dict[str, Any]] | list[float] | None = None,
    index_code: str | None = "000300",
    index_name: str | None = "沪深300",
    index_pe_ttm: float | None = None,
    index_pe_history: list[dict[str, Any]] | list[float] | None = None,
    industry_pe_percentile: float | None = None,
    stock_pe_percentile: float | None = None,
    provider: str | None = None,
    as_of: str | None = None,
) -> MarketContextResult:
    claims: list[ClaimDraft] = []
    yield_hist = _hist_values(bond_yield_history)
    pe_hist = _hist_values(index_pe_history)

    if bond_yield_10y is None and yield_hist:
        bond_yield_10y = yield_hist[-1]
    if index_pe_ttm is None and pe_hist:
        index_pe_ttm = pe_hist[-1]

    rate_trend = _rate_trend(yield_hist, bond_yield_10y)
    index_pe_pct = (
        _percentile_rank(pe_hist, float(index_pe_ttm))
        if index_pe_ttm is not None and pe_hist
        else None
    )
    stock_vs_index = None
    if stock_pe_percentile is not None and index_pe_pct is not None:
        stock_vs_index = float(stock_pe_percentile) - float(index_pe_pct)

    sm_thresh = safety_margin_threshold_for_rates(bond_yield_10y)

    missing_critical = bond_yield_10y is None or index_pe_pct is None
    if missing_critical:
        light = "insufficient"
        conf = "insufficient_data"
        claims.append(
            ClaimDraft(
                claim_id="mkt.context.insufficient",
                text="市场情景关键数据不足（利率或宽基估值分位缺失）",
                confidence="insufficient_data",
                section="market_context",
                dashboard_slot="market_context",
                evidence_kind="raw_field",
                evidence_payload={
                    "bond_yield_10y": bond_yield_10y,
                    "index_pe_percentile": index_pe_pct,
                    "provider": provider,
                },
            )
        )
    else:
        # Light: crowded + rising rates → red; elevated → yellow
        if index_pe_pct >= 90 or (index_pe_pct >= 80 and rate_trend == "up"):
            light = "red"
        elif index_pe_pct >= 70 or rate_trend == "up":
            light = "yellow"
        else:
            light = "green"
        conf = "high" if len(pe_hist) >= 24 and len(yield_hist) >= 12 else "medium"

        claims.append(
            ClaimDraft(
                claim_id="mkt.context.light",
                text=(
                    f"市场情景灯色 {light}：10Y 利率 "
                    f"{bond_yield_10y * 100:.2f}%（趋势 {rate_trend or '—'}），"
                    f"{index_name or index_code} PE 分位 {index_pe_pct:.0f}"
                ),
                confidence=conf,
                section="market_context",
                dashboard_slot="market_context",
                evidence_kind="calc",
                evidence_payload={
                    "light": light,
                    "bond_yield_10y": bond_yield_10y,
                    "rate_trend": rate_trend,
                    "index_pe_ttm": index_pe_ttm,
                    "index_pe_percentile": index_pe_pct,
                },
                calc_trace={
                    "formula": "market_light_v1",
                    "inputs": {
                        "bond_yield_10y": bond_yield_10y,
                        "rate_trend": rate_trend,
                        "index_pe_percentile": index_pe_pct,
                    },
                    "outputs": {"light": light},
                },
            )
        )
        claims.append(
            ClaimDraft(
                claim_id="mkt.context.sm_threshold",
                text=f"利率情景下观察买点安全边际门槛上调至 {sm_thresh * 100:.1f}%",
                confidence=conf,
                section="market_context",
                dashboard_slot="market_context",
                evidence_kind="calc",
                evidence_payload={
                    "safety_margin_threshold": sm_thresh,
                    "bond_yield_10y": bond_yield_10y,
                    "base": BASE_SAFETY_MARGIN_THRESHOLD,
                },
            )
        )
        if stock_vs_index is not None:
            claims.append(
                ClaimDraft(
                    claim_id="mkt.context.stock_vs_index",
                    text=(
                        f"个股 PE 分位相对宽基差距 {stock_vs_index:+.0f}pct"
                        "（正值=相对市场更贵）"
                    ),
                    confidence="medium",
                    section="market_context",
                    dashboard_slot="market_context",
                    evidence_kind="calc",
                    evidence_payload={
                        "stock_pe_percentile": stock_pe_percentile,
                        "index_pe_percentile": index_pe_pct,
                        "gap": stock_vs_index,
                    },
                )
            )
        if industry_pe_percentile is not None:
            claims.append(
                ClaimDraft(
                    claim_id="mkt.context.industry_pe",
                    text=f"行业估值分位约 {industry_pe_percentile:.0f}",
                    confidence="low",
                    section="market_context",
                    dashboard_slot="market_context",
                    evidence_kind="raw_field",
                    evidence_payload={"industry_pe_percentile": industry_pe_percentile},
                )
            )

    return MarketContextResult(
        light=light,
        confidence=conf,
        bond_yield_10y=bond_yield_10y,
        rate_trend=rate_trend,
        index_code=index_code,
        index_name=index_name,
        index_pe_ttm=index_pe_ttm,
        index_pe_percentile=index_pe_pct,
        industry_pe_percentile=industry_pe_percentile,
        stock_vs_index_pe_gap=stock_vs_index,
        safety_margin_threshold=sm_thresh,
        provider=provider,
        as_of=as_of,
        claims=claims,
        calc_trace={
            "yield_hist_n": len(yield_hist),
            "pe_hist_n": len(pe_hist),
            "light": light,
        },
    )


def revise_observation_for_market(
    verdict_code: str,
    *,
    light: str,
    rate_trend: str | None = None,
    index_pe_percentile: float | None = None,
) -> tuple[str, list[str]]:
    """Downgrade-only revision. Never upgrades directional optimism."""
    reasons: list[str] = []
    if verdict_code not in _DOWNGRADEABLE:
        return verdict_code, reasons
    if light == "insufficient":
        return verdict_code, reasons

    code = verdict_code
    if light == "red":
        nxt = _DOWNGRADE_MAP.get(code, code)
        if nxt != code:
            reasons.append("market_red_downgrade")
            code = nxt
        # red may cascade once more for entry → wait → neutral
        if code == "wait_better_price" and verdict_code == "watch_for_entry":
            # already one step; stop
            pass
    elif light == "yellow" and (
        (index_pe_percentile is not None and index_pe_percentile >= 80 and rate_trend == "up")
        or (index_pe_percentile is not None and index_pe_percentile >= 85)
    ):
        if code == "watch_for_entry":
            code = "wait_better_price"
            reasons.append("market_yellow_crowded")

    return code, reasons


class MarketContextEngine:
    def compute(self, **kwargs: Any) -> MarketContextResult:
        return compute_market_context(**kwargs)
