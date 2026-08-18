---
name: smoke-functional
description: Smokes the running stock_analyst app (health, search, indices, quotes, homepage) and reports what is broken. Use when the user says 整体测一遍、验证功能、功能性测试、看是否都正常、验证一下项目的功能性, or wants a post-change sanity check.
---

# Smoke functional

Default = hit the **already running** stack. Do not restart unless health is down (then use `restart-local` first).

## Fast path (always)

From repo root:

```bash
bash scripts/smoke-http.sh
```

Optional:

```bash
API=http://127.0.0.1:8000 WEB=http://127.0.0.1:3000 bash scripts/smoke-http.sh
# production via Nginx:
API=http://<public>/v1 WEB=http://<public> bash scripts/smoke-http.sh
```

The script checks: health, search (茅台 / 00700 / AAPL), indices, quotes, web `/`.

## When the user wants a deeper check

Only if they asked for 完整 / 分析链路 / 真数:

1. `LIVE=1 ./scripts/smoke_v1.sh` — live pipeline, slower, needs network
2. `./scripts/smoke_v2_docs.sh` and `./scripts/smoke_v2_dcf.sh` — fixture V2, offline

Do not run the LIVE analysis POST against production unless they explicitly asked; it can take minutes and hits external data vendors.

## Pass / fail rules

- Health must be `"status":"ok"`.
- Search must return hits for `600519` / 茅台. Empty search is a fail.
- Indices should include 沪深300 / 恒生 / 标普 / 纳指 when the vendor is reachable. Partial index failure = warn, not a hard fail if A-share search works.
- Quotes may be empty on vendor outage: report provider/error, do not “fix” by enabling fixture fallback.
- `USE_FIXTURE_DATA=true` or `fixture_fallback` on a “real data” check = fail.

## Report in Chinese

A short table: check → pass/fail → one-line evidence (status code or snippet). End with either “可以打开 localhost:3000 验证” or the first thing to fix.
