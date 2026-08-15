"""U2 market context + observation downgrade tests."""

from stock_engines.market_context import (
    compute_market_context,
    revise_observation_for_market,
    safety_margin_threshold_for_rates,
)
from stock_engines.observation import apply_market_context_revision, map_observation


def test_safety_margin_threshold_rises_with_rates():
    base = safety_margin_threshold_for_rates(None)
    assert abs(base - 0.15) < 1e-9
    high = safety_margin_threshold_for_rates(0.035)
    assert high > base
    assert abs(high - 0.17) < 1e-9


def test_market_context_green_fixture_like():
    pe_hist = [10 + i * 0.2 for i in range(20)]  # 10..13.8
    y_hist = [0.022 + i * 0.0001 for i in range(12)]
    m = compute_market_context(
        bond_yield_10y=y_hist[-1],
        bond_yield_history=y_hist,
        index_pe_ttm=pe_hist[5],  # low in series
        index_pe_history=pe_hist,
        provider="test",
    )
    assert m.light in ("green", "yellow")
    assert m.index_pe_percentile is not None
    assert m.confidence != "insufficient_data"


def test_market_context_red_when_crowded_and_rates_up():
    pe_hist = [10.0 + i * 0.3 for i in range(30)]
    # rates rising through history
    y_hist = [0.020 + i * 0.0004 for i in range(24)]
    m = compute_market_context(
        bond_yield_10y=y_hist[-1],
        bond_yield_history=y_hist,
        index_pe_ttm=pe_hist[-1],
        index_pe_history=pe_hist,
    )
    assert m.index_pe_percentile is not None
    assert m.index_pe_percentile >= 80
    assert m.rate_trend == "up"
    assert m.light == "red"


def test_market_context_insufficient():
    m = compute_market_context()
    assert m.light == "insufficient"
    assert m.confidence == "insufficient_data"


def test_revise_downgrades_entry_on_red():
    code, reasons = revise_observation_for_market(
        "watch_for_entry",
        light="red",
        rate_trend="up",
        index_pe_percentile=92,
    )
    assert code == "wait_better_price"
    assert reasons


def test_revise_never_upgrades():
    code, reasons = revise_observation_for_market(
        "neutral_monitor",
        light="green",
        rate_trend="down",
        index_pe_percentile=20,
    )
    assert code == "neutral_monitor"
    assert reasons == []


def test_apply_revision_updates_verdict():
    obs = map_observation(
        quality_overall=90,
        safety_margin_base=0.25,
        pe_percentile=40,
        risk_level="low",
        advisor_ready=True,
        safety_margin_threshold=0.15,
    )
    assert obs.verdict_code == "watch_for_entry"
    revised = apply_market_context_revision(
        obs,
        light="red",
        rate_trend="up",
        index_pe_percentile=95,
        advisor_ready=True,
    )
    assert revised.verdict_code == "wait_better_price"
    assert any("downgrade" in c.claim_id for c in revised.claims)


def test_higher_sm_threshold_blocks_entry():
    obs = map_observation(
        quality_overall=90,
        safety_margin_base=0.16,
        pe_percentile=40,
        risk_level="low",
        advisor_ready=True,
        safety_margin_threshold=0.18,
    )
    assert obs.verdict_code == "wait_better_price"
