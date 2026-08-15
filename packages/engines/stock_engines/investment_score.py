"""Eleven-dimension Investment Score — missing dims excluded then renormalized."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# Methodology §14.1 weights (sum 100)
WEIGHTS: dict[str, float] = {
    "business_model": 10,
    "industry_space": 10,
    "competition": 10,
    "moat": 15,
    "profitability": 10,
    "roe_capital": 10,
    "cashflow": 10,
    "balance_sheet": 8,
    "governance": 5,
    "growth": 5,
    "valuation": 7,
}


@dataclass
class DimensionScore:
    key: str
    label: str
    weight: float
    score: float | None
    included: bool


@dataclass
class InvestmentScoreResult:
    overall: float | None
    covered_weight: float
    dimensions: list[DimensionScore]
    uncovered: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall": self.overall,
            "covered_weight": self.covered_weight,
            "uncovered": self.uncovered,
            "dimensions": [
                {
                    "key": d.key,
                    "label": d.label,
                    "weight": d.weight,
                    "score": d.score,
                    "included": d.included,
                }
                for d in self.dimensions
            ],
        }


_LABELS = {
    "business_model": "商业模式",
    "industry_space": "行业空间",
    "competition": "竞争格局",
    "moat": "护城河",
    "profitability": "盈利能力",
    "roe_capital": "ROE / 资本回报",
    "cashflow": "现金流",
    "balance_sheet": "资产负债表",
    "governance": "管理层与治理",
    "growth": "成长性",
    "valuation": "估值与安全边际",
}


def compute_investment_score(
    *,
    business: float | None = None,
    moat: float | None = None,
    governance: float | None = None,
    profitability: float | None = None,
    growth: float | None = None,
    cashflow: float | None = None,
    balance_sheet: float | None = None,
    valuation: float | None = None,
    roe_capital: float | None = None,
    industry_space: float | None = None,
    competition: float | None = None,
) -> InvestmentScoreResult:
    # Map ROE capital: if not provided separately, reuse profitability as weak proxy only when set
    values = {
        "business_model": business,
        "industry_space": industry_space,
        "competition": competition,
        "moat": moat,
        "profitability": profitability,
        "roe_capital": roe_capital if roe_capital is not None else profitability,
        "cashflow": cashflow,
        "balance_sheet": balance_sheet,
        "governance": governance,
        "growth": growth,
        "valuation": valuation,
    }

    dims: list[DimensionScore] = []
    covered = 0.0
    weighted = 0.0
    uncovered: list[str] = []

    for key, w in WEIGHTS.items():
        score = values.get(key)
        included = score is not None
        # For roe_capital when copied from profitability, still include if profitability present
        if key == "roe_capital" and score is not None:
            included = True
        dims.append(
            DimensionScore(
                key=key,
                label=_LABELS[key],
                weight=w,
                score=score,
                included=included,
            )
        )
        if included and score is not None:
            covered += w
            weighted += score * w
        else:
            uncovered.append(key)

    overall = (weighted / covered) if covered > 0 else None
    return InvestmentScoreResult(
        overall=overall,
        covered_weight=covered,
        dimensions=dims,
        uncovered=uncovered,
    )


class InvestmentScoreEngine:
    def compute(self, **kwargs: float | None) -> InvestmentScoreResult:
        return compute_investment_score(**kwargs)
