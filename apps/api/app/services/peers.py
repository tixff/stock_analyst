"""Light peer financial snapshots for M4 peer compare (no full narrative)."""

from __future__ import annotations

import logging
from typing import Any

from stock_engines.financial import FinancialEngine, StatementYear
from stock_engines.score import FinancialQualityScoreEngine

from app.ingest.fixtures import KNOWN_COMPANIES
from app.ingest.industry import lookup_industry
from app.ingest.provider import load_company_bundle
from app.ingest.providers import detect_market, load_bundles
from app.ingest.universe import lookup_symbol

logger = logging.getLogger(__name__)


def _avg_metric(metrics: list, metric_id: str, n: int = 5) -> float | None:
    by = {m.metric_id: m for m in metrics}
    s = by.get(metric_id)
    if s is None:
        return None
    vals = [p.value for p in s.points if p.value is not None][-n:]
    if not vals:
        return None
    return sum(vals) / len(vals)


def light_peer_snapshot(symbol: str, *, use_fixture: bool) -> dict[str, Any] | None:
    """Compute key ratios for one peer; returns None if unsupported/missing."""
    try:
        if detect_market(symbol) in ("HK", "US"):
            bundle, _ = load_bundles(symbol, use_fixture=use_fixture, allow_fixture_fallback=False)
        else:
            bundle = load_company_bundle(symbol, use_fixture=use_fixture)
    except Exception as exc:  # noqa: BLE001
        logger.debug("peer bundle fail %s: %s", symbol, exc)
        return None
    meta = bundle.get("meta") or {}
    if meta.get("is_financial"):
        return None
    stmts = bundle.get("statements") or []
    if len(stmts) < 2:
        return None
    years = [
        StatementYear(
            fiscal_year=int(st["fiscal_year"]),
            **{k: st.get(k) for k in StatementYear.__dataclass_fields__ if k != "fiscal_year"},
        )
        for st in stmts
    ]
    metrics = FinancialEngine().compute(years)
    scores = FinancialQualityScoreEngine().compute(metrics)
    hit = lookup_symbol(symbol) or lookup_industry(symbol) or {}
    name = meta.get("name") or hit.get("name") or KNOWN_COMPANIES.get(symbol, {}).get("name") or symbol
    revs = [st.get("revenue") for st in stmts if st.get("revenue") is not None]
    return {
        "symbol": symbol,
        "name": name,
        "roe": _avg_metric(metrics, "roe"),
        "gross_margin": _avg_metric(metrics, "gross_margin"),
        "net_margin": _avg_metric(metrics, "net_margin"),
        "debt_ratio": _avg_metric(metrics, "debt_ratio"),
        "quality_overall": scores.overall,
        "revenue_avg": sum(revs) / len(revs) if revs else None,
        "metrics": metrics,
        "scores": scores,
    }
