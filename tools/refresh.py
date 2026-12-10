"""Rebuilds every generated file from GitHub and the data/ files.

    python tools/refresh.py            # fetch from GitHub, then render
    python tools/refresh.py --offline  # render from generated/github.json, no network

Writes README.md, assets/header-*.svg, assets/featured/ and generated/github.json,
each only when its content changed. Exits non-zero if the profile or repositories
can't be fetched; pins and gists fall back to the last snapshot instead.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_header  # noqa: E402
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


def check_names(snapshot):
    """Flag display-name exceptions for repos that no longer exist (renamed or deleted)."""
    names = {r["name"] for r in snapshot["repos"]}
    for key in SHOWCASE["names"]:
        if not key.startswith("_") and key not in names:
            print(f"::warning::data/showcase.json names: no public repo called {key!r}")
    for group in SHOWCASE["categories"]["groups"]:
        for key in group["repos"]:
            if key not in names:
                print(f"::warning::data/showcase.json category {group['title']!r}: no public repo called {key!r}")


def main(argv=()):
    if "--offline" in argv:
        snapshot = github.load_snapshot()
        if snapshot is None:
            sys.exit("refresh: no generated/github.json yet; run once online")
    else:
        try:
            snapshot = github.fetch_snapshot(USER)
        except Exception as e:
            sys.exit(f"refresh: GitHub fetch failed, nothing changed ({e})")
    check_names(snapshot)
    today = render.today_utc()
    by_name = {r["name"]: r for r in snapshot["repos"]}
    featured = update_featured.build(snapshot["pins"], by_name, snapshot["profile"])
    text = render.readme(snapshot, featured[0], today)
    svgs = build_header.render(render.counts(snapshot, today))

    # Everything rendered without errors: now write.
    update_featured.commit_images(*featured[1:])
    changed = bool(featured[1])
    for theme, svg in svgs.items():
        changed |= write_if_changed(ROOT / "assets" / f"header-{theme}.svg", svg)
    changed |= write_if_changed(README, text)
    # The snapshot follows the visible output: a star or topic that changes nothing a visitor
    # sees doesn't make a commit. It is always written the first time.
    if "--offline" not in argv and (changed or github.load_snapshot() is None):
        github.save_snapshot(snapshot)


if __name__ == "__main__":
    main(sys.argv[1:])
