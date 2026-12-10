"""Run with python -m unittest discover -s tools."""
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from unittest.mock import patch

import github
import render
from content import clean_heading, display_name, gist_title, humanize, plus, project_link

TODAY = datetime(2026, 12, 9, tzinfo=timezone.utc)


def repo(name, stars=0, topics=(), created="2026-01-01T00:00:00Z", **fields):
    return {
        "name": name, "description": f"{name} does things.", "url": f"https://github.com/Shilo/{name}",
        "homepage": "", "stars": stars, "archived": False, "created": created, "language": "GDScript",
        "topics": sorted(topics), "release": None, "heading": None, **fields,
    }


def gist(gid, stars=0, created="2020-01-01T00:00:00Z", **fields):
    return {
        "id": gid, "description": f"Gist {gid}.", "url": f"https://gist.github.com/{gid}", "stars": stars,
        "fork": False, "created": created, "files": [{"name": f"{gid}_tool.gd", "language": "GDScript"}], **fields,
    }


def pin(name):
    return {
        "__typename": "Repository", "id": name, "name": name, "nameWithOwner": f"Shilo/{name}",
        "description": "", "url": f"https://github.com/Shilo/{name}", "homepageUrl": None, "visibility": "PUBLIC",
        "isDisabled": False, "isArchived": False, "isFork": False,
        "usesCustomOpenGraphImage": False, "openGraphImageUrl": None,
    }


def snapshot(repos=(), gists=(), pins=()):
    return {"profile": {"login": "Shilo", "websiteUrl": None}, "repos": list(repos),
            "gists": sorted(gists, key=lambda g: g["created"], reverse=True), "pins": list(pins)}


class NamesTests(unittest.TestCase):
    def test_readme_heading_cleanup(self):
        self.assertEqual(clean_heading("Whisper i18n 🤫"), "Whisper i18n")
        self.assertEqual(clean_heading('<img src="icon.png" width="32" alt="x"> Tyle Map Editor'), "Tyle Map Editor")
        self.assertEqual(clean_heading("[Bongo Cat Catnip Mod →](https://github.com/x)"), "Bongo Cat Catnip Mod")
        self.assertIsNone(clean_heading("Minimal Godot 4 Three-Role Multiplayer Spike And More"))
        self.assertIsNone(clean_heading("🤫"))
        self.assertEqual(github.readme_heading("intro\n# Title  \n\ntext"), "Title")

    def test_display_name_order(self):
        self.assertEqual(display_name("SD2-Caffeine-Mod", {}), "SD2 Caffeine Mod")      # exception wins
        self.assertEqual(display_name("x", {"x": repo("x", heading="Fancy X")}), "Fancy X")
        self.assertEqual(display_name("my-cool_tool"), "My Cool Tool")
        self.assertEqual(humanize("vscode-markdown"), "VS Code Markdown")
        self.assertEqual(humanize("PixelDoll"), "PixelDoll")

    def test_gist_titles(self):
        self.assertEqual(gist_title(gist("abc")), "Abc Tool")
        self.assertEqual(gist_title(dict(gist("abc"), files=[{"name": "UIImage+Additions.h", "language": None}])),
                         "UIImage+Additions")

    def test_links_and_counts(self):
        self.assertEqual(project_link("https://github.com/Shilo/a", "https://shilo.github.io/a/"),
                         "https://shilo.github.io/a")
        self.assertEqual(project_link("https://github.com/Shilo/a", "http://insecure.example"), "https://github.com/Shilo/a")
        self.assertEqual(project_link("https://github.com/Shilo/a", "https://store.steampowered.com/app/1"),
                         "https://github.com/Shilo/a")
        self.assertEqual((plus(71), plus(228), plus(9)), (70, 200, 10))


class SectionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))

    def test_categories_skip_featured_and_take_first_match(self):
        snap = snapshot(
            repos=[
                repo("feat", topics=["web-app"]),
                repo("tool-a", stars=1, topics=["web-app"]),
                repo("tool-b", stars=5, topics=["web-app", "godot-addon"]),
                repo("bronze-ui"),
                repo("old", topics=["web-app"], archived=True),
                repo("blank", topics=["web-app"], description=""),
                repo("Shilo", topics=["web-app"]),
            ],
            pins=[pin("feat")],
        )
        groups = render.categorize(snap)
        self.assertEqual([r["name"] for r in groups["Tools"]], ["tool-b", "tool-a"])
        self.assertEqual([r["name"] for r in groups["Libraries"]], ["bronze-ui"])
        self.assertEqual(groups["Godot and Unity add-ons"], [])

    def test_top_gists_stars_plus_newest(self):
        snap = snapshot(gists=[
            gist("a", 9), gist("b", 5), gist("c", 4),
            gist("new", 0, created="2026-12-01T00:00:00Z"),
            gist("forked", 99, fork=True), gist("blank", 50, description=""),
        ])
        top, rest = render.top_gists(snap, TODAY)
        self.assertEqual([g["id"] for g in top], ["a", "b", "new"])
        self.assertEqual([g["id"] for g in rest], ["c"])

    def test_shipped_respects_age_and_order(self):
        rel = lambda d: {"tag": "v1", "published": d, "url": "https://github.com/x/releases/v1"}  # noqa: E731
        snap = snapshot(repos=[repo("a", release=rel("2026-12-01T00:00:00Z")),
                               repo("b", release=rel("2026-12-05T00:00:00Z")),
                               repo("stale", release=rel("2025-01-01T00:00:00Z"))])
        line = render.shipped(snap, {}, TODAY)
        self.assertLess(line.index("[B v1]"), line.index("[A v1]"))
        self.assertNotIn("Stale", line)
        self.assertEqual(render.shipped(snapshot(), {}, TODAY), "")

    def test_history_counts_and_auto_row(self):
        snap = snapshot(
            repos=[repo("new", stars=3, created="2026-03-01T00:00:00Z"), repo("mid", created="2024-03-01T00:00:00Z")],
            gists=[gist(f"g{i}", created="2024-01-01T00:00:00Z", description="Godot thing") for i in range(37)],
        )
        table = render.history(snap, {}, TODAY)
        self.assertIn("| 2026 | New | GDScript | 1 repo |", table)
        self.assertIn("about 40 Godot gists", table)
        self.assertIn("| 2023–2025 |", table)
        self.assertIn("1 repo · 37 gists", table)

    def test_template_fill(self):
        self.assertEqual(render.fill("a\n\n{{x}}\n\n{{ y }}\n\nb", {"x": "", "y": "Y"}), "a\n\nY\n\nb\n")
        with self.assertRaises(SystemExit):
            render.fill("{{nope}}", {})

    def test_full_readme_renders(self):
        snap = snapshot(repos=[repo("tool-a", topics=["web-app"])], gists=[gist("a", 1)], pins=[pin("tool-a")])
        text = render.readme(snap, "### Featured", TODAY)
        self.assertTrue(text.startswith("<!-- Generated"))
        self.assertNotIn("{{", text)
        self.assertIn("since 2020", text)
        self.assertNotIn("### Tools", text)  # its only repo is featured


class ReviewFixTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))

    def test_old_stars_fade(self):
        snap = snapshot(gists=[gist("old", 25, created="2011-01-01T00:00:00Z"),
                               gist("recent", 4, created="2026-01-01T00:00:00Z"),
                               gist("mid", 1, created="2013-01-01T00:00:00Z")])
        self.assertEqual([g["id"] for g in render.by_interest(snap["gists"], TODAY)], ["recent", "old", "mid"])

    def test_archived_only_when_named(self):
        snap = snapshot(repos=[repo("SD2-Caffeine-Mod", archived=True), repo("gone", topics=["mod"], archived=True)])
        self.assertEqual([r["name"] for r in render.categorize(snap)["Mods"]], ["SD2-Caffeine-Mod"])

    def test_descriptions_are_markdown_safe(self):
        line = render.gist_line(gist("a", description="Set my_var *now* via `x` and ping @someone"))
        self.assertIn(r"my\_var \*now\* via \`x\` and ping &#64;someone", line)

    def test_project_line_adds_source_link(self):
        line = render.repo_line(repo("a", homepage="https://a.example/"), {})
        self.assertIn("**[A](https://a.example)** · [Source](https://github.com/Shilo/a):", line)

    def test_heading_ignores_code_blocks_and_private_pins_dropped(self):
        self.assertIsNone(github.readme_heading("Intro\n```bash\n# install deps\n```\n"))
        user = {"itemShowcase": {"hasPinnedItems": True},
                "pinnedItems": {"totalCount": 2, "nodes": [pin("pub"), dict(pin("priv"), visibility="PRIVATE")]}}
        self.assertEqual([p["name"] for p in github.validate_pins(user)], ["pub"])

    def test_expired_token_falls_back(self):
        import urllib.error
        calls = []

        def fake_open(req, timeout):
            calls.append(req.get_header("Authorization"))
            if len(calls) == 1:
                raise urllib.error.HTTPError(req.full_url, 401, "Bad credentials", {}, None)
            return StringIO('{"ok": true}')
        with (patch.dict("os.environ", {"PROFILE_TOKEN": "dead", "GITHUB_TOKEN": "live"}, clear=False),
              patch("urllib.request.urlopen", fake_open)):
            self.assertEqual(github._request("https://api.github.com/x"), {"ok": True})
        self.assertEqual(calls, ["Bearer dead", "Bearer live"])


class FetchFallbackTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))

    def test_gist_graphql_forbidden_uses_rest_with_previous_stars(self):
        previous = {"pins": [pin("old")], "gists": [gist("a", 25)]}
        rest_page = [{"id": "a", "public": True, "description": "A", "html_url": "https://gist.github.com/a",
                      "created_at": "2011-01-01T00:00:00Z", "files": {"a.h": {"filename": "a.h", "language": "C"}}},
                     {"id": "secret", "public": False, "description": "S", "html_url": "https://gist.github.com/s",
                      "created_at": "2012-01-01T00:00:00Z", "files": {}}]
        with (
            patch.object(github, "load_snapshot", return_value=previous),
            patch.object(github, "fetch_profile", return_value=({"login": "Shilo"}, None, [])),
            patch.object(github, "fetch_gists_graphql", side_effect=RuntimeError("FORBIDDEN")),
            patch.object(github, "_request", return_value=rest_page),
        ):
            snap = github.fetch_snapshot("Shilo")
        self.assertEqual(snap["pins"], [pin("old")])           # pin failure keeps the last pins
        self.assertEqual([g["id"] for g in snap["gists"]], ["a"])  # secret gists never listed
        self.assertEqual(snap["gists"][0]["stars"], 25)         # stars carried over
        self.assertEqual(snap["gists"][0]["files"][0]["language"], "C")

    def test_total_gist_failure_keeps_snapshot(self):
        previous = {"pins": [], "gists": [gist("a", 3)]}
        with (
            patch.object(github, "load_snapshot", return_value=previous),
            patch.object(github, "fetch_profile", return_value=({"login": "Shilo"}, [], [])),
            patch.object(github, "fetch_gists_graphql", side_effect=RuntimeError("down")),
            patch.object(github, "_request", side_effect=OSError("down")),
        ):
            snap = github.fetch_snapshot("Shilo")
        self.assertEqual(snap["gists"], previous["gists"])


if __name__ == "__main__":
    unittest.main()
