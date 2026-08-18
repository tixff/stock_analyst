---
name: commit-and-push
description: Commits current stock_analyst changes with a concise message and pushes to origin. Use when the user says 提交、push、提交并 push、提交代码、push 到远程, or wants local work on GitHub.
---

# Commit and push

The user invoking this skill **is** asking to commit and push. Do it; do not ask again whether to commit.

## Sequence

Run these in parallel first:

```bash
git status
git diff && git diff --staged
git log -8 --oneline
```

Then:

1. Stage only the files that belong to this change. **Never** `git add -A` / `git add .`.
2. Commit with a HEREDOC message (1–2 sentences, why not what). Match recent style: English, imperative, like `Fix iPhone search Load failed by calling same-origin /v1.`
3. `git push -u origin HEAD` (needs network / `all` permissions).
4. `git status -sb` and report: what went in, commit hash, whether origin is up to date.

```bash
git commit -m "$(cat <<'EOF'
Message here.

EOF
)"
```

## Never stage

- `.env`, `.env.local`, tokens, passwords, keys, `credentials.json`
- `apps/web/tsconfig.tsbuildinfo`, `node_modules/`, `.next/`, `*.db`, `apps/api/data/`
- Unrelated dirty files the user did not mean to ship

**Default skip** `apps/api/app/ingest/data/a_share_universe.json` — it churns on universe refresh. Include it only if the user asked to update the A-share list.

If they insist on committing a secret file, refuse and warn.

## Do not

- `git config`, force push, `--no-verify`, amend (unless the last commit is yours, unpushed, and a hook only rewrote files)
- Push to `main`/`master` with `--force`
- Create a PR unless they asked
