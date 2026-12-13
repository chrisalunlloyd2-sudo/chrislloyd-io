#!/usr/bin/env python3
"""test_breadcrumb_schema.py — task 180: SITE step 26 BreadcrumbList JSON-LD.

Covers scripts/gen_area_pages.breadcrumb_jsonld (pure function), its render()
wiring (exactly one added head block per generated page), the real committed
area pages, and the check_schema_data.py breadcrumb contract (subprocess).

Run: python3 scripts/test_breadcrumb_schema.py -v
"""
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import gen_area_pages


def real_data():
    with open(os.path.join(ROOT, "data", "area-pages.json"), encoding="utf-8") as fh:
        return json.load(fh)


def ld_blocks(html):
    return [json.loads(m.group(1)) for m in re.finditer(
        r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.DOTALL)]


def fixture_page():
    return {"slug": "st-albert", "city": "St. Albert", "region": "AB",
            "drivingContext": "about 20 minutes from the shop",
            "intro": ["<p>Fixture intro.</p>"]}


class TestBreadcrumbJsonld(unittest.TestCase):
    def test_valid_json_with_context_and_type(self):
        data = json.loads(gen_area_pages.breadcrumb_jsonld("https://x/", "abc", "Alpha"))
        self.assertEqual(data["@context"], "https://schema.org")
        self.assertEqual(data["@type"], "BreadcrumbList")
        self.assertEqual(data["itemListElement"][0]["@type"], "ListItem")

    def test_positions_strictly_ascending(self):
        data = json.loads(gen_area_pages.breadcrumb_jsonld("https://x/", "abc", "Alpha"))
        poss = [e["position"] for e in data["itemListElement"]]
        self.assertEqual(poss, sorted(poss))
        self.assertEqual(len(set(poss)), len(poss))
        self.assertEqual(poss[0], 1)

    def test_item_urls_match_base_and_data_slugs(self):
        base = gen_area_pages.base_url()
        for page in real_data()["pages"]:
            data = json.loads(
                gen_area_pages.breadcrumb_jsonld(base, page["slug"], page["city"]))
            self.assertEqual(data["itemListElement"][0]["item"], base)
            self.assertEqual(data["itemListElement"][0]["name"], "Home")
            self.assertEqual(data["itemListElement"][1]["item"],
                             base + page["slug"] + ".html")
            self.assertEqual(data["itemListElement"][1]["name"], page["city"])

    def test_render_output_exactly_one_crumb_block(self):
        html = gen_area_pages.render(fixture_page(), is_draft=False, faq_entries=[])
        crumbs = [b for b in ld_blocks(html) if b.get("@type") == "BreadcrumbList"]
        self.assertEqual(len(crumbs), 1)
        self.assertEqual(json.dumps(html).count("BreadcrumbList"), 1)
        self.assertLess(html.find("BreadcrumbList"), html.find("</head>"))
        crumb = crumbs[0]
        self.assertEqual(crumb["itemListElement"][1]["item"],
                         gen_area_pages.base_url() + "st-albert.html")

    def test_render_crumb_comes_after_faq_block(self):
        html = gen_area_pages.render(
            fixture_page(), is_draft=False,
            faq_entries=[{"q": "Q?", "a": "A.", "areas": ["all"]}])
        self.assertEqual(html.count("BreadcrumbList"), 1)
        self.assertGreater(html.find("BreadcrumbList"), html.find("FAQPage"))
        # exactly one added block vs the pre-breadcrumb render: 3 head ld+json total
        self.assertEqual(len(ld_blocks(html)), 3)

    def test_real_area_pages_carry_the_crumb(self):
        base = gen_area_pages.base_url()
        for page in real_data()["pages"]:
            html = open(os.path.join(ROOT, page["slug"] + ".html"),
                        encoding="utf-8").read()
            crumbs = [b for b in ld_blocks(html)
                      if b.get("@type") == "BreadcrumbList"]
            self.assertEqual(len(crumbs), 1, page["slug"])
            self.assertEqual(crumbs[0]["itemListElement"][-1]["item"],
                             base + page["slug"] + ".html")


class TestCheckSchemaDataContract(unittest.TestCase):
    def test_check_schema_data_passes_with_breadcrumb_checks(self):
        rc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "check_schema_data.py")],
            capture_output=True, text=True)
        self.assertEqual(rc.returncode, 0, rc.stdout + rc.stderr)
        self.assertIn("exactly one BreadcrumbList JSON-LD", rc.stdout)
        self.assertIn("breadcrumb position-2 item is this page's URL", rc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
