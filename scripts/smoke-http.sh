#!/usr/bin/env bash
# HTTP smoke against a running stack. Default: local API + Next.
set -euo pipefail

API="${API:-http://127.0.0.1:8000}"
WEB="${WEB:-http://127.0.0.1:3000}"
API="${API%/}"
WEB="${WEB%/}"

# When API is same-origin via Nginx, health lives at /v1/health on WEB.
if [[ "$API" == *"/v1" ]]; then
  HEALTH="$API/health"
  SEARCH="$API/companies/search"
  INDICES="$API/market/indices"
  QUOTES="$API/companies/600519.SH/quotes"
else
  HEALTH="$API/v1/health"
  SEARCH="$API/v1/companies/search"
  INDICES="$API/v1/market/indices"
  QUOTES="$API/v1/companies/600519.SH/quotes"
fi

fail=0
pass() { echo "PASS  $1"; }
warn() { echo "WARN  $1"; }
bad()  { echo "FAIL  $1"; fail=1; }

json_get() {
  local url="$1"
  curl -sS -m 25 -w "\n%{http_code}" "$url" 2>/dev/null || echo -e "\n000"
}

echo "API=$API  WEB=$WEB"

body="$(json_get "$HEALTH")"
code="${body##*$'\n'}"
payload="${body%$'\n'*}"
if [[ "$code" == "200" && "$payload" == *'"status":"ok"'* ]]; then
  pass "health $code $payload"
else
  bad "health code=$code body=${payload:0:200}"
fi

check_search() {
  local q="$1"
  local expect="$2"
  local url="$SEARCH?q=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))" "$q")"
  body="$(json_get "$url")"
  code="${body##*$'\n'}"
  payload="${body%$'\n'*}"
  if [[ "$code" != "200" ]]; then
    bad "search q=$q code=$code"
    return
  fi
  if echo "$payload" | grep -q "$expect"; then
    pass "search q=$q -> $expect"
  else
    bad "search q=$q missing $expect body=${payload:0:180}"
  fi
}

check_search "600519" "600519"
check_search "茅台" "600519"
check_search "00700" "00700"
check_search "AAPL" "AAPL"

body="$(json_get "$INDICES")"
code="${body##*$'\n'}"
payload="${body%$'\n'*}"
if [[ "$code" == "200" && "$payload" == *'"indices"'* ]]; then
  n="$(python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(len(d.get('indices') or []))" "$payload" 2>/dev/null || echo 0)"
  if [[ "$n" -ge 1 ]]; then
    pass "indices count=$n"
  else
    warn "indices empty (vendor timeout?)"
  fi
else
  warn "indices code=$code body=${payload:0:180}"
fi

body="$(json_get "$QUOTES?range=1y")"
code="${body##*$'\n'}"
payload="${body%$'\n'*}"
if [[ "$code" == "200" && "$payload" == *'"points"'* ]]; then
  n="$(python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(len(d.get('points') or []))" "$payload" 2>/dev/null || echo 0)"
  if [[ "$n" -ge 10 ]]; then
    pass "quotes 600519.SH points=$n"
  else
    warn "quotes 600519.SH points=$n (vendor?)"
  fi
else
  warn "quotes code=$code body=${payload:0:180}"
fi

web_code="$(curl -sS -m 15 -o /dev/null -w "%{http_code}" "$WEB/" || echo 000)"
if [[ "$web_code" == "200" ]]; then
  pass "web / $web_code"
else
  bad "web / $web_code"
fi

echo "----"
if [[ "$fail" -ne 0 ]]; then
  echo "RESULT fail"
  exit 1
fi
echo "RESULT pass"
