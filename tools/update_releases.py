"""Rewrites the "Recently shipped" block in README.md from GitHub releases.

    python tools/update_releases.py

Display names come from profile.json "names". Standard library only.
If the API call fails, README.md is left untouched and the script exits non-zero.
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import github  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
README = ROOT / "README.md"
START, END = "<!-- releases:start -->", "<!-- releases:end -->"


def display_name(repo_name):
    return CONFIG.get("names", {}).get(repo_name, repo_name)


def md_text(s):
    """Escape characters that would break Markdown link text."""
    return re.sub(r"([\[\]\\*_`<>])", r"\\\1", s)


def render(repos):
    cfg = CONFIG["releases"]
    rows = github.latest_releases(repos, cfg["exclude"])
    if cfg.get("max_age_days"):  # only show projects that are actively shipping
        cutoff = (datetime.now(timezone.utc) - timedelta(days=cfg["max_age_days"])).isoformat()
        rows = [r for r in rows if r["latestRelease"]["publishedAt"] >= cutoff]
    items = []
    for r in rows[: cfg["limit"]]:
        rel = r["latestRelease"]
        label = md_text(f"{display_name(r['name'])} {rel['tagName']}")
        items.append(f"[{label}]({rel['url']})")
    return " · ".join(items)


def apply(block):
    """Replaces the marker block in README.md. Returns True if the file changed."""
    text = README.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise SystemExit(f"README.md must contain exactly one {START} ... {END} pair")
    new = re.sub(re.escape(START) + r"\n.*?" + re.escape(END), lambda m: f"{START}\n{block}\n{END}", text, flags=re.S)
    if new == text:
        return False
    README.write_text(new, encoding="utf-8", newline="\n")
    return True


def main(repos=None):
    if repos is None:
        try:
            repos = github.public_repos(CONFIG["user"])
        except Exception as e:
            sys.exit(f"releases: {e}")
    print("README updated" if apply(render(repos)) else "releases: no changes")


if __name__ == "__main__":
    main()
