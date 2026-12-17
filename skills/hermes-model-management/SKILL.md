---
name: hermes-model-management
description: "Use when Hermes inference needs changing or diagnosis."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [hermes, models, providers, fallback, consent]
---

# Hermes Model Management

Manage this Hermes install's inference: which model/provider serves turns,
the fallback chain, and consent for data-training tiers. Home is `$HERMES_HOME`
(exported in the environment; not necessarily `$HOME`) — never hardcode
`~/.hermes` or any absolute path; resolve it live.

## When to Use

Model or provider changes, fallback-chain edits, rate-limit / 502 / timeout
diagnosis on Hermes inference, and any request involving contributor or
other data-training model tiers.

## Procedure

1. Inspect before touching. Read the live state, in this order:
   `grep -A8 '^model:' $HERMES_HOME/config.yaml`, then `fallback_providers`,
   then `security`. Check departure from the session header (Model/Provider
   lines) — a mismatch means a fallback or override is currently serving.
2. Diagnose provider errors in `$HERMES_HOME/logs/errors.log` and `gateway.log`:
   HTTP 429 on the primary is transient upstream rate limiting — wait, do not
   reconfigure; the fallback chain covers the gap. HTTP 502 / DNS failures on
   `custom` LAN-box URLs mean that box or its upstream is unreachable from here
   (VPN-gated domains never resolve in this container). Stream TTFB timeouts
   with an accepted connection means the backend stalled, not a config break.
   Before reordering fallbacks over custom endpoints, probe each one live:
   logs show past failures, only a probe shows current reachability and the
   exact model ids to put in the chain — order healthy-first. For LM Studio,
   the three probes answer different questions, do not conflate them:
   `GET /v1/models` lists every *downloaded* model whether loaded or not,
   so a missing id means deleted from disk; `GET /api/v0/models` gives the
   per-model `state` (`loaded`/`not-loaded`), compat type and quant; only a
   real `POST /v1/chat/completions` proves a *not-loaded* model is actually
   loadable. LM Studio JIT-loads on request (evicting the currently loaded
   model, one at a time), so a chat probe changes server state — warn that
   it evicts, probe with a short timeout, and re-check `state` afterward.
   A 400 `Failed to load model "<id>"` after ~30s means that build will not
   load via JIT right now: keep it in the chain only if the user ordered it
   that way, but report it as configured-not-usable, never as ready.
   Reasoning models burn a tiny `max_tokens` budget on hidden reasoning and
   return empty content with `finish_reason: length` — that is a working
   endpoint, not a failure; probe reasoning-capable models with a generous
   token cap. LAN addresses for the Mac/LM Studio box drift with DHCP:
   probe candidate addresses live (`curl` http_code; connection-refused/
   000 = dead, a response at all = alive) and fix every stored copy of the
   URL (chain entries, `custom_providers`, pinned aux chains), not just one.
   A gateway warning that OPENAI_BASE_URL is set while model.provider differs
   means auxiliary calls (titles, summaries) may route to the wrong endpoint —
   fix with `hermes model` or by removing that env var from $HERMES_HOME/.env.
3. Change via commands, never by hand-editing config.yaml (a stray indent
   corrupts the live gateway). Interactive pick: `hermes model` / `hermes setup`.
   Single key: `hermes config set <dotted.key> <value>`.
   Make the session's current model the persistent default: resolve the model
   id from the session header (`Model:`) or `hermes status`, then set only
   `model.default <id>` — a mid-session switch does not rewrite config, and
   provider/`base_url`/`api_mode` stay untouched when the provider is
   unchanged. Verify by re-reading the `model:` block. Note unpinned cron jobs
   fire on the default model at fire time, so this also reroutes future
   unpinned runs.
   Fallback chain: `hermes fallback list` is the read surface; `add`/`remove`
   are interactive pickers only (same picker as `hermes model`) — do not
   drive them unattended, mutate the config programmatically instead. Any
   programmatic edit must go through `hermes_cli.config.atomic_config_write`
   (the same comment-preserving writer `config set` uses) — never a raw YAML
   dump. Its signature is `atomic_config_write(config_path, data)`: if unsure,
   `inspect.signature` it before the first write rather than guessing a
   one-argument call. It preserves every existing mapping path, so build the
   new config from the full `load_config()` dict and change only the intended
   keys (use `atomic_config_replace` only for a deliberate full replacement).
   When reordering, deep-copy the entries you keep and replace only the tail
   — never rebuild kept entries from memory. In the same write, fix every
   other stored copy of a moved endpoint: the named `custom_providers[]`
   `base_url` and any pinned `auxiliary.<task>.fallback_chain` (see below),
   or the stale URL keeps failing on side paths. No gateway restart needed
   after a fallback edit — the runner re-reads `fallback_providers` per turn.
   Verification ladder, in order, never skip a rung: (1) `hermes fallback
   list` in a fresh process shows the normalized order on disk; (2)
   `hermes fallback check` is static only (config+auth, no inference) —
   all-`ready (static)` proves nothing about reachability; (3)
   `hermes fallback check --live` sends one real request per entry and
   exits 1 if any fail — only this rung licenses calling an entry usable.
   Report per-entry live results honestly: configured-but-failing entries
   stay configured-not-usable in the summary.
   - Indexed list targets (`fallback_providers[0].model`, etc.) do NOT work
   through `hermes config set`: the literal index is stored verbatim as a
   stray top-level key (`'fallback_providers[0]'`) while the real list is left
   unchanged. Mutate the list element in the dict from `load_config()` and hand
   that dict to `atomic_config_write(cfg_path, cfg)` instead, with
   `cfg_path = Path(get_hermes_home()) / "config.yaml"`. Clean up any stray
   key a botched command created (`cfg.pop("fallback_providers[0]", None)`)
   before writing. Verify with `hermes fallback list` afterward.
   Run the edit under the Hermes CLI venv interpreter
   (`/opt/hermes/.venv/bin/python`), not bare `python3`: `hermes_cli.config`
   imports `yaml`/`ruamel`, so the plain interpreter raises `ModuleNotFoundError`.
   Pinned aux tasks (`auxiliary.<task>.provider: ...`) ignore `fallback_providers` when
   the pinned provider fails — only `auxiliary.<task>.fallback_chain` is tried for them
   "no fallback_chain / fallback_providers is configured — refusing to guess" in the log
   means that). Auto tasks use the main chain. When the user's fallback intent
   should cover side-LLM work too, mirror the new chain into the pinned
   task's `fallback_chain` in the same `atomic_config_write` call (deep-copy
   the same entry dicts) — editing only the main chain leaves pinned aux
   tasks (e.g. title generation) pointing at dead endpoints. `hermes config
   set auxiliary.<task>.fallback_chain "<yaml list>"` (multi-line value works)
   is the CLI-only alternative.
4. Contributor / data-training consent has TWO independent halves — set the
   Hermes half with tools, direct the user through the provider half:
   Hermes half: any model id matching `*-contributor` trips the data-training
   guard (`hermes_cli/model_data_policy_guard.py`) on every selection surface.
   Interactive confirms (`hermes model`, startup override, gateway /model)
   ask [y/N] every time by design — no persistent bypass exists for them.
   The only standing acknowledgment is unattended runs:
   `hermes config set security.allow_data_training_tiers_noninteractive true`.
   Provider half: the vendor dashboard opt-in (e.g. opencode's "allow models
   that train on request data") can only be clicked by the user — never
   settable from here. If calls still fail after both halves, suspect a vendor
   region block before re-diagnosing config. Detail: `references/data-training-tiers.md`.

## Standing rules

- Consent first, command second: state what a data-training tier permits
  (vendor trains on prompts and completions) before enabling it, and keep
  employer, client, secret, or personal material off training tiers.
- Never present a silent interactive prompt as broken — the per-selection
  confirm is intentional even with the noninteractive flag set.
- Price and region facts rot fast; verify against the vendor's current terms
instead of quoting remembered numbers.
- Switching `model.provider` leaves the previous provider's `model.base_url`
behind — clear it (`hermes config set model.base_url ""`) or calls silently
route at the old endpoint; re-read the `model:` block and probe it live
before declaring the switch done.
