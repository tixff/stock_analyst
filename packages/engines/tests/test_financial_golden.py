"""Golden-sample tests for appendix A formulas."""

from stock_engines.financial import StatementYear, compute_metrics
from stock_engines.score import score_financial_quality


def _sample_years() -> list[StatementYear]:
    # Deterministic 5-year series for golden checks
    return [
        StatementYear(
            fiscal_year=2020,
            revenue=100_000,
            operating_cost=60_000,
            operating_profit=30_000,
            net_profit_parent=20_000,
            ocf=22_000,
            capex=5_000,
            total_assets=200_000,
            total_liabilities=80_000,
            interest_bearing_debt=20_000,
            cash=30_000,
            equity_parent=100_000,
            current_assets=90_000,
            current_liabilities=40_000,
        ),
        StatementYear(
            fiscal_year=2021,
            revenue=110_000,
            operating_cost=66_000,
            operating_profit=33_000,
            net_profit_parent=22_000,
            ocf=24_000,
            capex=5_500,
            total_assets=220_000,
            total_liabilities=85_000,
            interest_bearing_debt=22_000,
            cash=35_000,
            equity_parent=110_000,
            current_assets=100_000,
            current_liabilities=42_000,
        ),
        StatementYear(
            fiscal_year=2022,
            revenue=121_000,
            operating_cost=72_600,
            operating_profit=36_300,
            net_profit_parent=24_200,
            ocf=26_500,
            capex=6_000,
            total_assets=240_000,
            total_liabilities=90_000,
            interest_bearing_debt=24_000,
            cash=40_000,
            equity_parent=121_000,
            current_assets=110_000,
            current_liabilities=44_000,
        ),
        StatementYear(
            fiscal_year=2023,
            revenue=133_100,
            operating_cost=79_860,
            operating_profit=39_930,
            net_profit_parent=26_620,
            ocf=29_000,
            capex=6_500,
            total_assets=260_000,
            total_liabilities=95_000,
            interest_bearing_debt=25_000,
            cash=45_000,
            equity_parent=133_100,
            current_assets=120_000,
            current_liabilities=46_000,
        ),
        StatementYear(
            fiscal_year=2024,
            revenue=146_410,
            operating_cost=87_846,
            operating_profit=43_923,
            net_profit_parent=29_282,
            ocf=32_000,
            capex=7_000,
            total_assets=280_000,
            total_liabilities=100_000,
            interest_bearing_debt=26_000,
            cash=50_000,
            equity_parent=146_410,
            current_assets=130_000,
            current_liabilities=48_000,
        ),
    ]


def test_gross_margin_2020():
    metrics = {m.metric_id: m for m in compute_metrics(_sample_years())}
    gm = metrics["gross_margin"].points[0]
    assert gm.fiscal_year == 2020
    assert gm.value == 0.4  # (100k-60k)/100k


def test_roe_uses_average_equity():
    metrics = {m.metric_id: m for m in compute_metrics(_sample_years())}
    # 2021: NI 22000 / avg((100000+110000)/2) = 22000/105000
    roe_2021 = next(p for p in metrics["roe"].points if p.fiscal_year == 2021)
    assert roe_2021.value is not None
    assert abs(roe_2021.value - (22_000 / 105_000)) < 1e-9


def test_fcf_formula():
    metrics = {m.metric_id: m for m in compute_metrics(_sample_years())}
    fcf_2020 = metrics["fcf"].points[0]
    assert fcf_2020.value == 17_000  # 22000 - 5000


def test_ocf_to_ni():
    metrics = {m.metric_id: m for m in compute_metrics(_sample_years())}
    r = metrics["ocf_to_ni"].points[0]
    assert abs(r.value - (22_000 / 20_000)) < 1e-9


def test_revenue_cagr_approx_10pct():
    metrics = {m.metric_id: m for m in compute_metrics(_sample_years())}
    cagr = metrics["revenue_cagr_5y"].points[0].value
    # 100k → 146410 over 4 years ≈ 10%
    assert cagr is not None
    assert abs(cagr - 0.10) < 1e-6


def test_missing_capex_marks_fcf_insufficient():
    years = _sample_years()
    for y in years:
        y.capex = None
    metrics = {m.metric_id: m for m in compute_metrics(years)}
    assert all(p.insufficient_data for p in metrics["fcf"].points)
    scores = score_financial_quality(list(metrics.values()))
    claim_ids = {c.claim_id for c in scores.claims}
    assert "fin.fcf.insufficient" in claim_ids
    # cashflow score still possible via OCF/NI
    assert scores.cashflow is not None


def test_financial_quality_overall_present():
    scores = score_financial_quality(compute_metrics(_sample_years()))
    assert scores.overall is not None
    assert scores.profitability is not None
    assert scores.growth is not None
    assert scores.cashflow is not None
    assert scores.balance_sheet is not None
    assert any(c.claim_id == "fin.ocf_to_ni.quality" for c in scores.claims)
