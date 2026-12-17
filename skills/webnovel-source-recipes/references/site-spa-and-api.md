# SPA and API sites — flight payloads, REST, Inertia, Cloudflare

## Next.js SPA sites — read the FLIGHT PAYLOAD, not the JS bundle

NovelShelf and similar Next.js reader sites return 200 with the chapter
list and full text already in the HTML, but triple-escaped inside
`self.__next_f` flight chunks. Do NOT hunt for a REST API: the story is
in the page.

```python
s = open(page, encoding="utf-8").read()
# Flight payloads are escaped up to 3x: \\\" , \\u003c , \\n
# strip in that order, then take the content-inner div
t = s.replace('\\\\u003c', '<').replace('\\u003c', '<')
# fix paragraphs and headings
t = t.replace('\\\\u003e', '>').replace('\\u003e', '>')
t = t.replace('\\\\\\\\\"', '"').replace('\\\"', '"')  # quotes last
i = t.find('content-inner')
end = t.find('INFOLINKS_OFF')  # infolinks marker, page-specific
# or locate the second flight chunk 'N:[...' or '</div>' followed by 'N:'
seg = t[i:end]
```

- Search the FLIGHT PAGE for the embedded title metadata before trusting
  a scraped one: `"chapter":{"id":N,"order":N+1,"title":"C.N+1 - Title"}`
  confirms both title and order in one grep on the raw page.
- `order` may lag `id` by one (`order:1302, title:C.1303`) — the URL id is
  NOT the chapter number on this site. Derive numbering from `order`.
- Verify continuity at the seam before writing the file: last paragraph
  of chN must flow into first of chN+1. A mismatch means you grabbed the
  wrong chapter, not that the text is corrupted.
- Paragraph-separating `<br>` tags carry content: the body is
  `<p>...</p><br><p>...</p>`. Split on `</p>` and discard `<br>` blocks.
- The heading line repeats as the first paragraph (`Chapter 1303 Coming
  to Life` precedes the story) — drop it before writing.

## botitranslation.com — SPA over a public REST API

The series page is a JS shell. Find the endpoints from the bundle:

```bash
curl -s "$URL" | grep -o 'src="/assets/[^"]*\.js"'      # entry bundles
grep -o 'baseURL[^,;}]\{0,80\}' bundle.js
grep -o '`[^`]\{3,80\}`' bundle.js | grep -iE 'api|book|chapter'
```

    base  https://api.mystorywave.com/story-wave-backend/api/
    GET   v1/content/books/{id}            (id = numeric prefix of /book/<id>-<slug>)
    GET   v1/content/books/{id}/firstChapter
    GET   v1/content/chapters/page?bookId=&pageNumber=&pageSize=&sortDirection=
    GET   v1/content/chapters/{id}            -> full text (`content` HTML:
          `<p><span style="font-weight: 400;">` paragraphs with `<br/>`
          line breaks *inside* paragraphs — split on `<br/>` or paired
          lines fuse into one)
    headers: site-domain: <hostname>, lang: en   (both required)

Probe the API origin directly with curl before fighting any browser
challenge: Cloudflare fronts www.botitranslation.com (JS challenge that
never clears headless) while the api host answers plain requests carrying
the two headers — the challenge is on the shell, not the data.

`authorNote` is a separate field — author notes are not inline in
`content`, so no cleanup pass is needed. Check the TOC's `tier` field,
not just `paywallStatus`: a chapter can read `free` and still be locked.

Drive the TOC walk off `totalCount`/`totalPages` and the returned list
length, not the echoed `pageSize` — the response echoes a constant
regardless of the requested size while the list itself honors it.

Key files, ordering, and resume on `chapterOrder`; keep titles verbatim:
the title's own number drifts from `chapterOrder` increasingly down-book,
so combining both doubles every header.

Locked (`tier > 0`) chapters answer 200 with ~1000-char mid-text teasers
leading with `...` — record them as gaps in `.locked.tsv` and never write
teaser files; the free prefix still packages as a complete partial book
with the paywalled tail noted in the catalog. Reusable scraper
`scrape_boti.py` at the books tree root implements this whole recipe.

## brightnovels.com — Laravel/Inertia, story inside `data-page` JSON

Every page is a shell: `<title inertia>Bright Novels</title>`, no story
markup. The series object, the TOC, and the chapter body all ride in the
escaped JSON of `<div id="app" data-page="...">` (`html.unescape`, then
the next literal `"` ends the attribute — the payload contains no literal
quotes). Parse it once per chapter page:

```python
props = json.loads(html.unescape(payload))["props"]
# props["component"] is "Chapter/Show" or "Series/Show"
series = props["series"]            # id, title, slug
ch = props["chapter"]               # title (may be null), slug, number, content HTML
toc = props["allChapters"]          # FULL TOC: [{id, slug, name, number}]
```

    TOC:    chapter 1's `allChapters` — the complete list, no walk needed
    CHAPTER:/series/<series-slug>/<chapter-slug>  (slug is the bare number)
    STORY:  `chapter.content` HTML — one `<span style="font-weight: 400">`
            per paragraph, `\r\n\r\n&nbsp;` between them, `<h1>` title echo first
    TITLE:  `chapter.title`, null on untitled chapters — keep bare `# Chapter N`

- Confirm the series with the escaped grep before writing any parser. A
  plain-text grep for `totalChapters` matches nothing — the payload is
  HTML-escaped, so grep the escaped form (`totalChapters&quot;:`) or
  unescape first.
- The chapter page IS the TOC. Fetch chapter 1 once: its `allChapters`
  carries every entry (1,280 on the first book), while the dedicated
  `/series/<slug>/chapters` JSON endpoint caps at 1,000 and silently
  drops the head of the book. When any list endpoint returns a round
  number, cross-check it against the embedded payload before concluding
  the book is short.
- The tab endpoints still report the true count. `/series/<slug>/chapters/free`
  returns the same capped 1,000-entry list but carries a `total` field —
  read `total` as the independent size gate.
- A missing chapter returns 200 with the SERIES page, not a 404. The
  fallback body is byte-identical in size to `/series/<slug>` and parses
  as `Series/Show` with no `chapter` key. Gate gaps on the `component`
  field (or the missing key), never on the status code.
- Drop the `<h1>` title echo before writing: the content opens with
  `Chapter N: Title` as its first block. Match case-insensitively against
  the recovered header (and the bare form) and pop it.
- Lock fields ride along: each entry carries `is_premium` and `price`;
  confirm `premium/chapters` totals zero before assuming the whole book
  is fetchable.
- Count duplicate numbers in `allChapters` before the run. Split chapters
  share one number under different slugs (`307-1`, `307-2`, both 307), so
  `len(toc)` exceeds the unique-number count by exactly the part surplus.
  Key on the full slug; store parts as `chapter-0307-2.md` with a
  `(Part N)` header stamp, confirm continuity at BOTH seams.
- Some chapters are plain text, not span-wrapped: a tag-scoped parser
  reads those as 2 "paragraphs" (title echo + one giant block). Split text
  nodes on blank lines (`re.split(r"\r?\n\s*\r?\n", data)`) inside the
  parser itself, and refuse to write any chapter under ~3 paragraphs.

## novellunar.com — Next.js behind Cloudflare; cleared browser only

    TOC:    /novel/<slug> shows 1–50 of N with a numbered pager; chapter
            bodies carry no usable pagination — enumerate 1..N directly
            off /novel/<slug>/chapter/<N>
    STORY:  <article> innerText (spans; paragraphs separated by blank lines)
    TITLE:  <title> in two shapes: `… Chapter N: Name: Chapter N: Name - Read Free …`
            or `… Chapter N Name: Chapter N Name - …`

- curl 403s even with a browser UA — the clearance cookie is httpOnly in
  the browser profile. Clear the Turnstile once in the real browser
  (click the Verify-you-are-human checkbox inside the challenge iframe),
  then do ALL fetching as in-page `fetch()` off the cleared session —
  never drop back to curl for transport.
- Fan chapter ranges out to parallel workers sharing the cleared session:
  fetch-only loops, no navigation, ~10 chapters per call, persist each
  batch to disk before the next call so a spillover loses at most one
  batch; assemble afterwards.
- Detect fallback titles by the `Read Free` suffix, not the absence of
  the word Chapter. Parse the fallback shape with
  `Chapter\s+\d+\s*:?\s*(.+?)\s*:\s*Chapter\s+\d+`, and html-unescape
  both titles and bodies.

## shanghaifantasy.com — WordPress REST TOC, story in `div.contenta`

    TOC:    /wp-json/fiction/v1/chapters?category=<cat>&order=asc&page=N&per_page=50
            (cat id from `data-cat` on `#chapterList`; gate completeness
            on X-WP-Total / X-WP-TotalPages headers, not the page count)
    STORY:  <div class="contenta ..."> with plain `<p>` children — anchor
            the container and cut at the comments/nav markers
    CHAPTER:/<series-slug>-chapter-<N>/  (site-rooted, no /series/ prefix)

- Read `locked` before fetching. Each TOC entry carries `locked`
  (+`price`); locked chapters return teasers. Only a zero count means
  the whole book is fetchable.
- Read the series page's own counters before hunting gaps: `Total
  Chapters` and `Translated Chapters` are the translator's completeness
  claim, independent of the scrape. When both agree with the TOC unique
  count, missing numbers are the site's own numbering; when `Translated`
  lags `Total`, the tail is genuinely untranslated.
- API titles are bare numbers (`Chapter 85`) — the real title lives ONLY
  in the chapter body, second paragraph, as `Chapter N: Title`. Promote
  it to the header and drop it from the body; never ship the API title.
- Template furniture rides inside the container. Strip in this order:
  the leading rating plea (`Please give the novel a rating…`), the
  donation plea plus any ko-fi.com URL line, a trailing bare `Next` nav
  bleed, and the translator sign-off (`[Translator]` line plus bio
  line). Keep every match line-anchored — only paragraph-initial or
  paragraph-final position marks these as furniture rather than prose.
