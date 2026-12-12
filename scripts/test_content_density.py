#!/usr/bin/env python3
"""test_content_density.py — task 176: SITE step 23 content-density gate.

Covers scripts/content_density.py (pinned trigram metric, owner-field check,
passing_pages gate) and its wiring into scripts/gen_area_pages.py build_all.
Tests 1-3 are synthetic fixtures; test 4 pins the 2026-12-12 measurement on
the REAL data/area-pages.json; test 5 verifies only passing pages are written.

Run: python3 scripts/test_content_density.py -v
"""
import itertools
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import content_density
import gen_area_pages


def real_data():
    with open(os.path.join(ROOT, "data", "area-pages.json"), encoding="utf-8") as fh:
        return json.load(fh)


def page(slug, intro, driving, city="Testville", region="AB"):
    return {"slug": slug, "city": city, "region": region,
            "drivingContext": driving, "intro": intro}


def pairwise_fracs(pages):
    grams = [(p["slug"], content_density.trigrams(content_density.page_text(p)))
             for p in pages]
    return {frozenset((sa, sb)): content_density.shared_frac(ga, gb)
            for (sa, ga), (sb, gb) in itertools.combinations(grams, 2)}


class TestTrigramMetric(unittest.TestCase):
    """Pinned metric + gate on synthetic fixtures."""

    def test_identical_texts_frac_1_fail(self):
        intro = ["Alpha bravo charlie delta echo foxtrot golf hotel india juliet."]
        a = page("dupe-a", intro, "north of test centre")
        b = page("dupe-b", intro, "north of test centre")
        ga = content_density.trigrams(content_density.page_text(a))
        gb = content_density.trigrams(content_density.page_text(b))
        self.assertEqual(content_density.shared_frac(ga, gb), 1.0)
        passing, report = content_density.passing_pages(
            {"pages": [dict(a), dict(b, intro=list(intro))]})
        self.assertEqual(passing, [])
        self.assertEqual({r["slug"] for r in report if not r["pass"]},
                         {"dupe-a", "dupe-b"})

    def test_synthetic_near_duplicate_over_threshold_fails(self):
        base = ("Painters serving the area with tidy preparation and clean "
                "lines across interior rooms, trim, ceilings and exterior "
                "siding all year long.")
        a = page("near-a", [base], "east of test centre")
        b = page("near-b", [base.replace("interior rooms", "inner rooms")],
                 "east of test centre")
        frac = content_density.shared_frac(
            content_density.trigrams(content_density.page_text(a)),
            content_density.trigrams(content_density.page_text(b)))
        self.assertGreater(frac, content_density.THRESHOLD)
        passing, report = content_density.passing_pages(
            {"pages": [dict(a), dict(b)]})
        self.assertEqual([p["slug"] for p in passing], [])
        for r in report:
            self.assertFalse(r["pass"], r)
            self.assertTrue(any("shared with sibling" in s for s in r["reasons"]))

    def test_field_check_catches_empty_owner_prose(self):
        cases = [
            (page("f1", [], "south of nowhere"), "intro is empty"),
            (page("f2", ["Good first line.", "   "], "south of nowhere"),
             "intro paragraph 1 is blank"),
            (page("f3", ["Good first line."], "   "), "drivingContext is empty"),
            ({"slug": "f4", "city": "X", "region": "AB"}, "intro is empty"),
        ]
        for pg, expect in cases:
            with self.subTest(slug=pg["slug"]):
                ok, reasons = content_density.field_check(pg)
                self.assertFalse(ok)
                self.assertTrue(any(expect in r for r in reasons), reasons)
                ok2, _ = content_density.field_check(
                    page("ok", ["Real copy."], "north of nowhere"))
                self.assertTrue(ok2)


class TestRealData(unittest.TestCase):
    """Pinned 2026-12-12 measurement: real pages pass, pairs < 0.60."""

    def test_real_pages_all_pass_pairwise_under_threshold(self):
        data = real_data()
        slugs = [p["slug"] for p in data["pages"]]
        self.assertEqual(
            slugs, ["st-albert", "sherwood-park", "leduc", "spruce-grove"])
        passing, report = content_density.passing_pages(data)
        self.assertEqual([p["slug"] for p in passing], slugs, report)
        self.assertTrue(all(r["pass"] for r in report), report)
        fracs = pairwise_fracs(data["pages"])
        for pair, frac in fracs.items():
            self.assertLess(frac, content_density.THRESHOLD, pair)
        best = content_density.max_pair(data)
        self.assertIsNotNone(best)
        self.assertEqual({best[0], best[1]}, {"sherwood-park", "spruce-grove"})
        self.assertGreaterEqual(best[2], 0.50)
        self.assertLess(best[2], content_density.THRESHOLD)


class TestWiring(unittest.TestCase):
    """gen_area_pages.build_all writes only pages that pass the gate."""

    def test_build_all_skips_failing_page(self):
        good1 = page("wire-good-1", ["Distinct copy one about trim and walls."],
                     "north of test centre", city="Onetown")
        good2 = page("wire-good-2", ["Distinct copy two about siding."], "far west",
                     city="Twotown")
        bad = {"slug": "wire-bad", "city": "Badtown", "region": "AB",
               "drivingContext": "somewhere", "intro": []}
        data = {"pages": [good1, bad, good2]}
        old = (gen_area_pages.ROOT, gen_area_pages.DATA, gen_area_pages.FAQ)
        try:
            with tempfile.TemporaryDirectory() as td:
                gen_area_pages.ROOT = td
                with tempfile.TemporaryDirectory() as tdd:
                    data_path = os.path.join(tdd, "data.json")
                    with open(data_path, "w", encoding="utf-8") as fh:
                        json.dump(data, fh)
                    faq_path = os.path.join(tdd, "faq.json")
                    with open(faq_path, "w", encoding="utf-8") as fh:
                        json.dump({"faq": []}, fh)
                    gen_area_pages.DATA = data_path
                    gen_area_pages.FAQ = faq_path
                    specs, is_draft = gen_area_pages.build_all()
                    self.assertEqual([s[1]["slug"] for s in specs],
                                     ["wire-good-1", "wire-good-2"])
                    self.assertNotIn("wire-bad", [s[1]["slug"] for s in specs])
                    gen_area_pages.main()
                    written = set(os.listdir(td))
                self.assertIn("wire-good-1.html", written)
                self.assertIn("wire-good-2.html", written)
                self.assertNotIn("wire-bad.html", written)
        finally:
            gen_area_pages.ROOT, gen_area_pages.DATA, gen_area_pages.FAQ = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
