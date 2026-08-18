#!/usr/bin/env bash
# Idempotent Cloud Agent install for stock_analyst.
# Base image already ships Python 3.12 and Node 22; this only adds uv and project deps.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# 1. uv (Python package/venv manager pinned by the architecture docs)
if [ ! -x "$HOME/.local/bin/uv" ] && ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"

# 2. Local env files (gitignored). Defaults already match, but create editable copies.
[ -f .env ] || cp .env.example .env
[ -f apps/web/.env.local ] || cp apps/web/.env.local.example apps/web/.env.local
mkdir -p apps/api/data

# 3. API + worker deps. `data` pulls AkShare/yfinance/Tushare live vendors; `dev` adds pytest.
(cd apps/api && uv sync --extra data --extra dev)

# 4. Engines package (own venv so `uv run pytest` works standalone).
(cd packages/engines && uv sync --extra dev)

# 5. Web deps.
(cd apps/web && npm install)

echo "install.sh complete"
