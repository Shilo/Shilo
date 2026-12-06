"""Weekly refresh: rebuilds the header, release list, and Featured pins.

    python tools/refresh.py

Exits non-zero if the repository fetch fails. The intro and Featured each
keep their last render when the optional data they need is unavailable.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_header  # noqa: E402
import github  # noqa: E402
import update_featured  # noqa: E402
import update_releases  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))


def main():
    try:
        repos = github.public_repos(CONFIG["user"])
    except Exception as e:
        sys.exit(f"refresh: GitHub fetch failed, nothing changed ({e})")
    try:
        gists = github.public_gist_count(CONFIG["user"])
    except Exception as e:
        gists = None
        print("::warning::Could not read GitHub gist counts. Kept the previous intro.")
        print(f"gists: {e!r}")
    featured = None
    try:
        pins = github.pinned_items(CONFIG["user"])
    except Exception as e:
        print("::warning::Could not read GitHub pins. Kept the previous Featured section.")
        print(f"featured: {e!r}")
    else:
        print(f"featured: received {len(pins)} pins from GitHub")
        featured = update_featured.prepare(pins)
    build_header.main(repos, gists)
    update_releases.main(repos)
    if featured is not None:
        update_featured.apply(featured)


if __name__ == "__main__":
    main()
