# akknovel.com, nobadnovel.com, freewebnovel.com

Shared story class: `<p class="mb-4 para">`. Confirm the classes are still
separated before writing a parser:

```bash
grep -o '<p class="[^"]*"' page.html | sort | uniq -c
```

Chapter URLs need the `series/<series-slug>/` prefix; a regex reducing them
to `/m/chapter-N-…` 404s every request, which reads as a blocked site
rather than a broken URL builder. Filenames carry a slug:
`chapter-12-slug.md`.

## akknovel.com

- The chapter page `<h1>`/`<title>` carries no title ("Book Name Chapter
  N"). Titles exist only in the series index:
  `<span class="inline-block mr-3">Ch.53</span>Two Armies at War`. Print
  the raw inner HTML per row before trusting a strip-tags parser — the
  last chapter is wrapped in `Last chapter: &nbsp; Ch.334&nbsp; Final
  Chapter`, so the `Ch.N` marker must be stripped at any position or the
  header reads `Chapter 334 Last chapter: Ch.334 Final Chapter`.
- The marker carries periods on BOTH sides with no space before the title
  (`Ch.53Two Armies at War`), so a letters-then-digits strip regex never
  fires. Strip `^\s*(?:[A-Za-z]+\.?\s*)?\d+\s*\.\s*` instead — the
  optional-letter group must tolerate its own period, and the digits must
  sit directly against the letters.
- Site markup in the body: `<glossary_translation>` pseudo-tags around
  proper nouns, plus `**…**` / `[**…**]` emphasis. Read the
  censored-profanity rule in `webnovel-scrape-pack` before writing a
  stripper — `Bull****` must survive.
- Empty TOC title field → the index renders the chapter NUMBER as the
  title (`Ch.2` → `02`). Strip digits-only titles; `# Chapter 2 02` is
  worse than bare `# Chapter 2`.

## nobadnovel.com — titles only in the index anchor text

The index at `/series/<slug>` links every chapter as
`/series/<slug>/chapter-N-slug`, and the DISPLAY text of each `<a>` is the
only place a title exists: `C1. Old Qin, Do you want your apprentice`.
The chapter page `<h1>`/`<title>` is just `Book Title c1 - Snippet` —
useless. Parse the index once and re-head from it with a small script
kept alongside the book.

Caveat: some nobadnovel books DO carry a real chapter title in the
chapter-page `<h1>`, others ship only `Book Title cN - Snippet`. Probe
3–4 chapter pages spread across the book before assuming the index-only
path; if the `<h1>` is a real title, `parse_chapter` already captures it.
A mid-book format change is possible — check spread-out pages.

The marker regex is load-bearing — `<optional letters><digits><optional
period>` with letters DIRECTLY against digits:

    LEAD = re.compile(r'^\s*(?:[A-Za-z]*\d+)(?:\.\s*)?', re.I)

Requiring whitespace between letter and digits, or requiring `ch`/
`chapter`, leaves every header reading `# C1. Old Qin...` — plausible,
and it ships. Verify with a census: `grep -lE '^# [A-Za-z]*[0-9]+[. ]'
out/*.md | wc -l` must be 0.

Ch1's anchor wraps the cover `<img>` and a "Start Reading" button, so the
recovered text is `Start Reading`, not a title. Skip known UI labels
(`start reading`, `read`, `continue`, `next chapter`) and keep the bare
`# Chapter 1` — a bare header beats a button label. On a re-run, files
already canonical report as "kept" — that count is the idempotence
check, not a failure.

Strip a leftover leading separator after the marker: some uploads title
chapters `C1. : The beginning...`, so LEAD-stripping leaves `# : The
beginning...` in BOTH the index anchor and the `<h1>`, and a rehead pass
reports kept=N reheaded=0. Confirm the colon is site furniture (index
and `<h1>` agree; no story sentence opens that way), then strip one
leading `:`, `：`, or `-` after marker removal and re-run the census.

An empty ~15-byte response (`<!DOCTYPE html>`) mid-check is a transient
fetch failure, not a site change — re-fetch the same URL before
concluding anything, and never treat one truncated body as a gap.

## freewebnovel.com — no slugged TOC, titles in a per-chapter meta tag

The series index exposes no slugged chapter list (only
`og:novel:lastest_chapter_name`) and the chapter URL carries no slug —
`/novel/<slug>/chapter-1`. A naive scrape leaves every file with a bare
`# Chapter N`. The title lives in one meta tag on the chapter page:

```bash
curl -sL -A "Mozilla/5.0 … Chrome/120.0" "$URL" \
  | grep -o '<meta property="og:novel:chapter_name" content="[^"]*"'
```

Its content drifts badly and must be normalised before it goes in a
header:

    "Chapter 1: Nightmare Begins"
    "Chapter 3205 Three Heroes Faced a Dreadful Worm"   (no separator)
    "Chapter 1501 - 1305: Did you say…"                 (stale old number)
    "The 1309th Chapter: Calculating that…"            (ordinal word)
    "Special Chapter 1313: The Demoness: …"            (chapter-type word)
    "1307 Chapter The Demoness Feels Strange_2"        (reversed + _2 marker)

Peel any leading chapter label only when it is the WHOLE leading label
and real text follows (a `1305:` inside a title is content), strip a
trailing `_2`/`-2` (the site's duplicate marker), and let the SITE's
title win over the URL number — its numbering drifted from URL numbering,
so concatenating yields `# Chapter 2962: Chapter 2960: …` across hundreds
of chapters. A digits-only title after normalisation carries no
information: keep the bare header.

- `clean()` must return the canonical string for an already-canonical
  header, not `None` — a doubled header `# Chapter 1501: Chapter 1305:
  Title` has a recoverable title and must normalise to the de-doubled
  form; returning `None` leaves the doubling in place forever.
- A header already carrying the site's title needs no re-fetch: use it as
  the fallback when the meta tag disagrees, and skip the request.
- This is a 3,000-request job — thread it at 2 workers, not 10. A
  sequential run with polite `time.sleep(0.4)` takes over an hour for a
  3.2k-chapter book; 2 workers ran all 3,205 clean; ten parallel fetchers
  tripped the rate limit after ~1,200 requests (HTTP 403 on everything
  after). Keep the normaliser in ONE module; the parallel driver imports
  it — a copy per script is how the two drift apart.
- Never let the fetcher report a transport error as 'no title'. Return
  None ONLY when the page loaded fine but carries no meta tag; raise on
  HTTPError/429/5xx with backoff. Report fetch-failed and
  no-title-on-page as two separate counts; nonzero fetch-failed is a
  retry signal, not a result. (One dry run reported 814 'missing' titles
  when every one existed on the site.)
- A run without `--apply` writes zero bytes: mtimes stay at scrape time
  and every header is still bare, indistinguishable from a failed run.
  Judge by stdout and a header census, and budget a SECOND full-length
  run for the `--apply` pass — there is no cache. `.bak` count 0
  afterwards is the expected end state of a successful apply (delete
  backups after verifying), not evidence nothing ran.
