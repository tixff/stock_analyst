---
name: restart-local
description: Restarts the stock_analyst local API (8000), ARQ worker, and Next.js web (3000) so the user can verify in the browser. Use when the user says 重启项目、重启服务、重启 app、帮我本地启动、重启我验证, or wants the local stack brought back up after a code change.
---

# Restart local stack

Goal: a running local app the user can open at http://localhost:3000.

## Do this

1. Run from repo root with host permissions (sandbox cannot kill/bind these ports):

```bash
./scripts/restart-local.sh
```

If the script is not executable: `bash scripts/restart-local.sh`.

2. Confirm:
   - `curl -sS http://127.0.0.1:8000/v1/health` → `"status":"ok"`
   - Web process listening on `:3000`

3. Tell the user, in Chinese:
   - Web: http://localhost:3000
   - API health: http://localhost:8000/v1/health
   - If health failed, paste the last 40 lines of `/tmp/stock_analyst-api.log` (and worker/web logs if relevant)

## Rules

- Do not ask which ports. API is `8000`, web is `3000`.
- Do not start `next start` / production build locally. Use `npm run dev`.
- Do not use `uvicorn main:app`. The entry is `app.main:app`.
- Worker command is `uv run arq app.worker.WorkerSettings` from `apps/api`.
- Redis/Postgres come from `docker compose up -d postgres redis`. If Docker Desktop is down, still start API+web (SQLite + inline analysis can run); mention Worker may be skipped.
- After restart, do not run a full analysis unless the user asked to verify functionality (then use the `smoke-functional` skill).
