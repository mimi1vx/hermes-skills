---
name: webnovel-scrape-pack
description: Scrape a full web novel series into epub, pdf and txt.
version: 1.0.0
author: hermes
license: MIT
metadata:
  hermes:
    tags: [webnovel, scraping, epub, pdf, packaging]
    related_skills: [grounded-citations]
---

# Scraping a full web serial into a book

## When to Use

- The user asks to scrape, download, or "get" a whole web novel / web serial
  (or one series from a chapter-index site) as a readable file.
- The deliverable should be a book: epub, pdf, or one combined text file.
- The user added a book manually (dropped-in epub/dir) and asks to check the
  library and update the wiki catalog — catalog-only, no scrape.
- Not for a single page fetch, and not for sites behind a paywall or login.

Goal: get every chapter of a serial as clean per-chapter markdown, then package
to txt + epub + pdf. ~1100 chapters takes ~10 min.

## The lesson that matters

**Scope extraction to the story container, never to "all `<p>` tags".**
On nobadnovel.com the page contains the story, 2-4 "related novels" teaser
blocks (gray previews), a footer copyright, and nav — all inside or near the
same content div. Grepping every `<p>` yields ~30% junk: the final chapter of
a book reads as ad copy for another series.

Fix: match the story paragraph class only — `<p class="mb-4 para">`. Inspect
the raw HTML first and confirm the classes are cleanly separated:

    grep -o '<p class="[^"]*"' page.html | sort | uniq -c
    # 79  <p class="mb-4 para">                           <- story
    #  4  <p class="text-sm text-gray-500 line-clamp-2">  <- teasers
    #  1  <p class="astro-DF3T5UYH">                      <- footer copyright

Keep a fallback to all `<p>` if the class is ever renamed, but verify the
fallback isn't firing (count of matched paragraphs should be non-zero and the
per-chapter word count should look stable across chapters).

## Verification that actually catches contamination

A count check (`grep -ci Copyright <site>`) proves nothing about the body text.
The word-count and junk-string checks also pass while real markup leaks through.
Sweep these classes explicitly, over the built epub/txt as well as the chapter
files:

- **Site-injected pseudo-HTML tags.** akknovel wraps proper nouns in
  `<glossary_translation>Chloe</glossary_translation>` to drive a hover
  glossary — 61 pairs in one chapter of 334. Markup, not text, and it renders
  as literal tags in every output format. A generic tag census
  (`grep -o '<[a-zA-Z_][\w:.-]*' | sort | uniq -c`) finds them; no keyword list
  would. The duplicated variant matters: some uploads wrap a CJK
  sound-effect/exclamation in `<m i='7'>…</m>` and then repeat the same text
  untagged immediately after (`<m i='24'>噗!</m>噗!The attacks…`), so
  tag-stripping alone ships the phrase twice, once in CJK. Repair to ONE copy
  — prefer the English reading the paragraph already carries nearby, else a
  plain transliteration of the sound (`噗!` → `Pfft!`) — and confirm the
  shape on the live page before editing.
- **The site's own emphasis markup.** `[** ... **]` around bracketed
  livestream barrage lines (8 in one chapter). Only the `**` reveals it — the
  brackets around it are legitimate story formatting.
- **Censored profanity is NOT emphasis markup.** akknovel censors swears as
  `f***ing` and `Bull****` — runs of asterisks with word characters around
  them. Any markup stripper must mask these FIRST: `**...**` with content
  between the delimiters cannot match an all-asterisk run, but a naive
  `replace('**', '')` turns `Bull****` into `Bull` and silently uncensors the
  book with no visible error. Unit-test the stripper on `Bull****`,
  `f***ing`, `**bold**`, `**[thought]**`, `**「dialogue」**` before trusting it,
  and report censored-word counts before AND after as proof they survived.
- **`**` counts must exclude censored words** or a clean book looks dirty: 2
  residual hits on a fully-cleaned book were exactly the two censored swears.
**Titles that exist only in the TOC.** The chapter page `<h1>`/`<title>` is
just "Book Name Chapter N" — no title at all — but the SERIES INDEX renders
`<span class="inline-block mr-3">Ch.53</span>Two Armies at War`. All 334
headers came out bare `# Chapter N`. Parse titles off the index page, and
expect its anchor text to vary per row: the last chapter is wrapped in the
site's own `Last chapter: &nbsp; Ch.334&nbsp; Final Chapter`, so the `Ch.N`
marker must be stripped at any position or the header reads `Chapter 334 Last
chapter: Ch.334 Final Chapter`. Print the raw inner HTML per row before
trusting a strip-tags parser.

- **A numeric "title" is a placeholder, not a title, and so is the site name.** Some uploads leave the TOC
  title field empty, so the index renders the chapter number as the title —
  `Ch.24` -> `Three-in-One` but `Ch.2` -> `02`, `Ch.95` -> `95`. On one book 94 of
  104 chapters came back numeric-only. Writing those into headers produces
  `# Chapter 2 02`, which is worse than a bare `# Chapter 2`. Strip any title
  that is only digits/dots after recovery and keep the bare header — unless
  stripping leaves nothing: a dots-only source title (`......`, no number)
  stays verbatim, since an empty header says less than the source's own
  placeholder; report the
  count so a genuinely untitled book is visible rather than silently mangled.
  The same applies when the only recovered "title" is the SITE's name: pages
  with no on-page heading reduce a `Book - Chapter N - Site` `<title>` to the
  bare site string, stamping dozens of chapters `# WuxiaWorld`. Reject any
  recovered title equal to the site name and keep the bare `# Chapter N`
  header. Check this before assuming a title-recovery step failed — dump the
  parsed titles and see whether the SOURCE has them.

- **Fill gapless arc continuations deterministically before generating.**
  Untitled chapters sitting between same-arc anchors whose part numbers are
  gapless need no LLM: prev `Testing And Trial, Part XXI` + next `Part XXIII`
  makes the middle chapter `Part XXII` with certainty, and the same holds for
  any run where the trailing anchor's part number equals leading part +
  run-length + 1. Only runs containing an arc transition (the trailing anchor
  starts a new arc or its part number does not continue the sequence) need
  content reads or generation — binary-search those runs by spot-reading
  heads/tails for the topic shift rather than generating every chapter blind.

Run `scripts/clean_chapters.py` in dry-run mode and a pattern sweep over the
chapter files before shipping; then re-check the packaged formats.

Findings that only a pattern sweep surfaces, all from real runs:

- **Site furniture**: `————` separator paragraphs (388 in one book), plus
  ASCII `------` variants. Check both dash styles.
- **MTL translator notes**: `ps: it takes twenty minutes to check for typos.`
  (168). Two were never translated from Chinese — scan for CJK residue too.
- **Translator live-reaction paragraphs are furniture, gloss notes are not.**
  Some uploads interleave full-paragraph translator commentary (`TL: ...` — or
  `TN: ...`, the same furniture under another prefix — with emoji reactions
  to the scene) across hundreds of chapters — drop them as line-anchored
  `^(TL|TN):` paragraph-starts, never a substring match, and
  count before/after. The same voice also appears WITHOUT any prefix:
  posting-schedule `^Note:` paragraphs, goal/promo notices, and bare
  plot-speculation or first-person (`I`/`we`/giggling) reactions. Sweep those
  with an exact-substring DROP list — one entry per distinct paragraph shape.
  Assert every entry occurs on the first run (a miss is a transcription error
  in the list), then downgrade misses to a printed warning so reruns stay
  idempotent: already-dropped strings must not fail the script. Inline
  `[TL: ...]` term glosses stay: they annotate
  CJK/hanja terms and are often the only reading the book gives. `E/N:`
  editor notes stay under the same gloss rule — even when a promo sentence
  or recommendation rides along in the same paragraph, only the emoji
  strips in the PDF and the note ships intact.
- **Author end-of-chapter notes**: monthly-pass begging (84), plus a closing
  sign-off block that may carry no marker at all — ch2139's farewell ran from
  its 85th paragraph to the end. Prefer a `(End of the book)` marker or a run
  of >=2 sign-off lines at the TAIL; `Thanks!` and `Happy New Year!` also occur
  as ordinary dialogue, so a global regex eats story text.
- **Tail furniture stacks.** An author `PS:` line can be followed by a
  separate promo/aside paragraph (a WeChat/social-handle announcement) that
  the cleaner never sees, because it matches no rule. After any tail drop,
  re-read the chapter's new last paragraphs and sweep them again before
  packaging — dropping the `PS:` line is not proof the tail is story.
- **Lone-paragraph uploader residue.** Some uploads interrupt mid-prose with a
  junk paragraph in its own `<p>` — a sentence fragment, letter salad split
  across two paragraphs, or a non-Latin token. The neighbors read continuous
  without it. Confirm each candidate against the live page (this class is the
  site's own markup, not a scraper bug), drop the exact paragraph string —
  never a regex — and re-check both seams.
- **Never put the NCX in the EPUB spine.** `book.spine = ["ncx", "nav"]`
  looks natural in ebooklib but emits `<itemref idref="ncx"/>`, which is
  invalid EPUB3 (spine entries must all be content documents) -- strict
  readers reject the whole file while lenient ones silently accept it, so
  the defect hides until someone's app refuses to open the book. Spine is
  `["nav"] + items`; the `toc="ncx"` attribute on `<spine>` stays, it is
  the itemref that is illegal. Fixed across all 40 `package_book.py`
  copies plus a surgical spine-only rewrite of every shipped epub
  (`_tools/fix_epub_spine.py`), since rebuilding would also have been
  fine but the spine edit keeps all content bytes identical.
- **A non-Latin sweep finds the residue class that word counts miss.** Run a
  non-Latin-script character sweep — `grep -rlP` over the CJK (4e00-9fff), hangul
  syllables (ac00-d7a3), jamo (3131-318e), Cyrillic (0400-04FF), Kannada
  (0c80-0cff), Thai (0e00-0e7f), halfwidth forms (ff61-ff9f), Yi (a000-a48f),
  and above-BMP pictographs in `out/*.md` — to surface lone
  Cyrillic/CJK/Bengali fragments plus Korean jamo (U+3131–U+318E — chat slang
  like `ㅇㅈ` in comment threads hides outside the CJK/Cyrillic ranges),
  composed hangul syllables (a TL slang gloss `꿀 빨다` hid outside the CJK/jamo
  ranges on a later run), and kaomoji built from non-CJK scripts (`ಠ_ಠ`,
  `(๑°⌓°๑)`, `(｡ŏ_ŏ)`, `(꒪⌓꒪)`, `🎵` — Kannada, Thai, halfwidth, Yi, and
  emoji codepoints a CJK/Cyrillic-only sweep never sees); legitimate hits (an
  untranslated prose line, kaomoji, CJK brackets) stay verbatim while residue
  drops. One sweep found 8 fragments plus 1 repair across 765 chapters of an
  otherwise all-zeros book. When the PDF build warns of missing glyphs,
  enumerate the full set from the font's own cmap (`fontTools`), never from
  the warning text — warnings truncate (`…and N others`) and hide the rest.
- **A homoglyph inside an English word is a repair, not a deletion.** A
  Cyrillic letter inside an otherwise English word reads as a one-letter
  typo — replace the codepoint in place and keep the paragraph, since the
  word is story text.
- **Sweep the current book, not the last one.** A copy-pasted sweep path
  silently reports all-zeros against the previous book's directory while the
  real residue ships. Echo the swept directory and its file count in the same
  command — and treat the PDF build's missing-glyph warnings as the backstop
  sweep, since headers and body render there together.
- **A drop-cap letter outside the story `<p>` beheads the title card.** When
  the heading's first letter is styled separately, the body opens with a
  `hapter N: ...` line under a bare `# Chapter N` header. Confirm the shape
  in the live HTML, reconstruct the title from the card line, promote it to
  the header, and drop the line.
- **Anti-piracy watermarks hidden in Unicode math script**: the site appends
  `𝒻𝒓𝒆𝒆𝒘𝒆𝒃𝓃𝒐𝒗𝒆𝓁.𝒸𝑜𝓂` to the END of ~1,100 paragraphs in MIXED font styles. A
  grep for `freewebnovel` never sees it and the whole-domain string never
  appears as a contiguous run. Two consequences:
  - Normalise per character (NFKC) and keep a 1:1 index back to the original.
    Whole-string NFKC is unsafe: 1,120 paragraphs change length under it, so
    offsets into the normalised text don't address the original.
  - Every codepoint inside a watermark must be in the mapping class. U+0212F
    (SCRIPT SMALL E) and U+02134 (SCRIPT SMALL O) sit in LETTERLIKE SYMBOLS,
    not the Mathematical Alphanumeric block — omitting them silently left 254
    chapters stamped. Guard the pattern and re-run the scan until the count is
    zero; a partial pass looks identical to a clean book.
  - Guard removal on "the reassembled letters spell a known domain", so real
    math in a xianxia novel survives. Test against paragraphs harvested from
    the book that contain math but no watermark: 0/75 collateral on the last run.
  - The same guard covers the OTHER obfuscation families: parens/spaces/
    homoglyph variants (`freew(e)bnovel.(c)om`, `freewe bnovel.com`,
    `direction. freewebnovel.cσ๓`, `freeweɓnøvel.com`) and per-chapter UNIQUE
    tokens (one book stamped ~400 chapters each with a different RANOBES
    spelling — `℞âŊoBЕS`, `ṙÄNȰβΕs`, `ꞦáNÓВΕṥ` — so no keyword list ever
    completes). De-obfuscate each paragraph (homoglyph map + NFD diacritic
    strip + drop parens/whitespace, keeping an index map back to the
    original), then remove only spans whose reassembled text spells the known
    signature. Whole-line template stamps (`Follow current novels on X`,
    `This chapter is updated by X`, ...) drop as paragraphs; inline appends
    keep the story and lose the token. Re-scan until the count is zero — the
    palette keeps growing (Greek/Cyrillic/Runic/Gothic lookalikes, macron
    vowels, enclosed alphanumerics), so a partial pass looks identical to a
    clean book. Anchor the search LOOSELY (any paragraph-final token) and
    guard STRICTLY (exact signature match after normalization) — the guard,
    not the anchor, is what keeps story text safe.
  - The palette now includes non-letter scripts: Gujarati digits for `o`
    (`freewebn૦νeƖ.com`, `ƒreewebn૦vel.com` — U+0AE6 is a digit, so NFKC
    never touches it and MATH_CHAR never matches it), the domain with the
    dot dropped (`freewebnoѵeƖ com`), and doubled domains
    (`NovelFull.cominnread.com`). Extend the homoglyph map per find
    (ƒ→f, ૦→o, ν/ѵ→v, Ɩ→l) and match the signature dot-optional. These hide
    from every cleaner built before them: one run's `clean_chapters.py`
    reported all-zeros while 185 hits shipped into all three formats —
    only a normalizing re-scan of the CHAPTER files caught it. Translators'
    real-life asides (`Hopping on a plane in 12 hours! ... 🙂`) ride in the
    same paragraphs as story text on some uploads; they drop as exact-match
    furniture like any promo line.

- **Sweep for duplicated text, not just junk, before calling a book clean.** Repeated paragraphs or sentences — usually at chapter tails — are a reader-visible defect class no junk-string check catches. Run five checks over `out/*.md`, then re-run the first over the packaged txt/epub: consecutive identical paragraphs (above ~60 chars so dividers never match), identical paragraphs anywhere inside one chapter, repeated sentences inside one paragraph (split on sentence ends, compare normalized), tail-of-N vs head-of-N+1 overlap, and repeated 8-word n-grams inside a paragraph. Two systematic false positives stay: deliberate rhetorical repetition (the same clause twice for emphasis is story voice) and a chapter opening by restating the previous chapter's closing line (the source's own recap style). Judge each hit in context and only touch extraction or packaging artifacts.
  Verify each surviving hit against the live page first: a repetition
  present in the source HTML (a doubled announcement line, a repeated punch
  description) is the source's shape and stays verbatim; only repetitions
  the scrape introduced get deduplicated.

- **A duplication report from a READER is a rendering suspect, not a content defect, until the layers are checked.** Apple Books repeats lines at page turns and drops chapter ends on files whose every paragraph is present exactly once. Before rescraping anything, verify all layers: `out/*.md`, the packaged txt, the epub's xhtml text per chapter, and the OPF spine for duplicate idrefs. If every layer is clean, build a small test epub of the chapters around the reported one with the same packager and have the reader app open it — a clean render proves the file was fine and the glitch is the app (try Scroll layout, force-quit/reopen, reimport); a still-duplicated render means the packaging needs the fix. Never rebuild a whole book on a reader-only symptom.
- **Bare unstyled epubs trigger Apple Books line duplication — ship a minimal stylesheet.** ebooklib emits plain `<p>` with no CSS by default, and Books paginates that shape badly (repeated lines at page turns/chapter ends even though the xhtml holds each paragraph once; confirmed Dec 2026, fixed by restyling). `package_book.py write_epub` now attaches `style.css` (`p{margin:0 0 1em 0;text-align:left;line-height:1.5;} h1{...}`) to every chapter. When rebuilding an older book for this symptom, repackaging from unchanged `out/` files is enough — no rescrape.

**Keep deliberate oddities.** ch1977's `"&...%￥#"` is garbled speech inside a
distorted space — it is the story, not a watermark. Likewise ch1947's "The next
Chapter shall begin anew" follows "The Chapter of three eras has nearly
ended": cultivation-world verse about an era closing. Judge each hit in
context; a blanket delete removes real text. U+FFFD replacement characters are
source mojibake, not a repair task — leave them verbatim and never guess at
the intended character.

**CJK BRACKETS ARE STORY, NOT SITE FURNITURE.** `【...】` (U+3010/3011) marks
internal monologue, system/skill panels and stat readouts — 124 in one book.
Never strip them; they are the convention that makes those passages readable
as thoughts rather than dialogue.

They are also a live trap for the watermark code: `MATH_CHAR` spans
U+3001-U+D7FF, which **contains** U+3010/3011, and both are NFKC-stable. So
they map to themselves harmlessly and `strip_watermark` leaves them alone —
verified: `【System: skill activated】` comes back byte-identical. The removal
stays safe because it is guarded on the reassembled letters spelling a known
domain, not on the character class. Do not "fix" this by narrowing MATH_CHAR
without re-running the full watermark scan: the guard, not the class, is what
keeps real math in a xianxia novel safe.

## Pick the source by testing, not by search results

**Verify what the series actually IS before you assert anything about it.**
Search snippets for a fan sequel read exactly like canon: same author name, a
book number, a "series" name, even a plausible chapter count. One run spent a
full search cycle asserting "book 3 of X, by Author Y, official mirror is Z"
— all three invented from snippets, and the "official mirror" turned out to be a
parked domain for sale. Before writing that sentence or opening a scraper:

- Check an authority that knows the canon — publisher page (webnovel.com),
  Wikipedia, or a novel database — and see whether the series is even listed.
  If it isn't, treat the request as unverified rather than guessing.
- Confirm the number of books from the source, not from a mirror's title slug.
  A slug like `lord-of-mysteries-3-city-of-horror` is a mirror's guess, and the
  rest of the family may not exist there at all (404 on the real index).
- Fanfic, derivative, and copy titles are the common case for popular series.
  Say "this looks like fan work, unverified" and ask for a URL instead of
  inventing an author, a book number, and a host.
- "Domain returns 200" is not "site is alive" — read the <title>; a parked or
  for-sale page returns 200 forever.

Search engines return five or six mirrors of the same serial; most are worse than
the one you want. Fetch chapter 1 from EVERY candidate and compare paragraph
counts and the first/last line of the extracted text before committing to a
3,000-chapter run. Measured on Shadow Slave (2026-10-06), same novel, four
sites:

    freewebnovel.com   57 paras, chapter-start scoping works -> USE
    novgo.net          65 paras, nav header/footer bleeds in
    freewebnovel.net   65 paras, same bleed, and a duplicate chapter listing
    readnovelfull.com  clean prose but no scoping hooks at all
    wuxiadreams.com    100-chapter cap; 91 of 100 <p> are JS/CSS

A site's index page loading 200 is not evidence it is scrapable, and a
"cloudflare" grep is not a reliable block detector — challenge-platform script
tags appear on pages that serve content fine. Judge by extracted paragraphs.

## Sites seen in the wild (as of 2026-10-21)

| host | status | notes |
|------|--------|-------|
| freewebnovel.com | scrapeable | chapter-start scoping works |
| nobadnovel.com | scrapeable | scope to `<p class="mb-4 para">`; no-space `Ch.N` markers |
| akknovel.com | scrapeable | same parser family; censors profanity as `f***ing` |
| readnovelfull.com | scrapeable | story in `<div id="chr-content" class="chr-c">` cut at `<hr class="chr-end">`; full TOC from `/ajax/chapter-archive?novelId=<id>` (the id is `data-novel-id` on the series page); first `<p>` is the heading, second is often a `Translator: X Editor: Y` credit (drop line-anchored); bare `chapter-NNN.html` hrefs are real untitled chapters whose `<title>` carries the number only — file them under a bare `# Chapter N` header, or recover the title from the mirror; `prev_chap`/`next_chap` nav confirms slot integrity |
| novelfull.com | scrapeable | category pages paginate; watch for split-chapter subparts |
| novelcool.com | scrapeable | shares novelfull's chapter numbering and translation — the fallback source for novelfull gaps; exact chapter URLs live in the chapter-page picker's dropdown/nav, which lists chapters the series index omits. If the series-page chapter links point at ad-redirect wrappers (`/go/rds/?data=...`) instead of chapter URLs, the list is unusable — do not unwrap them, use another source |
| dhibooks.com | rate-limited | hard 429s for hours at a time; titles are MTL-variants of the same numbering, but chapter slots can serve wrong content and the translation is a different, cruder MTL pipeline — verify slot integrity and translation family before trusting anything from here |
| lite.wuxiaworld.com | scrapeable | **preferred fallback when novellive.app is walled**: serves clean pages over curl, scope to `<div class="chapter-body" id="chapter-body">` with `<p data-uid>`; TOC lists only the first 100 chapters, so walk next-links from ch1 |
| novellive.app | Cloudflare-walled | curl and headless browser both get the JS challenge; the same novels are usually on lite.wuxiaworld.com |
| konkon.ink | scrapeable | Nuxt SSR: story HTML is inside the `__NUXT_DATA__` JSON payload (devalue index refs — resolve ints via the array), not in `<p>` markup; TOC hrefs are `/read/chapter/<id>/chapter-N-slug`, ch1-10 slugs carry no title (use the content's own subtitle lines); scraper `scrape_konkon.py` kept next to the books. Number by the slug, never by URL id or TOC position — chapters upload out of order (slug `6` on a late id, slug `26` on an early one) and id-ordering silently scrambles the book. When the content opens with its own `Chapter N: Title` line, capture the embedded title and drop the line — concatenating it with the file number doubles every header. A guessed short series slug can 404 (`Novel not found`) while every chapter URL stays live — resolve the true slug from any chapter page's `__NUXT_DATA__` payload (`novel.slug`), never by trimming the title |
| hostednovel.com | scrapeable | server-rendered; story in `<div id="chapter-content">` (close by nesting count), title in `#chapter-title`; chapter URLs `/novel/<slug>/chapter-N` (no slug); TOC paginates `?page=N` at 100/page, but pages are CUMULATIVE (page 2 shows 1–200, not 201–300) — walk until a page yields no new numbers and union them. TOC links can be dead: probe every linked number with a cheap status check first (one book had live 550 beside dead 540/555/559), then scrape only the live set and record the real gaps; chapter URLs that 404 are removed uploads, not a broken URL builder. Liveness probes flap under rapid requests — a no-delay sweep reports live chapters as dead, so probe with a delay between requests and retry 404s with backoff before trusting a dead list. Long chapters split as dot-suffixed parts (`chapter-610.1`, `.2`, sometimes `.3`) with no bare page, or bare + `.2` where the bare page's title ends `(1)` — enumerate every href shape from the TOC, never bare integers alone. Where a bare page coexists with suffixed parts, the bare page is Part 1: header `Chapter N (Part 1)` / `(Part 2)`, and strip the site's own `(1)`/`(2)` title markers, or every header doubles its numbering |
| 18.foxaholic.com | scrapeable (WordPress Madara + Cloudflare) | CF auto-clears in real Safari (may need a Turnstile click) — curl and headless Chromium never pass; TOC renders via AJAX (wait for 150+ links); story in `.reading-content` innerText, which also holds the translator's spin-off promo as its first paragraph — strip it (verify: identical first paragraph in every chapter; absent on some books); titles from `document.title` (`Chapter N: Title - Foxaholic 18`); verify a hand-built URL list by hash against the live TOC. When the Mac is on the LAN, Safari is drivable remotely through the `safari` MCP server (`mcp_servers.safari.url` in config.yaml): `tools/call` with `create_tab`, `evaluate_javascript` (in-page `fetch()` + `DOMParser` batches of ~10 chapters, base64 the result to dodge double-escaping), `get_page_content`. Clearance is session-wide — later navigations AND in-page `fetch()` pass while plain `curl` still 403s. Re-verify the server address before use (the Mac's DHCP lease moves); a 000 curl means the IP moved, not that the server is down. Reusable driver: `scripts/safari_mcp.sh <tool> '<args-json>'` (session init + SSE framing handled, `SAFARI_MCP_URL` override). |
| shanghaifantasy.com | scrapeable | WordPress: series page carries almost no chapter links — read the TOC from the REST API `fiction/v1/chapters?category=<id>&order=asc` (the id is the series page's `data-cat` on `#chapterList`; page with `per_page`, totals in `X-WP-Total`/`X-WP-TotalPages`). Story in `div.contenta` (plain `<p>`, no hooks) with template furniture *inside* the container: a rating plea first, the real title second (`Chapter N: Title` — the only title source, keep it), then story, then donation plea + ko-fi line + `Next`/nav bleed + translator sign-off last; strip positionally, keep `^Translated by` line-anchored sweeps. Split finales share one number (`chapter-500-1`, `chapter-500-2`) — write one file per part, never let the second overwrite the first; per-book scraper `scrape_shf.py` kept next to the book |
| wuxiaworld.site | scrapeable (Madara clone, AJAX-only chapter list) | the chapter list never reaches the HTML — walk next-links from ch1 (the walk IS the TOC, keep `.url` sidecars); stop at a chapter with no Next link or whose next number is not N+1 (a numbering break, not an error — record it); chapter URLs are `/novel/<slug>/chapter-N/` with no slug; headings can carry the number twice (`Chapter 1: Chapter 1. Title, Part I` — peel both prefixes); untitled chapters get bare `# Chapter N`; readnovelfull mirrors the same translations (full TOC via `/ajax/chapter-archive?novelId=`) |
| novellunar.com | scrapeable (Next.js + Cloudflare) | curl 403s; clear Turnstile in Safari (click Verify-you-are-human), then in-page fetch batches off the cleared session — story is `article` innerText, titles from `<title>` in `Chapter N: Title` / `Chapter N Title:` shapes, html-unescape bodies |
| brightnovels.com | scrapeable (Inertia.js SPA) | series page is a shell — TOC is JSON at `/series/<slug>/chapters/free` (`total` + `chapters` array with bare-number slugs; check `is_premium` flags, a free-listed chapter can still be teaser-locked); chapter page `/series/<slug>/<chapterSlug>` carries the story in the `data-page` JSON attr (`props.chapter.content` HTML, first `<p>` echoes the title — drop it, keep `props.chapter.title`); per-book scraper `scrape_bright.py` kept next to the book. Some uploads wrap paragraphs in `<span>` blocks separated by blank lines instead of `<p>` (7 chapters of one book) — fall back to `<span[^>]*>` then to tag-strip + blank-line split, or those chapters report 'no paragraphs extracted' forever. Rate-limits aggressively at 0.5s pace (dozens of HTTP 429s across a full run, roughly every 15th request) — keep the scraper's sleep env-overridable and re-run resume-style at 2-3s to fill the 429 gaps. Empty-page misses on the same run are usually 429-challenge pages, not locks — verify `is_premium` before treating them as locked |
| dreamy-translations.com | scrapeable | TOC on `/novel/<slug>` lists every chapter as `<a chapter-index="N" href="/novel/<slug>/chapter/N">` (no titles); story in `<p class="line">` (only `<em>` nested); titles from the page `<title>` (`Series - Chapter N: Title - Dreamy Translations`); past-the-end chapters answer 200 as a zero-paragraph "Chapter Not Found" shell — treat as missing, never write; per-book scraper `scrape_dreamy.py` kept next to the book |
| wuxia.click | scrapeable (titled TOC as embedded JSON) | the series page embeds the full chapter list as `{"number":N,"title":"..."}` JSON (100 per page, `?page=N`); an entry whose title is just `Chapter N` means that chapter is genuinely untitled at every source, not a parse failure — do not retry it as an error |
| wuxiaworld.eu | scrapeable (clean re-wrap of wuxiaworld.site translations) | series TOC paginates `?page=N` at 100/page with `Chapter N, Title` anchor text covering the full range; chapter pages are `/chapter/<slug>-<N>` with story in `<div class="reader-text" id="chapter-content">` (drop the `Translator:` credit line, a leading 1-2 word title-fragment stub, and the trailing nav para) and the full title in `og:title` (`Chapter N - Title : ...`, which can be LONGER than the wuxiaworld.site heading — prefer it on conflict); carries chapters wuxiaworld.site font-obfuscates, in the same translation (spot-check one shared chapter near-identical before grafting) |

`novellive.app`-hosted titles that were successfully re-sourced from wuxiaworld lite:
The Novel's Extra, A Villain's Will to Survive. Walker + renamer script:
`scrape_ww.py` in the per-book fixer directory (the books tree — see the
`webnovel-library` catalog page for its location).

`discover_max` must probe past the highest linked chapter (3205 here; 3206 404s),
and the series is often still ongoing, so "completed" in a search snippet is not
a chapter count.

## API-backed sites: read the JS bundle before writing a scraper

Some series sites are SPA shells — the series page returns 200 with no chapter
links, and every `<p class=...>` on it is nav furniture. Before concluding
"blocked/unscrapable", check whether the story is already embedded in the
page itself: Inertia/Livewire shells carry full page props in a `data-page`
JSON attribute (inner quotes are HTML-escaped, so scan to the next raw `"`,
then unescape and parse — chapter text usually sits at
`props.chapter.content`), Nuxt in `__NUXT_DATA__`. Only when the payload is
not in the page, fetch the page's `<script type="module">` bundle and grep
for the API paths. On botitranslation.com that took five minutes and replaced
the whole scrape with two clean REST calls.

    curl -s "$URL" | grep -o 'src="/assets/[^"]*\.js"'      # entry bundles
    # then grep the bundles for base URL and endpoints:
    grep -o 'baseURL[^,;}]\{0,80\}' bundle.js
    grep -o '`[^`]\{3,80\}`' bundle.js | grep -iE 'api|book|chapter'

Observed there: base `https://api.mystorywave.com/story-wave-backend/api/`,
paths `v1/content/books/{id}`, `v1/content/books/{id}/firstChapter`,
`v1/content/chapters/page?bookId=&pageNumber=&pageSize=&sortDirection=`,
`v1/content/chapters/{id}` (full text). Two non-obvious required headers:
`site-domain: <hostname>` and `lang: en`. The chapter payload has a separate
`authorNote` field — author notes are NOT inline in `content`, so they need no
cleanup pass.

**A `paywallStatus: free` chapter can still be locked.** The TOC listing
carries a `tier` field; 66 of 501 chapters had `free` + `tier > 0` and returned
only a ~1000-char teaser. Check `tier`, not just `paywallStatus`, or a
"complete" scrape silently drops the last fifth of the book. Those chapters
need purchase — fetch them yourself, then point the packaging scripts at the
local files.

## Generating chapter titles the source doesn't have

Some uploads leave the TOC title field empty, so no title exists anywhere to
recover. Fan out `delegate_task` with one agent per ~10 chapters — unless the
user asked for no delegation/dispatch, in which case generate the titles
directly in-session in small batches instead of fanning out: a fan-out against
an explicit no-dispatch request wastes the session and produces nothing usable.
Each agent
`read_file`s every one of its chapters IN FULL (10 chapters x 2-5k words fits
comfortably) and writes a TSV `<number>\t<title>`. Batches of 10 ran 95 chapters
in ~2 minutes wall clock. Split oversized fan-outs into sequential waves —
`delegate_task` caps concurrent children (ten per call), so twenty-plus batches
go out as successive waves rather than one refused call.

**Give the agents the book's real titles as a style reference** in the prompt —
the four or five the uploader did fill in. Agents working in parallel have no
shared context, so without reference titles the batches drift into different
registers and the TOC reads like three different books.

Verify the merged output before applying. Three defects showed up in one run:

- **Literal `\t` instead of a tab.** One batch wrote `92\tSilver Frost` as
  literal backslash-t characters. `line.split('\t')` then yields one field and
  the titles silently vanish. Count parsed titles vs expected — a shortfall of
  exactly the last batch's size points here. Normalise with
  `raw.replace('\\t', '\t')`.
- **Missing trailing newline** merges the last line of one file into the next
  when you `cat` them, producing a two-field line that parses as garbage.
  Rewrite each file as `'\n'.join(non_empty_lines) + '\n'`.
- **`wc -l` undercounts by one** per file without a trailing newline; 89 lines
  for 95 titles looked like missing data until parsed properly.

Then apply through `apply_titles.py`, which refuses to overwrite a real
source title, rejects numeric placeholders, and rejects duplicate titles across
batches (an agent that loops would otherwise stamp one line 10 times and the
count still reads 10). Legitimate duplicates collide too — independent agents
will title recurring iconic phrases identically. After merging, list
cross-batch duplicates, keep the first occurrence, and hand-retitle the later
ones after reading those chapters; a distinct accurate title beats a bare
header left behind by a dupe rejection.

**Chapters must end up titled — bare `# Chapter N` is a defect, not an
acceptable output.** Recover from every source first (index, headings,
`<title>`, single-word lead lines like `Prologue`), generate for the rest,
hand-name whatever the generator fails after retries, and leave bare only
chapters whose generated title duplicates an earlier one.

**Local-LLM generation (no delegation):** drive a local OpenAI-compatible
endpoint (LM Studio) sequentially or at most 2-way parallel — 6 concurrent
requests stampeded the server into mass failures, and thinking models burn
~1 min of reasoning per 3-word title, so budget ~1 title/min. Shrink excerpts
(~350 head + 100 tail words) to cut thinking time and empty responses; retry
empties with higher temperature before giving up on a chapter. Validate every
response (non-empty, ≤8 words, not numeric, not echoing `Chapter N`) and
append to the TSV immediately with fsync — a stalled pool must never take
finished titles with it.

**Generator and applier must share ONE canonical key function.** A `file_key`
that returns `N` for slugged names but the full basename for bare ones writes
TSV keys the applier never matches — one run applied 50 of 916 titles with
zero errors. Normalize both sides to the same key space (or match on a
candidate set) and assert applied-count equals loaded-count minus rejects
before calling the pass done.

## Madara-theme sites (hiraethtranslation and its many clones)

Mangareader.to / Madara clones serve ~545 KB per chapter page of which ~5 KB is
the novel: ads, sidebar widgets, related-reading carousels, a login modal and a
wpdiscuz comment thread.

    CONTENT = <div class="reading-content"> … <div class="text-left"> STORY
      … <div class="entry-header footer">  <- chapter nav pager = CUT HERE
    ads live in: <div class="code-block"> and bare <ins class="adsbygoogle">

Anchor on `<div class="text-left">` and cut at `entry-header footer`. Three
traps, all of which produce a plausible-looking but wrong result:

- `class="reading-content"` also prefixes `reading-content-wrap` and
  `related-reading-content` (4 ad carousels at the page bottom). A greedy
  capture runs into the comment thread and picks up `Reply`, usernames and
  `1 year ago` as story paragraphs.
- `grep 'chapter-1'` matches `chapter-199`. Match `chapter-\d+/` and sort -V.
- The series index (750 KB) has NO `<option>` rows. The chapter picker with
  all 1,023 titles lives on a CHAPTER page, in
  `<option … chapter-N>Chapter N - Title</option>` — note no `value="chapter-N"`,
  the URL is in `data-redirect`. Fetch chapter 1 once and take every title from
  there; the picker is duplicated across several selects, so dedupe.

The `<h1 id="chapter-heading">` is only "Book Title - Chapter N" — no title.
Reject that form (ends with `Chapter N` after the book name) and fall back to
the TOC. After a title-recovery fix on an already-scraped book, the resume
guard only re-fetches BARE `# Chapter N` headers, so files still carrying the
book-prefixed H1 look finished forever — re-head them from the TOC instead of
re-downloading the book.

## novelfull.com: paginated TOC, three URL shapes, drifting numbering

    body   : div#chapter-content.chapter-c — find the closing tag by NESTING
             COUNT, not by the next `<hr class="chapter-end">` or sibling div.
             Three ad iframes (`//ad.a-ads.com/...`) live INSIDE the container,
             so any "cut at the next marker" heuristic truncates the story.
    TOC    : /<slug>.html?page=N, 64 pages x ~50 for a 3k-chapter book. Page 1
             yields 55 links and looks complete; the highest chapter NUMBER on
             it (3165) is the only tell. Walk until a page errors or is empty —
             and CATCH that error: page 65 is a 404, and an uncaught HTTPError
             in the TOC walk aborts the run with an empty output directory.
             Pages may REPEAT only-known numbers while later pages still hold
             new ones (a 372-chapter block hid behind one all-known page),
             and pagination can CYCLE (pages 39-60 repeat pages 1-21), so stop
             only on an empty page or several consecutive stale pages, never
             on the first no-new page. The index can also simply OMIT upload
             ranges (169 chapters missing from every page) while prev/next
             nav chains through them -- when a solid block is absent from all
             pages, walk prev_chap links backward from a live chapter above
             the hole; the walk IS the TOC (keep `.url` sidecars).
    URL    : three shapes, all real:
               chapter-63.html                         (no slug)   x67
               chapter-1-mt-yellows-true-monarch.html  (dash+slug) x3097
               chapter-71tearing-down-a-building.html  (NO dash)   x1
             Use `chapter-(\d+)-?[^"]+\.html` and keep the FULL href. Requiring
             the dash loses 67; rebuilding the path from a dash/space-swapped
             display title 404s. `－`? see below — the shapes above are exact.
             A fourth shape is decimal splits with the dot dropped:
             `chapter-2041.html` serves "Chapter 204.1" (35 such groups on
             one book, up to 3 parts). The served `<title>` keeps the dot,
             so it -- not the URL -- decodes (N, P); file as `chapter-N-P`
             so the numeric sort orders parts, header `Chapter N (Part P)`
             with the heading's own "(part P)" suffix peeled. A fifth shape
             drops the `chapter-` prefix entirely (`485-intervening.html`)
             -- these never match a chapter-number TOC regex, find them
             through the live neighbors' prev/next links. When a kept href has
             no separator after the number (`chapter-71tearing-down-a-building.html`,
             `chapter-1773end-...`), the saved filename inherits it and `chap_num`
             (`chapter-(\d+)(?:-|\.|$)`) will not parse it -- the file sorts as
             10**9 and verify reports a phantom `1..1000000000` gap. Rename the
             file to `chapter-N-...` form (insert the dash) after scraping.

**Numbering drifts from the URL.** From ~ch2962 the site's own numbering is
offset by two (URL `chapter-2962` serves "Chapter 2960") and the offset grows.
The body keeps the site's title, so combining it with the TOC slug produces a
doubled header: `# Chapter 2962: Chapter 2960: Teaming Up with Top Tycoons`.
The file number and the printed number are both legitimate — trust the URL for
ordering, the body for the title, and never concatenate both. 206 chapters were
affected; a `h.count('Chapter') > 1` check finds every one.

**Abbreviated `Ch. N` body headings echo under the header instead of doubling
it.** Some uploads head the body with `Ch. 118 Title` (or no-space `Ch.1
Title`) while the title itself comes from `<title>` — the heading regex matches
`Chapter N` but not the abbreviation, so every chapter ships a `Ch. N ...` echo
line under a bare `# Title` header, and the `count('Chapter') > 1` check never
fires. Sweep `^Ch\. ?\d+` over `out/`: expect the hits at one fixed position
(line 3, directly under the header, exactly one per file) before dropping them.
Keep the bare `# Title` headers — the index already supplied full titles, so no
number needs injecting.

**A TOC gap is a never-uploaded chapter only with three signals.** The TOC
skipping a number plus a 404 on its bare URL is not enough — confirm with the
site's own prev/next navigation (fetch the live neighbors: ch541's Next links
straight to ch543) and a seam read (tail of N-1 into head of N+1, past any
watermark lines sitting at the tail). One book had 7 such gaps (542, 545, 548,
586, 852, 887, 955); all three signals agreed on every one, so they were
recorded as real gaps, not grafted. But a bare-URL 404 alone proves nothing on
hosts where even live chapters 404 bare — one book's whole 2062..2230 range
404'd bare including chapters that existed under titled slugs, so gate the
404 signal on a live control (a known-present chapter must 200 on the same
URL shape) before trusting it.

**When the index itself is incomplete, the prev/next chain is the true TOC.**
One book's index omitted a contiguous 169-chapter block that all existed:
the last chapter's Prev link named a page the index never listed, and walking
`prev_chap` backward from there recovered every URL in order. So treat a big
apparent hole as suspect until the chain is walked — fetch the highest live
chapter, follow `prev_chap` down into known territory, and scrape the walked
URLs (they often carry titled slugs the index lacks). Conversely, neighbors
linking straight to each other across a number (1109's Next -> 1111 and
1111's Prev -> 1109) confirms a true never-uploaded gap even when the bare
URL 404s everywhere by default on that host.

**Same chapter under two URL shapes: keep the titled slug.** Bare
`chapter-925.html` and slugged `chapter-925-the-origins-of-the-dao-tree.html`
can serve the same chapter (142 such pairs on one book); the slugged variant
carries the real heading and cleaner typography. Dedupe by body diff (expect
~0.99+), keep the longer header, and check the low-ratio pairs by hand — one
0.01 pair was two genuinely different chapters sharing the number `1100`,
resolved by the site's own prev/next links (the true 1100 sits between 1099
and 1101; the orphan keeps its content under a marked `(Duplicate Numbering)`
header, never silently dropped).

**Real gaps are still recoverable from same-numbering mirrors — verify the
graft four ways before inserting.** novelcool shares novelfull's chapter
numbering, so a gap there may exist here: 5 of 7 above were recovered this way. Read the exact chapter URLs off a chapter page's picker dropdown/nav — the series index omits the very chapters being hunted, the dropdown lists them.
For each candidate chapter: (1) prove the same translation — diff a chapter
both sites carry and require identical wording down to quirks (`Its`/`Weve`
without apostrophes); a different translation grafted in reads as a forgery.
A different `Translator:` credit line does NOT disprove it — credits vary by
upload era while the story text stays byte-identical; diff the bodies, never
the bylines.
Normalize typographic quotes (curly to straight) on both sides BEFORE
diffing: one mirror re-encoding quotes drops a raw difflib ratio to ~0.75 on
an byte-identical translation, which reads as a different translation and
kills a good graft — same paragraph count plus identical opening lines is the
tell, and normalized the same pair scores ~0.999;
(2) prove slot integrity — diff the candidate against both neighbors, because
a mirror's slot can be a mislabeled duplicate of the next chapter (98.8%
identical text); (3) seam-read both sides, tail of N-1 into candidate head and
candidate tail into head of N+1; (4) after grafting, assert zero shared
10-grams with either neighbor as the anti-duplication proof. Append the
mirror URLs to `chapter_urls.txt` so resume skips them and the provenance is
auditable, then repackage all three formats. (5) confirm the slot actually
serves the expected chapter — one mirror's `chapter-852` URL served chapter
849's text under an 849 title, so a live URL and a matching number prove
nothing until the body is diffed against the neighbors. Check the served
page's `<title>` AND its og:url/canonical AND the body against each other:
all three must agree, and the body must match neither neighbor.

**The translator's own blog outranks every mirror.** Before declaring the hunt
over, read the translation credit on the series page and search that name with
the series or chapter title — translators often post on personal
WordPress/Blogspot sites that aggregators scraped incompletely, so a chapter
missing everywhere else may sit there in the original translation. Run the same
five graft checks; a chapter both sites carry should diff ~0.98+ (the delta is
comment-form boilerplate). Extract from `.entry-content`, strip the trailing
comment/subscribe boilerplate, and keep lone `*` paragraphs — they are scene
dividers, and a minimum-length paragraph filter drops them.

**Align mirrors by content, not by number.** A mirror's numbering can be
shifted relative to yours, so a title mismatch on the same number does not by
itself prove a scrambled slot. When the candidate's title disagrees with your
numbering, diff its body against your N-3..N+3 neighbors: a content match at
an offset means a shifted mirror (map by content from there); a match with
nothing nearby means a corrupt slot, reject it.

**A cross-translation graft is a placeholder, not a fill.** When the only
source is a different MTL pipeline (systematic tells like `Lingmo` vs
`Ling Mo` name spacing, cruder voice), normalize names mechanically
longest-first, cut promo tails, and record the provenance caveat in the
catalog entry so a future same-translation source replaces it. A same-family
gap stays open; a cross-family graft closes it provisionally — never silently.

**A gap sometimes needs no graft because the content merged into a neighbor.**
Suspect this when the seam reads continuous mid-explanation. Verify against
another edition of the same novel (even another language): if the foreign
chapter spanning the gap opens and closes on exactly the lines your two
neighbors open and close on, the number was skipped with content intact —
record a numbering skip, do not graft. Back off aggregators that 429 — one
gentle fetch per several minutes, not a retry loop.

**Judge junk hits in context.** This book produced: "copyright" (a skill in the
story), "reply to" (dialogue), a wikipedia URL in a `[TL: ...]` translator note,
"monthly pass"/"subscribe" (characters discussing web novels ON PAGE — the author
is writing about novel site rankings), and fullwidth `＊＊＊＊＊` scene dividers.
All legitimate. Only the ad iframes were real.

**Translator credits also come in sentence form and group form.** Besides `Translator: X`
labels, uploads open the chapter with `Translated by X` as the first body
paragraph — a `^Translator` line-start filter never fires on it, so it ships
in every chapter — and batch-era uploads carry `Editor Group: X` /
`Translator Group: X` credit lines that a `^Translator:`/`^Editor:` filter
also misses, leaking the line into bodies and into headers recovered from
first-paragraph position. Sweep `^Translated by\b` plus `^(Translator|Editor)( Group)?:` paragraph-starts before packaging;
keep the match line-anchored, since only paragraph-initial position marks it
as furniture rather than prose. Same sweep: a lone `#` paragraph sitting just
before the copyright line is an ad-slot placeholder, never story — drop it.

**Strip translator end-markers that echo the chapter's own title.** Some uploads
close chapters with `< {title} > Fin.`, repeating that chapter's title inside
angle brackets — template furniture, not an epigraph. Drop a trailing paragraph
matching `^<.+>\s*(Fin\.)?$` when its inner text echoes the chapter title.
But a bare `Fin.` with no brackets on the genuine final chapter is the real
ending marker — judge it in context and keep it.

## Pitfalls that cost real time

- **Chapter URLs need the series prefix.** The series page links are
  `https://site.com/series/<series-slug>/chapter-N-title`, but a naive regex
  reduced them to `m/chapter-N-...` and every request 404'd. Always print the
  first constructed URL and `curl -o /dev/null -w "%{http_code}"` it before a
  long run. A 404-everything scrape looks like "blocked site" — it's a broken
  URL builder.
- **A run logging systematic 404s on one URL shape is enumerating wrong, not fetching wrong.** Every miss burns full retry backoff, so a few hundred part-only numbers turn a minutes-long run into an hours-long one. Kill it, confirm liveness per URL with cheap status checks (delay + retries), and re-drive the scraper off the confirmed-live URL list — resume skips what is already on disk, so nothing fetched is lost.
- **A past-the-end chapter can answer 200 with a not-found shell.** Some hosts serve HTTP 200 plus a "Chapter Not Found" page with zero story paragraphs instead of a 404. Gate the write on extracted-paragraph count, not the status code — a chapter that yields no paragraphs is missing, never written — and record it as a boundary, not an error to retry forever.
- **A reboot mid-run loses everything** unless the scraper resumes. Skip
  chapters whose `.md` already exists; then re-running after any interruption
  is safe and cheap.
- **Anti-piracy watermarks also come as plain-English promo paragraphs.**
  A dozen fixed sentences (`We are "NovelFull.com", find us on google.`,
  `Theft is never good, try looking at NovelFull.com.`, ...) plus the bare
  domain glued to story paragraph ends (`...for me.NovelFull.com`, sometimes
  doubled as `NovelFull.cominnread.com`). Strip trailing tokens keeping the
  story's own punctuation, drop whole paragraphs whose remainder is only
  promo shell, and guard translator footnote URLs (rebirth.online refs,
  wikipedia) that must survive. Promo templates can be batch-era — stamped
  only on the last-translated range (one run: ch1193-1275 of 1275) and
  differing by whitespace between variants — so enumerate every variant as an
  exact paragraph string and drop each. Always re-sweep the CHAPTER files for the
  domain after cleaning -- one sweep silently missed 185 hits and they
  shipped into all three formats.
- **Inline cross-novel promos hide at sentence ends, not as paragraphs.** Pirate hosts append other-series titles to the end of story sentences (`...college student. Entertainment Empire System.`, `...amuse them. I Really Didn't Want to Be Reincarnated without Pop - ups`, `...admire her. Latest chapter of "Reborn..."`, plus parenthetical variants `Title (full catalog).` and `Title (no pop-ups).`, plus bare unquoted Title-Case tails with no keyword at all — `...apartments," Chu Mingzhe suddenly said sarcastically. The Road to Promotion`). Sweep generic tails (`without Pop`, `no pop-ups`, `full catalog`, `Latest chapter of`, `Up Close`, bare quoted titles at paragraph end) across ALL of `out/`, not just the user-named examples — siblings hide in adjacent chapters, and one keyword sweep always undercounts: follow with a Title-Case-tail pass (text after the final sentence-end, 3-20 words, mostly capitalised) to catch keyword-free titles, judging each hit in context since dialogue tags (`X chimed in`) and system-reward lines match the same shape. Strip the promo fragment keeping the story sentence and its punctuation, then rebuild txt+epub+pdf from the cleaned chapters and re-sweep all three formats.
- **Key the resume guard on URL identity, not filename prefix.** A check like
  `chapter-118(-|\.|$)` also matches the split-part file `chapter-118-1-...`,
  so the whole chapter 118 is skipped forever once its part exists — 6 chapters
  silently never fetched on one run. Log every successfully fetched URL to
  `out/.fetched.txt` and resume off that set; use filename matching only as a
  backstop for runs predating the log, and then on exact `(N, P)` keys, never
  prefixes.
- **Decode HTML entities with `html.unescape`**, not a four-entry replace dict
  for `&amp; &quot; &lt; &gt;` — the site's text is full of `&#39;` (curly
  apostrophes) which the manual version leaves in as literal `&#39;`.
- **Send a browser User-Agent.** Without it every request is 403.
- **Sort chapters numerically**, not lexicographically — `sort` gives
  chapter-1, chapter-10, chapter-100, chapter-1000. Parse the integer out of
  the filename.
- **The cover image CDN blocks hotlinking** (403 AccessDenied on direct
  download). Don't spend time on it; build the epub without a cover.
- **Sanity-check the last chapter's tail.** It should end with the real final
  line (often `(The End)`), not a teaser or copyright line. That single check
  catches junk-contamination immediately. Same for the FIRST chapter: Shadow
  Slave's ch1 ends on `[Aspirant! Welcome to the Nightmare Spell...]`, a system
  line that is genuinely part of the story, not boilerplate to strip.
- **A `ps:`-shaped regex matches ordinary words.** `^ps\s*:` is safe, but a
  loose `ps:` substring hits `lips:` and `maps:` — seven false hits in one epub
  prompted a pointless detour. Anchor line-start patterns.
- **The cleaner's `AUTHOR_NOTE` rule needs a tail position, not just a text
  match.** Unconstrained it fires on story dialogue anywhere in the chapter:
  a gym-membership haggle mentioning a monthly pass price and a bare Thanks
  reply to a purser were both flagged as author notes on one book. The rule
  now only classifies the last three paragraphs, since classify finally
  receives real indices instead of zeroes. Apply the same
  position-before-text suspicion to every new furniture regex.
- **The cleanup step is one watermark CLASS per pass.** Removing full domains
  leaves bare `free`/`ree` fragments that need a second, differently-anchored
  rule. Always re-run `clean_chapters.py` until it reports 0 touched, then
  confirm with an NFKC scan for any remaining math-script run. Two classes over
  3,205 chapters: 1,608 + 29.
- **Chunk size must shrink as the book grows.** 50 chapters of xianxia (~2.9k
  words each) peaked near the memory ceiling for a 3.2M-word book; Shadow Slave's
  ~1.2k-word chapters ran the same 50 fine at 3.9M words. Start at 50 and lower
  it if a build is OOM-killed.
- **Verify PDFs by parsing them** (`pypdf`), not by grepping the bytes — PDF
  1.7 compresses object streams, so `/Type /Page` regex finds nothing in a
  perfectly valid file.
- **Can't verify from a guessed slug** — a hand-typed chapter URL returns
  404/empty and looks like broken extraction. Read the real slug from
  `chapter_urls.txt`.
- **Never hardcode the source domain in the packaging scripts.** These scripts
  get reused across sites, and a constant like `scraped from nobadnovel.com`
  stamps a false provenance on the title page of a book actually scraped from
  freewebnovel.com. Take the site as a positional arg (or `$SCRAPE_SOURCE`).
  Same rule for the SCRAPER's base URL — `scrape_series.py` now takes `--base`
  (or `$SCRAPE_BASE`) instead of carrying `nobadnovel.com` as a constant, so one
  scraper serves akknovel / nobadnovel / freewebnovel unchanged.
- **Chapter filenames are not consistent across scrapers, and parts need
  their own sort key.** `chapter-12-slug.md`
  (nobadnovel, akknovel) vs zero-padded `chapter-0012.md` (API scrapers) vs
  split parts `chapter-1-part3.html.md` (novelfull multi-part chapters) and
  `chapter-0089-2-foo.md`. A `chap_num` regex requiring a trailing dash
  sends every NON-slugged file — bare `chapter-N.html.md` above all — to
  the 10**9 sentinel, so one bare chapter in an otherwise slugged book
  ships after the finale as `CHAPTER 1000000000` / `ch1000000000.xhtml` in
  txt, epub and pdf while chapter counts and filename gaps stay green; a
  chapter-only key likewise sorts all parts of a chapter as EQUAL --
  `sorted` then falls back to filesystem order and ch1 ships as part
  3-2-1-4 (stop-friendly-fire repair 3). Newer packagers sort on `chap_key`
  returning `(chapter, part)` and label split headers `CHAPTER N (Part P)`
  with unique epub filenames, but older per-book copies of BOTH
  `package_book.py` and `make_pdf.py` may still carry the trailing-dash
  regex — grep the bookdir for `chapter-(\d+)-` and patch every copy to
  `chapter-(\d+)(?:-|\.|$)` (the shared `make_pdf_fpdf2.py` `chap_key`
  already parses bare files). Assert zero files parse to the sentinel
  before packaging; never trust a part order you haven't asserted from
  parsed headers.
- **A filename sort ties when URL numbering drifts, not just when chapters split.** Two hrefs can share one URL number with disjoint bodies (drift serving consecutive chapters under one number), so a `(chapter, part)` key ties and filesystem order decides the sequence — silently misordering the book with all counts green. When same-number files hold different chapters (not parts), sort packaging by the parsed header number and assert headers are gapless-unique before building.
- **A reader report of one chapter at the very end of the book is a
  sentinel-sort suspect, not missing content.** Grep the packaged txt for
  `CHAPTER 1000000000` and the epub spine for `ch1000000000.xhtml`: one bare
  `chapter-N.html.md` missed by a trailing-dash `chap_num` sorts there in
  all three formats while counts stay green. Seam-read the chapter's tail
  into its successor's head to confirm the content is intact, patch every
  packager copy in the bookdir, rebuild txt+epub+pdf from unchanged `out/`,
  then sweep siblings before declaring done — every book whose packager
  still has the old regex AND whose `out/` holds bare files shipped the
  same way (all-bare books on `chap_key` packagers are correctly ordered;
  leave them). `grep -l 'CHAPTER 1000000000' */book.txt` finds shipped
  instances in seconds; `grep -l 'chapter-(\\d+)-' */package_book.py`
  finds the still-vulnerable packagers.
- **The cleaner's file-selection glob must accept the same shapes as the
  filename regex.** Fixing `chap_num` while leaving a slugged-names-only glob
  makes the clean pass silently skip every bare and part-suffixed file — a run
  reporting `touched 7 of 421` on an 897-file directory reads as a clean book
  while most of it was never examined. The glob is `chapter-\d+(?:-.*)?\.md`;
  after any filename-convention change, re-run the cleaner and check its `of N`
  denominator against the directory file count. Bare `chapter-51.html.md`
  (no slug) is the shape that exposes this — the slugged-names-only glob
  skips it while the number regex parses it fine.
- **Zero clean hits is a finding, not a bug.** `clean_chapters.py` reporting
  all-zeros across 334 chapters means the site emits no separator/MTL/author
  furniture — akknovel was clean out of the box. Do not go hunting for
  watermarks that were never there.
- **The junk check must exempt the title page.** `grep -ci Copyright\|<site>`
  hits line 3 — the provenance line you just wrote. Require the count to be
  exactly 1 for the site name, and inspect every other hit before calling it
  contamination.
- **Never let a repair script `os.replace` a chapter without writing it back.**
  `os.replace(f, f + ".bak")` renames the file out of the scrape output, then
  nothing writes the repaired text — every `.md` vanishes, the run looks like
  catastrophic data loss, and recovery is a manual copy-back. Use
  `shutil.copy2(f, f + ".bak")` then `open(f, "w").write(new)`.
- **Build a chapter's new content in one pass, in the right order.** Rebuilding
  `new` from the ORIGINAL `raw` after already mutating it silently discards
  every repair: the title fix ran, the body-strip step overwrote it with
  untagged text, and the run reported success while leaving the tags in place.
  Compose once — title into `head`, repairs into `body`, then
  `new = head + sep + body` — and verify the OUTPUT, not the intent.
- **A batch header/content repair must prove the bodies survived.** A
  `re.match(r'(# ...)(.*)', full_text)` without DOTALL captures only the first
  line, so writing back `group(1) + group(2)` keeps every header perfect while
  deleting every body — 196 chapters gutted with a clean-looking diff. After
  any batch repair, assert total word count across `out/` is unchanged (within
  the edit's tolerance) before calling it done; operate line-wise or with
  DOTALL, and spot-read one repaired file top to bottom.
- **A repair script must be idempotent.** After one applied run, re-running
  reported "0 changed" while a stale header from the earlier buggy run was
  still wrong, because the guard only matched *bare* headers. Match the defect
  (any embedded `Ch.N` marker), not just the first-run symptom, and re-run until
  it reports no changes.
- **Order a transliteration table longest-first.** `pdf_sanitize` maps run in
  sequence, so a single-character entry (`人` -> `ren`) fires inside longer
  entries containing it and breaks their exact match — the longer fragments
  then sail through unmapped and the PDF still warns. Put multi-character
  terms before any of their substrings, and run a book's site-specific block
  before the shared generic mappings when the same character reads differently
  per language (`人` is Korean `in` in one book, Chinese `ren` in another — a
  generic single-char entry placed first mangles the site block's multi-character
  matches before they run). A whole foreign title maps as ONE string to its
  romaji reading (base it on the kana present plus standard readings, note
  the basis in the comment) rather than per-character.
- **Detect obfuscation with NFD + diacritic-strip, not NFKC.** NFKC keeps
  precomposed letters (`ē` stays `ē`), so a homoglyph scan built on it misses
  every macron-vowel variant. Normalize with NFD, drop `Mn`/`Me`, then map —
  and run table lookup AFTER casefold (or carry both cases): casefold turns an
  unmapped capital (`Ꞩ`) into a mapped small (`ꞩ`) only if lookup already ran,
  the capital sails through.
- **Delete `.bak` files before any glob-based step.** `glob('out/chapter-*.md')`
  does NOT match `chapter-16-x.md.bak`, but a looser `glob('out/chapter-*')`
  does — and then every chapter is processed twice, showing duplicate headers
  and double-counting every metric. Symptom: chapter count reported higher than
  the unique chapter numbers, with two files claiming the same number.
- **A lone `***` line — or a run of lone `*` lines — is a scene divider, not leftover markdown.** They survive
  the `**`-emphasis sweep by design and show up as a "literal **" hit in the
  final check. Do not chase it.
- **Probe the mirror's series page before hunting gaps on it.** A 404 or
  placeholder title on the series URL means that host does not carry the
  series at all, so per-chapter probing there is wasted requests — gate each
  mirror on series existence first and spend chapter-level probes only on
  hosts that list the book.
- **Know when a gap hunt is over.** If no same-translation mirror carries the
  series, the translation is marked complete by its own translator, every seam
  reads continuous, and the finale is present, the numbers are skipped uploads,
  not missing content — record them and stop hunting. Do not machine-translate
  the raw to fill the hole: an MTL graft in a different voice reads as a
  forgery next to a human translation, and the seam continuity already proves
  nothing is absent.
- **Run chapter headers through the same `pdf_sanitize` as body paragraphs.**
  Headers render on a separate code path (bold font), so CJK there warns
even after the body pass is fully mapped — verify with the sanitize
function itself over every line including headers, and drive its unmapped
set to zero against BOTH the regular and the bold font cmaps (a glyph
present in one weight can miss in the other) rather than eyeballing the
build log.
- **CJK kaomoji are story content — transliterate, don't strip.** Emoticons
  built from CJK presentation forms (`o(一︿一+)o`, `(⊙﹏⊙)`, `(︶︹︺)`)
  arrive as character dialogue, and DejaVu has no glyphs for them, so the PDF
  renders blanks with missing-glyph warnings. Map them to ASCII lookalikes
  in the PDF render path only, so txt/epub keep the originals — same doctrine
  as `pdf_sanitize`. They are content, not watermarks: never let a CJK sweep
  delete them.
- **Inline TL emoticons in story sentences: keep the text, strip the emoji
  in the PDF.** Narration and dialogue can carry the translator's inline
  emoji (`eyes turned into 🤑`, `face was 😦 dumbfounded`) — the sentence is
  story, so it stays in txt/epub, but DejaVu has no emoji glyphs. Strip the
  pictograph blocks (`U+1F000-U+1FAFF`, `U+2600-U+27BF`) plus `ZWJ`/`VS16`
  modifiers in the render path and verify the PDF parses back to zero
  unrenderable remnants.
- **Fold the fullwidth ASCII block, not just fullwidth punctuation.**
  System readouts use fullwidth ranks (`A＋`) and uploads carry
  fullwidth-letter typos (`Ｈe` for `He`) — fold `U+FF01-U+FF5E` to ASCII in
  the render path alongside the existing fullwidth-punctuation map.
- **A same-slug catalog row from another site is a different book until the
  bodies are diffed.** Before rewriting or deleting a catalog row as stale,
  check the books directory for the actual artifacts and diff chapter text:
  identical titles and chapter-1 header styling coincide across translations
  while full-text difflib scores near zero. Never drop a row whose book is
  complete on disk.
- **Verify a recorded author in the artifacts, not just the map.** The durable map (`author_map.json` under the books tree) can lag the newest books and can hold an empty author for a book whose files already carry one. For a pipeline book, grep the `book.txt` head (`Title` / `by <author>`) for the mapped string; for an epub-only book, parse the OPF `dc:creator`. Books not in the map at all may still carry the author in both places — harvest from the artifact, keyed by exact slug, rather than reporting the author missing.
- **Font-substitution obfuscation serves CJK glyphs that render as English.**
  Some wuxiaworld.site chapters show paragraphs of CJK codepoints that read as
  clean English in a browser: the page embeds a per-chapter subset font
  (`@font-face` family `Genuine_*`, base64 data URI) mapping those codepoints
  to Latin letterforms. Tell it apart from real CJK content by scope — real
  glosses/puns are a handful of characters inside English prose on many
  chapters; this class is whole paragraphs of pure CJK on a few chapters
  (5 of 538 on one book) whose live page has zero CJK in the story `<p>`s.
  Each chapter page embeds its own subset with a DIFFERENT codepoint
  assignment, so one decoded map never transfers — and matching outlines
  against DejaVu/Nunito references fails (wrong typeface). Do not burn the
  run on glyph OCR: check wuxiaworld.eu for the same translation first and
  graft its clean text after the usual same-translation check. While there,
  harvest its series-page TOC for titles the obfuscated source never had.
- **Verify a user-supplied HTML save before trusting its filename.** A 429 page
  and a wrong-chapter save both arrived wearing the right filename. Check the
  `<title>` tag, the og:url/canonical URL, and diff the body text against the
  neighboring chapters — a same-numbered chapter from another mirror can also
  be a wholly different translation (full-text difflib ratio near zero,
  telltale name-segmentation differences like `Lingmo` vs `Ling Mo`), which
  reads as a forgery grafted into the book. Reject on mismatch.
- **Count URLs in the epub against known xmlns declarations.** A sweep for
  `https?://` reports ~3 hits per chapter file, all boilerplate namespace URIs
  in the head: `http://www.w3.org/1999/xhtml`, `idpf.org`, and `daisy.org`.
  Exempt all three before counting — an exemption list with only `w3.org`
  false-positives on every chapter — and verify any remaining hit against the
  epub source before calling it contamination.
- **Recompute EVERY derived aggregate from the catalog table after every row
  change — not just the header line.** The header (series/chapters/words),
  the genre-mix rows, the source-split counts and host count, the `index.md`
  library one-liner, and Known-state packaged counts all drift independently
  of a correct new row within a session or two of hand edits. Recompute from
  the parsed rows: genre mix groups by head term (`System*`→System/litRPG,
  `Cultivation*` incl. Urban cultivation→Cultivation (fold it — do not add a
  separate Urban-cultivation row to the mix table, or the same bucket gets
  described twice across rows), `Magic*`→Magic/occult,
  `Romance / modern family` folds the `Romance (modern family)` variant while
  other Romance/Fantasy parentheticals stay distinct,
  `Apocalyptic*`→Apocalyptic);
  source split counts the PRIMARY host per row (text before any `+` graft
  clause or parenthetical note). Assert genre sum == source sum == row count
  == book-directory count (excluding `_tools`/`epubenv`) and the slug set
  equals the directory set before calling the catalog done. A stale total
  beside a correct row is the next session's false confident.
- **Inserting a catalog row by string-replacing the last row deletes it.**
  Anchor the edit on the existing final row and include that row unchanged in
  BOTH the old and new strings, then assert the row count grew by exactly
  one — a patch whose new string holds only the added row silently eats its
  anchor, and re-adding the lost row from memory risks stale numbers.

## Manual additions: user-supplied books (catalog-only, no scrape)

When the user says they added a book manually, diff the book directories
against the catalog slugs first (exact names; the new entry is the directory
absent from the catalog — exclude `_tools`/`epubenv`). Do not assume the
pipeline layout: an external download may be a lone epub with no
`book.txt`/`book.pdf`/`out/`, and may not even be named `book.epub`. Verify
the artifact in place, then catalog only what is actually there:

1. **Verify the epub itself.** Zip-test it; parse the OPF for
   `dc:title`/`dc:creator`/`dc:description` and the `dc:source`/`dc:identifier`
   URLs — those give the true title, author, and provenance host (catalog
   Source comes from there, never from the folder slug). Check spine↔manifest
   integrity (every spine idref resolves, no duplicate idrefs, NCX not in the
   spine). Enumerate the chapter xhtml files, parse their numbers, and assert
   gapless + unique + in order; hash the extracted story text per file to
   catch duplicate bodies. Read the first story chapter's head and the last
   story chapter's tail: completeness is a real finale marker/tail line, not
   the max filename number. The Chapters cell counts files, but the annotation
   must separate the story range from trailing extras (afterwords, side
   stories) explicitly.
2. **Count words like the pipeline books.** External epubs repeat the chapter
   title (`<h1>` plus an in-body `Chapter N:` line) and a translator/editor/
   Discord credit block in every file, plus Discord/URL lines at the tail —
   counting raw body text inflates the total and won't match sibling rows'
   method. Strip duplicated headers, credit blocks, and trailing promo lines
   before counting (find the story start as the last `Chapter N:` heading
   within the first ~10 lines; afterword files key on their own heading), and
   state the exclusion method in the catalog's Known state.
3. **Census the per-chapter heads.** Print the first ~8 lines of every chapter
   (or at least flag anomalies): external epubs hide placeholder lines
   (`Insert text`) and missing/extra credit lines at line 2, invisible to
   body sweeps. Report anomalies by chapter number in Known state; keep the
   file as served unless the user asks to normalize it — a doubled title or
   credit furniture is the source's shape, not a scraper bug to silently fix.
4. **Catalog verbatim.** Use the exact directory slug as the Series cell —
   even if it is misspelled — because the rows==directories assertion depends
   on it; don't rename the directory or the epub unasked. Formats reflects
   what is present (e.g. `epub only`), Source is the OPF host, and the
   annotation notes user-supplied plus the generating tool when the OPF
   contributor field names one. Derive the genre from a term census over the
   full text plus the chapter-1 opening, like every other row — never from
   title words alone. Then update every derived aggregate (see the recompute
   pitfall), not just the header totals.

## Pipeline

0. **Check for an existing completed run first.** Before fetching anything,
   list `$HOME/books/<series-slug>/`: if `book.txt`/`book.epub`/`book.pdf`
   plus a full `out/` already exist, verify them (step 6 checks) instead of
   re-scraping — a repeat request for the same series is usually a re-ask,
   not a new scrape, and a full re-run burns thousands of requests for
   nothing.
1. **Fetch the series page**, save HTML.
2. **Extract chapter URLs**: `grep -o 'https://site.com/series/<slug>/chapter-[^"]*' | sort -u`.
   Check the count and that chapter numbers are contiguous (strip the number
   with a regex, `sort -n`, inspect the max).
3. **Scrape chapters** → `out/chapter-N-slug.md`, one `# Title` header then
   paragraphs. Resume-aware, errors to `out/.errors.tsv`.
4. **Verify**: file count matches URL count, `.errors.tsv` absent/empty, no
   junk strings (`Copyright`, site name) anywhere, no chapter under ~50 words.
5. **Package** (see scripts/) → txt + epub (ebooklib) + pdf (weasyprint).
6. **Verify outputs**: assert the packaged txt `CHAPTER N` numbers equal
   `1..N` as a SEQUENCE — strictly increasing and gapless, no
   `CHAPTER 1000000000` sentinel (a count match plus a filename-gap check
   passes while a sentinel-sorted chapter sits after the finale); epub
   spine filenames likewise `1..N` in order (resolve OPF manifest hrefs
   attribute-order-independently — ebooklib emits `href` before `id`, so an
   id-first regex resolves nothing and reads as a broken spine), zip test
   clean; page count +
   last-page text in pdf, locating a chapter by searching extracted text
   for its `Chapter N - Title` header rather than assuming pages-per-
   chapter. Recompute word counts and byte sizes
   from the final artifacts in this same pass — numbers carried forward from
   mid-run outputs go stale across repair/repackage cycles.
7. **Move out of scratch** — scratch is pruned after 24h idle. Keep deliverables
   plus the scripts somewhere durable so a re-run can pick up new chapters.

## Scripts

- `scripts/make_pdf.py <dir> [title] [source-site] [--chunk=N]` — chunked
  weasyprint render + pypdf merge.
- `scripts/make_pdf_fpdf2.py <dir> [title]` — fpdf2 + DejaVu fallback for
  boxes without libpangoft2 (weasyprint cannot load). Produces the same
  book.pdf; sanitize is render-path only, txt/epub keep originals.
- `scripts/clean_chapters.py <bookdir> [--apply]` — dry run by default; strips
  separators, MTL notes, author notes, and math-script watermarks.
  `<bookdir>` is the book directory that CONTAINS `out/` — passing `out/`
  itself fails with `FileNotFoundError: 'out/out'`.
- `scripts/scrape_series.py <series-slug>` — TOC fetch, chapter scrape
  (scoped, resumable), verification summary.
- `scripts/scrape_rnf.py <slug> [outdir] --novel-id <id>` — readnovelfull
  scrape: TOC from `/ajax/chapter-archive?novelId=`, story from
  `#chr-content` cut at the `chr-end` rule, translator-credit drop, bare
  `# Chapter N` for untitled pages.
- `scripts/scrape_wws.py <novel-slug> [outdir] [--base URL]` — wuxiaworld.site
  next-link walk from chapter 1 (the walk IS the TOC); Madara `text-left`
  scoping, translator-credit drop, `.url` sidecars, stop at no-Next or a
  next number that is not N+1 (a numbering break, not an error — record it).
- `scripts/package_book.py <dir> [title] [source-site]` — combined txt + epub.
- `scripts/make_pdf.py <dir>` — weasyprint PDF, A5, page break per chapter.

Dependencies (not in system python; make a uv venv):

    uv venv epubenv && uv pip install -p epubenv/bin/python ebooklib weasyprint pypdf

Older finished books may have no local `epubenv`; the shared `$HERMES_HOME/books/epubenv/bin/python` (ebooklib + fpdf2, no weasyprint) runs their packagers — probe `<bookdir>/epubenv/bin/python` first, then the shared one, and run ANY ebooklib work (epub inspection, test-epub builds, repackaging) under whichever exists, since system python has no ebooklib. Never assume the local venv is there.

Memory ceiling: `make_pdf.py` renders in chunks (default 50 chapters, `--chunk=N`)
and merges with pypdf. A single-shot weasyprint build of a 2,900k-word novel was
OOM-killed by the cgroup limit at ~2.9 GB RSS, because it holds the whole
document tree in memory. Chunked rendering keeps peak RSS flat.

**PDF backend selection.** weasyprint needs libpangoft2, which is absent on this
box (and on the user's Box). When `import weasyprint` fails with
`cannot load library 'libpangoft2-1.0-0'`, do NOT install pango or fight the
system package manager — run `make_pdf_fpdf2.py` (fpdf2 + DejaVu) instead. It
reads the same `out/chapter-*.md` layout and emits the same `book.pdf`; its
`pdf_sanitize` transliterates only in the render path, so txt/epub keep the
originals. Both scripts run under the epubenv python, not system python.

## Notes

- Respect the site's terms and rate: this pipeline sleeps 0.5s per request
  (~9 chapters/sec), which is polite for a full-series fetch.
- Word-count delta is the best junk detector: contaminated run 2.0M words,
  clean run 1.31M for the same 1076 chapters (~25-33% per chapter removed).
- Deliverables convention: `$HOME/books/<series-slug>/` with `book.pdf`,
  `book.epub`, `book.txt`, `out/` and the three scripts.