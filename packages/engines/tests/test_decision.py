"""U5 decision / expected return / position cap tests."""

from __future__ import annotations

from stock_engines.decision import (
    compute_decision,
    compute_position_cap_pct,
    falsifier_verdict_suggestion,
    revise_observation_for_expected_return,
    revise_observation_for_falsifiers,
)
from stock_engines.observation import (
    apply_expected_return_revision,
    apply_falsifier_revision,
    map_observation,
)


def test_implied_return_and_hurdle():
    d = compute_decision(
        verdict_code="watch_for_entry",
        advisor_ready=True,
        price=100.0,
        base_value=120.0,
        bear_value=90.0,
        bull_value=150.0,
        risk_free=0.025,
        equity_risk_premium=0.04,
    )
    assert abs(d.expected_return_base - 0.2) < 1e-9
    assert abs(d.required_return - 0.065) < 1e-9
    assert d.meets_base_hurdle is True
    assert d.position_cap_pct > 0
    assert d.action


def test_hurdle_fail_revises_entry():
    code, reasons = revise_observation_for_expected_return(
        "watch_for_entry", meets_base_hurdle=False
    )
    assert code == "wait_better_price"
    assert "expected_return_below_hurdle" in reasons

    code2, r2 = revise_observation_for_expected_return(
        "wait_better_price", meets_base_hurdle=False
    )
    assert code2 == "wait_better_price"
    assert r2 == []


def test_apply_expected_return_downgrade_only():
    obs = map_observation(
        quality_overall=80,
        safety_margin_base=0.3,
        pe_percentile=40,
        risk_level="low",
        veto=False,
        missing_critical=False,
        financial_or_leverage_red=False,
        advisor_ready=True,
    )
    # Force entry-oriented if map didn't land there
    if obs.verdict_code != "watch_for_entry":
        from dataclasses import replace

        obs = replace(obs, verdict_code="watch_for_entry", text="可纳入观察并等待买点确认")
    revised = apply_expected_return_revision(
        obs, meets_base_hurdle=False, advisor_ready=True
    )
    assert revised.verdict_code == "wait_better_price"
    assert revised.reason_trace["expected_return_revision"]["applied"] is True


def test_position_cap_zero_when_not_ready():
    assert (
        compute_position_cap_pct(
            verdict_code="watch_for_entry",
            advisor_ready=False,
        )
        == 0.0
    )
    assert (
        compute_position_cap_pct(
            verdict_code="avoid_until_cleared",
            advisor_ready=True,
        )
        == 0.0
    )
    assert (
        compute_position_cap_pct(
            verdict_code="watch_for_entry",
            advisor_ready=True,
            market_light="red",
        )
        == 0.02
    )


def test_falsifier_suggestion_and_revise():
    assert falsifier_verdict_suggestion("risk_veto") == "avoid_until_cleared"
    assert falsifier_verdict_suggestion("roe_drop_3pp") == "neutral_monitor"
    code, reasons = revise_observation_for_falsifiers(
        "watch_for_entry", fired_rule_ids=["roe_drop_3pp", "risk_veto"]
    )
    assert code == "avoid_until_cleared"
    assert reasons

    obs = map_observation(
        quality_overall=80,
        safety_margin_base=0.3,
        pe_percentile=40,
        risk_level="low",
        veto=False,
        missing_critical=False,
        financial_or_leverage_red=False,
        advisor_ready=True,
    )
    from dataclasses import replace

    obs = replace(obs, verdict_code="watch_for_entry")
    revised = apply_falsifier_revision(
        obs, fired_rule_ids=["safety_margin_negative"], advisor_ready=True
    )
    assert revised.verdict_code == "wait_better_price"
