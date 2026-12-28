"""Run with python -m unittest discover -s tools."""
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from unittest.mock import patch

import feed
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
        self.assertEqual((plus(71), plus(228), plus(9)), (70, 200, 9))


class SectionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))

    def test_categories_keep_featured_and_take_first_match(self):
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
        self.assertEqual([r["name"] for r in groups["Tools"]], ["tool-b", "tool-a", "feat"])
        self.assertEqual([r["name"] for r in groups["Libraries"]], ["bronze-ui"])
        self.assertEqual(groups["Godot and Unity add-ons"], [])

    def test_named_repo_ignores_earlier_topic_match(self):
        groups = [{"title": "One", "topics": ["web-app"]}, {"title": "Two", "repos": ["b"]}]
        snap = snapshot(repos=[repo("a", topics=["web-app"]), repo("b", topics=["web-app"])])
        with patch.dict(render.SHOWCASE["categories"], {"groups": groups}):
            out = render.categorize(snap, TODAY)
        self.assertEqual({k: [r["name"] for r in v] for k, v in out.items()}, {"One": ["a"], "Two": ["b"]})

    def test_hand_written_links_come_first(self):
        entry = {"name": "Arcade", "url": "https://arcade.example/", "description": "Play_now."}
        line = "- **[Arcade](https://arcade.example)**: Play\\_now."
        for is_open, build, heading in ((True, render.highlights, "### Fun\n\n"),
                                        (False, render.projects_more, "**Fun**\n")):
            group = {"title": "Fun", "open": is_open, "links": [entry]}
            with self.subTest(open=is_open), patch.dict(render.SHOWCASE["categories"], {"groups": [group]}):
                self.assertIn(heading + line, build({"Fun": []}, {}))
                self.assertIn(line + "\n- **[A](", build({"Fun": [repo("a")]}, {}))

    def test_link_genres_go_beside_the_name(self):
        entry = {"name": "Arcade", "genres": ["Shooter", "Score Attack"], "url": "https://a.example/", "description": "Play."}
        self.assertEqual(render.link_line(entry), "- **[Arcade](https://a.example)** · <code>Shooter</code> <code>Score&nbsp;Attack</code>: Play.")
        self.assertIn("<code>Score&nbsp;Attack</code> <code>Contributor</code>: Play.", render.link_line({**entry, "status": "Contributor"}))

    def test_link_text_is_markdown_safe(self):
        entry = {"name": "R&copy;D", "genres": ["Hack_*n*_`x`"], "url": "https://a.example/", "description": ""}
        self.assertEqual(render.link_line(entry), "- **[R&amp;copy;D](https://a.example)** · "
                         "<code>Hack&#95;&#42;n&#42;&#95;&#96;x&#96;</code>")

    def test_old_links_are_collapsed_after_the_rest(self):
        new = {"name": "Arcade", "url": "https://a.example/", "description": "Play."}
        old = {"name": "Relic", "old": True, "url": "https://a.example/?relic", "description": "Dig."}
        lines = render.group_lines({"title": "Games", "links": [old, new]}, {"Games": []}, {})
        self.assertEqual("\n".join(lines),
                         "- **[Arcade](https://a.example)**: Play.\n\n<details>\n<summary><b>Old games</b>: Relic</summary>\n\n"
                         "- **[Relic](https://a.example/?relic)**: Dig.\n\n</details>")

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
        self.assertIn("| 2023–2024 |", table)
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
        self.assertIn("### Tools", text)  # a featured repo is listed too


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


class SecondReviewTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))

    def test_heading_forms(self):
        h = github.readme_heading
        self.assertEqual(h('<h1 align="center">\n<img src="x.png"><br>\nCool Tool\n</h1>\n\n# Install'),
                         '<img src="x.png"><br> Cool Tool')
        self.assertEqual(clean_heading(h('<h1 align="center">\n<img src="x.png"><br>\nCool Tool\n</h1>')), "Cool Tool")
        self.assertEqual(h("Cool Tool\n===\n\n# License"), "Cool Tool")
        self.assertIsNone(h("## Install\n\n# Later"))
        self.assertIsNone(h("<!-- # hidden -->\nText only"))
        self.assertEqual(display_name("bongo-cat-bingo", {"bongo-cat-bingo": repo("bongo-cat-bingo", heading="bongo-cat-bingo")}),
                         "Bongo Cat Bingo")

    def test_small_counts_are_exact(self):
        self.assertEqual((plus(0), plus(7), plus(10)), (0, 7, 10))

    def test_empty_sections_vanish(self):
        self.assertEqual(render.projects_more({g["title"]: [] for g in render.SHOWCASE["categories"]["groups"]}, {}), "")
        self.assertEqual(render.gists_more(snapshot(), []), "")

    def test_timeline_auto_row(self):
        snap = snapshot(repos=[repo("feat", created="2026-02-01T00:00:00Z")], pins=[pin("feat")])
        self.assertIn("| 2026 | The featured projects above |", render.history(snap, {}, TODAY))
        quiet = snapshot(repos=[repo("old", created="2024-01-01T00:00:00Z")])
        self.assertNotIn("| 2026 |", render.history(quiet, {}, TODAY))

    def test_recent_untagged_repo_is_caught(self):
        snap = snapshot(repos=[repo("fresh", created="2026-10-01T00:00:00Z"),
                               repo("ancient", created="2015-01-01T00:00:00Z")])
        groups = render.categorize(snap, TODAY)
        self.assertEqual([r["name"] for r in groups["Other recent projects"]], ["fresh"])

    def test_featured_card_has_no_duplicate_source(self):
        import update_featured
        block = update_featured.build([pin("pixellab-pip")])[0]
        self.assertNotIn("Source", block)
        steam = dict(pin("mod"), homepageUrl="https://store.steampowered.com/app/1")
        self.assertIn('<a href="https://github.com/Shilo/mod">', update_featured.build([steam])[0])

    def test_unreachable_github_rebuilds_from_snapshot(self):
        import refresh
        snap = snapshot(repos=[repo("a")])
        self.enterContext(patch.object(feed, "fetch_all", return_value={}))
        with (patch.object(github, "fetch_snapshot", side_effect=OSError("offline")),
              patch.object(github, "load_snapshot", return_value=snap),
              patch.object(github, "save_snapshot") as save,
              patch.object(refresh, "write_if_changed", return_value=False) as write,
              patch.object(refresh.update_featured, "commit_images")):
            refresh.main([])
        self.assertTrue(write.called)
        save.assert_not_called()
        with (patch.object(github, "fetch_snapshot", side_effect=OSError("offline")),
              patch.object(github, "load_snapshot", return_value=None)):
            refresh.main([])  # nothing to do, but no exception

    def test_retries_server_errors_and_falls_back_to_no_token(self):
        import urllib.error
        calls = []

        def fake_open(req, timeout):
            calls.append(req.get_header("Authorization"))
            if len(calls) == 1:
                raise urllib.error.HTTPError(req.full_url, 502, "Bad gateway", {}, None)
            if req.get_header("Authorization"):
                raise urllib.error.HTTPError(req.full_url, 401, "Bad credentials", {}, None)
            return StringIO("[]")
        with (patch.dict("os.environ", {"PROFILE_TOKEN": "dead", "GITHUB_TOKEN": "dead2"}, clear=False),
              patch("urllib.request.urlopen", fake_open), patch.object(github.time, "sleep")):
            self.assertEqual(github._request("https://api.github.com/users/x/gists"), [])
        self.assertEqual(calls, ["Bearer dead", "Bearer dead", "Bearer dead2", None])


class ExtraRepoTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.extra = repo("pinertia", stars=1, url="https://github.com/XIDA/pinertia", listed_as="XIDA/pinertia",
                          release={"tag": "v1", "published": "2026-12-01T00:00:00Z", "url": "https://github.com/x/v1"})

    def test_first_list_orders_a_category(self):
        snap = dict(snapshot(repos=[repo("bronze-ui", stars=9), repo("whisper-i18n", stars=2, topics=["i18n"]),
                                    repo("other", stars=50, topics=["library"])]), extra_repos=[self.extra])
        self.assertEqual([r["name"] for r in render.categorize(snap, TODAY)["Libraries"]],
                         ["pinertia", "whisper-i18n", "bronze-ui", "other"])

    def test_last_list_goes_to_the_bottom(self):
        repos = [repo("a", stars=9), repo("b", stars=5), repo("c", stars=1), repo("d")]
        self.assertEqual([r["name"] for r in render.ranked(repos, ["c"], ["b", "a"])], ["c", "d", "b", "a"])

    def test_extra_repo_is_shown_but_not_counted(self):
        own = snapshot(repos=[repo("a", stars=3)])
        snap = dict(own, extra_repos=[self.extra])
        self.assertEqual(render.counts(snap, TODAY), render.counts(own, TODAY))
        self.assertEqual(render.history(snap, {}, TODAY), render.history(own, {}, TODAY))
        self.assertIn("[Pinertia v1]", render.shipped(snap, {}, TODAY))
        self.assertIn("[Source](https://github.com/XIDA/pinertia):", render.readme(snap, "", TODAY))

    def test_homepage_fallback(self):
        url = "https://github.com/XIDA/pinertia"
        with patch.dict(render.SHOWCASE["homepages"], {"xida/pinertia": "https://fallback.example/"}):
            self.assertEqual(project_link(url, ""), "https://fallback.example")
            self.assertEqual(project_link(url, "https://live.example/"), "https://live.example")
        self.assertEqual(project_link("https://github.com/Shilo/a", ""), "https://github.com/Shilo/a")

    def test_pinned_extra_repo_is_featured_and_listed(self):
        import update_featured
        pinned = dict(pin("pinertia"), nameWithOwner="XIDA/pinertia", url="https://github.com/XIDA/pinertia")
        snap = dict(snapshot(pins=[pinned]), extra_repos=[self.extra])
        self.assertEqual([r["name"] for r in render.categorize(snap, TODAY)["Libraries"]], ["pinertia"])
        self.assertIn(">Pinertia</a></b>", update_featured.build([pinned], render.repos_by_name(snap))[0])

    def test_fetch_failures(self):
        def fetch(**result):
            with patch.object(github, "_graphql", **result):
                return github.fetch_extra_repos(["XIDA/pinertia"], [self.extra])
        self.assertEqual(fetch(side_effect=OSError("down")), [self.extra])
        self.assertEqual(fetch(side_effect=RuntimeError("GraphQL error: [{'type': 'NOT_FOUND'}]")), [])
        self.assertEqual(fetch(return_value={"repository": {"visibility": "PRIVATE"}}), [])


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
