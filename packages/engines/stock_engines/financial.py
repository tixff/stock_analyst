from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class StatementYear:
    """One fiscal year's key line items (currency units as provided)."""

    fiscal_year: int
    revenue: float | None = None
    operating_cost: float | None = None
    operating_profit: float | None = None
    net_profit_parent: float | None = None
    ocf: float | None = None
    capex: float | None = None
    total_assets: float | None = None
    total_liabilities: float | None = None
    interest_bearing_debt: float | None = None
    cash: float | None = None
    equity_parent: float | None = None
    current_assets: float | None = None
    current_liabilities: float | None = None
    depreciation: float | None = None
    interest_expense: float | None = None
    inventory: float | None = None


@dataclass
class CalcTrace:
    formula: str
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)


@dataclass
class MetricPoint:
    fiscal_year: int
    value: float | None
    insufficient_data: bool = False


@dataclass
class MetricSeries:
    metric_id: str
    name: str
    unit: str | None
    points: list[MetricPoint]
    calc_trace: CalcTrace


def _safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return num / den


def _cagr(values: list[tuple[int, float | None]], years: int = 4) -> tuple[float | None, CalcTrace]:
    """CAGR over `years` intervals (needs years+1 points). Prefer latest contiguous window."""
    clean = [(y, v) for y, v in values if v is not None and v > 0]
    formula = f"(V_n / V_0)^(1/{years}) - 1"
    if len(clean) < years + 1:
        return None, CalcTrace(
            formula=formula,
            inputs={"values": values, "required_intervals": years},
            outputs={"cagr": None, "reason": "insufficient_data"},
        )
    # use last years+1 points by year order
    clean = sorted(clean, key=lambda x: x[0])
    window = clean[-(years + 1) :]
    v0 = window[0][1]
    vn = window[-1][1]
    n = window[-1][0] - window[0][0]
    if v0 is None or vn is None or n <= 0 or v0 <= 0:
        return None, CalcTrace(
            formula=formula,
            inputs={"window": window},
            outputs={"cagr": None, "reason": "invalid_window"},
        )
    cagr = (vn / v0) ** (1 / n) - 1
    return cagr, CalcTrace(
        formula=formula,
        inputs={"V_0": v0, "V_n": vn, "n": n, "years": [w[0] for w in window]},
        outputs={"cagr": cagr},
    )


def _series_ratio(
    metric_id: str,
    name: str,
    unit: str | None,
    years: list[StatementYear],
    formula: str,
    compute_fn,
) -> MetricSeries:
    points: list[MetricPoint] = []
    inputs: dict[str, Any] = {"years": []}
    outputs: dict[str, Any] = {"values": []}
    for y in years:
        val, detail = compute_fn(y)
        insuf = val is None
        points.append(MetricPoint(fiscal_year=y.fiscal_year, value=val, insufficient_data=insuf))
        inputs["years"].append({"fiscal_year": y.fiscal_year, **detail.get("inputs", {})})
        outputs["values"].append({"fiscal_year": y.fiscal_year, "value": val})
    return MetricSeries(
        metric_id=metric_id,
        name=name,
        unit=unit,
        points=points,
        calc_trace=CalcTrace(formula=formula, inputs=inputs, outputs=outputs),
    )


def compute_metrics(statements: list[StatementYear]) -> list[MetricSeries]:
    """Compute appendix-A core metrics for a sorted list of annual statements."""
    years = sorted(statements, key=lambda s: s.fiscal_year)
    if not years:
        return []

    series: list[MetricSeries] = []

    def gross_margin(y: StatementYear):
        if y.revenue is None or y.operating_cost is None:
            return None, {"inputs": {"revenue": y.revenue, "operating_cost": y.operating_cost}}
        gp = y.revenue - y.operating_cost
        return _safe_div(gp, y.revenue), {
            "inputs": {"revenue": y.revenue, "operating_cost": y.operating_cost, "gross_profit": gp}
        }

    series.append(
        _series_ratio(
            "gross_margin",
            "毛利率",
            "ratio",
            years,
            "毛利润 / 营业收入；毛利润 = 收入 − 营业成本",
            gross_margin,
        )
    )

    def op_margin(y: StatementYear):
        return _safe_div(y.operating_profit, y.revenue), {
            "inputs": {"operating_profit": y.operating_profit, "revenue": y.revenue}
        }

    series.append(
        _series_ratio(
            "operating_margin",
            "营业利润率",
            "ratio",
            years,
            "营业利润 / 营业收入",
            op_margin,
        )
    )

    def net_margin(y: StatementYear):
        return _safe_div(y.net_profit_parent, y.revenue), {
            "inputs": {"net_profit_parent": y.net_profit_parent, "revenue": y.revenue}
        }

    series.append(
        _series_ratio(
            "net_margin",
            "净利率",
            "ratio",
            years,
            "归母净利润 / 营业收入",
            net_margin,
        )
    )

    # ROE with average equity (prior year equity if available)
    equity_by_year = {y.fiscal_year: y.equity_parent for y in years}
    roe_points: list[MetricPoint] = []
    roe_inputs: list[dict[str, Any]] = []
    roe_outputs: list[dict[str, Any]] = []
    for y in years:
        prev_eq = equity_by_year.get(y.fiscal_year - 1)
        if y.net_profit_parent is None or y.equity_parent is None:
            val = None
            avg_eq = None
        elif prev_eq is not None:
            avg_eq = (prev_eq + y.equity_parent) / 2
            val = _safe_div(y.net_profit_parent, avg_eq)
        else:
            avg_eq = y.equity_parent
            val = _safe_div(y.net_profit_parent, avg_eq)
        roe_points.append(
            MetricPoint(fiscal_year=y.fiscal_year, value=val, insufficient_data=val is None)
        )
        roe_inputs.append(
            {
                "fiscal_year": y.fiscal_year,
                "net_profit_parent": y.net_profit_parent,
                "equity_parent": y.equity_parent,
                "prev_equity": prev_eq,
                "avg_equity": avg_eq,
            }
        )
        roe_outputs.append({"fiscal_year": y.fiscal_year, "roe": val})
    series.append(
        MetricSeries(
            metric_id="roe",
            name="ROE",
            unit="ratio",
            points=roe_points,
            calc_trace=CalcTrace(
                formula="归母净利润 / 平均归母权益",
                inputs={"years": roe_inputs},
                outputs={"values": roe_outputs},
            ),
        )
    )

    # ROA
    assets_by_year = {y.fiscal_year: y.total_assets for y in years}
    roa_points: list[MetricPoint] = []
    roa_inputs: list[dict[str, Any]] = []
    roa_outputs: list[dict[str, Any]] = []
    for y in years:
        prev_a = assets_by_year.get(y.fiscal_year - 1)
        if y.net_profit_parent is None or y.total_assets is None:
            val = None
            avg_a = None
        elif prev_a is not None:
            avg_a = (prev_a + y.total_assets) / 2
            val = _safe_div(y.net_profit_parent, avg_a)
        else:
            avg_a = y.total_assets
            val = _safe_div(y.net_profit_parent, avg_a)
        roa_points.append(
            MetricPoint(fiscal_year=y.fiscal_year, value=val, insufficient_data=val is None)
        )
        roa_inputs.append(
            {
                "fiscal_year": y.fiscal_year,
                "net_profit_parent": y.net_profit_parent,
                "total_assets": y.total_assets,
                "prev_assets": prev_a,
                "avg_assets": avg_a,
            }
        )
        roa_outputs.append({"fiscal_year": y.fiscal_year, "roa": val})
    series.append(
        MetricSeries(
            metric_id="roa",
            name="ROA",
            unit="ratio",
            points=roa_points,
            calc_trace=CalcTrace(
                formula="归母净利润 / 平均总资产",
                inputs={"years": roa_inputs},
                outputs={"values": roa_outputs},
            ),
        )
    )

    def ocf_to_ni(y: StatementYear):
        return _safe_div(y.ocf, y.net_profit_parent), {
            "inputs": {"ocf": y.ocf, "net_profit_parent": y.net_profit_parent}
        }

    series.append(
        _series_ratio(
            "ocf_to_ni",
            "OCF/净利润",
            "ratio",
            years,
            "经营现金流 / 归母净利润",
            ocf_to_ni,
        )
    )

    def fcf(y: StatementYear):
        if y.ocf is None or y.capex is None:
            return None, {"inputs": {"ocf": y.ocf, "capex": y.capex}}
        # CapEx stored as positive outflow amount
        val = y.ocf - abs(y.capex)
        return val, {"inputs": {"ocf": y.ocf, "capex": y.capex, "fcf": val}}

    series.append(
        _series_ratio(
            "fcf",
            "FCF",
            "currency",
            years,
            "FCF = OCF − CapEx",
            fcf,
        )
    )

    def fcf_margin(y: StatementYear):
        if y.ocf is None or y.capex is None or y.revenue is None:
            return None, {"inputs": {"ocf": y.ocf, "capex": y.capex, "revenue": y.revenue}}
        f = y.ocf - abs(y.capex)
        return _safe_div(f, y.revenue), {"inputs": {"fcf": f, "revenue": y.revenue}}

    series.append(
        _series_ratio(
            "fcf_margin",
            "FCF Margin",
            "ratio",
            years,
            "FCF / 营业收入",
            fcf_margin,
        )
    )

    def capex_to_ocf(y: StatementYear):
        if y.ocf is None or y.capex is None or y.ocf == 0:
            return None, {"inputs": {"ocf": y.ocf, "capex": y.capex}}
        return abs(y.capex) / y.ocf, {"inputs": {"ocf": y.ocf, "capex": y.capex}}

    series.append(
        _series_ratio(
            "capex_to_ocf",
            "CapEx/OCF",
            "ratio",
            years,
            "资本开支 / 经营现金流",
            capex_to_ocf,
        )
    )

    def debt_ratio(y: StatementYear):
        return _safe_div(y.total_liabilities, y.total_assets), {
            "inputs": {"total_liabilities": y.total_liabilities, "total_assets": y.total_assets}
        }

    series.append(
        _series_ratio(
            "debt_ratio",
            "资产负债率",
            "ratio",
            years,
            "总负债 / 总资产",
            debt_ratio,
        )
    )

    def ib_debt_ratio(y: StatementYear):
        return _safe_div(y.interest_bearing_debt, y.total_assets), {
            "inputs": {
                "interest_bearing_debt": y.interest_bearing_debt,
                "total_assets": y.total_assets,
            }
        }

    series.append(
        _series_ratio(
            "interest_bearing_debt_ratio",
            "有息负债率",
            "ratio",
            years,
            "有息负债 / 总资产",
            ib_debt_ratio,
        )
    )

    def current_ratio(y: StatementYear):
        return _safe_div(y.current_assets, y.current_liabilities), {
            "inputs": {
                "current_assets": y.current_assets,
                "current_liabilities": y.current_liabilities,
            }
        }

    series.append(
        _series_ratio(
            "current_ratio",
            "流动比率",
            "ratio",
            years,
            "流动资产 / 流动负债",
            current_ratio,
        )
    )

    # CAGRs
    rev_cagr, rev_trace = _cagr([(y.fiscal_year, y.revenue) for y in years], years=4)
    series.append(
        MetricSeries(
            metric_id="revenue_cagr_5y",
            name="收入 CAGR（约5年）",
            unit="ratio",
            points=[
                MetricPoint(
                    fiscal_year=years[-1].fiscal_year,
                    value=rev_cagr,
                    insufficient_data=rev_cagr is None,
                )
            ],
            calc_trace=rev_trace,
        )
    )
    ni_cagr, ni_trace = _cagr([(y.fiscal_year, y.net_profit_parent) for y in years], years=4)
    series.append(
        MetricSeries(
            metric_id="net_profit_cagr_5y",
            name="归母净利润 CAGR（约5年）",
            unit="ratio",
            points=[
                MetricPoint(
                    fiscal_year=years[-1].fiscal_year,
                    value=ni_cagr,
                    insufficient_data=ni_cagr is None,
                )
            ],
            calc_trace=ni_trace,
        )
    )

    return series


class FinancialEngine:
    """Programmatic financial metrics engine (M1)."""

    def compute(self, statements: list[StatementYear]) -> list[MetricSeries]:
        return compute_metrics(statements)
