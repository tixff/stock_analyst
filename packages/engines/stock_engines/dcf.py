"""FCFF ↔ WACC DCF (V2.1) — yearly revenue × margin path + reinvestment intensities."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_engines.dcf_bridge import calibrate_reinvestment


@dataclass
class DcfScenarioAssumptions:
    name: str  # bear | base | bull
    revenue_growth: float
    ebit_margin: float
    wacc: float
    terminal_growth: float
    capex_to_sales: float | None = None
    nwc_to_sales: float | None = None
    da_to_sales: float | None = None


@dataclass
class DcfAssumptionSet:
    assumption_set_id: str
    label: str
    forecast_years: int
    tax_rate: float
    notes: str
    scenarios: list[DcfScenarioAssumptions]
    method_declaration: str = "FCFF↔WACC"


DCF_DEFAULT_V1 = DcfAssumptionSet(
    assumption_set_id="dcf_default_v1",
    label="默认 FCFF DCF（WACC 折现）",
    forecast_years=5,
    tax_rate=0.25,
    notes=(
        "显式预测期 + Gordon 永续终端价值。"
        "FCFF：逐年收入×EBIT利润率 → NOPAT + D&A − CapEx − ΔNWC；"
        "再投资强度可校准或由假设覆盖；缺 EBIT 时降级 OCF−CapEx。"
    ),
    method_declaration="FCFF↔WACC",
    scenarios=[
        DcfScenarioAssumptions("bear", revenue_growth=0.02, ebit_margin=0.20, wacc=0.12, terminal_growth=0.015),
        DcfScenarioAssumptions("base", revenue_growth=0.08, ebit_margin=0.28, wacc=0.10, terminal_growth=0.025),
        DcfScenarioAssumptions("bull", revenue_growth=0.12, ebit_margin=0.32, wacc=0.09, terminal_growth=0.030),
    ],
)

# Fallback intensities when neither statement nor scenario override is available
_DEFAULT_CAPEX_TO_SALES = 0.05
_DEFAULT_DA_TO_SALES = 0.03
_DEFAULT_NWC_TO_SALES = 0.08


@dataclass
class DcfScenarioResult:
    name: str
    enterprise_value: float | None
    equity_value: float | None
    value_per_share: float | None
    upside_vs_price: float | None
    wacc: float
    terminal_growth: float
    fcff_path: list[float]
    calc_trace: dict[str, Any] = field(default_factory=dict)


@dataclass
class DcfResult:
    assumption_set_id: str
    method_declaration: str
    cashflow_mode: str  # standard_fcff | ocf_minus_capex_proxy
    degraded: bool
    price: float | None
    net_debt: float | None
    shares: float | None
    scenarios: list[DcfScenarioResult]
    confidence: str
    claims: list[Any] = field(default_factory=list)
    calc_trace: dict[str, Any] = field(default_factory=dict)
    bridge: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "assumption_set_id": self.assumption_set_id,
            "method_declaration": self.method_declaration,
            "cashflow_mode": self.cashflow_mode,
            "degraded": self.degraded,
            "price": self.price,
            "net_debt": self.net_debt,
            "shares": self.shares,
            "confidence": self.confidence,
            "calc_trace": self.calc_trace,
            "bridge": self.bridge,
            "scenarios": [
                {
                    "name": s.name,
                    "enterprise_value": s.enterprise_value,
                    "equity_value": s.equity_value,
                    "value_per_share": s.value_per_share,
                    "upside_vs_price": s.upside_vs_price,
                    "wacc": s.wacc,
                    "terminal_growth": s.terminal_growth,
                    "fcff_path": s.fcff_path,
                    "calc_trace": s.calc_trace,
                }
                for s in self.scenarios
            ],
        }


@dataclass
class _Claim:
    claim_id: str
    text: str
    confidence: str
    section: str
    dashboard_slot: str | None
    evidence_kind: str
    evidence_payload: dict[str, Any]
    calc_trace: dict[str, Any] | None = None
    metric_id: str | None = None


def _fcff_year(
    *,
    revenue: float,
    ebit_margin: float,
    tax_rate: float,
    da_to_sales: float,
    capex_to_sales: float,
    nwc_to_sales: float,
    delta_revenue: float,
) -> tuple[float, dict[str, float]]:
    ebit = revenue * ebit_margin
    nopat = ebit * (1.0 - tax_rate)
    da = da_to_sales * revenue
    capex = capex_to_sales * revenue
    dnwc = nwc_to_sales * delta_revenue
    fcff = nopat + da - capex - dnwc
    return fcff, {
        "revenue": revenue,
        "ebit": ebit,
        "nopat": nopat,
        "da": da,
        "capex": capex,
        "delta_nwc": dnwc,
        "fcff": fcff,
    }


def compute_dcf(
    *,
    revenue: float | None,
    ebit: float | None = None,
    depreciation: float | None = None,
    capex: float | None = None,
    delta_nwc: float | None = None,
    ocf: float | None = None,
    interest_bearing_debt: float | None = None,
    cash: float | None = None,
    shares: float | None = None,
    price: float | None = None,
    prev_revenue: float | None = None,
    nwc_source: str | None = None,
    da_source: str | None = None,
    assumption_set: DcfAssumptionSet | None = None,
) -> DcfResult:
    asm = assumption_set or DCF_DEFAULT_V1
    claims: list[_Claim] = []

    if revenue is None or revenue <= 0:
        claims.append(
            _Claim(
                claim_id="dcf.insufficient.revenue",
                text="缺少收入基数，无法计算 DCF",
                confidence="insufficient_data",
                section="valuation",
                dashboard_slot="dcf",
                evidence_kind="raw_field",
                evidence_payload={},
            )
        )
        return DcfResult(
            assumption_set_id=asm.assumption_set_id,
            method_declaration=asm.method_declaration,
            cashflow_mode="standard_fcff",
            degraded=True,
            price=price,
            net_debt=None,
            shares=shares,
            scenarios=[],
            confidence="insufficient_data",
            claims=claims,
            bridge={},
        )

    # Proxy only when EBIT missing (cannot run margin path from reported base)
    use_proxy = ebit is None
    if use_proxy and (ocf is None or capex is None):
        claims.append(
            _Claim(
                claim_id="dcf.insufficient.cashflow",
                text="缺少 EBIT 且无 OCF−CapEx，DCF 降级失败",
                confidence="insufficient_data",
                section="valuation",
                dashboard_slot="dcf",
                evidence_kind="raw_field",
                evidence_payload={},
            )
        )
        return DcfResult(
            assumption_set_id=asm.assumption_set_id,
            method_declaration=asm.method_declaration,
            cashflow_mode="ocf_minus_capex_proxy",
            degraded=True,
            price=price,
            net_debt=None,
            shares=shares,
            scenarios=[],
            confidence="insufficient_data",
            claims=claims,
            bridge={},
        )

    calibrated = calibrate_reinvestment(
        revenue=revenue,
        prev_revenue=prev_revenue,
        capex=capex,
        depreciation=depreciation,
        delta_nwc=delta_nwc,
    )
    nwc_src = nwc_source or ("reported" if delta_nwc is not None else "assumed")
    da_src = da_source or ("reported" if depreciation is not None else "assumed")
    capex_src = "reported" if capex is not None else "assumed"

    cashflow_mode = "ocf_minus_capex_proxy" if use_proxy else "standard_fcff"
    degraded = use_proxy or nwc_src == "assumed" or da_src == "assumed"
    if use_proxy:
        claims.append(
            _Claim(
                claim_id="dcf.mode.proxy",
                text="缺 EBIT：使用 OCF−CapEx 作为非标准 FCFF 近似，已声明降级",
                confidence="medium",
                section="valuation",
                dashboard_slot="dcf",
                evidence_kind="calc",
                evidence_payload={"mode": cashflow_mode},
            )
        )
    else:
        claims.append(
            _Claim(
                claim_id="dcf.mode.standard",
                text="标准 FCFF：逐年收入×EBIT利润率 → NOPAT+D&A−CapEx−ΔNWC，折现率 WACC",
                confidence="high" if not degraded else "medium",
                section="valuation",
                dashboard_slot="dcf",
                evidence_kind="calc",
                evidence_payload={
                    "mode": cashflow_mode,
                    "nwc_source": nwc_src,
                    "da_source": da_src,
                    "capex_source": capex_src,
                },
            )
        )

    net_debt = None
    if interest_bearing_debt is not None or cash is not None:
        net_debt = float(interest_bearing_debt or 0) - float(cash or 0)

    if use_proxy:
        base_fcff = float(ocf) - float(capex)  # type: ignore[arg-type]
    else:
        nopat = float(ebit) * (1 - asm.tax_rate)  # type: ignore[arg-type]
        da0 = float(depreciation) if depreciation is not None else (
            (calibrated["da_to_sales"] or _DEFAULT_DA_TO_SALES) * revenue
        )
        cap0 = float(capex) if capex is not None else (
            (calibrated["capex_to_sales"] or _DEFAULT_CAPEX_TO_SALES) * revenue
        )
        dnwc0 = float(delta_nwc) if delta_nwc is not None else 0.0
        base_fcff = nopat + da0 - cap0 - dnwc0

    bridge = {
        "delta_nwc": delta_nwc,
        "nwc_source": nwc_src,
        "da_source": da_src,
        "capex_source": capex_src,
        "depreciation": depreciation,
        "capex": capex,
        "base_fcff": base_fcff,
        "calibrated": calibrated,
        "prev_revenue": prev_revenue,
        "ebit": ebit,
        "revenue": revenue,
    }

    scenarios: list[DcfScenarioResult] = []
    for sc in asm.scenarios:
        capex_ts = sc.capex_to_sales if sc.capex_to_sales is not None else (
            calibrated["capex_to_sales"] or _DEFAULT_CAPEX_TO_SALES
        )
        da_ts = sc.da_to_sales if sc.da_to_sales is not None else (
            calibrated["da_to_sales"] or _DEFAULT_DA_TO_SALES
        )
        nwc_ts = sc.nwc_to_sales if sc.nwc_to_sales is not None else (
            calibrated["nwc_to_sales"] or _DEFAULT_NWC_TO_SALES
        )

        fcff_path: list[float] = []
        year_traces: list[dict[str, float]] = []
        pv = 0.0
        last_fcff = base_fcff
        prev_rev = float(revenue)

        if use_proxy:
            for t in range(1, asm.forecast_years + 1):
                last_fcff = last_fcff * (1 + sc.revenue_growth)
                fcff_path.append(last_fcff)
                pv += last_fcff / ((1 + sc.wacc) ** t)
        else:
            for t in range(1, asm.forecast_years + 1):
                rev_t = float(revenue) * ((1 + sc.revenue_growth) ** t)
                drev = rev_t - prev_rev
                fcff_t, tr = _fcff_year(
                    revenue=rev_t,
                    ebit_margin=sc.ebit_margin,
                    tax_rate=asm.tax_rate,
                    da_to_sales=float(da_ts),
                    capex_to_sales=float(capex_ts),
                    nwc_to_sales=float(nwc_ts),
                    delta_revenue=drev,
                )
                fcff_path.append(fcff_t)
                year_traces.append(tr)
                pv += fcff_t / ((1 + sc.wacc) ** t)
                last_fcff = fcff_t
                prev_rev = rev_t

        if sc.wacc <= sc.terminal_growth:
            tv = None
            ev = None
        else:
            tv = last_fcff * (1 + sc.terminal_growth) / (sc.wacc - sc.terminal_growth)
            ev = pv + tv / ((1 + sc.wacc) ** asm.forecast_years)

        equity = None
        vps = None
        upside = None
        if ev is not None:
            equity = ev - (net_debt or 0)
            if shares and shares > 0:
                vps = equity / shares
                if price and price > 0:
                    upside = (vps - price) / price

        scenarios.append(
            DcfScenarioResult(
                name=sc.name,
                enterprise_value=ev,
                equity_value=equity,
                value_per_share=vps,
                upside_vs_price=upside,
                wacc=sc.wacc,
                terminal_growth=sc.terminal_growth,
                fcff_path=fcff_path,
                calc_trace={
                    "base_fcff": base_fcff,
                    "revenue_growth": sc.revenue_growth,
                    "ebit_margin": sc.ebit_margin,
                    "capex_to_sales": capex_ts,
                    "da_to_sales": da_ts,
                    "nwc_to_sales": nwc_ts,
                    "terminal_value": tv,
                    "pv_explicit": pv,
                    "years": year_traces,
                },
            )
        )

    base = next((s for s in scenarios if s.name == "base"), None)
    if base and base.value_per_share is not None:
        claims.append(
            _Claim(
                claim_id="dcf.base.value",
                text=f"DCF Base 每股价值约 {base.value_per_share:.2f}（{asm.method_declaration}）",
                confidence="medium" if degraded else "high",
                section="valuation",
                dashboard_slot="dcf",
                evidence_kind="calc",
                evidence_payload={"value_per_share": base.value_per_share, "mode": cashflow_mode},
            )
        )

    return DcfResult(
        assumption_set_id=asm.assumption_set_id,
        method_declaration=asm.method_declaration,
        cashflow_mode=cashflow_mode,
        degraded=degraded,
        price=price,
        net_debt=net_debt,
        shares=shares,
        scenarios=scenarios,
        confidence="medium" if degraded else "high",
        claims=claims,
        bridge=bridge,
        calc_trace={
            "tax_rate": asm.tax_rate,
            "forecast_years": asm.forecast_years,
            "base_fcff": base_fcff,
            "cashflow_mode": cashflow_mode,
            "bridge": bridge,
        },
    )


class DcfEngine:
    def compute(self, **kwargs: Any) -> DcfResult:
        return compute_dcf(**kwargs)
