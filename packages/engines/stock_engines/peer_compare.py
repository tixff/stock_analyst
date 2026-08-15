"""Peer comparison engine — relative ranks across a peer set."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_engines.score import ClaimDraft


@dataclass
class PeerRow:
    symbol: str
    name: str
    roe: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    debt_ratio: float | None = None
    quality_overall: float | None = None
    pe_percentile: float | None = None
    safety_margin_base: float | None = None
    is_self: bool = False


@dataclass
class PeerCompareResult:
    industry: str | None
    industry_code: str | None
    rows: list[PeerRow]
    self_ranks: dict[str, int | None]  # 1 = best for that metric (higher better except debt/pe_pct)
    claims: list[ClaimDraft] = field(default_factory=list)


_HIGHER_BETTER = {
    "roe",
    "gross_margin",
    "net_margin",
    "quality_overall",
    "safety_margin_base",
}
_LOWER_BETTER = {"debt_ratio", "pe_percentile"}


def _rank(values: list[tuple[str, float]], *, higher_better: bool) -> dict[str, int]:
    ordered = sorted(values, key=lambda x: x[1], reverse=higher_better)
    return {sym: i + 1 for i, (sym, _) in enumerate(ordered)}


def compute_peer_compare(
    rows: list[PeerRow],
    *,
    industry: str | None = None,
    industry_code: str | None = None,
) -> PeerCompareResult:
    claims: list[ClaimDraft] = []
    self_row = next((r for r in rows if r.is_self), rows[0] if rows else None)
    self_ranks: dict[str, int | None] = {}

    metrics = [
        ("roe", True),
        ("gross_margin", True),
        ("net_margin", True),
        ("quality_overall", True),
        ("safety_margin_base", True),
        ("debt_ratio", False),
        ("pe_percentile", False),
    ]

    for field_name, higher in metrics:
        pairs: list[tuple[str, float]] = []
        for r in rows:
            v = getattr(r, field_name)
            if v is not None:
                pairs.append((r.symbol, float(v)))
        if len(pairs) < 2:
            self_ranks[field_name] = None
            continue
        ranks = _rank(pairs, higher_better=higher)
        self_ranks[field_name] = ranks.get(self_row.symbol) if self_row else None

    if self_row:
        adv: list[str] = []
        disadv: list[str] = []
        for k, rank in self_ranks.items():
            if rank is None:
                continue
            n = sum(1 for r in rows if getattr(r, k) is not None)
            if rank == 1:
                adv.append(k)
            elif rank == n:
                disadv.append(k)
        if adv:
            claims.append(
                ClaimDraft(
                    claim_id="peer.advantage",
                    text=f"相对同业领先项：{', '.join(adv)}",
                    confidence="medium",
                    section="peers",
                    dashboard_slot="peers",
                    evidence_kind="peer",
                    evidence_payload={"advantage": adv, "ranks": self_ranks},
                )
            )
        if disadv:
            claims.append(
                ClaimDraft(
                    claim_id="peer.disadvantage",
                    text=f"相对同业落后项：{', '.join(disadv)}",
                    confidence="medium",
                    section="peers",
                    dashboard_slot="peers",
                    evidence_kind="peer",
                    evidence_payload={"disadvantage": disadv, "ranks": self_ranks},
                )
            )
        if not adv and not disadv:
            claims.append(
                ClaimDraft(
                    claim_id="peer.neutral",
                    text="同业对比未出现极端领先/落后项",
                    confidence="low",
                    section="peers",
                    dashboard_slot="peers",
                    evidence_kind="peer",
                    evidence_payload={"ranks": self_ranks},
                )
            )

    return PeerCompareResult(
        industry=industry,
        industry_code=industry_code,
        rows=rows,
        self_ranks=self_ranks,
        claims=claims,
    )


class PeerCompareEngine:
    def compute(
        self,
        rows: list[PeerRow],
        *,
        industry: str | None = None,
        industry_code: str | None = None,
    ) -> PeerCompareResult:
        return compute_peer_compare(rows, industry=industry, industry_code=industry_code)
