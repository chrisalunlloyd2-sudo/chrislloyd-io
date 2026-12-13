#!/usr/bin/env python3
"""test_blog_area_links.py — task 181: SITE step 27 blog -> area page links by tag.

Covers scripts/gen_area_pages.area_links_for (pure function, fixture + real
committed data), the tag contract in data/area-pages.json (every page carries
[slug, "edmonton"]), and scripts/add_post --tags storage (lowercased, order
preserved, deduped; real data/posts.json untouched).

Run: python3 scripts/test_blog_area_links.py -v
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import add_post
import gen_area_pages


def real_data():
    with open(os.path.join(ROOT, "data", "area-pages.json"), encoding="utf-8") as fh:
        return json.load(fh)


def fixture_pages():
    """Two-fixture stand-in for area-pages.json 'pages' (order-sensitive)."""
    return [
        {"slug": "alpha", "city": "Alpha", "tags": ["alpha", "metro"]},
        {"slug": "beta", "city": "Beta", "tags": ["beta", "metro"]},
        {"slug": "gamma", "city": "Gamma", "tags": ["gamma"]},
    ]


class TestAreaLinksFor(unittest.TestCase):
    def test_empty_tags_give_no_links(self):
        self.assertEqual(gen_area_pages.area_links_for([]), [])

    def test_unknown_tag_gives_no_links(self):
        self.assertEqual(gen_area_pages.area_links_for(["nonexistent"]), [])

    def test_non_list_or_junk_types_never_raise(self):
        for bad in (None, 42, "edmonton", {"edmonton"}, ("edmonton",)):
            self.assertEqual(gen_area_pages.area_links_for(bad), [],
                             "non-list/empty tags must yield []: %r" % (bad,))
        self.assertEqual(
            gen_area_pages.area_links_for(["metro"], pages="not-a-list"), [])
        self.assertEqual(
            gen_area_pages.area_links_for(["metro"], pages={"alpha": {}}), [])
        # non-string members are skipped, real strings still match
        self.assertEqual(
            len(gen_area_pages.area_links_for([None, 42, "metro"],
                                              pages=fixture_pages())), 2)

    def test_metro_tag_hits_all_fixture_pages_in_page_order(self):
        links = gen_area_pages.area_links_for(["metro"], pages=fixture_pages())
        self.assertEqual([l["slug"] for l in links], ["alpha", "beta"])

    def test_edmonton_hits_exactly_the_four_real_pages_in_order(self):
        links = gen_area_pages.area_links_for(["edmonton"])
        self.assertEqual([l["slug"] for l in links],
                         ["st-albert", "sherwood-park", "leduc", "spruce-grove"])
        self.assertEqual(len(links), 4)

    def test_exact_slug_tag_hits_only_that_page(self):
        links = gen_area_pages.area_links_for(["st-albert"])
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["slug"], "st-albert")

    def test_match_is_case_insensitive(self):
        self.assertEqual(gen_area_pages.area_links_for(["ST-ALBERT"]),
                         gen_area_pages.area_links_for(["st-albert"]))
        self.assertEqual(gen_area_pages.area_links_for(["EdMoNtOn"]),
                         gen_area_pages.area_links_for(["edmonton"]))

    def test_hrefs_are_relative_and_names_come_from_city(self):
        pages = real_data()["pages"]
        links = gen_area_pages.area_links_for(["edmonton"], pages=pages)
        for page, link in zip(pages, links):
            self.assertEqual(link["href"], page["slug"] + ".html")
            self.assertNotIn("/", link["href"])  # relative, same-directory
            self.assertEqual(link["name"], page["city"])

    def test_duplicate_slugs_collapse(self):
        dupes = [
            {"slug": "alpha", "city": "Alpha", "tags": ["alpha", "metro"]},
            {"slug": "alpha", "city": "Alpha", "tags": ["metro"]},
            {"slug": "beta", "city": "Beta", "tags": ["beta", "metro"]},
        ]
        links = gen_area_pages.area_links_for(["alpha", "metro"], pages=dupes)
        self.assertEqual([l["slug"] for l in links], ["alpha", "beta"])

    def test_committed_data_carries_the_tag_contract(self):
        for page in real_data()["pages"]:
            self.assertEqual(page["tags"], [page["slug"], "edmonton"],
                             "data drift on %s" % page["slug"])


class TestAddPostTags(unittest.TestCase):
    def write_post(self, argv):
        """Run scripts.add_post.main() with POSTS redirected to a tmp file.

        subprocess.run is stubbed so gen_sitemap.py never fires, and the real
        data/posts.json is compared byte-for-byte before/after.
        """
        real_path = add_post.POSTS
        with open(real_path, "rb") as fh:
            before = fh.read()
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp_path = os.path.join(tmpdir.name, "posts.json")
        argv = ["add_post.py", "--title", "Tagged post", "--date", "2026-12-13",
                "--excerpt", "Test.", "--body", "Para one."] + argv
        with mock.patch.object(add_post, "POSTS", tmp_path), \
             mock.patch.object(add_post.subprocess, "run") as fake_run, \
             mock.patch.object(sys, "argv", argv):
            add_post.main()
        # subprocess.run was intercepted (posts-only main); no real gen_sitemap fired
        self.assertEqual(fake_run.call_count, 1)
        self.assertIn("gen_sitemap.py", str(fake_run.call_args))
        with open(real_path, "rb") as fh:
            after = fh.read()
        self.assertEqual(before, after, "real data/posts.json mutated")
        with open(tmp_path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_tags_stored_lowercased_deduped_in_order(self):
        posts = self.write_post(
            ["--tags", "ST-ALBERT", "--tags", "Edmonton", "--tags", "st-albert",
             "--tags", "   "])
        entry = [p for p in posts if p["title"] == "Tagged post"][0]
        self.assertEqual(entry["tags"], ["st-albert", "edmonton"])

    def test_no_tags_flag_still_yields_an_empty_list(self):
        posts = self.write_post([])
        entry = [p for p in posts if p["title"] == "Tagged post"][0]
        self.assertEqual(entry["tags"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
