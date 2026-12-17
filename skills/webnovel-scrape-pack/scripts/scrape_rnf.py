#!/usr/bin/env python3
"""Scrape readnovelfull.com series into per-chapter markdown files.

Usage:  python3 scrape_rnf.py <slug> [outdir] [--novel-id ID] [--base URL]

readnovelfull specifics:
  TOC   /ajax/chapter-archive?novelId=<id> returns full HTML listing
        (the id is data-novel-id on the series page). Keep every href
        verbatim: slugged chapter-N-slug.html plus bare chapter-NNN.html.
  STORY <div id="chr-content" class="chr-c"> ; cut at <hr class="chr-end">.
        First <p> is the heading ("Chapter 1: Title"); second is usually a
        "Translator: X Editor: Y" credit line (dropped). Prev/next nav
        carries id="prev_chap" / id="next_chap" (slot-integrity checks).
        Bare pages whose <title> carries the number only are genuinely
        untitled -> bare "# Chapter N" header.

Resumable: chapters whose URL is in out/.fetched.txt are skipped.
"""
import html as html_mod
import os
import re
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("SCRAPE_BASE", "https://readnovelfull.com").rstrip("/")
UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
SLEEP = 0.5
CHAP_LINK = None
CONTENT_START = re.compile(r'<div id="chr-content"[^>]*>', re.I)
CONTENT_END = re.compile(r'<hr class="chr-end"[^>]*>', re.I)
ANY_P = re.compile(r"<p[^>]*>(.*?)</p>", re.I | re.S)
CHAPTER_HEAD = re.compile(r"^\s*Chapter\s+(\d+)\s*[:.\-\u2013]?\s*(.*)$", re.I)
STAFF = re.compile(
    r"^(translator\s*:|translated\s+by\b|editor\s*:|proofreader|reviewer|source\s*:|"
    r"if you find any errors|please let us know|report chapter|"
    r"read latest chapters at|follow current novels on|"
    r"visit freeweb|this chapter is updated by|"
    r"the source of this content is|this content is taken from|"
    r"new novel chapters are published on|"
    r"the most uptodate novels are published on|"
    r"updated from)", re.I)


def configure(slug, base=None):
    global CHAP_LINK, BASE
    if base:
        BASE = base.rstrip("/")
    CHAP_LINK = re.compile(
        r'href="(/' + re.escape(slug) + r'/chapter-(\d+)(?:-[^\"]+)?\.html)"')


def get(url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return ""
            if attempt == retries - 1:
                raise
        except Exception:
            if attempt == retries - 1:
                raise
        time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def clean(text):
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", html_mod.unescape(text)).strip()


def parse(page):
    m = CONTENT_START.search(page)
    if not m:
        return "", []
    rest = page[m.end():]
    me = CONTENT_END.search(rest)
    seg = rest[:me.start()] if me else rest[:60000]
    paras = []
    for p in ANY_P.findall(seg):
        t = clean(p)
        if not t or t == "#" or STAFF.match(t):
            continue
        paras.append(t)
    title = ""
    if paras:
        m2 = CHAPTER_HEAD.match(paras[0])
        if m2:
            title = m2.group(2).strip()
            paras = paras[1:]
    if not title:
        mt = re.search(r"<title>(.*?)</title>", page, re.I | re.S)
        if mt:
            t = clean(mt.group(1))
            t = re.sub(r"^Read\s+.*?\s*Chapter\s+\d+\s*[:\-\u2013]?\s*", "", t)
            t = re.sub(r"\s*online for free\s*-\s*ReadNovelFull\s*$", "", t, flags=re.I)
            m3 = CHAPTER_HEAD.match(t)
            title = m3.group(2).strip() if m3 and m3.group(2).strip() else t.strip()
    return title, paras


def toc(slug, novel_id, base=None):
    configure(slug, base)
    page = get(f"{BASE}/ajax/chapter-archive?novelId={novel_id}")
    if not page:
        return []
    seen, out = set(), []
    for href, num in CHAP_LINK.findall(page):
        n = int(num)
        if n in seen:
            continue
        seen.add(n)
        out.append((n, href))
    return sorted(out)


def main():
    slug = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else "out"
    base = None
    novel_id = os.environ.get("NOVEL_ID", "")
    args = sys.argv[3:]
    i = 0
    while i < len(args):
        if args[i] == "--base":
            base = args[i + 1]
            i += 2
        elif args[i] == "--novel-id":
            novel_id = args[i + 1]
            i += 2
        else:
            i += 1
    if not novel_id:
        sys.exit("need --novel-id (data-novel-id on series page)")
    items = toc(slug, novel_id, base)
    print(f"[toc] {len(items)} chapters, range {items[0][0]}..{items[-1][0]}" if items else "[toc] EMPTY")
    os.makedirs(outdir, exist_ok=True)
    urls_path = os.path.join(outdir, "chapter_urls.txt")
    have_urls = set()
    if os.path.exists(urls_path):
        have_urls = set(open(urls_path).read().split())
    fetched_log = os.path.join(outdir, ".fetched.txt")
    fetched = set()
    if os.path.exists(fetched_log):
        fetched = set(open(fetched_log).read().split())
    errors = []
    done = 0
    with open(urls_path, "a") as uf, open(fetched_log, "a") as ff:
        for n, href in items:
            url = BASE + href
            if url not in have_urls:
                uf.write(url + "\n")
                uf.flush()
                have_urls.add(url)
            fname = re.sub(r"\.html$", ".md", href.split("/")[-1])
            dest = os.path.join(outdir, fname)
            if url in fetched and os.path.exists(dest):
                continue
            page = get(url)
            if not page:
                errors.append((n, url, "empty/404"))
                continue
            title, paras = parse(page)
            if not paras:
                errors.append((n, url, "no-paragraphs"))
                continue
            if not title:
                title = f"Chapter {n}"
            with open(dest, "w") as f:
                f.write(f"# {title}\n\n" + "\n\n".join(paras) + "\n")
            ff.write(url + "\n")
            ff.flush()
            done += 1
            if done % 25 == 0:
                print(f"  {done} fetched (ch{n})", flush=True)
            time.sleep(SLEEP)
    print(f"[scrape] +{done} fetched")
    if errors:
        print(f"[errors] {len(errors)}")
        for n, u, e in errors[:20]:
            print(f"  ch{n} {e} {u}")


if __name__ == "__main__":
    main()
