#!/usr/bin/env bash
# V2.1 FCFF DCF smoke (fixture financials → standard_fcff).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="${HOME}/.local/bin:${PATH}"
cd "$ROOT/apps/api"

SMOKE_DB="${SMOKE_DB:-./data/smoke_v2_dcf.db}"
rm -f "$SMOKE_DB"

# Force engine for this smoke (ignore ambient ENGINE_VERSION from a prior shell)
ENGINE_VERSION=0.7.0
export ENGINE_VERSION USE_FIXTURE_DATA=true ALLOW_FIXTURE_FALLBACK=true
export DATABASE_URL="sqlite+aiosqlite:///${SMOKE_DB#./}"
export DATABASE_URL_SYNC="sqlite:///${SMOKE_DB#./}"

uv run python - <<'PY'
import asyncio
import copy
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
        assert run.engine_version.startswith("0.7"), run.engine_version
        dcf = p.get("dcf") or {}
        assert dcf.get("cashflow_mode") == "standard_fcff", dcf.get("cashflow_mode")
        assert dcf.get("bridge", {}).get("base_fcff") is not None
        base = next(x for x in dcf.get("scenarios") or [] if x.get("name") == "base")
        v0 = base.get("value_per_share")
        assert v0 is not None and len(base.get("fcff_path") or []) == 5
        text_blob = str(p)
        for bad in BANNED_PHRASES:
            assert bad not in text_blob, bad

        cloned = await create_assumption_set(
            s, label="smoke_dcf_margin", kind="dcf", clone_from="dcf_default_v1"
        )
        sc = copy.deepcopy((cloned.payload or {}).get("scenarios") or [])
        for row in sc:
            if str(row.get("name", "")).lower() == "base":
                row["ebit_margin"] = float(row.get("ebit_margin") or 0.28) + 0.1
        await patch_assumption_set(s, cloned.id, scenarios=sc)
        run2 = await create_run(s, "600519", force=True, dcf_assumption_set_id=cloned.id)
        await run_analysis_pipeline(s, run2.id)
        await s.refresh(run2)
        dcf2 = (run2.result_payload or {}).get("dcf") or {}
        base2 = next(x for x in dcf2.get("scenarios") or [] if x.get("name") == "base")
        assert base2.get("value_per_share") != v0, "ebit_margin change should move Base"
        print(
            "SMOKE_V2_DCF_OK",
            run.id,
            run.engine_version,
            "mode",
            dcf.get("cashflow_mode"),
            "nwc",
            (dcf.get("bridge") or {}).get("nwc_source"),
        )

asyncio.run(main())
PY
