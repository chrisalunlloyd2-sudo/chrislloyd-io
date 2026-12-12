#!/usr/bin/env python3
"""content_density.py — SITE step 23 (task 176): the content-density gate.

Given data/area-pages.json, a page is generated ONLY if
  (a) its owner-written fields are non-empty (intro list non-empty with no
      blank paragraphs; drivingContext non-empty after strip — city, region
      and slug are identifiers, not gated, but they do count as page text),
  and (b) its text shares < 60% of trigrams with EVERY sibling page.

Pinned metric (measured 2026-12-12, task 176): page text = drivingContext +
intro paragraphs + city + region joined with " " and lowercased; every char
outside [a-z0-9] maps to '#'; trigrams are all 3-char windows;
shared_frac(A, B) = |A & B| / min(|A|, |B|) (min == 0 -> 1.0, fail-closed).
Reproduces the pinned measurement: all four real pages pass, worst pair
sherwood-park/spruce-grove at 0.533.

Importable with no side effects; stdlib only.

CLI (run from the repo root):
  python3 scripts/content_density.py          human report, exit 0 iff
                                              >=1 page and all pass, else 1
  python3 scripts/content_density.py --json   machine report only
"""
import argparse
import itertools
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "area-pages.json")

THRESHOLD = 0.60


def page_text(page):
    """Pinned text corpus for one page: drivingContext + intro + city + region."""
    intro = page.get("intro") or []
    if not isinstance(intro, list):
        intro = []
    parts = [str(page.get("drivingContext") or "")]
    parts.extend(str(p) for p in intro)
    parts.append(str(page.get("city") or ""))
    parts.append(str(page.get("region") or ""))
    return " ".join(parts).lower()


def trigrams(text):
    """All 3-char windows; every char outside [a-z0-9] first mapped to '#'."""
    t = re.sub(r"[^a-z0-9]", "#", text)
    return set(t[i:i + 3] for i in range(len(t) - 2))


def shared_frac(a, b):
    """|A n B| / min(|A|, |B|) over trigram sets; min == 0 -> 1.0 (fail-closed)."""
    den = min(len(a), len(b))
    if den == 0:
        return 1.0
    return len(a & b) / den


def field_check(page):
    """(ok, reasons) for the owner-written prose: intro + drivingContext."""
    reasons = []
    intro = page.get("intro")
    if not isinstance(intro, list) or not intro:
        reasons.append("intro is empty or not a list")
    else:
        for i, p in enumerate(intro):
            if not isinstance(p, str) or not p.strip():
                reasons.append(f"intro paragraph {i} is blank")
    dc = page.get("drivingContext")
    if not isinstance(dc, str) or not dc.strip():
        reasons.append("drivingContext is empty")
    return (not reasons), reasons


def passing_pages(data):
    """Gate a whole data dict -> (list_of_passing_pages, report).

    report is one dict per input page (input order preserved):
      {"slug": ..., "pass": bool, "reasons": [str, ...]}
    Similarity reasons name each sibling whose shared_frac >= THRESHOLD.
    Field-failing pages are not used as similarity siblings.
    """
    pages = data.get("pages") or []
    report = []
    ok_pages = []
    for page in pages:
        ok, reasons = field_check(page)
        if ok:
            ok_pages.append(page)
        else:
            report.append({"slug": page.get("slug", "?"), "pass": False,
                           "reasons": reasons})

    grams = {id(p): trigrams(page_text(p)) for p in ok_pages}
    pairs = {}
    for a, b in itertools.combinations(ok_pages, 2):
        frac = shared_frac(grams[id(a)], grams[id(b)])
        pairs[(id(a), id(b))] = frac
        pairs[(id(b), id(a))] = frac

    by_id = {id(p): p for p in ok_pages}
    ok_slugs = set()
    for page in ok_pages:
        reasons = [
            f"text {pairs[(id(page), other_id)]:.3f} shared with sibling "
            f"'{by_id[other_id].get('slug', '?')}' (threshold {THRESHOLD})"
            for other_id in by_id
            if other_id != id(page)
            and pairs[(id(page), other_id)] >= THRESHOLD
        ]
        if reasons:
            report.append({"slug": page.get("slug", "?"), "pass": False,
                           "reasons": reasons})
        else:
            report.append({"slug": page.get("slug", "?"), "pass": True,
                           "reasons": []})
            ok_slugs.add(id(page))

    report.sort(key=lambda r: next(i for i, p in enumerate(pages)
                                   if p.get("slug", "?") == r["slug"]))
    return [p for p in ok_pages if id(p) in ok_slugs], report


def max_pair(data):
    """Worst sibling pair among field-passing pages: (a_slug, b_slug, frac) or None."""
    pages = [p for p in (data.get("pages") or [])
             if field_check(p)[0]]
    grams = [(p.get("slug", "?"), trigrams(page_text(p))) for p in pages]
    best = None
    for (sa, ga), (sb, gb) in itertools.combinations(grams, 2):
        frac = shared_frac(ga, gb)
        if best is None or frac > best[2]:
            best = (sa, sb, frac)
    return best


def load_data():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description="content-density gate (SITE step 23)")
    ap.add_argument("--json", action="store_true", help="machine report only")
    args = ap.parse_args(argv)

    passing, report = passing_pages(load_data())
    all_pass = len(passing) == len(report) and bool(passing)
    maxp = max_pair(load_data())

    if args.json:
        print(json.dumps({
            "threshold": THRESHOLD,
            "total": len(report),
            "passing": len(passing),
            "all_pass": all_pass,
            "max_pair": None if maxp is None else {
                "a": maxp[0], "b": maxp[1], "frac": round(maxp[2], 4)},
            "pages": report,
        }, indent=2, ensure_ascii=False))
    else:
        for entry in report:
            if entry["pass"]:
                print(f"PASS {entry['slug']}")
            else:
                print(f"FAIL {entry['slug']} — {'; '.join(entry['reasons'])}")
        print(f"{len(passing)}/{len(report)} pages pass"
              + ("" if maxp is None else
                 f" (max pair {maxp[2]:.3f} {maxp[0]}/{maxp[1]})"))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
