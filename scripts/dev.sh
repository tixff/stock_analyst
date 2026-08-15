#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
cp -n .env.example .env 2>/dev/null || true
docker compose up -d postgres redis minio
echo "Infra up. Next:"
echo "  cd apps/api && uv sync && uv run uvicorn app.main:app --reload --port 8000"
echo "  cd apps/web && npm install && npm run dev"
