"""Run with python -m unittest discover -s tools."""
import json
import unittest
from contextlib import redirect_stdout
from email.message import Message
from io import BytesIO, StringIO
from unittest.mock import patch
from urllib.error import URLError

import feed
import render
import update_featured

URL = "https://games.example/?catalog"
HIDE = ["other"]


def game(gid, **fields):
    return {"id": gid, "title": gid.title(), "description": f"Play {gid}.\nMore.", "genres": ["Pinball", "Arcade"],
            "state": "released", "url": f"/?{gid}", **fields}


def entry(gid, **fields):
    return {"id": gid, "name": gid.title(), "url": f"https://games.example/?{gid}", "description": f"Play {gid}.",
            "genres": ["Pinball", "Arcade"], "old": False, **fields}


def response(raw, cache="public, max-age=300"):
    res = BytesIO(raw)
    res.headers = Message()
    res.headers["Cache-Control"] = cache
    return res


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stdout(StringIO()))

    def fetch(self, body, previous=(), **headers):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        with patch.object(feed, "urlopen", return_value=response(raw, **headers)):
            return feed.fetch(URL, HIDE, previous)

    def catalog(self, *games):
        return {"version": 1, "games": list(games)}

    def test_every_game_but_the_hidden_ones_in_catalog_order(self):
        found = self.fetch(self.catalog(game("relic", state="archived"), game("other"), game("ball", genres=["A", "B", "C"])))
        self.assertEqual(found, [entry("relic", old=True), entry("ball", genres=["A", "B"])])
        self.assertEqual(self.log.getvalue(), "")

    def test_an_unusable_catalog_keeps_the_last_games(self):
        last = [entry("ball"), entry("relic")]
        bad = [b"<html>", b"", {}, [], None, {"version": 1}, {"version": 2, "games": []}, {"version": True, "games": []},
               *({"version": 1, "games": g} for g in (None, {}, "", 0)),
               *(self.catalog(g) for g in ({}, None, "ball", {"id": None}, {"id": ""}))]
        for body in bad:
            with self.subTest(body=body):
                self.assertEqual(self.fetch(body, last), last)
        with patch.object(feed, "urlopen", side_effect=URLError("down")):
            self.assertEqual(feed.fetch(URL, HIDE, last), last)
            self.assertEqual(feed.fetch(URL, ["ball"], last), [entry("relic")])
        self.assertEqual(self.log.getvalue().count("::warning::"), len(bad) + 2)

    def test_a_temporary_catalog_keeps_the_last_games(self):
        last = [entry("ball"), entry("relic")]
        for cache in ("no-store", "private, No-Store"):
            for body in (self.catalog(), self.catalog(game("ball", title="Half")), self.catalog(game("ball"), game("relic"))):
                with self.subTest(cache=cache, body=body):
                    self.assertEqual(self.fetch(body, last, cache=cache), last)
        self.assertIn("temporary", self.log.getvalue())
        self.assertEqual(self.fetch(self.catalog(game("ball")), last), [entry("ball")])  # the next settled one counts

    def test_a_usable_catalog_without_a_game_removes_it(self):
        last = [entry("ball"), entry("relic")]
        self.assertEqual(self.fetch(self.catalog(game("relic")), last), [entry("relic")])
        self.assertEqual(self.fetch(self.catalog(game("other")), last), [])
        self.assertEqual(self.fetch(self.catalog(), last), [])

    def test_a_broken_game_keeps_its_own_last_entry(self):
        for change in ({"title": " "}, {"genres": "Pinball"}, {"state": None}, {"url": "javascript:alert(1)"}, {"description": None}):
            with self.subTest(change=change):
                body = self.catalog(game("ball", **change), game("relic", title="New"))
                self.assertEqual(self.fetch(body, [entry("ball")]), [entry("ball"), entry("relic", name="New")])
                self.assertEqual(self.fetch(body), [entry("relic", name="New")])

    def test_a_game_in_an_unknown_state_goes_away(self):
        body = self.catalog(game("ball", state="hidden"), game("relic", state="playtest"))
        self.assertEqual(self.fetch(body, [entry("ball"), entry("relic")]), [entry("relic", status="Playtest")])

    def test_games_follow_the_hand_written_links_and_can_be_featured(self):
        group = {"title": "Games", "links": [{"name": "Hall", "url": "https://games.example/", "description": "All."}],
                 "feed": {"url": URL, "hide": ["gone"]}}
        feeds = {URL: [entry("relic", old=True), entry("gone"), entry("ball")]}
        lines = "\n".join(render.group_lines(group, {"Games": []}, {}, feeds))
        self.assertLess(lines.index("[Hall]"), lines.index("[Ball]"))
        self.assertIn("<b>Archived</b>: Relic</summary>", lines)
        self.assertNotIn("Gone", lines)
        config = {"categories": {"groups": [group]}, "featured": {"extra": [{"name": "Ball"}]}}
        with patch.object(update_featured, "SHOWCASE", config):
            self.assertEqual(update_featured.extra_cards(feeds), [entry("ball")])
            self.assertEqual(update_featured.extra_cards({}), [])

    def test_a_new_catalog_address_saves_the_games_again(self):
        import refresh
        pages = {"profile": {"login": "Shilo", "websiteUrl": None}, "repos": [], "gists": [], "pins": []}
        for old, saved in ((URL, False), ("https://games.example/?old", True)):
            with (self.subTest(old=old),
                  patch.object(feed, "fetch_all", return_value={URL: [entry("ball")]}),
                  patch.object(refresh.github, "fetch_snapshot", return_value=dict(pages)),
                  patch.object(refresh.github, "load_snapshot", return_value={**pages, "feeds": {old: [entry("ball")]}}),
                  patch.object(refresh.github, "save_snapshot") as save,
                  patch.object(refresh, "write_if_changed", return_value=False),
                  patch.object(refresh.update_featured, "build", return_value=("", {}, set())),
                  patch.object(refresh.update_featured, "commit_images")):
                refresh.main([])
                self.assertEqual(save.called, saved)


if __name__ == "__main__":
    unittest.main()
