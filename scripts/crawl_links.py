#!/usr/bin/env python3
"""crawl_links.py — internal link graph for chrislloyd-io (PLAN-SITE-100 phase 1 step 5).

Deterministic, stdlib HTMLParser, no browser, no network. Reads every top-level *.html
page, follows every <a href> that points at another local page, and reports two failure
classes:
  dead    - an internal link whose target file doesn't exist on disk.
  orphan  - a real top-level page that nothing else on the site links to.

query-string "routes" into the same file (blog.html?post=X) are treated as the file
blog.html, not a separate target - this site has no server-side routing.
External links (http(s) to another host), mailto:, tel:, and #anchor-only links are
never checked - they're out of scope for an internal link audit.

SITE step 28: two data files inject links at RUNTIME (assets/blog.js renders
data/posts.json post bodies and task-181 "Also serving" rows sourced from
data/area-pages.json), so a static <a> walk can never see them. crawl() now also
sweeps those files; every JSON-sourced internal target is counted inbound from
"blog.html" (the page that renders both) and dead-checked like an HTML target.
Missing data files are skipped with a one-line note; malformed JSON raises.

Run: python3 scripts/crawl_links.py   (exit 0 = clean, 1 = findings printed to stdout)
"""
import html.parser
import json
import os
import re
import sys
from urllib.parse import urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SKIP_PREFIXES = ("http://", "https://", "mailto:", "tel:", "javascript:")


class LinkParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        for name, value in attrs:
            if name == "href" and value:
                self.hrefs.append(value)


def local_pages():
    """Every top-level *.html file this site actually serves."""
    return sorted(f for f in os.listdir(ROOT) if f.endswith(".html"))


def internal_target(href):
    """Return the local filename a link resolves to, or None if out of scope
    (external, anchor-only, mailto/tel, or a non-.html asset)."""
    href = href.strip()
    if not href or href.startswith(SKIP_PREFIXES) or href.startswith("#"):
        return None
    path = urlsplit(href).path  # drops ?query and #fragment
    if not path:
        return None  # pure "#frag" or "?query" on the current page
    name = os.path.basename(path)
    if not name.endswith(".html"):
        return None
    return name


def crawl():
    pages = local_pages()
    page_set = set(pages)
    linked_to = set()
    dead = []  # (source_page, target)
    for page in pages:
        with open(os.path.join(ROOT, page), encoding="utf-8") as fh:
            text = fh.read()
        p = LinkParser()
        p.feed(text)
        for href in p.hrefs:
            target = internal_target(href)
            if target is None:
                continue
            linked_to.add(target)
            if target not in page_set:
                dead.append((page, target))
    # SITE step 28: runtime-injected links (post bodies, area page targets) are
    # part of the real link graph; attribute them all to blog.html so the orphan
    # math and dead-checking cover what a visitor can actually reach.
    targets, notes = json_targets()
    for href in targets:
        target = internal_target(href)
        if target is None:
            continue
        linked_to.add(target)
        if target not in page_set:
            dead.append(("blog.html", target))
    for note in notes:
        print(note)
    # index.html is the entry point and never needs an inbound link; everything else
    # should be reachable from somewhere, or it's effectively invisible to users/crawlers.
    orphans = sorted(page_set - linked_to - {"index.html"})
    return dead, orphans


# Post bodies live in data/posts.json as markdown-flavoured text, so a runtime link
# is usually [text](page.html) rather than an <a> tag. The lookbehind keeps "![..]"
# image syntax out (it is not a link); classification stays with internal_target().
MARKDOWN_LINK_RE = re.compile(r"(?<!!)\]\(([^()\s]+)\)")


def body_hrefs(body_items):
    """All href-like strings in one post's body. blog.js treats a string body as
    markdown and non-strings (img dicts) as media, so only strings carry links;
    each string is fed to LinkParser (real <a> tags) plus the markdown-link regex."""
    items = body_items if isinstance(body_items, list) else [body_items]
    hrefs = []
    for item in items:
        if not isinstance(item, str):
            continue
        p = LinkParser()
        p.feed(item)
        hrefs.extend(p.hrefs)
        hrefs.extend(m.group(1) for m in MARKDOWN_LINK_RE.finditer(item))
    return hrefs


def json_targets():
    """Runtime-injected internal targets from the two data files blog.html renders
    on the client. Returns (targets, notes): notes are one-line skips for MISSING
    data files (graceful); malformed JSON is deliberately not caught — that is a
    deterministic failure a test can see. Each entry's slug IS its page target
    (task 181: pages carry ["slug", "edmonton"] tag tuples)."""
    data_dir = os.path.join(ROOT, "data")
    targets, notes = [], []
    posts_path = os.path.join(data_dir, "posts.json")
    if os.path.isfile(posts_path):
        with open(posts_path, encoding="utf-8") as fh:
            for post in json.load(fh):
                if isinstance(post, dict):
                    targets.extend(body_hrefs(post.get("body", [])))
    else:
        notes.append("crawl_links: note - data/posts.json missing, post body links not audited")
    area_path = os.path.join(data_dir, "area-pages.json")
    if os.path.isfile(area_path):
        with open(area_path, encoding="utf-8") as fh:
            for pg in json.load(fh).get("pages", []):
                slug = pg.get("slug") if isinstance(pg, dict) else None
                if slug:
                    targets.append(slug + ".html")
    else:
        notes.append("crawl_links: note - data/area-pages.json missing, area page targets not audited")
    return targets, notes


def main():
    dead, orphans = crawl()
    if not dead and not orphans:
        print("crawl_links: clean —", len(local_pages()), "pages, all internal links resolve")
        return 0
    for page, target in dead:
        print(f"DEAD LINK: {page} -> {target} (file does not exist)")
    for page in orphans:
        print(f"ORPHAN: {page} (no other page links to it)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
