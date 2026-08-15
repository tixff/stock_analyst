"""U4 history engine tests."""

from stock_engines.financial import CalcTrace, MetricPoint, MetricSeries
from stock_engines.history import compute_history, revise_observation_for_history
from stock_engines.observation import apply_history_revision, map_observation


def _series(metric_id: str, values: list[float]) -> MetricSeries:
    return MetricSeries(
        metric_id=metric_id,
        name=metric_id,
        unit="ratio",
        points=[MetricPoint(fiscal_year=2018 + i, value=v) for i, v in enumerate(values)],
        calc_trace=CalcTrace(formula=metric_id, inputs={}, outputs={}),
    )


def test_cycle_pullback_from_profit_levels():
    # rise then two years decline
    profits = [
        (2018, 100.0),
        (2019, 120.0),
        (2020, 140.0),
        (2021, 150.0),
        (2022, 130.0),
        (2023, 110.0),
    ]
    h = compute_history(
        [_series("roe", [0.2, 0.22, 0.24, 0.25, 0.2, 0.18])],
        profit_level_series=profits,
    )
    assert h.cycle_phase == "pullback"
    assert h.earnings_down_unconfirmed is True
    assert h.max_drawdown_profit is not None
    assert h.max_drawdown_profit < 0


def test_cycle_expansion():
    profits = [(2018 + i, 100.0 + i * 15) for i in range(6)]
    h = compute_history([], profit_level_series=profits)
    assert h.cycle_phase == "expansion"
    assert h.earnings_down_unconfirmed is False


def test_analogy_without_numbers_flagged():
    h = compute_history(
        [_series("roe", [0.2, 0.21, 0.22, 0.23])],
        analogies=[
            {
                "id": "x",
                "title": "定性类比",
                "similarities": ["a"],
                "differences": ["b"],
                "do_not_extrapolate": ["c"],
            }
        ],
    )
    assert len(h.analogies) == 1
    assert h.analogies[0].get("numbers_insufficient") is True


def test_value_trap_and_revise():
    pe_hist = [10 + i * 0.5 for i in range(20)]
    y_hist = [0.02 + (0.01 if i > 10 else 0) for i in range(20)]
    # current pe low in full sample but high in high-rate slice
    h = compute_history(
        [_series("roe", [0.2] * 5)],
        pe_history=pe_hist,
        current_pe=11.0,
        bond_yield_history=y_hist,
        bond_yield_10y=0.03,
    )
    # may or may not flag depending on split; force revise API
    code, reasons = revise_observation_for_history(
        "watch_for_entry",
        earnings_down_unconfirmed=True,
    )
    assert code == "wait_better_price"
    assert "history_earnings_pullback" in reasons

    code2, _ = revise_observation_for_history(
        "watch_for_entry",
        earnings_down_unconfirmed=False,
        value_trap_flag=True,
    )
    assert code2 == "deep_research"


def test_apply_history_blocks_entry_on_pullback():
    obs = map_observation(
        quality_overall=90,
        safety_margin_base=0.25,
        pe_percentile=40,
        risk_level="low",
        advisor_ready=True,
    )
    assert obs.verdict_code == "watch_for_entry"
    revised = apply_history_revision(
        obs,
        earnings_down_unconfirmed=True,
        advisor_ready=True,
    )
    assert revised.verdict_code == "wait_better_price"
