"""M5 falsifier + DCF tests."""

from __future__ import annotations

from stock_engines.dcf import DCF_DEFAULT_V1, compute_dcf
from stock_engines.falsifiers import build_falsifiers, evaluate_falsifiers


def test_falsifier_ocf_fires():
    rules = build_falsifiers(ocf_to_ni=0.5, safety_margin_base=0.1, veto=False)
    fired = evaluate_falsifiers(rules, {"ocf_to_ni": 0.5, "safety_margin_base": 0.1, "veto": False})
    assert any(f.rule_id == "ocf_ni_below_0_8" for f in fired)
    assert not any(f.rule_id == "safety_margin_negative" for f in fired)


def test_falsifier_roe_delta():
    rules = build_falsifiers(roe_last=0.25, roe_prev=0.32)
    fired = evaluate_falsifiers(rules, {"roe_last": 0.25, "roe_prev": 0.32})
    assert any(f.rule_id == "roe_drop_3pp" for f in fired)


def test_falsifier_veto():
    rules = build_falsifiers(veto=True)
    fired = evaluate_falsifiers(rules, {"veto": True})
    assert any(f.rule_id == "risk_veto" for f in fired)


def test_dcf_reproducible_base():
    kwargs = dict(
        revenue=100_000,
        ebit=30_000,
        depreciation=5_000,
        capex=8_000,
        delta_nwc=1_000,
        interest_bearing_debt=10_000,
        cash=20_000,
        shares=1_000,
        price=50.0,
        assumption_set=DCF_DEFAULT_V1,
    )
    a = compute_dcf(**kwargs)
    b = compute_dcf(**kwargs)
    assert a.cashflow_mode == "standard_fcff"
    assert a.degraded is False
    assert a.method_declaration == "FCFF↔WACC"
    base_a = next(s for s in a.scenarios if s.name == "base")
    base_b = next(s for s in b.scenarios if s.name == "base")
    assert base_a.value_per_share == base_b.value_per_share
    assert base_a.value_per_share is not None and base_a.value_per_share > 0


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
    assert next(s for s in r.scenarios if s.name == "base").value_per_share is not None
