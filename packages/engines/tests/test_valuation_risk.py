"""Golden samples for valuation & risk engines."""

from stock_engines.financial import StatementYear, compute_metrics
from stock_engines.risk import compute_risk
from stock_engines.valuation import compute_valuation


def test_pe_percentile_and_scenarios():
    pe_hist = [{"date": f"202{i}-12-31", "value": v} for i, v in enumerate([20, 25, 30, 35, 40, 45, 50])]
    # current pe 35 → between mid of series
    result = compute_valuation(
        price=100.0,
        eps=4.0,  # pe = 25
        current_pe=25.0,
        current_pb=3.0,
        pe_history=pe_hist,
        pb_history=[{"date": "2020-01-01", "value": 2}, {"date": "2024-01-01", "value": 4}],
    )
    assert result.current_pe == 25.0
    assert result.pe_percentile is not None
    # 20,25,30,35,40,45,50 → values < 25: only 20 → 1/7
    assert abs(result.pe_percentile - 100 / 7) < 1e-6
    assert result.pe_band == "low"
    by = {s.name: s for s in result.scenarios}
    assert "base" in by and by["base"].value is not None
    # base growth 8%, exit_pe = median of pe_hist = 35
    assert abs(by["base"].forward_eps - 4.0 * 1.08) < 1e-9
    assert by["base"].exit_pe == 35.0
    assert abs(by["base"].value - 4.0 * 1.08 * 35.0) < 1e-6
    assert result.safety_margin_base is not None
    expected_safety = (by["base"].value - 100.0) / by["base"].value
    assert abs(result.safety_margin_base - expected_safety) < 1e-9
    assert result.valuation_score is not None
    assert any(c.claim_id == "val.scenario.base" for c in result.claims)


def test_missing_price_insufficient():
    result = compute_valuation(
        price=None,
        eps=4.0,
        current_pe=None,
        current_pb=None,
        pe_history=[20, 30, 40],
        pb_history=[],
    )
    assert result.confidence == "insufficient_data"
    assert result.scenarios == []
    assert any(c.claim_id == "val.price.insufficient" for c in result.claims)


def test_risk_high_leverage_and_valuation():
    years = [
        StatementYear(
            fiscal_year=y,
            revenue=100 + y,
            operating_cost=60,
            operating_profit=20,
            net_profit_parent=15,
            ocf=18,
            capex=3,
            total_assets=100,
            total_liabilities=80,
            interest_bearing_debt=50,
            equity_parent=20,
            current_assets=40,
            current_liabilities=30,
        )
        for y in range(2020, 2025)
    ]
    metrics = compute_metrics(years)
    val = compute_valuation(
        price=100,
        eps=5,
        current_pe=50,
        current_pb=5,
        pe_history=[10, 15, 20, 25, 30],  # 50 is above all → 100th pct
        pb_history=[1, 2, 3],
    )
    risk = compute_risk(metrics, val)
    assert risk.veto is True or risk.risk_level in ("high", "medium")
    assert any(r.dimension == "估值" and r.level in ("yellow", "red") for r in risk.radar)
    assert len(risk.top3) <= 3
    assert any(c.section == "risk" for c in risk.claims)
