#!/usr/bin/env python3
"""check_schema_data.py — deterministic task-029 structured-data validator (no LLM).

Asserts the JSON-LD contracts WITHOUT a browser:
  1. index.html #local-business-jsonld parses and its NAP triple (name,
     telephone, streetAddress/postalCode) matches data/site.json.
  2. Index block carries url/image/logo/sameAs; placeholder socials are absent.
  3. Area pages (st-albert, sherwood-park, leduc, spruce-grove) each carry a
     JSON-LD block that parses and matches the same NAP, plus exactly one
     BreadcrumbList crumb whose URLs follow gen_area_pages.base_url() truth:
     2 levels, Home at the canonical base -> the page itself (task 180).
  4. data/faq.json: at least 6 entries, each with non-empty q and a (FAQPage contract
     served by assets/main.js renderFAQ — no static duplicate in the HTML).
     Entries may also carry "areas": [page slugs or "all"] — every generated area
     page then shows a static FAQ section plus a matching FAQPage JSON-LD for
     exactly the tagged entries (task 106; the no-static-duplicate ban is scoped
     to index.html only).

Run: python3 scripts/check_schema_data.py   (exit 0 = pass, 1 = failures)
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
failures = []

AREA_SLUGS = ["st-albert", "sherwood-park", "leduc", "spruce-grove"]
try:
    with open(os.path.join(ROOT, "data", "area-pages.json"), encoding="utf-8") as f:
        AREA_CITY = {p["slug"]: p["city"] for p in json.load(f).get("pages", [])}
except (OSError, json.JSONDecodeError):
    AREA_CITY = {}
PAGES_BASE = "https://chrisalunlloyd2-sudo.github.io/chrislloyd-io/"
# Generator truth is gen_area_pages.base_url(): site.json canonicalBase (rstrip "/"
# + "/") when set, else the default Pages base above.
DEFAULT_PAGES_BASE = PAGES_BASE
try:
    _cb = (json.load(open(os.path.join(ROOT, "data", "site.json"),
                          encoding="utf-8")).get("site", {}).get("canonicalBase") or "").strip()
    if _cb:
        PAGES_BASE = _cb.rstrip("/") + "/"
except (OSError, json.JSONDecodeError):
    pass
GITHUB_URL = "https://github.com/chrisalunlloyd2-sudo"
EXPECTED_SAMEAS = [s["url"] for s in json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "site.json"), encoding="utf-8")).get("socials", []) if s.get("url") and s.get("placeholder") is False]

# site.json phone is display-formatted; the JSON-LD wire format is E.164-style.
EXPECT_NAP = {
    "name": "Chris Alun Lloyd Ltd",
    "telephone": "+1-587-926-4323",
    "streetAddress": "10412 66 Ave NW",
    "postalCode": "T6H 1V9",
}


def check(label, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + label + ((" — " + detail) if detail else ""))
    if not cond:
        failures.append(label)


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def jsonld_blocks(html):
    out = []
    for m in re.finditer(
        r'<script type="application/ld\+json"[^>]*>(.*?)</script>',
        html, re.DOTALL,
    ):
        try:
            out.append(json.loads(m.group(1)))
        except json.JSONDecodeError as exc:
            out.append({"__parse_error__": str(exc)})
    return out


def nap_ok(biz, where):
    addr = biz.get("address") or {}
    for key, want in EXPECT_NAP.items():
        got = biz.get(key) if key != "streetAddress" and key != "postalCode" else addr.get(key)
        check(f"[{where}] NAP {key} matches site.json", got == want, f"got {got!r}")


def biz_blocks(where, blocks):
    biz = [b for b in blocks if b.get("@type") == "HomeAndConstructionBusiness" and "__parse_error__" not in b]
    return biz[0] if biz else None


# --- 1+2: index.html LocalBusiness -------------------------------------------
index_html = read("index.html")
site = json.loads(read("data/site.json")).get("site", {})
blocks = jsonld_blocks(index_html)
check("index.html JSON-LD blocks all parse as JSON",
      all("__parse_error__" not in b for b in blocks),
      "; ".join(b["__parse_error__"] for b in blocks if "__parse_error__" in b))
biz = biz_blocks("index", blocks)
check("index.html has LocalBusiness JSON-LD", biz is not None)
if biz:
    nap_ok(biz, "index")
    check("[index] url is the Pages URL", biz.get("url") == PAGES_BASE, f"got {biz.get('url')!r}")
    og = PAGES_BASE + "assets/og-image.png"
    check("[index] image absolute og-image", biz.get("image") == og, f"got {biz.get('image')!r}")
    check("[index] logo absolute og-image", biz.get("logo") == og, f"got {biz.get('logo')!r}")
    check("[index] sameAs is exactly the non-placeholder socials", sorted(biz.get("sameAs") or []) == sorted(EXPECTED_SAMEAS),
          f"got {biz.get('sameAs')!r}")
    check("[index] description is the site.json blurb verbatim",
          biz.get("description") == site.get("blurb"), f"got {biz.get('description')!r}")
    same_as = biz.get("sameAs") or []
    site_socials = {s.get("url") for s in json.loads(read("data/site.json")).get("socials", [])
                    if s.get("placeholder") is True}
    check("[index] no placeholder socials in sameAs", not (set(same_as) & site_socials))

# --- 3: area pages ------------------------------------------------------------
for slug in AREA_SLUGS:
    ablocks = jsonld_blocks(read(slug + ".html"))
    check(f"[{slug}] JSON-LD blocks all parse",
          all("__parse_error__" not in b for b in ablocks),
          "; ".join(b["__parse_error__"] for b in ablocks if "__parse_error__" in b))
    abiz = biz_blocks(slug, ablocks)
    check(f"[{slug}] has LocalBusiness JSON-LD", abiz is not None)
    if abiz:
        nap_ok(abiz, slug)
        check(f"[{slug}] url is the per-page Pages URL",
              abiz.get("url") == PAGES_BASE + slug + ".html", f"got {abiz.get('url')!r}")
        check(f"[{slug}] sameAs is exactly the non-placeholder socials", sorted(biz.get("sameAs") or []) == sorted(EXPECTED_SAMEAS),
              f"got {abiz.get('sameAs')!r}")
        city = AREA_CITY.get(slug, slug)
        check(f"[{slug}] description is the page's own meta copy",
              abiz.get("description") ==
              (f"Interior & exterior house painting in {city}, Alberta, "
               f"plus drywall repair and small renovation work. "
               f"Based in nearby Edmonton — tidy prep, honest quotes."),
              f"got {abiz.get('description')!r}")
    crumbs = [b for b in ablocks
              if b.get("@type") == "BreadcrumbList" and "__parse_error__" not in b]
    check(f"[{slug}] exactly one BreadcrumbList JSON-LD", len(crumbs) == 1,
          f"got {len(crumbs)}")
    if len(crumbs) == 1:
        items = [it for it in (crumbs[0].get("itemListElement") or [])
                 if isinstance(it, dict)]
        poss = [it.get("position") for it in items]
        check(f"[{slug}] breadcrumb positions strictly ascending 1..n",
              poss == list(range(1, len(poss) + 1)), f"got {poss!r}")
        if poss and poss != list(range(1, len(poss) + 1)):
            poss = None  # item checks below only make sense on a valid ladder
        if poss and len(items) >= 1:
            check(f"[{slug}] breadcrumb position-1 item is base_url(), named Home",
                  items[0].get("item") == PAGES_BASE and items[0].get("name") == "Home",
                  f"got {items[0].get('item')!r} / {items[0].get('name')!r}")
        if poss and len(items) >= 2:
            check(f"[{slug}] breadcrumb position-2 item is this page's URL",
                  items[1].get("item") == PAGES_BASE + slug + ".html"
                  and items[1].get("name") == AREA_CITY.get(slug, slug),
                  f"got {items[1].get('item')!r} / {items[1].get('name')!r}")

# --- 4: FAQ data contract ------------------------------------------------------
faq = json.loads(read("data/faq.json")).get("faq", [])
check("faq.json has at least 6 entries", len(faq) >= 6, f"got {len(faq)}")
for i, item in enumerate(faq):
    check(f"faq[{i}] non-empty q/a",
          isinstance(item.get("q"), str) and item["q"].strip()
          and isinstance(item.get("a"), str) and item["a"].strip())
check("no static FAQPage JSON-LD duplicate in index.html",
      '"@type"' not in index_html or "FAQPage" not in index_html)

# --- 4b: per-area FAQ tags + static FAQPage blocks on area pages (task 106) ----
# Re-derives the shown-entry filter here (not imported from gen_area_pages) so
# the validator stays an independent check of what the generator renders.
area_slugs = set(AREA_CITY)
valid_area_tags = area_slugs | {"all"}
area_tag_problems = []
for i, item in enumerate(faq):
    areas = item.get("areas")
    if areas is None:
        continue
    if not isinstance(areas, list) or not areas:
        area_tag_problems.append(f"faq[{i}] areas must be a non-empty list, got {areas!r}")
        continue
    for tag in areas:
        if tag not in valid_area_tags:
            area_tag_problems.append(
                f"faq[{i}] area tag {tag!r} is not an area-pages.json slug or \"all\" "
                f"(valid: {', '.join(sorted(valid_area_tags))})")
check("faq.json areas reference real page slugs or \"all\"",
      not area_tag_problems, "; ".join(area_tag_problems))


def shown_area_faq(slug):
    """(q, a) pairs of the entries gen_area_pages would show for this slug."""
    return [(f.get("q"), f.get("a")) for f in faq
            if isinstance(f.get("areas"), list)
            and (slug in f["areas"] or "all" in f["areas"])]


faqpage_problems = []
for slug in AREA_SLUGS:
    area_html = read(slug + ".html")
    shown = shown_area_faq(slug)
    has_section = '<section id="faq"' in area_html
    faqpages = [b for b in jsonld_blocks(area_html) if b.get("@type") == "FAQPage"]
    if shown:
        if not has_section:
            faqpage_problems.append(f"[{slug}] tagged entries exist but no FAQ section rendered")
        if len(faqpages) != 1:
            faqpage_problems.append(f"[{slug}] expected exactly 1 FAQPage JSON-LD, got {len(faqpages)}")
        else:
            got = [(q.get("name"), (q.get("acceptedAnswer") or {}).get("text"))
                   for q in faqpages[0].get("mainEntity", [])]
            if got != shown:
                faqpage_problems.append(f"[{slug}] FAQPage mainEntity {got!r} != shown entries {shown!r}")
    elif has_section or faqpages:
        faqpage_problems.append(f"[{slug}] no tagged entries but FAQ section/FAQPage JSON-LD present")
check("area pages: static FAQPage JSON-LD matches shown entries",
      not faqpage_problems, "; ".join(faqpage_problems))

# --- generator parity guard ----------------------------------------------------
GEN = read("scripts/gen_area_pages.py")
for field in ('"description"', '"image"', '"logo"', '"sameAs"'):
    check(f"gen_area_pages.py emits {field}", field in GEN)

# --- 5: real HTML parse (regex checks cannot see a broken attribute quote) -----
from html.parser import HTMLParser


class HeadScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_head = False
        self.ld_in_head = 0
        self.ld_in_body = 0
        self.meta = set()
        self.has_nav = False
        self.has_mbar = False
        self.fx = False
        self.map_link = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "head":
            self.in_head = True
        elif tag == "body":
            self.in_head = False
        elif tag == "script":
            if a.get("type") == "application/ld+json":
                if self.in_head:
                    self.ld_in_head += 1
                else:
                    self.ld_in_body += 1
            if (a.get("src") or "").endswith("fx.js"):
                self.fx = True
        elif tag == "meta" and a.get("name"):
            self.meta.add(a["name"])
        elif tag == "nav" and a.get("aria-label") == "Main":
            self.has_nav = True
        elif tag == "div" and "mbar" in (a.get("class") or "").split():
            self.has_mbar = True
        elif tag == "a" and "google.com/maps" in (a.get("href") or ""):
            self.map_link = True


for page in ["index"] + AREA_SLUGS + ["products", "blog"]:
    hs = HeadScan()
    hs.feed(read(page + ".html"))
    if page != "products" and page != "blog":
        check(f"[{page}] JSON-LD is a script inside <head> (parsed, not regex)",
              hs.ld_in_head >= 1 and hs.ld_in_body == 0, f"head={hs.ld_in_head} body={hs.ld_in_body}")
    check(f"[{page}] geo.region and geo.placename meta present",
          {"geo.region", "geo.placename"} <= hs.meta or page in ("products", "blog"))
    check(f"[{page}] shared nav, mobile bar and fx.js present",
          hs.has_nav and hs.has_mbar and hs.fx)
    check(f"[{page}] has a Google Maps link", hs.map_link)

for page in ["index"] + AREA_SLUGS:
    for b in jsonld_blocks(read(page + ".html")):
        if b.get("@type") == "HomeAndConstructionBusiness":
            check(f"[{page}] LocalBusiness has hasMap", str(b.get("hasMap", "")).startswith("https://www.google.com/maps"))

sys.exit(1 if failures else 0)