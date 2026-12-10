"""The terminal-style header card (assets/header-dark.svg and header-light.svg).

Rows come from data/identity.json; {placeholders} in them are filled with computed counts.
Standard library only.
"""
import base64
import html

from content import IDENTITY, ROOT, SKILLS, USER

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


def image_block():
    img = IDENTITY["header"].get("image")
    if not img:
        return None
    path = ROOT / img.get("path", "")
    if not path.is_file():
        print(f"image: {path} not found, building without an image")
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


def build(theme, rows, image, title):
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

    prompt = f'<tspan fill="{c["prompt"]}">{esc(USER)}@GitHub</tspan><tspan fill="{c["dim"]}">:~$ </tspan>'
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
<title id="t">{esc(title)}</title>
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


def picked(row):
    """`pick` items are shown in the order written and must exist in one of the Skills lists."""
    pool = {x for items in SKILLS["lists"].values() for x in items}
    unknown = [p for p in row["pick"] if p not in pool]
    if unknown:
        raise SystemExit(f"header row {row['key']!r}: {unknown} not in any list in data/skills.json")
    return row["pick"]


def rows(counts):
    out = []
    for row in IDENTITY["header"]["rows"]:
        if "pick" in row:
            out.append((row["key"], picked(row)))
        elif isinstance(row["value"], list):
            out.append((row["key"], [v.format(**counts) for v in row["value"]]))
        else:
            out.append((row["key"], row["value"].format(**counts)))
    return out


def title(counts):
    return f"{USER} {IDENTITY['tagline']}. {counts['years']}+ years, {counts['languages']}+ languages."


def render(counts):
    """{theme: svg text} for both themes."""
    image = image_block()
    r, t = rows(counts), title(counts)
    return {theme: build(theme, r, image, t) for theme in THEMES}


def markdown(counts):
    alt = esc("Terminal-style card: " + title(counts))
    return ('<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="assets/header-dark.svg">\n'
            f'  <img src="assets/header-light.svg" width="{W}" alt="{alt}">\n</picture>')
