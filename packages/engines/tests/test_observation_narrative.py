"""Golden tests for observation mapping and narrative templates."""

from stock_engines.narrative_templates import BANNED_PHRASES, build_narrative_templates, scrub_banned
from stock_engines.observation import map_observation


def test_wait_better_price():
    v = map_observation(
        quality_overall=90,
        safety_margin_base=0.05,
        pe_percentile=80,
        risk_level="medium",
        veto=False,
        advisor_ready=True,
    )
    assert v.verdict_code == "wait_better_price"
    assert "等待更好价格" in v.text
    assert v.confidence == "medium"


def test_watch_for_entry():
    v = map_observation(
        quality_overall=85,
        safety_margin_base=0.20,
        pe_percentile=40,
        risk_level="low",
        advisor_ready=True,
    )
    assert v.verdict_code == "watch_for_entry"


def test_avoid_on_veto():
    v = map_observation(
        quality_overall=90,
        safety_margin_base=0.3,
        pe_percentile=10,
        risk_level="high",
        veto=True,
        advisor_ready=True,
    )
    assert v.verdict_code == "avoid_until_cleared"


def test_data_insufficient():
    v = map_observation(
        quality_overall=None,
        safety_margin_base=None,
        pe_percentile=None,
        risk_level=None,
        missing_critical=True,
        advisor_ready=False,
    )
    assert v.verdict_code == "data_insufficient"


def test_deep_research():
    v = map_observation(
        quality_overall=60,
        safety_margin_base=0.1,
        pe_percentile=20,
        risk_level="low",
        advisor_ready=True,
    )
    assert v.verdict_code == "deep_research"


def test_partial_assessment_blocks_wait_better_price():
    v = map_observation(
        quality_overall=90,
        safety_margin_base=0.05,
        pe_percentile=80,
        risk_level="medium",
        advisor_ready=False,
    )
    assert v.verdict_code == "partial_assessment"


def test_narrative_binds_claims_and_scrubs():
    class C:
        def __init__(self, claim_id, text):
            self.claim_id = claim_id
            self.text = text

    claims = [
        C("fin.roe.level", "近五年平均 ROE 约 25%"),
        C("val.pe.percentile", "当前 PE 处于历史高分位"),
        C("risk.cashflow.ocf", "现金流风险：覆盖一般"),
    ]
    bundle = build_narrative_templates(
        company_name="测试公司",
        observation_text="等待更好价格",
        observation_code="wait_better_price",
        quality_overall=90,
        valuation_score=40,
        safety_margin_base=0.05,
        pe_percentile=85,
        risk_level="medium",
        source_claims=claims,
    )
    assert bundle.why_track
    assert bundle.why_track[0].claim_ids == ["fin.roe.level"]
    assert "等待更好价格" in bundle.path_conclusion
    assert bundle.thesis["bull"]
    assert bundle.thesis["bear"]
    dirty = scrub_banned("不构成买入或强烈推荐")
    for p in ("买入", "强烈推荐"):
        assert p not in dirty
    assert all(p not in bundle.path_conclusion for p in BANNED_PHRASES)
