---
name: webnovel-source-recipes
description: "Use when scraping a webnovel from a known serial site."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [webnovel, scraping, selectors, toc, pagination]
    related_skills: [webnovel-scrape-pack]
---

# Webnovel Source Recipes

Companion to `webnovel-scrape-pack`, which owns the class-level rules
(contamination sweeps, packaging, watermark handling). This skill is the
site schema table: story/ad selectors, TOC/pagination scheme, and the
traps that produced plausible-but-wrong output on known serial sites.

Depth by site — load the file for the URL in hand:

- `references/site-novelfull.md` — novelfull.com + readnovelfull.com mirror
- `references/site-madara.md` — hiraethtranslation + wuxiaworld.site
- `references/site-akknovel-family.md` — akknovel, nobadnovel, freewebnovel
- `references/site-paginated-tocs.md` — lite.wuxiaworld.com + hostednovel.com
- `references/site-spa-and-api.md` — Next.js flight payloads, botitranslation,
  brightnovels, novellunar, shanghaifantasy
- `references/title-recovery.md` — title evidence order, header defects,
  clean-up ordering, shelf-wide complaint sweep

Scripts: `scripts/audit_chapters.py` (numbering/dupes/headers) and
`scripts/reconcile_book.py` (TOC-vs-disk diff). Run the audit after every
scrape and every header repair.

## When to Use

- A series URL on a known site arrives and you need the story selector,
  the ad selectors, and the TOC/pagination scheme before writing a scraper.
- A scrape produced plausible-but-wrong output — prose turning into
  "Reply / 1 year ago", a chapter count below the highest chapter number.
  Look up that site's entry for its trap.
- A TOC regex you just edited silently matches fewer links. The
  verification rules below answer whether the book is short or the parser
  regressed, without re-scraping.
- Not for deciding WHETHER to scrape, and not for packaging — see
  `webnovel-scrape-pack`.

## Always inspect before writing a scraper

```bash
curl -sL -A "Mozilla/5.0 … Chrome/120.0" "$URL" -o page.html
grep -o '<p class="[^"]*"' page.html | sort | uniq -c   # paragraph census
grep -o 'chapter-[0-9]*' page.html | sort -u -V | tail  # chapter range
```

- **Check the shelf first.** A fresh slug can point at a series already on
  disk under another slug — compare the chapter-1 slug/title against
  existing book dirs before fetching anything; a match is "already have
  it", not a re-scrape. Rescrape only as a staged upgrade when the shelf
  copy ends mid-serialization while the live edition runs to a marked
  COMPLETE finale: stage in `out_<host>/`, verify, swap in, keep the
  superseded set as `out_<oldhost>/`.
- **Page-1 links far fewer than the highest chapter number implies**
  (novelfull: 55 links, max chapter 3165) — the TOC is paginated or capped.
- **Listing stops at a round number while the header claims more**
  (wuxiaworld lite: exactly 100 links, header says 383) — numeric 1..N
  enumeration silently misses chapters; walk next-links from chapter 1.
- **Zero chapter links but HTTP 200** — an SPA shell over an API; read the
  JS bundle for endpoints instead of hunting markup that will not appear.

## Always-on verification rules

1. **Print the TOC's own count and gap count before scraping.** Gaps
   computed against the parser's own output are circular and prove nothing;
   a resume-aware run hides a broken parser behind files from earlier runs.
2. **Count unique chapter NUMBERS on disk** (not file count) and diff the
   sets — duplicate numbers and file-vs-unique disagreement are real bugs
   a matching file count hides.
3. **Reconcile parsed-unique count against the TOC's raw href count.** A
   large raw-vs-unique gap is split parts collapsed onto one number — the
   run can print self-consistent `53/53, gaps=0` while ~60% of the story
   never landed. Audit with the scraper's own optional-slug pattern,
   never a bare-number grep (hand-audits with a different regex report
   false gaps).
4. **Dedupe, pending, and resume are keyed on the full href**, never the
   bare number. Same number, different slug: near-identical bodies are
   split parts; disjoint bodies are numbering drift — keep both, under
   their body numbers. Order parts strictly after their parent.
5. **The walk ends only on the first 404 one step past the last non-empty
   page.** A 200 page with zero links is ambiguous — resolve it from that
   page's own `?page=` anchors. Re-walk 1..N+1 after ANY truncation
   repair; a short recovery reads as a finished repair.
6. **Gaps: probe both URL shapes** (`chapter-N.html`, guessed slug) before
   calling a site gap. Split the populations: thousands of ID-artifact
   gaps (source work's own numbering, neighbours continuous) versus small
   real gaps among present numbers — probe only the small ones. Graft a
   missing chapter from a mirror only after both-seam continuity and a
   word-count sanity check (~2x neighbour length means it absorbed the
   missing number). An origin host has no upstream mirror. Seed grafts
   with the scraper's own filename convention.
7. **Recover dropped parts through the scraper's own functions**
   (`configure(slug)`, then `parse(get(url))` per missing URL) so sort
   keys and packaging pick files up untouched. Keep fixers at the books
   tree root — scratch is pruned after 24h.
8. **Header census after every title-recovery pass:**
   `grep -lE '^# [A-Za-z]*[0-9]+[. ]' out/*.md | wc -l` must be 0 — but
   confirm hits against the TOC slug; a number-led title the slug also
   carries is legitimate. Bare `# Chapter N` is the correct output for a
   genuinely untitled chapter; never invent a title. Evidence order and
   sequencing: `references/title-recovery.md`.
9. **Trust the URL for ordering, the body for title — never concatenate**
   (site numbering drift doubles headers across hundreds of chapters).
   Probe heading shape on 3-4 chapters spread across the book before the
   long run; shapes change mid-book and between sequels. Match prev/next
   anchors attribute-order-independently and verify the walk advances
   past chapter 2.
10. **A clean verifier run is not a complete book.** The only independent
    gates are the TOC's raw href count and a read of the final chapter's
    tail. A user question about one aspect is an audit prompt for all of
    it; a quality complaint triggers a sweep of every book on the shelf.
11. **A challenge page means substitute, not fight.** A ~6 KB
    `Just a moment...` page is a JS challenge curl will never pass: name
    an accessible same-translation host in the catalog note, or allow
    exactly one real-browser check for a clickable widget, then stop and
    ask the user for an alternate source. Park the book with no catalog
    entry and no stub directory.

## Site index

| Site | Story anchor | TOC scheme | Depth |
|---|---|---|---|
| novelfull.com | `#chapter-content`, close by nesting count | `?page=N`, four href shapes | `site-novelfull.md` |
| readnovelfull.com | bare `<p>` sequence | AJAX `/ajax/chapter-archive` | `site-novelfull.md` |
| hiraethtranslation.com | `.reading-content`, cut at nav pager | picker on chapter page (`data-redirect`) | `site-madara.md` |
| wuxiaworld.site | `.reading-content`, cut at nav pager | next-link walk IS the TOC | `site-madara.md` |
| akknovel.com | `<p class="mb-4 para">` | index spans carry titles | `site-akknovel-family.md` |
| nobadnovel.com | `<p class="mb-4 para">` | index anchor text carries titles | `site-akknovel-family.md` |
| freewebnovel.com | `<p class="mb-4 para">` | no TOC; `og:novel:chapter_name` meta | `site-akknovel-family.md` |
| lite.wuxiaworld.com | `#chapter-body` | first 100 only; walk `a.next` | `site-paginated-tocs.md` |
| hostednovel.com | `#chapter-content` | cumulative `?page=N` pages | `site-paginated-tocs.md` |
| Next.js SPA sites | `content-inner` in flight payload | embedded in page | `site-spa-and-api.md` |
| botitranslation.com | REST API `content` field | paged API, `totalCount`-driven | `site-spa-and-api.md` |
| brightnovels.com | `chapter.content` in `data-page` JSON | `allChapters` on chapter 1 | `site-spa-and-api.md` |
| novellunar.com | `<article>` innerText via cleared browser | numbered pager off series page | `site-spa-and-api.md` |
| shanghaifantasy.com | `div.contenta` | WP REST `/wp-json/fiction/v1/chapters` | `site-spa-and-api.md` |

## Verify the shelf copy against the live site

When asked "is it really here", a directory listing proves nothing. Fetch
the live index, extract chapter URLs with the scraper's own pattern, run:

1. **URL-set diff both ways** against `out/chapter_urls.txt` — both 0.
2. **Chapter-1 content parity** — live story paragraphs vs disk body.
3. **Last-chapter tail parity** — where a truncated book shows first.
4. **Word counts + three-file check** below.

Fetch live URLs from `chapter_urls.txt`, never reconstructed from a slug
(a hand-built URL can serve a 15-byte stub that reads as a site change).
Report measured numbers, not "it's on disk".

## Record, deliverables, packaging

Per finished series: llm-wiki catalog row (genre census, chapter/word
counts, file sizes), log entry, updated index totals, slug added to the
verifier's book list, completed kanban task on the `books` board.
Insert catalog rows by anchoring on the neighbour row (anchor in both
old and new strings) and assert the row count grew by exactly one.
A repair is not finished until catalog row, totals, and index line carry
the corrected numbers — note the correction explicitly.

Deliverables: `$HOME/books/<series-slug>/` with `book.{txt,epub,pdf}`,
`out/` (per-chapter markdown), and the scraper used. Never leave the only
copy in scratch. A finished book: all three files exist and are
non-empty, epub opens as a zip containing `mimetype`, pdf starts `%PDF-`
and ends `%%EOF`, unique chapter numbers in `out/` gapless against the
max. Beware naming drift (`book_<slug>.txt` vs `book.txt` — check both
patterns before declaring unpackaged) and stub artifacts inside `out/`
(only top-level `book.*` count; delete the stubs). Renaming a finished
book moves the directory and patches hardcoded paths/catalog rows;
never repackage for a rename.

Library tables are computed from disk in one pass (per-book `out/` count,
`wc -w book.txt`, `du -sh`), sorted — never hand-built from catalog rows,
and superlatives read off the sorted result, never asserted from memory.
State the counting basis (`wc -w` vs parser counts differ by design).
Emit only real books: filter empty dirs before printing. Packaging needs
a venv — reuse an existing packaging venv if one is on the box; extend
it in place (`uv pip install --python <venv>/bin/python <pkg>`) rather
than building a second venv around a missing package.
