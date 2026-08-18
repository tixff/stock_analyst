---
name: deploy-aliyun
description: Updates cloud deploy docs from this session, then git-pulls and rebuilds stock_analyst on the Aliyun VPS and restarts systemd. Use when the user says 部署、阿里云、上阿里云重启、更新文档然后部署、重新 build 阿里云、云服务器重启, or wants production updated after a push.
---

# Deploy to Aliyun VPS

Remote layout is in `docs/云服务器部署.md`. Do not invent a different topology.

## 0. Connection (no secrets in git)

Resolve SSH in this order:

1. Env `STOCK_ANALYST_SSH` (example `root@1.2.3.4`)
2. `ssh -G stock-analyst` / `~/.ssh/config` Host `stock-analyst`
3. Ask the user once for `user@host`

Remote dir: `STOCK_ANALYST_REMOTE` or `/opt/stock_analyst`.

- Use `ssh -o BatchMode=yes`. **Never** put a password on the command line or into a skill/repo file.
- If BatchMode fails, tell the user to add an SSH key; do not use `sshpass`.
- Shell tool needs `all` permissions for SSH.

Public URL: `STOCK_ANALYST_PUBLIC_URL` if set, else `http://<host>` (port 80 via Nginx). Do not curl `:3000`/`:8000` on the public IP.

## 1. Docs (only if this session taught something new)

If this deploy/debug revealed a pitfall not already in `docs/云服务器部署.md` (especially §9 日常运维 or §10 常见坑), update that file first.

Skip the doc edit when nothing new was learned.

Uncommitted doc/code that should ship: follow the `commit-and-push` skill, then continue. The VPS does `git pull`.

## 2. Update the VPS

SSH and run (one session). Do **not** parallelize `next build` with other heavy jobs.

```bash
set -euo pipefail
cd /opt/stock_analyst
git pull
cd apps/api && uv sync --extra data
cd /opt/stock_analyst/apps/web
npm install
NODE_OPTIONS=--max-old-space-size=512 npm run build
sudo systemctl restart stock-api stock-worker stock-web
```

If Postgres/Redis died after a resize/reboot:

```bash
cd /opt/stock_analyst
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d postgres redis
```

Changed `NEXT_PUBLIC_*` or CORS/domain: rebuild web, then restart all three units.

## 3. Verify

On the VPS:

```bash
curl -sS http://127.0.0.1:8000/v1/health
curl -sS http://127.0.0.1/v1/health
sudo systemctl is-active stock-api stock-worker stock-web
```

From here: `curl -sS "$PUBLIC/v1/health"` and `curl -sSI "$PUBLIC/"`.

Expect `"status":"ok"`, no `fixture_fallback` as the intended production path.

## 4. Report in Chinese

- git commit on the VPS (`git log -1 --oneline`)
- health result
- which units restarted
- if build was slow/OOM: point at the memory notes in the deploy doc

## Do not

- Expose 3000/8000/5432/6379 on the public NIC
- Set `NEXT_PUBLIC_API_BASE_URL` to `localhost` or `:8000`
- Set `ALLOW_FIXTURE_FALLBACK=true` on the VPS
- Use `uvicorn --reload` in production
