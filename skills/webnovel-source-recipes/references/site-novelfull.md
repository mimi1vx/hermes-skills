# novelfull.com (+ readnovelfull.com mirror)

    TOC    /<slug>.html?page=N     (N=1..64 on a 3k-chapter book; page 65 → 404)
        STORY:  <div id="chapter-content" class="chapter-c">
        ADS:    <iframe src="//ad.a-ads.com/…">  nested INSIDE the content div

    Scope every TOC count to `#list-chapter` (cut at `pagination`); the page
    also carries a "latest chapters" shortcut of ~5 links, so whole-page
    greps overcount (55 raw for 50 real on page 1, 8 for 3 on the last page)
    and make the shortcut look like TOC content. The pagination block's
    `Last »` anchor names the final page number — read it instead of guessing
    where the walk ends.

## Closing the content div

Close by NESTING COUNT, not by searching for the next marker. The ad iframes
are real `<div>` descendants, so a "cut at the next `<hr>` / sibling div"
approach either truncates the story or runs into the site footer:

```python
i = page.find('<div id="chapter-content"'); j = page.find('>', i) + 1
depth, k = 1, j
while depth and k < len(page):
    nd, cd = page.find('<div', k), page.find('</div>', k)
    if cd == -1: break
    if nd != -1 and nd < cd: depth += 1; k = nd + 4
    else:        depth -= 1; k = cd + 6
seg = page[j:k - 6]                 # then drop <iframe>…</iframe>
```

## The four TOC href shapes

The TOC contains FOUR href shapes in the same listing, and the boundary
between the number and the slug is unreliable in both directions:

    /<slug>/chapter-63.html                          bare, no slug        x66
    /<slug>/chapter-1-mt-yellows-true-monarch.html   dash + slug      x3097
    /<slug>/chapter-71tearing-down-a-building.html   NO dash + slug      x1
    /<slug>/chapter-2865(no-dash).html               dash + slug w/ parens

Make the whole slug segment optional AND capture the full href verbatim:

```python
CHAP_LINK = re.compile(rf'href="(/{re.escape(SLUG)}/chapter-(\d+)(?:-?[^"]+)?\.html)"')
```

Each half is load-bearing — getting either wrong reads as a site gap:

- A mandatory slug group drops all bare-number links; when every link on a
  page is bare, an out-of-spec pattern matches nothing.
- Requiring a dash before the slug drops the no-dash shapes.
- Never rebuild the path from a dash/space-swapped display title — slugs
  contain parens and doubled dashes, so reconstruction 404s even though
  every component came from the TOC. Store the href, use it as-is.
- A hand-audit with a different regex than the scraper is a false gap
  report; always audit with the scraper's exact pattern, or run `toc()`.

Test the pattern against several pages, not page 1: malformed links cluster
mid-book (ch63-66, ch641+); page 1 shows no difference while the full walk
loses them. Diff old vs new link counts on pages 1, 2, 13 and 58.

## Title recovery shapes on this host

- The chapter-page `<h1>` is the book title — reject it. Recover the title
  from the body heading line (first non-empty `<p>` matching
  `Chapter N: Title`, colon separator accepted), promoted to the header
  and dropped from the body. Fall back to the `<title>` tag only when the
  body carries no heading. Trust body for title, URL for ordering.
- Translate credits glued into the heading on the same line
  (`Chapter 444: ConfessionTranslator: Atlas Studios…`) miss the
  line-anchor guard; scrub with
  `re.sub(r"(translator|editor)\s*:.*$", "", title, flags=re.I).strip()`
  on the recovered title and the paragraph text.
- A doubled number can glue dialogue into the header
  (`Chapter 42: Chapter 42"Dialogue…"`) — split at the dialogue open,
  restore the dialogue as body line 1, byte-verify against the live page.
- A header reading `# Up - Chapter N` carries no title — re-head bare.
- Numberless `# Title` headers: normalize to `# Chapter N: Title` with N
  from the filename; assert bodies byte-identical apart from the header.
- A heading repeated as the first paragraph is furniture — drop leading
  paragraphs equal to (or a suffix of) the title, repeatedly. Credits
  before the heading: strip furniture first, then match; credits after
  the heading: strip a second time, skipping blank `<p>`s — an empty
  paragraph between heading and credit stops a head-position loop.
- Drop-cap first letter split across elements (`hapter 56: Real Title` as
  body line 1): reconstruct from raw HTML, promote the title part, never
  promote the truncated text verbatim.
- Heading shape changes between books in the same family (sequel drops
  the `Chapter` prefix: bare `N Title`). Handle both, and guard the
  bare-number form so a sentence beginning with a year is not swallowed:

      CHAPTER_HEAD = re.compile(r"^\s*Chapter\s+(\d+)\s*[:.\-–]?\s*(.*)$", re.I)
      NUM_HEAD     = re.compile(r"^(\d{1,4})\s+(\S.*)$")

- The printed chapter number drifts from the URL number (from ~ch2962,
  URL `chapter-2962` serves "Chapter 2960", drift growing) — concatenating
  produced `# Chapter 2962: Chapter 2960: …` across 206 chapters. Find
  every instance with `header.count('Chapter') > 1`.
- A duplicate-listing TOC can report success with all links present while
  enumerating only the first ~20 chapters per page — print the per-page
  range (`ch[0]..ch[-1]`) and verify the last page tops out at max.
- Uploader residue arrives as lone fragment paragraphs (sentence shard,
  non-Latin shard, split-word pair) mid-prose with continuous neighbours:
  confirm against the live page, read both seams without it, drop the
  exact paragraph, sweep every file for short non-Latin lines. A non-Latin
  lookalike glued inside an English word repairs to the Latin spelling
  instead of dropping.

## Scraper structure

- Wrap the end-of-walk page, or one uncaught `HTTPError` aborts the run
  before a single chapter is written.
- Give the scraper a `configure(slug)` setting module globals, so a
  verification script imports the real `toc()` instead of re-typing the
  regex — a second copy of the pattern is exactly what drifts.
- Recover dropped parts by importing the scraper module and looping the
  missing URLs through `s.parse(s.get(url))`, writing in the scraper's own
  filename convention so sort keys and packaging pick them up untouched.

---

## readnovelfull.com — same-translation mirror, AJAX chapter archive

Different markup despite the name. The series page lists only ~31 links
(first 30 + latest shortcut) and `?page=N` re-serves the same set — the
full TOC rides behind `/ajax/chapter-archive?novelId=<id>`, `<id>` from the
series page's `novel-id="<id>"` attribute. Chapter slugs carry `-v1`
suffixes; store hrefs verbatim, never rebuild from titles.

    STORY: bare `<p>…</p>` sequences (`<br>`-separated) — first paragraph
           is a translator-credit line, last is an empty `<p>`; drop both.
    TITLE:  `<title>` as `Read <Book> Chapter <N> - <Title> online free - …`.

Before grafting from here, paragraph-diff one chapter against the shelf
copy (head and tail identical = same translation); then the standard
graft rule applies (both seams, zero 10-gram overlap).

**Junk hits on this site are almost all legitimate.** Measured false
positives: "copyright" (a skill named in the story), "reply to"
(dialogue), a wikipedia URL inside a `[TL: …]` note, "monthly pass" /
"subscribe" — characters discussing web novels ON PAGE. Also fullwidth
`＊＊＊＊＊` scene dividers, a skill name in literal angle brackets (not
markup), and balanced `<ul>…</ul>` blocks wrapping background-chatter
dialogue — keep verbatim. Only the ad iframes were real contamination,
plus two rarer kinds, both verified per occurrence:

- Uploader extraction residue: an inline `<segment NNNN ¶>` token glued to
  a paragraph tail — delete the token, keep the sentence.
- CJK in the body splits two ways: kaomoji emoticons (`o(一︿一+)o`) must
  be ASCII-ized (`o(-^-+)o`) because the PDF font has no such glyphs, but
  an untranslated CJK prose line stays verbatim — translating it invents
  text. Determine the font's missing set by querying its cmap
  (`fontTools`: `TTFont(path).getBestCmap()`), never by reading build
  warnings (they truncate); fix exactly the missing set with 1:1 shape
  mappings, re-query until zero remain. Note it in the catalog.
