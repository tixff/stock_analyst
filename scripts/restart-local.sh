#!/usr/bin/env bash
# Kill and restart local API :8000, ARQ worker, and Next :3000.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="${HOME}/.local/bin:/usr/local/bin:/opt/homebrew/bin:${PATH}"

kill_port() {
  local port="$1"
  local pids
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  if [[ -n "$pids" ]]; then
    echo "Stopping :$port -> $pids"
    # shellcheck disable=SC2086
    kill $pids 2>/dev/null || true
    sleep 1
    pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
    if [[ -n "$pids" ]]; then
      # shellcheck disable=SC2086
      kill -9 $pids 2>/dev/null || true
    fi
  fi
}

pkill -f "arq app.worker.WorkerSettings" 2>/dev/null || true
kill_port 8000
kill_port 3000

cd "$ROOT"
if docker info >/dev/null 2>&1; then
  docker compose up -d postgres redis >/dev/null
  echo "Compose postgres/redis: up"
else
  echo "Docker not running; API may use SQLite, worker may be skipped"
fi

mkdir -p "$ROOT/apps/api/data"

echo "Starting API on :8000"
cd "$ROOT/apps/api"
nohup uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 \
  >/tmp/stock_analyst-api.log 2>&1 &

if docker info >/dev/null 2>&1; then
  echo "Starting worker"
  cd "$ROOT/apps/api"
  nohup uv run arq app.worker.WorkerSettings \
    >/tmp/stock_analyst-worker.log 2>&1 &
fi

echo "Starting web on :3000"
cd "$ROOT/apps/web"
if [[ ! -d node_modules ]]; then
  npm install
fi
nohup npm run dev >/tmp/stock_analyst-web.log 2>&1 &

ok=0
for _ in $(seq 1 40); do
  if curl -sf http://127.0.0.1:8000/v1/health >/dev/null; then
    ok=1
    break
  fi
  sleep 0.5
done

if [[ "$ok" -ne 1 ]]; then
  echo "API health failed. Last API log:"
  tail -n 40 /tmp/stock_analyst-api.log || true
  exit 1
fi

echo "API health: $(curl -sS http://127.0.0.1:8000/v1/health)"
echo "Web: http://localhost:3000  (logs: /tmp/stock_analyst-web.log)"
echo "Done."
