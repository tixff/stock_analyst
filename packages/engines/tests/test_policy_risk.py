"""U3 policy risk engine tests."""

from stock_engines.observation import apply_policy_risk_revision, map_observation
from stock_engines.policy_risk import compute_policy_risk, revise_observation_for_policy


def _ev(**kwargs):
    base = {
        "id": "e1",
        "title": "测试政策",
        "published_at": "2021-01-01",
        "source_uri": "https://www.gov.cn/example",
        "severity": "high",
        "direction": "negative",
        "status": "effective",
    }
    base.update(kwargs)
    return base


def test_rumor_does_not_turn_red():
    r = compute_policy_risk(
        industry_code="baijiu",
        industry_assessed=True,
        sensitive_industry=False,
        events=[
            _ev(
                id="rumor1",
                status="draft_rumor",
                severity="critical",
                direction="negative",
                title="传闻加税",
            )
        ],
    )
    assert r.light == "green"
    assert len(r.rumor_events) == 1
    assert len(r.active_events) == 0


def test_critical_effective_turns_red():
    r = compute_policy_risk(
        industry_code="education",
        industry_assessed=True,
        sensitive_industry=True,
        events=[_ev(id="edu", severity="critical", status="effective")],
    )
    assert r.light == "red"
    assert any(c.evidence_payload.get("source_uri") for c in r.claims if c.claim_id.startswith("policy.event."))


def test_no_uri_ignored():
    r = compute_policy_risk(
        industry_code="education",
        industry_assessed=True,
        events=[_ev(source_uri="", severity="critical")],
    )
    assert r.light == "green"
    assert any("source_uri" in c.text for c in r.claims)


def test_sensitive_unevaluated():
    r = compute_policy_risk(
        industry_code="gaming",
        industry_assessed=False,
        sensitive_industry=True,
        events=[],
    )
    assert r.light == "unevaluated"


def test_revise_red_to_avoid():
    code, reasons = revise_observation_for_policy("watch_for_entry", light="red")
    assert code == "avoid_until_cleared"
    assert "policy_red" in reasons


def test_revise_yellow_blocks_entry():
    code, reasons = revise_observation_for_policy("watch_for_entry", light="yellow")
    assert code == "wait_better_price"


def test_apply_policy_revision_on_obs():
    obs = map_observation(
        quality_overall=90,
        safety_margin_base=0.25,
        pe_percentile=40,
        risk_level="low",
        advisor_ready=True,
    )
    assert obs.verdict_code == "watch_for_entry"
    revised = apply_policy_risk_revision(obs, light="red", advisor_ready=True)
    assert revised.verdict_code == "avoid_until_cleared"
