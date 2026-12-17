# Madara / mangareader.to clones — hiraethtranslation.com, wuxiaworld.site

## hiraethtranslation.com

~545 KB per chapter page, ~5 KB of it novel: ads, widgets, related-reading
carousels, a login modal, a wpdiscuz comment thread.

    STORY:  <div class="reading-content"> … <div class="text-left"> …
            <div class="entry-header footer">    <- chapter nav pager = CUT HERE
    ADS:    <div class="code-block">, bare <ins class="adsbygoogle">

- `class="reading-content"` also prefixes `reading-content-wrap` and
  `related-reading-content` (4 ad carousels at page bottom). A greedy
  capture runs into the comment thread and ingests `Reply`, usernames,
  `1 year ago`.
- `grep 'chapter-1'` matches `chapter-199`. Match `chapter-\d+/`, sort `-V`.
- The series index (750 KB) has no `<option>` rows. The picker with all
  titles lives on a CHAPTER page: `<option … chapter-N>Chapter N - Title</option>`
  — no `value="chapter-N"`, the URL is in `data-redirect`. Fetch chapter 1
  once, dedupe with `setdefault` (it repeats across several selects).
- `<h1 id="chapter-heading">` is only "Book Title - Chapter N" — reject
  that shape, use the TOC.
- After adding title recovery to an already-scraped book, the resume guard
  only re-fetches BARE `# Chapter N` headers, so files still carrying the
  book-prefixed H1 look finished forever. Re-head them from the TOC rather
  than re-downloading.

## wuxiaworld.site — MADARA with an AJAX-only chapter list

Same theme family, but the series page carries NO server-side chapter list
at all — only the series URL, the chapter-1 link, and the latest-chapter
link. `?novel-paged=N` re-serves page 1, and
`admin-ajax.php?action=manga_get_chapters&manga=<id>` answers 400 even
with the page's own manga id and cookies. Do not burn time on the AJAX
route: walk next-links from chapter-1 — the walk IS the TOC.

    STORY:  <div class="reading-content"> … cut at
            <div class="entry-header footer">  (chapter nav pager)
    TITLE:  <title> as `Book - Chapter N - Real Title - WuxiaWorld` — strip
            the book prefix and trailing host, keep the remainder.
            (The `<h1>` is book-plus-number only; reject it.)
    NEXT:   last `/chapter-/` link on the page that is not the current URL;
            the novel index URL (no `/chapter-/`) ends the walk.

- Key files AND the resume guard on the full URL slug; record each step's
  next URL in a sidecar (`.<slug>.url`) so skipped files still advance
  the walk.
- Gate the walk's end against the series page's latest-chapter link
  (seen: `chapter-587-end/`): the final file's slug must match it, or the
  walk stopped early.
- Suffixed end slugs (`chapter-587-end`) are ordinary steps, not parts —
  file them verbatim under their full slug.
- Check the series page's tag links for machine-translation markers
  (`/tag/…-mtl/`, `…-machine-translated-novel/`) before the run: note an
  MTL tag in the catalog entry and spot-check mid-book chapters, not
  just ch1.
- Untitled chapters are common (98 of 587, in contiguous blocks).
  `<title>` with no title segment means genuinely untitled — confirm by
  sampling live titles across the ranges, keep bare `# Chapter N`, never
  ship the book-prefixed shape. Tolerate bracket tags between number and
  dash (`Chapter 587 [END] - Happy Ending` → `Happy Ending`).
- A graft onto this host takes the walker's bare `chapter-N.md` filename.
- A 200 page with zero story paragraphs is an empty stub, not a chapter —
  gate gaps on parse success (reading-content present and non-empty),
  never on the status code. Confirm the site's own nav skips the number,
  then source it from a mirror under the standard graft rule.
- Export the sidecar chain to `out/chapter_urls.txt` when the walk
  finishes, so future URL-set diffs have something to diff against.
