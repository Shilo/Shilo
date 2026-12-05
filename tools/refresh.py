"""Weekly refresh: fetches GitHub once, then rebuilds the header and the release list
from that same snapshot so they can never disagree.

    python tools/refresh.py

Exits non-zero (and changes nothing) if GitHub can't be reached, so the Action
won't commit a fallback header.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_header  # noqa: E402
import github  # noqa: E402
import update_releases  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))


def main():
    try:
        repos = github.public_repos(CONFIG["user"])
        gists = github.public_gist_count(CONFIG["user"])
    except Exception as e:
        sys.exit(f"refresh: GitHub fetch failed, nothing changed ({e})")
    build_header.main(repos, gists)
    update_releases.main(repos)


if __name__ == "__main__":
    main()
