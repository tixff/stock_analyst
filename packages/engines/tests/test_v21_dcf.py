"""V2.1 DCF yearly margin path + bridge tests."""

from __future__ import annotations

from stock_engines.dcf import DCF_DEFAULT_V1, DcfAssumptionSet, DcfScenarioAssumptions, compute_dcf
from stock_engines.dcf_bridge import compute_delta_nwc


def test_delta_nwc_operating():
    prev = {
        "current_assets": 100,
        "cash": 20,
        "current_liabilities": 40,
        "short_term_debt": 5,
    }
    curr = {
        "current_assets": 120,
        "cash": 25,
        "current_liabilities": 45,
        "short_term_debt": 5,
    }
    # prev NWC = (100-20)-(40-5)=45; curr=(120-25)-(45-5)=55; delta=10
    d, src = compute_delta_nwc(prev, curr)
    assert src == "operating_nwc"
    assert d == 10


def test_dcf_ebit_margin_moves_base():
    kwargs = dict(
        revenue=100_000.0,
        ebit=25_000.0,
        depreciation=3_000.0,
        capex=5_000.0,
        delta_nwc=1_000.0,
        prev_revenue=90_000.0,
        interest_bearing_debt=10_000.0,
        cash=15_000.0,
        shares=1_000.0,
        price=50.0,
        nwc_source="operating_nwc",
        da_source="reported",
    )
    low = DcfAssumptionSet(
        assumption_set_id="t_low",
        label="low",
        forecast_years=5,
        tax_rate=0.25,
        notes="",
        scenarios=[
            DcfScenarioAssumptions("base", revenue_growth=0.05, ebit_margin=0.20, wacc=0.10, terminal_growth=0.02),
            DcfScenarioAssumptions("bear", revenue_growth=0.02, ebit_margin=0.15, wacc=0.11, terminal_growth=0.015),
            DcfScenarioAssumptions("bull", revenue_growth=0.08, ebit_margin=0.25, wacc=0.09, terminal_growth=0.025),
        ],
    )
    high = DcfAssumptionSet(
        assumption_set_id="t_high",
        label="high",
        forecast_years=5,
        tax_rate=0.25,
        notes="",
        scenarios=[
            DcfScenarioAssumptions("base", revenue_growth=0.05, ebit_margin=0.35, wacc=0.10, terminal_growth=0.02),
            DcfScenarioAssumptions("bear", revenue_growth=0.02, ebit_margin=0.15, wacc=0.11, terminal_growth=0.015),
            DcfScenarioAssumptions("bull", revenue_growth=0.08, ebit_margin=0.25, wacc=0.09, terminal_growth=0.025),
        ],
    )
    a = compute_dcf(**kwargs, assumption_set=low)
    b = compute_dcf(**kwargs, assumption_set=high)
    assert a.cashflow_mode == "standard_fcff"
    assert a.degraded is False
    assert a.bridge.get("base_fcff") is not None
    va = next(s for s in a.scenarios if s.name == "base").value_per_share
    vb = next(s for s in b.scenarios if s.name == "base").value_per_share
    assert va is not None and vb is not None
    assert vb > va
    assert len(next(s for s in a.scenarios if s.name == "base").fcff_path) == 5


def test_dcf_wacc_moves_base():
    kwargs = dict(
        revenue=100_000.0,
        ebit=30_000.0,
        depreciation=5_000.0,
        capex=8_000.0,
        delta_nwc=1_000.0,
        shares=1_000.0,
        price=50.0,
        nwc_source="operating_nwc",
        da_source="reported",
        assumption_set=DCF_DEFAULT_V1,
    )
    a = compute_dcf(**kwargs)
    high_wacc = DcfAssumptionSet(
        assumption_set_id="w",
        label="w",
        forecast_years=5,
        tax_rate=0.25,
        notes="",
        scenarios=[
            DcfScenarioAssumptions("base", 0.08, 0.28, 0.15, 0.025),
            DcfScenarioAssumptions("bear", 0.02, 0.20, 0.16, 0.015),
            DcfScenarioAssumptions("bull", 0.12, 0.32, 0.14, 0.03),
        ],
    )
    b = compute_dcf(**{**kwargs, "assumption_set": high_wacc})
    va = next(s for s in a.scenarios if s.name == "base").value_per_share
    vb = next(s for s in b.scenarios if s.name == "base").value_per_share
    assert va is not None and vb is not None and vb < va


def test_dcf_proxy_degraded():
    r = compute_dcf(
        revenue=100_000,
        ocf=40_000,
        capex=10_000,
        shares=1_000,
        price=80.0,
    )
    assert r.degraded is True
    assert r.cashflow_mode == "ocf_minus_capex_proxy"
    assert any(c.claim_id == "dcf.mode.proxy" for c in r.claims)
