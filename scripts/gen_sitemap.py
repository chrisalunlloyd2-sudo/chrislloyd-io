#!/usr/bin/env python3
"""Regenerate sitemap.xml from the real site structure.

Usage:
  python3 scripts/gen_sitemap.py

Lists every root *.html page (index, products, blog, area and reference
pages) — discovered exactly the way scripts/crawl_links.py does, so the
sitemap self-heals when a new page lands — plus every blog post view URL
from data/posts.json. Placeholder posts (excerpt contains "PLACEHOLDER") are
excluded so crawlers only ever see real content — they reappear
automatically once a real post replaces them. Run after add_post.py /
add_item.py, or just before you push; idempotent.

Canonical base URL is taken from data/site.json -> site.canonicalBase
(falls back to the GitHub Pages URL). Update that field when the custom
domain goes live.

--langs en,fr (optional): also emits <xhtml:link rel="alternate" hreflang="...">
entries per URL (PLAN-SITE-100 phase 5 step 51/52). Off by default -- today's
live site has no localized pages deployed, so default output (and every
existing test of it) is byte-for-byte unchanged unless you pass --langs.
"""
import argparse
import json, os, sys, tempfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "data", "site.json")
POSTS = os.path.join(ROOT, "data", "posts.json")
SITEMAP = os.path.join(ROOT, "sitemap.xml")

DEFAULT_BASE = "https://chrisalunlloyd2-sudo.github.io/chrislloyd-io/"

# Explicit priorities for the pages with real landing weight; every other
# discovered static page defaults to 0.7.
PRIORITY = {"index.html": "1.0", "products.html": "0.9", "blog.html": "0.8"}


def base_url():
    try:
        with open(SITE, encoding="utf-8") as f:
            base = (json.load(f).get("site") or {}).get("canonicalBase", "")
        if base:
            return base.rstrip("/") + "/"
    except (OSError, json.JSONDecodeError):
        pass
    return DEFAULT_BASE


def is_placeholder(post):
    # posts.json bodies may embed dict (image) entries between str items —
    # only the str items carry searchable text (task 183 TypeError fix).
    blob = (post.get("excerpt", "") + " " +
            " ".join(b for b in post.get("body", []) if isinstance(b, str)))
    return "PLACEHOLDER" in blob.upper()


AREA_PAGES_FILE = os.path.join(ROOT, "data", "area-pages.json")


def load_area_pages():
    """Slugs of real service-area pages (data/area-pages.json -> pages[].slug).

    Returns [] when the file is missing/malformed so the sitemap never lists
    pages that can't be generated. Empty or placeholder-marked slugs are
    skipped: a page either exists as a real generated file or it's not listed.
    """
    try:
        with open(AREA_PAGES_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return []
    slugs = []
    for page in data.get("pages", []):
        slug = (page.get("slug") or "").strip()
        if not slug or "PLACEHOLDER" in slug.upper():
            continue
        slugs.append(slug + ".html")
    return slugs


def load_static_pages():
    """Every top-level *.html file this site serves — same contract as
    crawl_links.local_pages() in scripts/crawl_links.py. Discovery instead of
    a hardcoded list, so the sitemap self-heals whenever a new root page
    lands."""
    return sorted(f for f in os.listdir(ROOT) if f.endswith(".html"))


def load_posts():
    try:
        with open(POSTS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return []


def write(path, content):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def hreflang_block_for(static_rel_paths, base, langs):
    """static_rel_paths: e.g. ["index.html", "products.html", ...] -- the pages that
    actually go through i18n_splice.py (never the dynamic blog.html?post=... anchors,
    which have no separate per-locale page to point to). Matches i18n_splice.py's own
    index.html -> trailing-slash convention exactly, so this lines up with whatever
    hreflang hrefs splice.py actually writes into those pages."""
    block = {}
    for rel in static_rel_paths:
        hreflangs = {}
        for lang in langs:
            prefix = "" if lang == "en" else lang + "/"
            hreflangs[lang] = base + prefix + ("" if rel == "index.html" else rel)
        hreflangs["x-default"] = base + ("" if rel == "index.html" else rel)
        for lang in langs:
            prefix = "" if lang == "en" else lang + "/"
            loc = base + prefix + ("" if rel == "index.html" else rel)
            block[loc] = hreflangs
    return block


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--langs", default="", help="comma-separated, e.g. en,fr (default: off, unchanged output)")
    args = ap.parse_args(argv)
    langs = [l.strip() for l in args.langs.split(",") if l.strip()]

    base = base_url()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    static_pages = load_static_pages()
    # index, products, blog keep their lead spots and explicit priorities;
    # every other discovered page is 0.7, in sorted order after the lead trio.
    lead = [p for p in ("index.html", "products.html", "blog.html") if p in static_pages]
    urls = [(base + rel, PRIORITY[rel]) for rel in lead]
    urls += [(base + rel, PRIORITY.get(rel, "0.7")) for rel in static_pages if rel not in lead]
    for p in sorted(load_posts(), key=lambda x: x.get("date", ""), reverse=True):
        if is_placeholder(p):
            continue
        urls.append((base + "blog.html?post=" + p["id"], "0.6"))

    hreflang_by_loc = {}
    if langs:
        hreflang_by_loc = hreflang_block_for(static_pages, base, langs)
        # add the non-en locale variants of each discovered static page as
        # their own <url> entries, same priority as the English original
        for rel in static_pages:
            for lang in langs:
                if lang == "en":
                    continue
                loc = base + lang + "/" + ("" if rel == "index.html" else rel)
                urls.append((loc, PRIORITY.get(rel, "0.7")))

    xhtml_ns = ' xmlns:xhtml="http://www.w3.org/1999/xhtml"' if langs else ""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"{xhtml_ns}>',
    ]
    for loc, prio in urls:
        lines += [
            "  <url>",
            f"    <loc>{escape(loc)}</loc>",
            f"    <lastmod>{today}</lastmod>",
            "    <changefreq>monthly</changefreq>",
            f"    <priority>{prio}</priority>",
        ]
        for hl, href in sorted(hreflang_by_loc.get(loc, {}).items()):
            lines.append(f'    <xhtml:link rel="alternate" hreflang="{escape(hl)}" href="{escape(href)}"/>')
        lines.append("  </url>")
    lines.append("</urlset>")
    write(SITEMAP, "\n".join(lines) + "\n")
    print(f"sitemap.xml: {len(urls)} URLs (base {base})" + (f" + hreflang for {langs}" if langs else ""))


if __name__ == "__main__":
    sys.exit(main())