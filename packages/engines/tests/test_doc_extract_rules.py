"""V2.0 document rule extract tests."""

from __future__ import annotations

import json
from pathlib import Path

from stock_engines.doc_rules import chunks_from_dicts, find_market_share_quote, match_business_checklist
from stock_engines.financial import CalcTrace, MetricPoint, MetricSeries
from stock_engines.quality_extra import compute_business, compute_moat

FIXTURE = (
    Path(__file__).resolve().parents[3]
    / "apps"
    / "api"
    / "app"
    / "ingest"
    / "fixtures"
    / "docs"
    / "600519_annual_excerpt.json"
)


def _series(metric_id: str, values: list[float]) -> MetricSeries:
    return MetricSeries(
        metric_id=metric_id,
        name=metric_id,
        unit="ratio",
        points=[MetricPoint(fiscal_year=2020 + i, value=v) for i, v in enumerate(values)],
        calc_trace=CalcTrace(formula=metric_id, inputs={}, outputs={}),
    )


def test_fixture_six_questions_hit():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    chunks = [{**c, "source_uri": data["source_uri"]} for c in data["chunks"]]
    hits = match_business_checklist(chunks_from_dicts(chunks))
    covered = sum(1 for v in hits.values() if v)
    assert covered >= 5
    b = compute_business(document_chunks=chunks, document_count=1)
    assert b.confidence in ("low", "medium")
    assert b.confidence != "insufficient_data"
    assert any(c.claim_id.startswith("biz.") and c.evidence_kind == "document" for c in b.claims)
    assert not any("强烈推荐" in c.text for c in b.claims)


def test_soft_moat_with_quotes_no_fabricated_share():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    chunks = [{**c, "source_uri": data["source_uri"]} for c in data["chunks"]]
    metrics = [
        _series("gross_margin", [0.90, 0.91, 0.915, 0.92, 0.91]),
        _series("roe", [0.30, 0.31, 0.32, 0.33, 0.32]),
        _series("net_margin", [0.48, 0.49, 0.50, 0.50, 0.49]),
    ]
    m = compute_moat(metrics, document_chunks=chunks)
    assert m.score is not None
    assert m.subscores.get("economic_persistence") is not None
    assert any(c.claim_id == "moat.brand.doc" for c in m.claims)
    assert any(c.claim_id == "moat.scarce_assets.doc" for c in m.claims)
    assert any(c.claim_id == "moat.market_share.missing" for c in m.claims)
    assert find_market_share_quote(chunks_from_dicts(chunks)) is None


def test_moat_financial_only_no_fabricated_moat_score():
    metrics = [
        _series("gross_margin", [0.90, 0.91, 0.915, 0.92, 0.91]),
        _series("roe", [0.30, 0.31, 0.32, 0.33, 0.32]),
    ]
    m = compute_moat(metrics)
    assert m.score is None
    assert m.subscores.get("doc_evidence_count") == 0.0



def test_business_insufficient_without_docs():
    b = compute_business(has_document_excerpt=False, document_count=0, revenue_avg=1e11)
    assert b.confidence == "insufficient_data"
    assert any("缺年报" in c.text for c in b.claims)


def test_english_20f_keywords_hit_critical_questions():
    raw = [
        {
            "page": 1,
            "text": "Item 4. Information on the Company — Business Overview. We operate online games.",
            "source_uri": "https://www.sec.gov/ntes-20f.htm",
        },
        {
            "page": 2,
            "text": (
                "Our customers and subscribers pay for services. Net revenues were $16 billion. "
                "Operating expenses increased. Risk Factors: we are subject to competition. "
                "Our trademark portfolio and network effect from the platform. "
                "Loyalty programs support user retention. Intellectual property and exclusive licenses."
            ),
            "source_uri": "https://www.sec.gov/ntes-20f.htm",
        },
    ]
    hits = match_business_checklist(chunks_from_dicts(raw))
    assert hits["sells_what"]
    assert hits["customers"]
    assert hits["how_earns"]
    assert hits["risks"]
    b = compute_business(document_chunks=raw, document_count=1)
    assert b.confidence != "insufficient_data"
    assert b.subscores.get("critical_ok") == 1.0
    m = compute_moat(
        [_series("gross_margin", [0.5, 0.52, 0.54]), _series("roe", [0.2, 0.21, 0.22])],
        document_chunks=raw,
    )
    assert m.score is not None
    assert m.subscores.get("doc_evidence_count", 0) >= 1

