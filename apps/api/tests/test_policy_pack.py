"""API policy pack matching tests."""

from app.ingest.policy_pack import load_policy_context, match_policy_events


def test_baijiu_pack_has_rumor_and_low_official():
    ctx = load_policy_context(symbol="600519", industry_code="baijiu", industry="白酒")
    assert ctx["industry_assessed"] is True
    assert ctx["sensitive_industry"] is False
    statuses = {e["status"] for e in ctx["events"]}
    assert "draft_rumor" in statuses
    assert "effective" in statuses
    assert all(e.get("source_uri") for e in ctx["events"])


def test_education_pack_critical():
    evs = match_policy_events(symbol=None, industry_code="education")
    assert any(e["id"] == "edu-shuangjian-2021" for e in evs)
    assert any(e["severity"] == "critical" for e in evs)
