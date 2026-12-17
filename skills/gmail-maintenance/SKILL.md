---
name: gmail-maintenance
description: "Bulk Gmail cleanup via himalaya v2, keeping protected mail."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [Email, Gmail, IMAP, Maintenance, Cleanup, Himalaya]
---

# Gmail Bulk Maintenance (himalaya v2)

## When to Use

Use when the user asks to clean, purge, or maintain a Gmail mailbox in bulk
(promos, newsletters, automated notifications, CI/build mail) through the
himalaya v2 CLI. Trigger: any delete/archive/move request scoped by sender,
subject, or age rather than by individual message.

Remove promo and automated mail in bulk while provably keeping protected
mail (orders, payments, password/security). Default to read + scope, never
delete without an explicit approved set — presenting counts first is the job.

## Procedure

### 1. Scope with counts, one sender or rule at a time

`himalaya imap search` ANDs every flag; the footer `Found N` is the count.
Save each result to a file for later set arithmetic:

```bash
himalaya imap search -m Inbox --from "sender" --before <YYYY-MM-DD> > set.txt 2>&1
```

Useful axes: `--from`, `--subject`, `--before/--since`. `--subject` is
ASCII-only (see pitfalls). For multi-word or negated envelope queries use
`himalaya envelope search -m MBOX --json "from X and not subject Y"`.

Discover candidate senders before scoping: the newest page alone can be
burst-skewed by one active thread, so sample slices across the mailbox
depth (`envelope list -m MBOX -p <N> -s 500 --json` for several widely
spread pages plus the newest), save each to a file, and aggregate `from`
addresses across all slices — full-mailbox `imap search --from` counts
only pay off once the candidates are known. When unread is enumerable (low
thousands), sweep it whole instead of sampling: page
`envelope search -m MBOX -s 500 -p <N> --json "not flag seen"` to one file
per page, then aggregate sender and subject counts across ALL pages in a
script file and audit every mixed sender's subjects before assigning keep
or delete. Write one ID file per delete rule, assert zero overlap between
delete sets and between delete and keep sets, and reconcile coverage (keep
+ delete vs total, with a sender breakdown of the leftover) before
presenting the batch — the leftover table is what catches rules you forgot. Frame the cleanup with an
age distribution first (`imap search -m MBOX --before YYYY-MM-DD` at
1/2/3-year cutoffs); it decides whether rules need a `--before` cutoff
at all.
Purging a whole label mailbox: `imap search -m LABEL` with no criteria
returns every UID in it. For whole-account totals use `mailbox list
--counts` (one STATUS per mailbox, slow on many labels) and split its
columns on `┆`, not `│`; `[Gmail]/All Mail` is the closest to a
unique-message count because labels duplicate.

### 2. Split mixed senders into keep-set and delete-set

Never bulk-delete a sender that mixes promo with protected mail. Extract
UIDs from each saved search and subtract the keep-set:

```bash
grep -o '│ [0-9]*' set.txt | grep -o '[0-9]*' | sort -n -u > set.uids
cat keep1.uids keep2.uids | sort -n -u > keep.uids
comm -23 all.uids keep.uids > del.uids
```

When a full sweep to envelope-JSON files already exists (step 1), prefer
writing each rule's ID file straight from the swept envelopes — the
envelope `id` is the IMAP UID `imap move` accepts — instead of re-running
per-sender searches. One script pass partitions the audited IDs into
`del_<rule>.txt` files, asserts zero overlap between delete sets and
against the keep set, and reconciles keep + delete against the swept total
before anything moves. IDs taken from the audited sweep are exactly the set
the user approved; freshly re-searched UIDs can shift under parallel
clients and silently change the scope.

Typical keep-set: order/receipt/invoice/payment subjects plus the
mailbox locale's commercial stems (ASCII stems only, e.g. Czech
faktura/objedn/platba — diacritic forms silently match nothing, see
pitfalls), password/verification/security subjects, the user's
own-domain subjects, security and dependency-update senders. Verify each
keep-set returns its expected count before subtracting.

Standing exception for this user: Snapchat notifications are delete-on-sight
even when the notification subject names a family member — automated
'X sent you new messages' mail is trash, not correspondence. Keep this as
a delete rule in every sweep unless the user reverses it.

### 3. Present the approval batch, then move in chunks

Report per rule: mailbox, selector, count to delete, what is kept, and
that the move is Trash-first (recoverable; Gmail auto-purges Trash after
30 days). State the sweep total and the mailbox's live unread count
side by side so a truncated page set is visible before approval. Move with IMAP UIDs as a comma SEQUENCE, ~400 per call, in a
background job with a log when there are more than ~10 chunks:

```bash
himalaya imap move -m Inbox "$(paste -sd, chunk.csv)" "[Gmail]/Bin"
```

(`message delete` takes envelope IDs, `imap move` takes IMAP UIDs — for
search results always use `imap move` with UIDs. Confirm the real trash
name with `mailbox list` first: `[Gmail]/Bin` vs `[Gmail]/Trash`.)

### 4. Retry failures by splitting, then verify by exact deltas

On `NO System Error (Failure)`, retry once, then split the chunk (100s,
then 25s) and re-run — transient Gmail errors clear on smaller batches.
A chunk can half-succeed despite the error, so verify state, not exit
codes: the delete-set searches must return 0, keep-sets unchanged, and
`mailbox list --counts` must show Inbox −N / Trash +N exactly. Re-collect UID lists from fresh searches before any retry pass — moved UIDs vanish from the source mailbox, so stale lists mislead both retries and verification.

Before every retry pass, re-sweep the unread set and intersect it with the
failed chunk's IDs — retry ONLY the IDs actually still present. A failed
chunk often moved most of its messages (errors reported after delivery),
so blindly re-moving the whole chunk replays already-moved UIDs and
understates what remains; the intersection is the retry list, and an
empty intersection means the 'failed' chunk fully landed — record that
instead of retrying. Split to 50/25 only over the still-present remainder.

### 5. Make recurrence a script + cron, not a memory

Encode approved rules in a script (dynamic `--before $(date -d '14 days
ago' +%F)` cutoff, same keep-set subtraction, skip empty sets) and
register it as a `no_agent` script cron with local delivery. The cron `script` field takes a bare filename from the scripts dir (absolute paths are rejected). In `no_agent` mode empty stdout sends nothing, so exit quietly when there is nothing to move. A rule sweeping an active list subscription only bails water — check liveness with `envelope list -m LABEL -s 3` (newest-first dates) and unsubscribe at the source: `message read --raw` on a recent sample, take the `List-Unsubscribe` header (mailto or web link), and complete its confirmation round-trip.

## Pitfalls

- Trusting a move's exit code over mailbox state — a failed MOVE can still
deliver (Gmail Spam moves report failure after succeeding); always
re-search source and target to confirm where the mail is. An ambiguous log
tail (a `--log-level` hint line instead of a delivery confirmation) is not
a success either — re-search that rule in both mailboxes, since a chunk can
half-move with no error surfaced. Post-verify every rule with an UNFILTERED
search too: already-read mail matching the rule was never in the unread
sweep files and silently stays behind.
- Trusting a delegated scoping count — re-run the searches yourself before
presenting the approval batch, because a report's count can understate
reality by orders of magnitude; if your count differs from the approved
scope, stop and re-confirm with the user instead of deleting. When the
scope is an explicit ID range from a monitor report, re-list the live
inbox window first and act only on IDs confirmed present — IDs shift and
gaps appear; on any mismatch stop and ask for explicit IDs instead of
guessing.
- Sampling arbitrary UIDs to verify a set — IMAP UIDs are mailbox-wide, so
a guessed UID shows unrelated mail and misleads scoping; always read back
UIDs taken from the saved search-result UID files.
- Using IMAP `--subject` with non-ASCII text — diacritics silently match
nothing; use ASCII stems or `envelope search` for those.
- Piping himalaya output into an interpreter — blocked by the security
scanner; redirect to files and parse with grep/cut/sort, or write a
script file and run it by path.
- Presenting a sweep whose page count stops short of the mailbox total —
paging `-s 500` a few pages deep silently truncates when unread runs to
thousands, so the proposal understates the same rules' scope. Keep paging
until a page returns fewer than the page size, then cross-check the swept
count against the UNREAD column from `mailbox list --counts` before
presenting anything; a mismatch means the sweep, not the rules, is wrong.
- Precomputing UID sets across several label mailboxes, then moving in
one pass — trashing from one label trashes the whole message globally,
so every later set is stale and the moves warn on missing UIDs; search
and move one mailbox at a time, inside the loop.
- Deleting a whole sender that also sends receipts or security mail —
check order/payment/password/security/token subjects per sender first;
the keep-set is what makes bulk deletion safe.
