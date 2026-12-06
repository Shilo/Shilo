"""Draw deterministic fallback art at the same size as the Featured screenshots."""
import hashlib
import re
from html import escape
from math import ceil
from unicodedata import category, east_asian_width, normalize

from build_header import THEMES

TEXT_X = 229
TEXT_RIGHT = 712
TEXT_WIDTH = TEXT_RIGHT - TEXT_X
TITLE_SIZE = 78
SINGLE_LINE_SIZE = 62
MIN_TITLE_SIZE = 52
EMBLEM_X = 64
EMBLEM_HEIGHT = 119  # The visible height of Pixilate's URL and single-line title.
CARD_CENTER_Y = 225
URL_SIZE = 33
URL_ASCENT = 23  # Visible ascenders in the profile URL at URL_SIZE.
FONT = "Segoe UI, Arial, sans-serif"
TITLE_BREAK = re.compile(r"[ /_.-]+|(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")

# Printable ASCII (space through tilde), in thousandths of an em.
# Use the larger advance measured in Segoe UI Bold and Arial Bold.
ASCII_ADVANCES = (
    278, 333, 493, 592, 575, 889, 850, 293, 369, 369, 455, 707,
    278, 404, 278, 443, 575, 575, 575, 575, 575, 575, 575, 575,
    575, 575, 333, 333, 707, 707, 707, 611, 975, 722, 722, 722,
    737, 667, 611, 778, 766, 317, 556, 722, 611, 957, 790, 778,
    667, 778, 722, 667, 611, 723, 667, 1005, 667, 667, 611, 369,
    436, 369, 707, 556, 333, 556, 620, 556, 619, 556, 383, 619,
    611, 284, 284, 559, 284, 916, 611, 611, 620, 619, 398, 556,
    389, 611, 556, 797, 556, 556, 500, 389, 326, 389, 707,
)


def text_units(text):
    """Measure common title characters without requiring fonts on the CI runner."""
    total = 0
    for char in text:
        if 128 <= ord(char) <= 591:
            char = normalize("NFD", char)[0]
        if "\x20" <= char <= "\x7e":
            total += ASCII_ADVANCES[ord(char) - 32]
            continue
        if category(char) in {"Mn", "Me", "Cf"}:
            continue
        total += 1000 if char == "…" or east_asian_width(char) in {"F", "W"} else 650
    return total / 1000


def character_breaks(text):
    for index in range(1, len(text) + 1):
        if index == len(text) or (
            category(text[index]) not in {"Mn", "Mc", "Me", "Cf"} and text[index - 1] != "\u200d"
        ):
            yield index


def title_layout(name):
    text = " ".join(name.split()) or "Project"
    units = text_units(text)
    if units * SINGLE_LINE_SIZE <= TEXT_WIDTH:
        return [text], min(TITLE_SIZE, int(TEXT_WIDTH / max(units, 1)))

    boundaries = [match.end() for match in TITLE_BREAK.finditer(text) if 0 < match.end() < len(text)]
    if not boundaries and units * MIN_TITLE_SIZE <= TEXT_WIDTH:
        return [text], int(TEXT_WIDTH / units)
    split_points = boundaries or list(character_breaks(text))[:-1]
    candidates = [(text[:i].rstrip(), text[i:].lstrip()) for i in split_points]
    if candidates:
        first, second = min(candidates, key=lambda pair: max(map(text_units, pair)))
        widest = max(text_units(first), text_units(second))
        if widest * MIN_TITLE_SIZE <= TEXT_WIDTH:
            return [first, second], min(TITLE_SIZE, int(TEXT_WIDTH / widest))

    # Keep a readable prefix if the full name cannot fit across both lines.
    fitting = [i for i in split_points if text_units(text[:i].rstrip()) * MIN_TITLE_SIZE <= TEXT_WIDTH]
    index = fitting[-1] if fitting else fitting_prefix(text, "")
    if not index:
        return ["…"], MIN_TITLE_SIZE
    first = text[:index].rstrip()
    second = text[index:].lstrip(" /_.-")
    lines = [first, clip_title(second)] if second else [clip_title(text)]
    return lines, MIN_TITLE_SIZE


def clip_title(line):
    if text_units(line) * MIN_TITLE_SIZE <= TEXT_WIDTH:
        return line
    index = fitting_prefix(line, "…")
    return line[:index].rstrip() + "…"


def fitting_prefix(line, suffix):
    last = 0
    for index in character_breaks(line):
        if text_units(line[:index].rstrip() + suffix) * MIN_TITLE_SIZE > TEXT_WIDTH:
            break
        last = index
    return last


def emblem(slug, colors):
    """Give each mirrored pattern the same visible height."""
    digest = hashlib.sha1(slug.casefold().encode()).digest()
    bits = int.from_bytes(digest[:4], "big")
    rows = [(bits >> (row * 3)) & 7 for row in range(5)]
    missing = 5 - sum(row.bit_count() for row in rows)
    if missing > 0:
        empty = [cell for cell in range(15) if not bits & (1 << cell)]
        empty.sort(key=lambda cell: digest[cell + 5])
        for cell in empty[:missing]:
            row, col = divmod(cell, 3)
            rows[row] |= 1 << col
    occupied = [row for row, value in enumerate(rows) if value]
    if not occupied or occupied[-1] - occupied[0] < 3:
        rows[0] |= 4
        rows[4] |= 4
        occupied = [row for row, value in enumerate(rows) if value]
    top, height = occupied[0], occupied[-1] - occupied[0] + 1
    left = min(col for col in range(3) if any(row & (1 << col) for row in rows))
    path = "".join(
        f"M{col} {row}h1v1h-1z"
        for row, value in enumerate(rows)
        for col in range(5)
        if value & (1 << min(col, 4 - col))
    )
    color = colors["prompt"] if digest[5] & 1 else colors["key"]
    width = 5 - 2 * left
    pixel_width = ceil(EMBLEM_HEIGHT * width / height)
    y = CARD_CENTER_Y - EMBLEM_HEIGHT // 2
    return (
        f'<svg x="{EMBLEM_X}" y="{y}" width="{pixel_width}" height="{EMBLEM_HEIGHT}"'
        f' viewBox="{left} {top} {width} {height}" preserveAspectRatio="xMinYMid meet">'
        f'<path fill="{color}" shape-rendering="crispEdges" d="{path}"/></svg>'
    )


def title_descent(line, size):
    # Visible ink below the baseline in Segoe UI Bold. Ordinary lowercase
    # letters need only a little room for the overshoot on rounded shapes.
    descent = 0.013
    for char in normalize("NFD", line):
        if char in "gjpqy|":
            descent = max(descent, 0.23)
        elif char in "()[]{}_,;/":
            descent = max(descent, 0.16)
        elif char == "Q":
            descent = max(descent, 0.095)
    return round(size * descent)


def render(name, slug, site):
    colors = THEMES["dark"]
    lines, size = title_layout(name)
    step = round(size * 1.13)
    url_gap = round(size * 1.06) + 12
    title_offset = (len(lines) - 1) * step
    height = URL_ASCENT + url_gap + title_offset + title_descent(lines[-1], size)
    url_y = CARD_CENTER_Y - height // 2 + URL_ASCENT
    first_y = url_y + url_gap
    widths = [max(1, round(text_units(line) * size)) for line in lines]
    title = "\n".join(
        f'    <text x="{TEXT_X}" y="{first_y + i * step}" textLength="{width}"'
        f' lengthAdjust="spacingAndGlyphs">{escape(line)}</text>'
        for i, (line, width) in enumerate(zip(lines, widths))
    )
    cursor_x = TEXT_X + widths[-1] + 12
    cursor_y = first_y + (len(lines) - 1) * step - round(size * 0.72)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="800" height="450" viewBox="0 0 800 450">
  <title>{escape(name)}</title>
  <rect width="800" height="450" fill="{colors['bg']}"/>
  {emblem(slug, colors)}
  <text x="{TEXT_X}" y="{url_y}" fill="{colors['dim']}" font-size="{URL_SIZE}"
        font-family="Consolas, Liberation Mono, monospace">{escape(site)}</text>
  <g fill="{colors['text']}" font-family="{FONT}" font-size="{size}" font-weight="700">
{title}
  </g>
  <rect x="{cursor_x}" y="{cursor_y}" width="11" height="{round(size * 0.74)}" fill="{colors['key']}"/>
  <path fill="{colors['border']}" d="M0 442h800v8H0z"/>
  <path fill="{colors['key']}" d="M0 442h288v8H0z"/>
  <path fill="{colors['prompt']}" d="M288 442h72v8h-72z"/>
</svg>
'''.encode("utf-8")
