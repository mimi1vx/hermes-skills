---
name: hermes-memory-maintenance
description: "Use when a memory entry is wrong, stale, or duplicated."
---

Hermes persistent memory is files on disk, not only what the memory tool shows. There are three separate stores — identify which one the complaint is about before acting.

## The three stores

- Live memory: `$HERMES_HOME/memories/MEMORY.md` (agent notes) and `$HERMES_HOME/memories/USER.md` (user profile). This is what gets injected into sessions.
- Pending approvals: `$HERMES_HOME/pending/memory/<id>.json` — one file per queued add/replace/remove op, each with `summary`, `payload.old_text`, `payload.content`, and `payload.matched_entry`. A short hex id the user quotes is a pending-file name — look for it here first.
- MCP knowledge graph: entities with observations, queried via search_nodes/read_graph. It holds project/person/task knowledge, NOT pending ops — a pending id will never match anything there, so do not go hunting in the graph for it.

## Procedure

1. Grep the live files and the pending dir for the disputed text (match exact bytes, diacritics included): `grep -rn '<text>' $HERMES_HOME/memories $HERMES_HOME/pending/memory`. This single step usually locates every occurrence.
2. Read the matching pending JSON in full (`id`, `action`, `payload.old_text` vs `payload.content`) and the live file it targets. If the user quotes an id with no exact file match, try near-matches (single-character substitutions) before asking — quoted ids are often mistyped.
3. When the pending op asserts a fact about the environment (a tool missing from PATH, a path wrong, a service down), verify it live first — run the binary, check PATH, list the directory. A claim that was true when queued goes stale like any other text; withdraw the op when the claim no longer holds instead of applying a workaround for a problem that is gone.
4. Decide:
   - Live file already correct and pending op's old_text no longer matches anything live → the op is stale. Withdraw it by deleting its pending JSON; approving a stale replace would fail or reintroduce drift, and its stale text keeps surfacing in pending listings.
   - Live file still wrong and no pending op covers it → fix via the memory tool (replace with an old_text substring that matches live bytes exactly).
   - Pending op is current (old_text still matches live) but its new content is wrong → fix the live file via the memory tool and withdraw the pending op, rather than stacking a second op on top.
   - Multiple pending ops stacked on the same live entry (same old_text/matched_entry): they are competing proposals, not a queue — do NOT approve them in sequence. Verify the disputed facts live (counts, file lists, service state), write one corrected replacement via the memory tool, approve it, then withdraw the rest. Approving several in a row would replay each full entry and leave the last one standing.
5. Gate-on apply workflow: when memory.write_approval is true, the memory tool stages instead of committing and returns `pending_id`. Finish in-session: load a fresh store per target, replay that staged payload, then discard it — never leave a verified op queued for the user:

```python
import sys; sys.path.insert(0, "/opt/hermes")  # run with the Hermes venv python
from tools.memory_tool import load_on_disk_store, apply_memory_pending
from approval.write_approval import get_pending, discard_pending
store = load_on_disk_store()
res = apply_memory_pending(get_pending("memory", pid)["payload"], store)
if res.get("success"):
    discard_pending("memory", pid)
```

Inspect `res["patched_entries_after"]` and re-read the live file — `success` only means the batch applied, not that span semantics produced the entry you intended (see the span pitfall below).
6. Re-grep both locations to verify the wrong text is gone everywhere.

## Pitfalls

- Never re-apply a correction that is already live — check the live files before writing any op; a duplicate replace against already-fixed text creates the next stale entry.
- Other pending files in the queue are unrelated until proven otherwise — read them before touching; withdraw only the stale one.
- A pending op's new content can be wrong even when its old_text still matches live — verify the disputed facts live (series counts, file lists, binary availability, service state) before approving. A count that was "39" when queued may already be "40" on disk. Do not trust queued numbers over the filesystem.
- When memory.write_approval is true, every memory tool call stages rather than commits. Finish the maintenance by replaying the staged op with apply_memory_pending and discarding it; do not leave a verified op sitting in the pending queue.
- A pending add can duplicate a fact already live (e.g. "Medium mail is spam" already in the user profile). Merge it into the existing entry instead of adding a second near-duplicate; check the live file for overlap before staging.
- A patch replaces exactly its `old_text` span, keeping the rest of the entry. To replace a whole entry, `old_text` must cover everything you do not want kept — a prefix-only `old_text` with a full-entry `content` leaves the entry's tail appended after your new text, duplicating it. To delete text inside an entry, patch a longer span containing it, or `remove` the whole entry and re-add the survivor.
- Budget a batch before staging it. Compute the projected store size including the entry separators; the char limit applies to the final result and the batch is all-or-nothing. If adds overflow, include shortening patches for verbose live entries in the same batch, or defer the lowest-value adds — do not stage, fail, and retry blind. When the store is nearly full, merging a pending add into an existing entry beats appending a near-duplicate.
- Probe cold-start service paths with a cold-start timeout. A JIT/cold model load or first generation can take tens of seconds; a 3-10s probe reads as 'down' or 'unloaded' and writes a false fact into memory. Give generation probes ~60s, and distinguish a fast models-listing response from a slow first completion.
- Probe hosts with moving DHCP addresses at every known address before recording one. A single successful probe freezes that moment's winner into memory and spawns competing patches flipping the address later; record the alternation (or 'probe both') instead of the last IP that answered.
