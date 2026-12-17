#!/usr/bin/env python3
"""Scrape wuxiaworld.site novels by walking next-links from chapter 1.

Usage:  python3 scrape_wws.py <novel-slug> [outdir] [--base URL]

The chapter list never reaches the HTML (AJAX-only), so the walk IS the TOC.
Story: <div class="text-left"> ... cut at 'entry-header footer'.
First <p> is the heading ("Chapter 1: Title"), sometimes echoed, followed by
Translator:/Editor: credit lines (dropped). Keep .url sidecars.
Untitled chapters (no on-page heading) get bare `# Chapter N` headers.
Resumable: chapters whose .md already exists (and are in .fetched.txt) skip.
"""
import html as html_mod
import os
import re
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("SCRAPE_BASE", "https://wuxiaworld.site").rstrip("/")
UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
SLEEP = 0.5
ANY_P = re.compile(r"<p[^>]*>(.*?)</p>", re.I | re.S)
NEXT = re.compile(r'href="((?:https://wuxiaworld\.site)?/novel/[^"]*?/chapter-(\d+)/?)"[^>]*>\s*Next', re.I)
CHAPTER_HEAD = re.compile(r"^\s*Chapter\s+(\d+)\s*[:.\-–]?\s*(.*)$", re.I)
STAFF = re.compile(
    r"^(translator\s*:|translator\s+group\s*:|editor\s*:|editor\s+group\s*:|"
    r"translated\s+by\b|proofreader|reviewer|source\s*:|"
    r"if you find any errors|please let us know|report chapter|"
    r"read latest chapters at|follow current novels on|"
    r"visit freeweb|this chapter is updated by|"
    r"the source of this content is|this content is taken from|"
    r"new novel chapters are published on|"
    r"the most uptodate novels are published on|"
    r"updated from)", re.I)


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
    j = page.find("text-left")
    if j < 0:
        return "", [], ("", 0)
    j = page.find(">", j) + 1
    k = page.find("entry-header footer", j)
    seg = page[j:k] if k > 0 else page[j:j + 60000]
    paras = []
    for p in ANY_P.findall(seg):
        t = clean(p)
        if not t or t == "#" or STAFF.match(t):
            continue
        paras.append(t)
    title = ""
    if paras:
        m = CHAPTER_HEAD.match(paras[0])
        if m:
            title = m.group(2).strip()
            # headings like "Chapter 1: Chapter 1. Title, Part I" carry the
            # number twice; peel the inner remnant too
            title = re.sub(r"^Chapter\s+\d+\s*[.\-–:]\s*", "", title).strip()
            paras = paras[1:]
    if not title:
        mt = re.search(r"<title>(.*?)</title>", page, re.I | re.S)
        if mt:
            t = clean(mt.group(1))
            # strip the trailing site name FIRST: pages with no on-page
            # heading reduce "Book - Chapter N - Site" to the bare site
            # string if the Chapter-prefix strip runs first
            t = re.sub(r"\s*[-–]\s*WuxiaWorld\s*$", "", t, flags=re.I)
            t = re.sub(r"^.*?\s*-\s*Chapter\s+\d+\s*[-–:]?\s*", "", t)
            m2 = CHAPTER_HEAD.match(t)
            title = m2.group(2).strip() if m2 and m2.group(2).strip() else t.strip()
    # drop a body line that re-states the heading (with or without number)
    while paras and title and (
            paras[0].strip().lower() == title.strip().lower()
            or re.sub(r"^chapter\s+\d+\s*[:.–-]?\s*", "", paras[0].strip().lower()) == title.strip().lower()):
        paras = paras[1:]
    nxt = NEXT.search(page)
    next_url = nxt.group(1) if nxt else ""
    if next_url.startswith("/"):
        next_url = BASE + next_url
    next_num = int(nxt.group(2)) if nxt else 0
    return title, paras, (next_url, next_num)


def main():
    slug = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else "out"
    global BASE
    if "--base" in sys.argv:
        BASE = sys.argv[sys.argv.index("--base") + 1].rstrip("/")
    os.makedirs(outdir, exist_ok=True)
    fetched_log = os.path.join(outdir, ".fetched.txt")
    fetched = set()
    if os.path.exists(fetched_log):
        fetched = set(open(fetched_log).read().split())
    urls_path = os.path.join(outdir, "chapter_urls.txt")
    have_urls = set()
    if os.path.exists(urls_path):
        have_urls = set(open(urls_path).read().split())
    url = "%s/novel/%s/chapter-1/" % (BASE, slug)
    n = 1
    done = errors = 0
    visited = set()
    with open(urls_path, "a") as uf, open(fetched_log, "a") as ff:
        while url and n not in visited:
            visited.add(n)
            dest = os.path.join(outdir, "chapter-%d.html.md" % n)
            if url not in have_urls:
                uf.write(url + "\n")
                uf.flush()
                have_urls.add(url)
            page = get(url)
            if not page:
                errors += 1
                print("  ch%d: empty/404, stop" % n)
                break
            if not (os.path.exists(dest) and url in fetched):
                title, paras, _ = parse(page)
                if paras:
                    if not title or title.lower() == "wuxiaworld":
                        title = "Chapter %d" % n
                    with open(dest, "w") as f:
                        f.write("# %s\n\n" % title + "\n\n".join(paras) + "\n")
                    with open(dest + ".url", "w") as f:
                        f.write(url + "\n")
                    ff.write(url + "\n")
                    ff.flush()
                    done += 1
                    if done % 25 == 0:
                        print("  +%d (ch%d)" % (done, n), flush=True)
                else:
                    errors += 1
                    print("  ch%d: no paragraphs" % n)
            _, _, (next_url, next_num) = parse(page)
            if not next_url or next_num != n + 1:
                if next_url and next_num != n + 1:
                    print("  numbering break after ch%d: next is ch%d %s" % (n, next_num, next_url))
                else:
                    print("  end of chain at ch%d" % n)
                break
            url, n = next_url, next_num
            time.sleep(SLEEP)
    print("[scrape] +%d fetched, errors=%d" % (done, errors))


if __name__ == "__main__":
    main()
