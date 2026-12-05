"""Renders README.md with GitHub's own Markdown API into _preview.html (git-ignored).

    python tools/preview.py

Open _preview.html in a browser. It follows your OS light/dark setting, like GitHub.
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import github  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CSS = "https://cdnjs.cloudflare.com/ajax/libs/github-markdown-css/5.8.1/github-markdown.min.css"


def main():
    body = json.dumps({"text": (ROOT / "README.md").read_text(encoding="utf-8"), "mode": "gfm"}).encode()
    req = urllib.request.Request(
        "https://api.github.com/markdown",
        data=body,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {tok}"} if (tok := github.token()) else {})},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        rendered = res.read().decode()
    assets = (ROOT / "assets").as_uri()
    rendered = re.sub(r'(src|srcset)="assets/', rf'\1="{assets}/', rendered)
    page = f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Profile preview</title>
<link rel="stylesheet" href="{CSS}">
<style>body{{margin:0;background:#0d1117}}.wrap{{max-width:860px;margin:24px auto;padding:24px;border:1px solid #30363d;border-radius:6px}}
@media (prefers-color-scheme: light){{body{{background:#fff}}.wrap{{border-color:#d0d7de}}}}.markdown-body img{{max-width:100%}}</style>
</head><body><article class="wrap markdown-body">{rendered}</article></body></html>"""
    out = ROOT / "_preview.html"
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
