"""Games read live from a website's catalog, such as https://games.xida.net/?catalog.

A category in data/showcase.json can have a "feed": the catalog's url, and "hide", the ids of the
games to leave out. All others are listed, in the catalog's order. Names, descriptions, genres, links and state come from the catalog.
The last entries are kept in generated/github.json, for a run where the website is unreachable.
"""
import json
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from content import SHOWCASE, https_url

STATES = ("released", "playtest", "archived")  # a game in any other state is left out


def _entry(game, base):
    title, text, genres, state = game["title"], game["description"], game["genres"], game["state"]
    if not (isinstance(title, str) and title.strip() and isinstance(text, str) and isinstance(state, str)
            and isinstance(genres, list) and all(isinstance(g, str) and g.strip() for g in genres)):
        raise ValueError("a field has the wrong type or is empty")
    url = https_url(urljoin(base, game["url"]))
    if not url:
        raise ValueError("unsafe url")
    return {"id": game["id"], "name": " ".join(title.split()), "url": url,
            "description": next((" ".join(line.split()) for line in text.splitlines() if line.strip()), ""),
            "genres": [" ".join(g.split()) for g in genres[:2]], "old": state == "archived",
            **({"status": "Playtest"} if state == "playtest" else {})}


def _read(url):
    """{id: game}. Raises unless the whole catalog is usable, so a fault never looks like an empty one."""
    with urlopen(Request(url, headers={"User-Agent": "profile-refresh"}), timeout=15) as response:
        if "no-store" in (response.headers["Cache-Control"] or "").lower():  # such as during an upload: may miss games
            raise ValueError("temporary answer")
        data = json.loads(response.read(1_000_000))
    if type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("unknown version")
    if type(data["games"]) is not list:
        raise ValueError("games is not a list")
    if not all(isinstance(g["id"], str) and g["id"] for g in data["games"]):
        raise ValueError("a game without a usable id")
    return {g["id"]: g for g in data["games"]}


def fetch(url, hide, previous=()):
    """The entries of all games but those in hide. An unusable catalog keeps all the last entries, a broken game
    its own. A game that a usable catalog doesn't list goes away until it is back."""
    last = {e["id"]: e for e in previous if e["id"] not in hide}
    try:
        games = _read(url)
    except Exception as e:
        print(f"::warning::Could not read {url} ({e!r}). Using the last games, if any.")
        return list(last.values())
    entries = []
    for i, game in games.items():
        state = game.get("state")
        if i in hide or (isinstance(state, str) and state not in STATES):
            continue
        try:
            entries.append(_entry(game, url))
        except Exception as e:
            print(f"::warning::{url}: game {i!r} is broken ({e!r}). {'Using its last entry' if i in last else 'Leaving it out'}.")
            if i in last:
                entries.append(last[i])
    return entries


def fetch_all(previous):
    """{catalog url: entries} for every category with a feed."""
    feeds = [g["feed"] for g in SHOWCASE["categories"]["groups"] if "feed" in g]
    return {f["url"]: fetch(f["url"], f.get("hide", []), (previous or {}).get(f["url"], [])) for f in feeds}


def group_links(group, feeds):
    """A category's hand-written links, then the games of its feed."""
    links = list(group.get("links", []))
    if feed := group.get("feed"):
        links += [e for e in (feeds or {}).get(feed["url"], []) if e["id"] not in feed.get("hide", [])]
    return links
