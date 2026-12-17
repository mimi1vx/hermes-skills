---
name: opencode-v2
description: "Use OpenCode V2 via --server and background service."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Coding-Agent, OpenCode, Autonomous, Server]
    related_skills: [opencode]
---

# OpenCode V2 (server mode)

V2 variant of the `opencode` skill. V2 runs one shared background server per
user account; every local client connects to it. Source: upstream docs at
https://opencode.ai/v2/docs (CLI intro + commands reference).

## When to Use

- User asks for OpenCode V2, server mode, or `--server`.
- Delegating coding to a shared/long-lived opencode server.
- Managing the background service, plugins, or V2 sessions.

## Server model (the V2 change)

- Default: commands use the shared background service (owns sessions, config,
  permissions, tool execution).
- `opencode run --server http://localhost:4096 "..."` targets a specific server.
- `opencode run --standalone` (documented as `--standalone`) runs a private server.
- Manage the service: `opencode service {start|stop|restart|status}`,
  `opencode service {get|set|unset} <key>` (e.g. `service set disabled true`
  makes private servers the default).
- `opencode serve [--hostname 0.0.0.0 --port 4096]` starts a standalone
  API/web server; `opencode reload` applies config without restart.
- Auth for a server: `-u/--username` (default `opencode`, else
  `OPENCODE_SERVER_USERNAME`), `-p/--password` (else
  `OPENCODE_SERVER_PASSWORD`).

## One-shot runs (preferred for automation)

step-5 models are rate-limited on opencode-go: run SMALL batches with a short
pause between each (no long back-to-back stream of runs). Treat HTTP 429 as
back-off-and-retry-later, never hammer the endpoint.

```
opencode run --server http://127.0.0.1:4096 --model provider/model 'Do X' --format json
opencode run --server http://127.0.0.1:4096 -f file.ts 'Review for bugs'
```

`--dir` sets the run directory (remote path when targeting a server).
`--agent build|plan`, `--title`, `--share`, `--thinking`, `--variant`,
`--auto` (dangerous: auto-approves) work as in V1.

## Sessions, auth, plugins

- `opencode session list --max-count 20 --format json`; `session delete`,
  `session export [--sanitize]`, `session import [--directory]`.
- `opencode auth list|login|logout|switch` (login supports `--method key`).
- `opencode plugin list|add|check|update|remove` — how the ocskillz set
  (skills/agents/commands) is installed and updated.
- `opencode stats [--days 7] [--models] [--cost] [--json]`.
- `opencode api GET /api/session` (raw server API), `opencode pair` (one-time
  browser/app links), `opencode mini` (minimal UI), `opencode acp` (editor
  integrations), `opencode debug paths|config|agents`.

## Hermes procedure (verified against a live V2 server)

1. Binary: `~/.bun/bin/opencode` — detect the real install method from the
   binary path/symlink before upgrading: `~/.bun/bin/opencode` ->
   `~/.bun/install/global/node_modules/@opencode/cli` means bun-global, so
   upgrade with `opencode upgrade --method bun` (read `opencode upgrade
   --help` for the exact flag; `--method` takes
   `curl|npm|pnpm|bun|yarn|brew`). Match the local client to the server
   version and verify with `opencode --version` plus the authenticated API
   call below — a version-mismatch warning on stderr means the upgrade did
   not take. Inside the Hermes container it IS on the default PATH
   (`$HOME/.bashrc` and `.profile` prepend `$HOME/.bun/bin`); on other
   machines keep the belt-and-braces `export PATH="$HOME/.bun/bin:$PATH"`
   rather than assuming. Never probe with `which` alone — print the resolved
   symlink target. Note an upgraded client does not imply a local background
   service is running (`opencode service status` can legitimately say
   `stopped` while remote `--server` access works fine).
   Auth is *server-side*, in two separate layers — do not conflate them:
   HTTP Basic to the server uses username `opencode` (or
   `OPENCODE_SERVER_USERNAME`) and `OPENCODE_SERVER_PASSWORD` from the env
   (stored in `$HERMES_HOME/.env`; the same password also lives in
   `~/.config/opencode/service.json`, where its `env` block can carry
   provider keys such as `OPENCODE_GO_API_KEY` for the local service).
   Model/provider auth (`opencode auth list`) is evaluated on the server
   that executes the session, so an empty local `auth list` is expected and
   is NOT an access problem when `--server` calls authenticate. When
   answering "how is access configured", report both layers separately and
   mask every secret value (presence + length only).
   List via the raw API because bare `session list` 500s when local cwd isn't
   a server project: `opencode api --server <url> GET /api/session`.
   A bare `run` without a session 500s — always create the session first,
   with a server-local directory AND explicit model (exact keys — the server
   silently ignores wrong ones):
   `opencode api --server <url> session.create --data '{"title":"t","location":{"directory":"/tmp"},"model":{"providerID":"opencode-go","id":"space-bunny-free","variant":"max"}}'`
   Verify the reply (projectID, location.directory, model echoed back).
2. Run inside it with an explicit model. Default model order on
   provider `opencode-go`: 1) `space-bunny-free`,
   2) `muse-spark-1.3-contributor`:
   `opencode run --server <url> --session <id> --model provider/model '...' [--format json]`
   Both are the user's private projects/toys. Employer work goes to Claude
   on `google-vertex` (company-paid endpoints) — keep the two apart.
3. Scope each task to one repo/workdir (server-local paths).
4. Delete scratch sessions when done: `opencode session delete <id> --server <url>`.
5. Summarize file changes, test results, next steps back to the user.

## Notes

- Requires a V2 binary (`opencode upgrade X.Y.Z --method bun`); 1.x has
  `serve`/`--attach` but no `--server`/`service` model.
- Needs model auth (`opencode auth login`) or a custom provider with a key;
  without it runs fail at model load.
- Binary + REST recipe live-verified against the Mac V2 server 2026-10-04.
- Server address drifts with DHCP — treat any stored IP as a hint, not
  fact. Probe candidates live before use: connection refused / curl 000 =
  unreachable, 401 = alive but unauthenticated, a JSON `data` array from
  `opencode api --server <url> GET /api/session` = authenticated and working.
  When an address moves, update every place it is stored (skill notes,
  memory, every config copy of the URL) in the same pass — a half-updated
  address keeps failing on the surface you forgot.
- `opencode stats --server <url> --days 30 --models --cost --json` works from
  the local client and returns the full per-model token/cost breakdown.

## Raw REST curl — FALLBACK ONLY (live-verified 2026-10-04)

Primary path is always the `opencode` binary (`run --server`, `session`,
`api`, ...). Use raw REST below ONLY when the binary is absent on the
machine you're working from. Do not reach for curl while a binary path exists.

```
URL=http://192.168.64.1:49374   # Mac V2 server (verified 2026-10-10; password in $HERMES_HOME/.env). NOTE: older 192.168.66.1 / localhost:4096 addresses are gone — the Mac's DHCP lease moved; re-check with `curl -u opencode:$PW -o /dev/null -w %{http_code} http://<ip>:49374/api/session` before trusting a stored address.
# create — exact key shapes matter, server ignores wrong ones with 200:
# model.* is {"id", "providerID", "variant"} (NOT "modelID");
# directory lives under "location" (top-level "directory" is ignored ->
# session lands in the parent project with the server-default model).
curl -u "opencode:$PW" -X POST $URL/api/session \
  -d '{"title":"t","location":{"directory":"/path/to/repo"},"model":{"providerID":"opencode-go","id":"space-bunny-free","variant":"max"}}'
# verify the reply: projectID == repo canonical id, location.directory exact,
# model echoed back. Mismatch -> delete and retry, don't prompt into it.
# prompt (body needs "text"; "agent":"build"|"planner")
curl -u "opencode:$PW" -X POST $URL/api/session/<sid>/prompt -d '{"agent":"build","text":"..."}'
# poll: GET .../session/<sid>/message -> ids; detail per message:
# GET .../session/<sid>/message/<mid> -> model/finish/error/content[].text
# (list payloads are empty — always fetch detail per id)
# switch model mid-session: POST .../session/<sid>/model
# -d '{"model":{"providerID":"opencode-go","id":"...","variant":"max"}}'
# cleanup: DELETE .../api/session/<sid>
```

Gotchas: model `fledge-alpha-free` / provider `opencode` with 403
"not available in your country" means the override was lost (wrong keys)
and the geo-blocked server default ran instead — fix the shape, don't retry
the prompt. API reference: https://opencode.ai/v2/docs/api/ (prompt =
`v2.session.prompt`, model switch = `v2.session.switchmodel`).
