#!/usr/bin/env bash
# V2.0 docs + business/moat evidence smoke (fixture path).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="${HOME}/.local/bin:${PATH}"
cd "$ROOT/apps/api"

SMOKE_DB="${SMOKE_DB:-./data/smoke_v2_docs.db}"
rm -f "$SMOKE_DB"

ENGINE_VERSION=0.7.0 \
USE_FIXTURE_DATA=true \
ALLOW_FIXTURE_FALLBACK=true \
DATABASE_URL="sqlite+aiosqlite:///${SMOKE_DB#./}" \
DATABASE_URL_SYNC="sqlite:///${SMOKE_DB#./}" \
uv run python - <<'PY'
import asyncio
from app.config import get_settings
get_settings.cache_clear()
from app.db import SessionLocal, init_db_schema
from app.pipeline import create_run, run_analysis_pipeline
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
        docs = p.get("documents_meta") or []
        assert docs, "expected fixture documents"
        assert any(d.get("extract_status") == "ok" for d in docs)
        biz = p.get("business") or {}
        assert biz.get("confidence") in ("low", "medium"), biz
        assert biz.get("confidence") != "insufficient_data"
        text_blob = str(p)
        for bad in BANNED_PHRASES:
            assert bad not in text_blob, f"banned: {bad}"
        # claims committed with document evidence
        from sqlalchemy import select
        from app.models import Claim, Evidence
        claims = list((await s.execute(select(Claim).where(Claim.run_id == run.id))).scalars())
        biz_claims = [c for c in claims if c.section == "business"]
        assert any("六问" in c.text or c.id.startswith("biz.") for c in biz_claims)
        evids = list((await s.execute(select(Evidence).where(Evidence.run_id == run.id))).scalars())
        doc_evids = [e for e in evids if e.kind == "document"]
        assert doc_evids, "expected document evidences"
        assert any((e.payload or {}).get("quote") for e in doc_evids)
        print("SMOKE_V2_DOCS_OK", run.id, run.engine_version, "docs", len(docs), "biz", biz.get("confidence"))

asyncio.run(main())
PY
