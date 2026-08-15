#!/usr/bin/env bash
# V1 acceptance smoke — fixture path by default (offline). Set LIVE=1 for akshare.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="${HOME}/.local/bin:${PATH}"
cd "$ROOT/apps/api"

USE_FIXTURE="${USE_FIXTURE_DATA:-true}"
if [[ "${LIVE:-0}" == "1" ]]; then
  USE_FIXTURE=false
fi

SMOKE_DB="${SMOKE_DB:-./data/smoke_v1.db}"
rm -f "$SMOKE_DB"

ENGINE_VERSION="${ENGINE_VERSION:-0.7.0}" \
USE_FIXTURE_DATA="$USE_FIXTURE" \
ALLOW_FIXTURE_FALLBACK="${ALLOW_FIXTURE_FALLBACK:-true}" \
DATABASE_URL="sqlite+aiosqlite:///${SMOKE_DB#./}" \
DATABASE_URL_SYNC="sqlite:///${SMOKE_DB#./}" \
uv run python - <<'PY'
import asyncio
import copy
import os
from app.config import get_settings
get_settings.cache_clear()
from app.db import SessionLocal, init_db_schema
from app.pipeline import create_run, run_analysis_pipeline
from app.services.assumptions import create_assumption_set, patch_assumption_set
from stock_engines.narrative_templates import BANNED_PHRASES

async def main():
    await init_db_schema()
    async with SessionLocal() as s:
        run = await create_run(s, "600519", force=True)
        await run_analysis_pipeline(s, run.id)
        await s.refresh(run)
        p = run.result_payload or {}
        assert run.status in ("succeeded", "degraded"), run.status
        assert p.get("scores"), "missing scores"
        assert p.get("valuation"), "missing valuation"
        assert p.get("observation"), "missing observation"
        assert p.get("dcf"), "missing dcf"
        biz = p.get("business") or {}
        assert biz.get("confidence") in ("insufficient_data", "low", "medium", "high")
        text_blob = str(p)
        for bad in BANNED_PHRASES:
            assert bad not in text_blob, f"banned phrase: {bad}"
        print("provider", p.get("provider"), "fixture_fallback", p.get("fixture_fallback"))
        print("financial_provider", p.get("financial_provider"), "market_provider", p.get("market_provider"))
        print("provider_attempts", p.get("provider_attempts"))
        print("sources", p.get("sources"))
        if os.environ.get("USE_FIXTURE_DATA", "true").lower() in ("1", "true", "yes"):
            assert p.get("provider") in ("fixture", "fixture_hk", "fixture_fallback")

        base_sc = next(
            (x for x in (p.get("valuation") or {}).get("scenarios") or [] if str(x.get("name", "")).lower() == "base"),
            None,
        )
        base_price = (base_sc or {}).get("value")
        assert base_price is not None, "missing Base value"

        cloned = await create_assumption_set(
            s, label="smoke_exit_pe", kind="exit_pe", clone_from="default_v1"
        )
        scenarios = copy.deepcopy((cloned.payload or {}).get("scenarios") or [])
        for sc in scenarios:
            if str(sc.get("name", "")).lower() == "base":
                sc["growth"] = float(sc.get("growth") or 0) + 0.15
        await patch_assumption_set(s, cloned.id, scenarios=scenarios)
        run2 = await create_run(
            s, "600519", force=True, assumption_set_id=cloned.id
        )
        await run_analysis_pipeline(s, run2.id)
        await s.refresh(run2)
        p2 = run2.result_payload or {}
        base2 = next(
            (x for x in (p2.get("valuation") or {}).get("scenarios") or [] if str(x.get("name", "")).lower() == "base"),
            {},
        )
        assert base2.get("value") != base_price, "exit-PE growth change should move Base"

        dcf_base = next(
            (x for x in (p.get("dcf") or {}).get("scenarios") or [] if str(x.get("name", "")).lower() == "base"),
            {},
        )
        dcf_price = dcf_base.get("value_per_share")
        dcf_cloned = await create_assumption_set(
            s, label="smoke_dcf", kind="dcf", clone_from="dcf_default_v1"
        )
        dcf_sc = copy.deepcopy((dcf_cloned.payload or {}).get("scenarios") or [])
        for sc in dcf_sc:
            if str(sc.get("name", "")).lower() == "base":
                sc["wacc"] = float(sc.get("wacc") or 0.1) + 0.05
        await patch_assumption_set(s, dcf_cloned.id, scenarios=dcf_sc)
        run3 = await create_run(
            s, "600519", force=True, dcf_assumption_set_id=dcf_cloned.id
        )
        await run_analysis_pipeline(s, run3.id)
        await s.refresh(run3)
        p3 = run3.result_payload or {}
        dcf3 = next(
            (x for x in (p3.get("dcf") or {}).get("scenarios") or [] if str(x.get("name", "")).lower() == "base"),
            {},
        )
        dcf_price3 = dcf3.get("value_per_share")
        assert dcf_price is not None and dcf_price3 is not None
        assert dcf_price3 != dcf_price, "DCF WACC change should move Base"

        print("SMOKE_V1_OK", run.id, run.engine_version)

asyncio.run(main())
PY
