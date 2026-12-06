"""Run with python -m unittest discover -s tools."""
import itertools
import re
import tempfile
import unittest
from xml.etree import ElementTree
from contextlib import redirect_stdout
from email.message import Message
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

import github
import refresh
import update_featured as featured
from featured_thumbnail import emblem, render, title_layout


def repository(name, **fields):
    return {
        "__typename": "Repository",
        "id": "id:" + name,
        "name": name,
        "nameWithOwner": f"Shilo/{name}",
        "description": None,
        "url": f"https://github.com/Shilo/{name}",
        "homepageUrl": None,
        "visibility": "PUBLIC",
        "isDisabled": False,
        "isArchived": False,
        "isFork": False,
        "usesCustomOpenGraphImage": False,
        "openGraphImageUrl": None,
        **fields,
    }


class FeaturedTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.readme = root / "README.md"
        self.original = "# Profile\n\n<!-- featured:start -->\nold\n<!-- featured:end -->\n\n### Tools\nKeep this.\n"
        self.readme.write_text(self.original, encoding="utf-8")
        self.images = root / featured.IMAGE_DIR
        for target, value in (("ROOT", root), ("README", self.readme)):
            patcher = patch.object(featured, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_cap_and_pin_order(self):
        pins = [repository(name) for name in "abcdef"]
        for order in itertools.permutations(pins):
            self.assertEqual(featured.pin_cards(order), list(order[:4]))

    def test_mixed_pins_skip_gists_private_and_disabled(self):
        pins = [
            {"__typename": "Gist"},
            repository("secret", visibility="PRIVATE"),
            repository("disabled", isDisabled=True),
            repository("archive", isArchived=True),
            repository("fork", isFork=True),
            repository("org-repo", nameWithOwner="other/org-repo", url="https://github.com/other/org-repo"),
        ]
        block, _, _ = featured.prepare(pins)
        self.assertIn(">archive</a>", block)
        self.assertIn(">fork</a>", block)
        self.assertIn(">other/org-repo</a>", block)
        self.assertNotIn("secret", block)
        self.assertNotIn("disabled", block)

    def test_empty_replaces_only_featured(self):
        featured.apply(featured.prepare([]))
        self.assertEqual(self.readme.read_text(encoding="utf-8"), self.original.replace("old\n", "\n"))

    def test_invalid_markers_rejected_before_image_requests(self):
        self.readme.write_text(self.original.replace("<!-- featured:end -->", "broken"), encoding="utf-8")
        with patch.object(featured, "download_image") as fetch, self.assertRaises(ValueError):
            featured.prepare([repository("new")])
        fetch.assert_not_called()

    def test_invalid_source_rejected(self):
        with self.assertRaises(ValueError):
            featured.prepare([repository("new", url="https://different.example/new")])
        self.assertEqual(self.readme.read_text(encoding="utf-8"), self.original)

    def test_description_preserves_text_and_escapes_html(self):
        pin = repository(
            "unknown-project",
            description="Make <b>art</b> & test it at https://example.com/demo. See <https://example.com/docs>.",
            homepageUrl="javascript:alert(1)",
        )
        text, _, _ = featured.prepare([pin])
        self.assertIn("Make &lt;b&gt;art&lt;/b&gt; &amp; test it at. See.", text)
        self.assertNotIn("https://example.com", text)
        self.assertNotIn("javascript:", text)
        self.assertRegex(text, r'<img src="assets/featured/[0-9a-f]{16}-title\.svg"')

    def test_description_exceptions_keep_live_copy(self):
        doll = repository("PixelDoll", description="New copy. Not an official PixelLab app. https://pixeldoll.app/")
        self.assertEqual(featured.description_for(doll), "New copy.")
        colorfetti = repository("colorfetti", description="New copy.")
        self.assertEqual(featured.description_for(colorfetti), "New copy.")

    def test_url_stripping_preserves_balanced_brackets(self):
        pin = repository("unknown", description="Read (see https://example.com/path) or [docs https://example.com/A_(B)].")
        self.assertEqual(featured.description_for(pin), "Read (see) or [docs].")
        pin["description"] = "An editor (https://example.com/)."
        self.assertEqual(featured.description_for(pin), "An editor.")

    def test_custom_image_cache_and_cleanup(self):
        image_url = "https://repository-images.githubusercontent.com/1/original"
        pin = repository("new", usesCustomOpenGraphImage=True, openGraphImageUrl=image_url)
        with patch.object(featured, "download_image", return_value=("png", b"test")) as fetch:
            featured.apply(featured.prepare([pin]))
            featured.apply(featured.prepare([pin]))
        fetch.assert_called_once_with(image_url)
        cached = next(self.images.iterdir())
        self.assertIn(cached.name, self.readme.read_text(encoding="utf-8"))
        changed_pin = dict(pin, openGraphImageUrl=image_url + "-replacement")
        with patch.object(featured, "download_image", side_effect=URLError("test timeout")):
            featured.apply(featured.prepare([changed_pin]))
        self.assertTrue(cached.is_file())
        self.assertIn(cached.name, self.readme.read_text(encoding="utf-8"))
        unrelated = self.images / "README.txt"
        unrelated.write_text("keep", encoding="utf-8")
        featured.apply(featured.prepare([dict(pin, usesCustomOpenGraphImage=False)]))
        self.assertFalse(cached.exists())
        self.assertTrue(unrelated.is_file())

    def test_default_and_untrusted_images_never_download(self):
        with patch.object(featured, "download_image") as fetch:
            for pin in (
                repository("default", openGraphImageUrl="https://opengraph.githubassets.com/default"),
                repository("unsafe", openGraphImageUrl="https://example.com/image", usesCustomOpenGraphImage=True),
            ):
                text, _, _ = featured.prepare([pin])
                self.assertIn("-title.svg", text)
        fetch.assert_not_called()

    def test_mixed_row_fallback_is_a_stable_16_by_9_image(self):
        curated = self.readme.parent / "assets/pixiful.png"
        curated.parent.mkdir()
        curated.write_bytes(b"curated")
        pin = repository("PixelLab-Backpack-&-a-very-long-name")
        prepared = featured.prepare([pin, repository("pixiful")])
        block, writes, _ = prepared
        self.assertEqual(block.count("<img "), 2)
        self.assertIn('src="assets/pixiful.png"', block)
        path, image = next(iter(writes.items()))
        svg = ElementTree.fromstring(image)
        self.assertEqual((svg.attrib["width"], svg.attrib["height"]), ("800", "450"))
        self.assertIn(b"&amp;", image)
        self.assertEqual(len(svg.findall(".//{http://www.w3.org/2000/svg}g/{http://www.w3.org/2000/svg}text")), 2)
        featured.apply(prepared)
        self.assertTrue((self.readme.parent / path).is_file())
        self.assertEqual(featured.prepare([repository("pixiful"), pin])[1], {})
        renamed = dict(pin, name="Renamed", usesCustomOpenGraphImage=True,
                       openGraphImageUrl="https://repository-images.githubusercontent.com/1/preview")
        with patch.object(featured, "download_image", side_effect=URLError("test timeout")):
            self.assertIn(b"Renamed", featured.prepare([renamed])[1][path])
        featured.apply(featured.prepare([repository("pixiful")]))
        self.assertFalse((self.readme.parent / path).exists())

    def test_thumbnail_title_emblem_and_cursor_geometry(self):
        namespace = {"s": "http://www.w3.org/2000/svg"}
        cases = ("Pixilate", "PixelLab Backpack", "X", "W" * 100, "開発者向け画像編集ツール")
        for name in cases:
            with self.subTest(name=name):
                svg = ElementTree.fromstring(render(name, name, "shilo.github.io"))
                url = svg.find("s:text", namespace)
                title = svg.findall("s:g/s:text", namespace)
                emblem = svg.find("s:svg", namespace)
                cursor = svg.findall("s:rect", namespace)[-1]
                last = title[-1].attrib
                self.assertEqual(url.text, "shilo.github.io")
                self.assertLess(int(url.attrib["y"]), int(title[0].attrib["y"]))
                top = int(emblem.attrib["y"])
                bottom = top + int(emblem.attrib["height"])
                self.assertEqual((top, bottom), (166, 285))
                self.assertLessEqual(int(emblem.attrib["x"]) + int(emblem.attrib["width"]) + 16,
                                     int(url.attrib["x"]))
                if name == "Pixilate":
                    self.assertEqual(len(title), 1)
                    self.assertEqual(top, int(url.attrib["y"]) - 23)
                    self.assertEqual(bottom, int(last["y"]) + 1)
                if name == "PixelLab Backpack":
                    self.assertEqual(len(title), 2)
                    self.assertLess(int(url.attrib["y"]) - 23, top)
                    self.assertGreater(int(last["y"]), bottom)
                self.assertLessEqual(len(title), 2)
                self.assertEqual(int(cursor.attrib["x"]), int(last["x"]) + int(last["textLength"]) + 12)
                self.assertLessEqual(int(cursor.attrib["x"]) + int(cursor.attrib["width"]), 800 - 64)
                self.assertEqual(svg.find("s:title", namespace).text, name)
        self.assertEqual(render("Pixilate", "pixilate", "shilo.github.io"),
                         render("Pixilate", "PIXILATE", "shilo.github.io"))

    def test_thumbnail_wraps_at_word_boundaries(self):
        self.assertEqual(title_layout("PixelLab Backpack")[0], ["PixelLab", "Backpack"])
        self.assertEqual(title_layout("FloatingCombatText")[0], ["Floating", "CombatText"])
        self.assertEqual(title_layout("GameMaker-Character-Creation")[0], ["GameMaker-", "Character-Creation"])
        lines, _ = title_layout("SD2-Caffeine-Mod-Dynamic-Soda-System")
        self.assertTrue(lines[1][0].isalnum())
        self.assertTrue(lines[1].endswith("…"))
        lines, _ = title_layout("W" * 100)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[1].endswith("…"))

    def test_emblem_fills_the_fixed_height_for_many_hashes(self):
        for seed in range(128):
            svg = ElementTree.fromstring(emblem(f"project-{seed}", {"prompt": "green", "key": "amber"}))
            left, top, width, height = map(int, svg.attrib["viewBox"].split())
            cells = {(int(col), int(row)) for col, row in re.findall(r"M(\d) (\d)h1", svg[0].attrib["d"])}
            self.assertEqual(cells, {(4 - col, row) for col, row in cells})
            self.assertGreaterEqual(len({(min(col, 4 - col), row) for col, row in cells}), 5)
            self.assertEqual(min(col for col, _ in cells), left)
            self.assertEqual(max(col for col, _ in cells), left + width - 1)
            self.assertEqual(svg.attrib["preserveAspectRatio"], "xMinYMid meet")
            self.assertEqual(min(row for _, row in cells), top)
            self.assertEqual(max(row for _, row in cells), top + height - 1)
            self.assertGreaterEqual(height, 4)
            self.assertGreaterEqual(int(svg.attrib["width"]), width * int(svg.attrib["height"]) / height)

    def test_oversize_and_content_type_are_checked(self):
        for media_type, data in (
            ("image/png", b"not an image"),
            ("text/html", b"<html>"),
            ("image/png", b"\x89PNG\r\n\x1a\n" + b"x" * featured.IMAGE_LIMIT),
        ):
            response = BytesIO(data)
            response.headers = Message()
            response.headers["Content-Type"] = media_type
            with patch.object(featured, "build_opener") as opener, self.assertRaises(ValueError):
                opener.return_value.open.return_value = response
                featured.download_image("https://repository-images.githubusercontent.com/1/test")

    def test_pin_response_validation(self):
        for total, nodes in ((1, []), (2, [repository("one"), None]), (1, [{"__typename": "Repository"}]), (0, [])):
            user = {"itemShowcase": {"hasPinnedItems": True}, "pinnedItems": {"totalCount": total, "nodes": nodes}}
            with patch.object(github, "_graphql", return_value={"user": user}):
                with self.assertRaises(ValueError):
                    github.pinned_items("Shilo")
        user = {"itemShowcase": {"hasPinnedItems": False}, "pinnedItems": {"totalCount": 0, "nodes": []}}
        with patch.object(github, "_graphql", return_value={"user": user}):
            self.assertEqual(github.pinned_items("Shilo"), [])

    def test_pin_api_failure_preserves_featured_and_allows_other_updates(self):
        with (
            patch.object(github, "public_repos", return_value=[]),
            patch.object(github, "public_gist_count", return_value=0),
            patch.object(github, "pinned_items", side_effect=RuntimeError("offline")),
            patch.object(refresh.build_header, "main") as header,
            patch.object(refresh.update_releases, "main") as releases,
            patch.object(featured, "apply") as apply,
        ):
            refresh.main()
        header.assert_called_once_with([], 0)
        releases.assert_called_once_with([])
        apply.assert_not_called()

    def test_gist_api_failure_still_refreshes_featured(self):
        with (
            patch.object(github, "public_repos", return_value=[]),
            patch.object(github, "public_gist_count", side_effect=RuntimeError("forbidden")),
            patch.object(github, "pinned_items", return_value=[repository("new")]),
            patch.object(refresh.build_header, "main") as header,
            patch.object(refresh.update_releases, "main") as releases,
        ):
            refresh.main()
        header.assert_called_once_with([], None)
        releases.assert_called_once_with([])
        self.assertIn(">new</a>", self.readme.read_text(encoding="utf-8"))
