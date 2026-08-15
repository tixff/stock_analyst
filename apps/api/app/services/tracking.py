"""Watchlist tracking evaluation (M5)."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from stock_engines.decision import falsifier_verdict_suggestion
from stock_engines.falsifiers import evaluate_falsifiers

from app.models import Alert, AnalysisRun, WatchlistItem
from app.pipeline import create_run, run_analysis_pipeline

logger = logging.getLogger(__name__)


def _snapshot_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    scores = payload.get("scores") or {}
    val = payload.get("valuation") or {}
    risk = payload.get("risk") or {}
    metrics = {m["metric_id"]: m for m in (payload.get("metrics") or [])}

    def last_two(metric_id: str) -> tuple[float | None, float | None]:
        pts = (metrics.get(metric_id) or {}).get("points") or []
        vals = [p["value"] for p in pts if p.get("value") is not None]
        if not vals:
            return None, None
        if len(vals) == 1:
            return vals[-1], None
        return vals[-1], vals[-2]

    roe_last, roe_prev = last_two("roe")
    ocf_vals = [p["value"] for p in ((metrics.get("ocf_to_ni") or {}).get("points") or []) if p.get("value") is not None]
    return {
        "roe_last": roe_last,
        "roe_prev": roe_prev,
        "ocf_to_ni": ocf_vals[-1] if ocf_vals else None,
        "safety_margin_base": val.get("safety_margin_base"),
        "pe_percentile": val.get("pe_percentile"),
        "veto": bool(risk.get("veto")),
        "risk_level": risk.get("risk_level"),
        "quality_overall": scores.get("overall"),
    }


async def evaluate_symbol_alerts(session: AsyncSession, symbol: str, run: AnalysisRun) -> list[Alert]:
    payload = run.result_payload or {}
    rules = payload.get("falsifiers") or []
    if not rules:
        return []
    snap = _snapshot_from_payload(payload)
    fired = evaluate_falsifiers(rules, snap)
    created: list[Alert] = []
    for f in fired:
        # de-dupe open alerts same rule
        existing = (
            await session.execute(
                select(Alert).where(
                    Alert.symbol == symbol,
                    Alert.rule_id == f.rule_id,
                    Alert.status == "open",
                )
            )
        ).scalar_one_or_none()
        if existing:
            continue
        suggestion = falsifier_verdict_suggestion(f.rule_id)
        severity = (
            "high"
            if suggestion == "avoid_until_cleared"
            else "medium"
            if suggestion in ("neutral_monitor", "wait_better_price")
            else "low"
        )
        fired_payload = {
            **f.to_dict(),
            "verdict_suggestion": suggestion,
            "severity": severity,
        }
        alert = Alert(
            id=uuid.uuid4(),
            symbol=symbol,
            rule_id=f.rule_id,
            status="open",
            message=f"{f.message} → 建议结论倾向：{suggestion}",
            payload=fired_payload,
            claim_ids=f.claim_ids,
            run_id=run.id,
            fired_at=datetime.now(timezone.utc),
        )
        session.add(alert)
        created.append(alert)
    await session.commit()
    return created


async def run_tracking_pass(session: AsyncSession, *, force_rerun: bool = True) -> dict[str, Any]:
    items = (
        await session.execute(select(WatchlistItem).where(WatchlistItem.enabled.is_(True)))
    ).scalars().all()
    summary: dict[str, Any] = {"checked": 0, "alerts": 0, "errors": []}
    for item in items:
        summary["checked"] += 1
        try:
            if force_rerun:
                run = await create_run(session, item.symbol, force=True)
                await run_analysis_pipeline(session, run.id)
                await session.refresh(run)
            else:
                q = (
                    select(AnalysisRun)
                    .where(
                        AnalysisRun.symbol == item.symbol,
                        AnalysisRun.status.in_(("succeeded", "degraded")),
                    )
                    .order_by(AnalysisRun.created_at.desc())
                    .limit(1)
                )
                run = (await session.execute(q)).scalar_one_or_none()
                if run is None:
                    run = await create_run(session, item.symbol, force=True)
                    await run_analysis_pipeline(session, run.id)
                    await session.refresh(run)
            created = await evaluate_symbol_alerts(session, item.symbol, run)
            summary["alerts"] += len(created)
        except Exception as exc:  # noqa: BLE001
            logger.exception("tracking failed for %s", item.symbol)
            summary["errors"].append({"symbol": item.symbol, "error": str(exc)})
    return summary
