"""Builds assets/header-dark.svg and assets/header-light.svg from profile.json,
and the intro and Skills blocks in README.md from the same config.

    python tools/build_header.py            # uses the GitHub API for the dynamic row
    python tools/build_header.py --offline  # no network, uses now.fallback

If the API is unreachable (and --offline isn't given) nothing is rewritten, so a
working header never regresses to the fallback text. Standard library only.
"""
import base64
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import github  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
README = ROOT / "README.md"

# ---- layout (sized so the card stays readable when a phone scales it down) ----
W = 640
PAD = 28
FONT = 17
CHAR_W = FONT * 0.605     # conservative monospace advance (most monospace fonts are 0.55-0.60)
LINE = 27
IMAGE_GAP = 28
MAX_IMAGE_W = 160        # leaves room for ~30 characters of text
MAX_IMAGE_H = 320
SEP = " · "

THEMES = {
    "dark": dict(bg="#161b22", border="#30363d", text="#e6edf3", dim="#8b949e", key="#f0b46c", prompt="#7ee787"),
    "light": dict(bg="#f6f8fa", border="#d0d7de", text="#1f2328", dim="#656d76", key="#9a5b13", prompt="#1a7f37"),
}
MIME = {".png": "image/png", ".gif": "image/gif", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".svg": "image/svg+xml", ".webp": "image/webp"}


def esc(s):
    return html.escape(s, quote=True)


def wrap_items(items, max_chars):
    """Greedy wrap of list items into lines joined by ' · '."""
    lines, cur = [], ""
    for item in items:
        nxt = item if not cur else cur + SEP + item
        if cur and len(nxt) > max_chars:
            lines.append(cur)
            cur = item
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines


def fit_text(text, max_chars):
    return text if len(text) <= max_chars else text[: max(1, max_chars - 1)].rstrip() + "…"


def picked(row):
    """Items for a list row. `pick` is shown in the order written (keep it most popular first) and may
    mix several lists; without `pick`, the whole `list` is shown."""
    if "pick" not in row:
        return CONFIG["lists"][row["list"]]
    pool = {x for items in CONFIG["lists"].values() for x in items}
    unknown = [p for p in row["pick"] if p not in pool]
    if unknown:
        raise SystemExit(f"row {row['key']!r}: {unknown} not in any of `lists`")
    return row["pick"]


def plus(n):
    """Round down for "N+" counts: 104 -> 100, 252 -> 250, 47 -> 40."""
    step = 10 if n < 100 else 50
    return max(step, n // step * step)


def intro_markdown(repos, gists):
    return CONFIG["intro"].format(repos=plus(len(repos)), gists=plus(gists))


def now_text(repos):
    cfg = CONFIG["now"]
    if repos is None:
        return cfg["fallback"]
    exclude = cfg.get("exclude", [])
    mode = cfg.get("mode", "latest_release")
    if cfg.get("pin"):  # a fixed repo wins over the mode; still pulls its live name/tag/stars
        repos = [r for r in repos if r["name"] == cfg["pin"]]
    elif mode == "latest_release":
        repos = github.latest_releases(repos, exclude)
    elif mode == "latest_push":
        repos = [r for r in repos if r["name"] not in exclude]
    elif mode == "most_stars":
        repos = sorted((r for r in repos if r["name"] not in exclude), key=lambda r: r["stargazerCount"], reverse=True)
    else:
        raise SystemExit(f"unknown now.mode: {mode}")
    if not repos:
        return cfg["fallback"]
    r = repos[0]
    name = CONFIG.get("names", {}).get(r["name"], r["name"])
    tag = (r["latestRelease"] or {}).get("tagName", "")
    return cfg["template"].format(name=name, tag=tag, repo=r["name"], stars=r["stargazerCount"]).strip()


def image_block():
    img = CONFIG.get("image")
    if not img:
        return None
    path = ROOT / img.get("path", "")
    if not path.is_file():
        print(f"image: {path} not found, building without an image", file=sys.stderr)
        return None
    mime = MIME.get(path.suffix.lower())
    if not mime:
        raise SystemExit(f"image: unsupported type {path.suffix!r} (use {', '.join(MIME)})")
    w, h = int(img.get("width", 0)), int(img.get("height", 0))
    if not (0 < w <= MAX_IMAGE_W and 0 < h <= MAX_IMAGE_H):
        raise SystemExit(f"image: width must be 1-{MAX_IMAGE_W} and height 1-{MAX_IMAGE_H} (got {w}x{h})")
    data = base64.b64encode(path.read_bytes()).decode()
    pix = ' image-rendering="pixelated" style="image-rendering:pixelated"' if img.get("pixelated") else ""
    return dict(w=w, h=h, tag=f'<image x="{PAD}" y="{{y}}" width="{w}" height="{h}"{pix} href="data:{mime};base64,{data}"/>')


def build(theme, rows, image):
    c = THEMES[theme]
    tx = PAD + (image["w"] + IMAGE_GAP if image else 0)
    key_col = round((max(len(k) for k, _ in rows) + 1) * CHAR_W)  # longest key + one space
    max_chars = int((W - tx - key_col - PAD) / CHAR_W)
    if max_chars < 20:
        raise SystemExit("header: not enough room for text; use a smaller image or shorter keys")

    # Resolve each row to one or more display lines.
    lines = []
    for key, value in rows:
        parts = wrap_items(value, max_chars) if isinstance(value, list) else [fit_text(value, max_chars)]
        for i, part in enumerate(parts):
            lines.append((key if i == 0 else "", part))

    text_h = LINE * (len(lines) + 2) + 8
    H = max(text_h, image["h"] if image else 0) + PAD * 2 - 8
    top = (H - text_h) // 2 + 20

    prompt = f'<tspan fill="{c["prompt"]}">Shilo@GitHub</tspan><tspan fill="{c["dim"]}">:~$ </tspan>'
    out = [f'<text x="{tx}" y="{top}">{prompt}<tspan fill="{c["text"]}">whoami</tspan></text>']
    y = top + LINE + 8
    for key, value in lines:
        if key:
            out.append(f'<text x="{tx}" y="{y}" fill="{c["key"]}" font-weight="700">{esc(key)}</text>')
        out.append(f'<text x="{tx + key_col}" y="{y}" fill="{c["text"]}">{esc(value)}</text>')
        y += LINE
    # The cursor is a block character in the same text run as the prompt, so the font itself places it
    # exactly where "whoami" starts on the first line (no width guessing).
    out.append(f'<text x="{tx}" y="{y + 8}">{prompt}<tspan class="cursor" fill="{c["text"]}">█</tspan></text>')

    img = image["tag"].replace("{y}", str((H - image["h"]) // 2)) if image else ""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t">
<title id="t">{esc(CONFIG["title"])}</title>
<style>
text{{font-family:ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace;font-size:{FONT}px;white-space:pre}}
@keyframes blink{{0%,49%{{fill-opacity:1}}50%,100%{{fill-opacity:0}}}}
.cursor{{animation:blink 1.1s step-end infinite}}
@media (prefers-reduced-motion:reduce){{.cursor{{animation:none}}}}
</style>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="10" fill="{c["bg"]}" stroke="{c["border"]}"/>
{img}
{chr(10).join(out)}
</svg>
"""


def skills_markdown():
    """The README's collapsed Skills section: a summary line with counts, then one table row per group."""
    cfg, lists = CONFIG["skills"], CONFIG["lists"]
    counts = {k: len(v) for k, v in lists.items()}
    counts["rest"] = sum(len(lists[k]) for _, k in cfg["groups"] if k not in ("languages", "game_engines"))
    rows = "\n".join(f"  <tr><td><b>{esc(label)}</b></td><td>{esc(SEP.join(lists[k]))}</td></tr>"
                     for label, k in cfg["groups"])
    return (f"<details>\n<summary>{cfg['summary'].format(**counts)}</summary>\n<br>\n\n"
            f"<table>\n{rows}\n</table>\n\n</details>")


def replace_block(text, name, block):
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise SystemExit(f"README.md must contain exactly one {start} ... {end} pair")
    return re.sub(re.escape(start) + r"\n.*?" + re.escape(end), lambda m: f"{start}\n{block}\n{end}", text, flags=re.S)


def write_if_changed(path, content):
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.write_text(content, encoding="utf-8", newline="\n")
    print(f"wrote {path.relative_to(ROOT)}")


def main(repos=None, gists=None):
    if repos is None and "--offline" not in sys.argv:
        try:
            repos = github.public_repos(CONFIG["user"])
            gists = github.public_gist_count(CONFIG["user"])
        except Exception as e:
            sys.exit(f"header: GitHub fetch failed, nothing rewritten ({e}). Use --offline to force.")
    rows = []
    for row in CONFIG["rows"]:
        if "list" in row or "pick" in row:
            rows.append((row["key"], picked(row)))
        elif row.get("dynamic") == "now":
            rows.append((row["key"], now_text(repos)))
        else:
            rows.append((row["key"], row["value"]))
    image = image_block()
    for theme in THEMES:
        write_if_changed(ROOT / "assets" / f"header-{theme}.svg", build(theme, rows, image))
    readme = replace_block(README.read_text(encoding="utf-8"), "skills", skills_markdown())
    if repos is not None and gists is not None:  # offline builds leave the counts as they are
        readme = replace_block(readme, "intro", intro_markdown(repos, gists))
    write_if_changed(README, readme)
    print("dynamic row:", next((v for k, v in rows if isinstance(v, str) and k == next(
        (r["key"] for r in CONFIG["rows"] if r.get("dynamic")), None)), "-"))


if __name__ == "__main__":
    main()
