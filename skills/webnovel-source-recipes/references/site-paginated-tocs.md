# lite.wuxiaworld.com, hostednovel.com — capped and cumulative TOCs

## lite.wuxiaworld.com

    NOVEL:  /novel/<slug>              (lists only the FIRST 100 chapters)
    STORY:  <div class="chapter-body" id="chapter-body"> — one `<p data-uid>`
            per paragraph, text in `<span>`s; title in `<h1>` as
            `Chapter N: Title`

- Enumerate by walking `.chapter-nav-top a.next` from chapter 1 and save
  as you walk — the walk IS the TOC. Later chapters use split slugs
  (`357-1`, `360-2`), dot-slugs (`117.1`), and dash-less numbers (`4241` =
  Side-Stories 45.1), all invisible to a numeric fetch and to the 100-link
  listing.
- Chapter slugs carry a site prefix (`avws-chapter-N`, `tne-chapter-N`)
  and some books start at 0 (`tne-chapter-0` is the prologue). Rename to
  `chapter-N.html.md` before clean/pack — the cleaner's `chapter-\d+`
  glob matches zero prefixed files and reports `0 of 0` on a full
  directory, which reads as an empty book.
- Place dash-less numeric slugs by walk order, not by parsing: `4241` sat
  between `424` and `424-2`, i.e. part 1 of a two-parter — confirm with a
  seam read, not the number.
- Short chapters are this host's pacing (a few hundred words each), not
  truncation — confirm against the page HTML before re-fetching.

## hostednovel.com

    TOC:    /novel/<slug>?page=N, 100 per page — but pages are CUMULATIVE
            (page 2 shows 1–200, not 201–300). Union pages until one
            yields no new numbers.
    STORY:  <div id="chapter-content"> (close by nesting count), no ad iframes
    TITLE:  <div id="chapter-title"> as `Chapter N: Title`

- TOC links can be dead and probes flap. Some linked numbers 404 (removed
  uploads) while neighbours live — probe every linked URL with a delay
  between requests and retry 404s with backoff before trusting a dead
  list; a no-delay sweep reports live chapters as dead. Scrape only the
  confirmed-live set and record the real gaps.
- Long chapters split as dot-suffixed parts (`chapter-610.1`, `.2`,
  sometimes `.3`) with no bare page, or bare + `.2` where the bare page's
  own title ends `(1)`. Enumerate every href shape from the TOC, never
  bare integers alone; key files, pending, and resume on the full suffix
  (`chapter-0510-2.md`); stamp `(Part N)` in the header.
- Part markers leak into titles (`Chapter 510: 1: Our Ancestors'
  Conclusion (1)`) — concatenating with the file number doubles every
  header. Strip the leading `N:` and trailing `(N)` and rely on the
  `(Part N)` stamp; census afterwards.
- Translator credits can be a single mid-chapter line
  (`… Please read this novel in <domain> -<name>`), not just a
  first-paragraph block. Sweep for the translator name + domain, not
  just the `^Support the translator` anchor.
