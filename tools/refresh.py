"""Rebuilds every generated file from GitHub and the data/ files.

    python tools/refresh.py            # fetch from GitHub, then render
    python tools/refresh.py --offline  # render from generated/github.json, no network

Writes README.md, assets/header-*.svg, assets/featured/ and generated/github.json,
each only when its content changed. Network trouble never fails a run: pins, gists and
game catalogs fall back to the last snapshot, and if GitHub is unreachable the whole run renders
from the last snapshot.
"""
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_header  # noqa: E402
import feed  # noqa: E402
import github  # noqa: E402
import render  # noqa: E402
import update_featured  # noqa: E402
from content import ROOT, SHOWCASE, USER  # noqa: E402

README = ROOT / "README.md"


def write_if_changed(path, content):
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    print(f"wrote {path.relative_to(ROOT).as_posix()}")
    return True


def check_config(snapshot, today):
    """Warn about data/showcase.json entries for repos or gists that no longer exist,
    and mention recent repos that no category shows."""
    repos = {r["name"] for r in render.all_repos(snapshot)}
    owned = {r["url"].removeprefix("https://github.com/").casefold() for r in render.all_repos(snapshot)}
    gists = {g["id"] for g in snapshot["gists"]}

    def warn(where, key, kind):
        print(f"::warning::data/showcase.json {where}: no public {kind} {key!r} (renamed or deleted?)")

    for key in SHOWCASE["names"]:
        if not key.startswith("_") and key not in repos:
            warn("names", key, "repo")
    for key in SHOWCASE["exclude_repos"]:
        if key not in repos:
            warn("exclude_repos", key, "repo")
    for group in SHOWCASE["categories"]["groups"]:
        for key in dict.fromkeys(group.get("repos", []) + group.get("first", []) + group.get("last", [])):
            if key not in repos:
                warn(f"category {group['title']!r}", key, "repo")
    for where, keys in (("descriptions", SHOWCASE["descriptions"]), ("homepages", SHOWCASE["homepages"])):
        for key in keys:
            if not key.startswith("_") and key not in owned:
                warn(where, key, "repo")
    for list_name in ("include", "exclude", "titles"):
        for key in SHOWCASE["gists"][list_name]:
            if key not in gists:
                warn(f"gists.{list_name}", key, "gist")
    shown = {r["name"] for rs in render.categorize(snapshot, today).values() for r in rs}
    shown |= set(SHOWCASE["exclude_repos"])
    cutoff = (today - timedelta(days=180)).isoformat()
    for r in render.all_repos(snapshot):
        if r["created"] >= cutoff and r["description"] and not r["archived"] and r["name"] not in shown:
            print(f"::notice::{r['name']} is new but not on the profile: give it a topic that a"
                  " category in data/showcase.json matches.")


def main(argv=()):
    offline = "--offline" in argv
    snapshot = None
    if not offline:
        feeds = feed.fetch_all((github.load_snapshot() or {}).get("feeds"))
        extras = update_featured.extra_cards(feeds)
        try:
            snapshot = github.fetch_snapshot(USER, SHOWCASE["extra_repos"], [e["url"] for e in extras])
            snapshot["feeds"] = feeds
        except Exception as e:
            print(f"::warning::GitHub fetch failed ({e}). Rebuilding from the last snapshot instead.")
            offline = True
    if snapshot is None:
        snapshot = github.load_snapshot()
        if snapshot is None:
            print("::warning::No generated/github.json yet and GitHub is unreachable; nothing to do.")
            return
        extras = update_featured.extra_cards(snapshot.get("feeds"))
    today = render.today_utc()
    check_config(snapshot, today)
    by_name = render.repos_by_name(snapshot)
    featured = update_featured.build(snapshot["pins"], by_name, snapshot["profile"], extras, snapshot.get("share_images"))
    text = render.readme(snapshot, featured[0], today)
    svgs = build_header.render(render.counts(snapshot, today))

    # Everything rendered without errors: now write.
    update_featured.commit_images(*featured[1:])
    changed = bool(featured[1])
    for theme, svg in svgs.items():
        changed |= write_if_changed(ROOT / "assets" / f"header-{theme}.svg", svg)
    changed |= write_if_changed(README, text)
    # The snapshot follows the visible output: a star or topic that changes nothing a visitor
    # sees doesn't make a commit. It is always written the first time, and when the games are stored
    # differently (a new catalog address), or an outage would find no last games.
    previous = github.load_snapshot()
    if not offline and (changed or previous is None or previous.get("feeds") != snapshot["feeds"]):
        github.save_snapshot(snapshot)


if __name__ == "__main__":
    main(sys.argv[1:])
