"""Render up to four public repository pins and cache approved thumbnails."""
import hashlib
import json
import re
from html import escape
from http.client import HTTPException
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from build_header import replace_block
from featured_thumbnail import render as render_thumbnail

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
README = ROOT / "README.md"
IMAGE_DIR = Path("assets/featured")
IMAGE_LIMIT = 1_000_000
CACHE_NAME = re.compile(r"[0-9a-f]{16}-(?:[0-9a-f]{16}\.(?:png|jpg|gif)|title\.svg)")
IMAGE_TYPES = {
    "image/png": ("png", (b"\x89PNG\r\n\x1a\n",), b"\x00\x00\x00\x00IEND\xaeB\x60\x82"),
    "image/jpeg": ("jpg", (b"\xff\xd8\xff",), b"\xff\xd9"),
    "image/gif": ("gif", (b"GIF87a", b"GIF89a"), b";"),
}
DESCRIPTION_URL = re.compile(r"<https?://[^\s<>]+>|https?://[^\s<>]+")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def https_url(value, host=None):
    if not isinstance(value, str) or any(ord(c) < 32 or c.isspace() or c in "\\<>" for c in value):
        return None
    try:
        parts = urlsplit(value)
        if (
            parts.scheme == "https" and parts.hostname
            and parts.username is None and parts.password is None
            and (host is None or (parts.hostname == host and parts.port in (None, 443)))
        ):
            return value
    except ValueError:
        pass
    return None


def pin_cards(pins):
    return [
        pin for pin in pins
        if pin["__typename"] == "Repository"
        and pin["visibility"] == "PUBLIC"
        and not pin["isDisabled"]
    ][:4]


def description_for(pin):
    text = pin["description"] or ""

    def sentence_end(match):
        before = text[:match.start()].rstrip()
        token = match[0]
        body = token.rstrip(".!?")
        suffix = token[len(body):] if before and before[-1] not in ".!?" else ""
        closers = ""
        if not body.startswith("<"):
            while body and body[-1] in ")]":
                close = body[-1]
                opening = "(" if close == ")" else "["
                if body.count(close) <= body.count(opening) or before.count(opening) <= before.count(close):
                    break
                closers = close + closers
                body = body[:-1]
        return closers + suffix

    cleaned = " ".join(DESCRIPTION_URL.sub(sentence_end, text).split())
    cleaned = re.sub(r"\(\s*\)|\[\s*\]", "", cleaned)
    cleaned = re.sub(r"\s+([,.!?\)\]])", r"\1", " ".join(cleaned.split()))
    override = CONFIG["featured"]["descriptions"].get(pin["nameWithOwner"].casefold(), {})
    if suffix := override.get("remove_suffix"):
        if cleaned.endswith(" " + suffix) or cleaned == suffix:
            cleaned = cleaned.removesuffix(suffix).rstrip()
    if cleaned == override.get("append_to"):
        cleaned += " " + override["append"]
    return cleaned


def download_image(url):
    """Fetch only the GitHub image host, with no credentials or redirects."""
    with build_opener(NoRedirect()).open(
        Request(url, headers={"User-Agent": "profile-pin-refresh"}), timeout=10
    ) as response:
        image_type = IMAGE_TYPES.get(response.headers.get_content_type())
        if image_type is None:
            raise ValueError("unsupported image type")
        extension, signatures, trailer = image_type
        data = response.read(IMAGE_LIMIT + 1)
        if len(data) > IMAGE_LIMIT or not data.startswith(signatures) or data.rfind(trailer) < len(signatures[0]):
            raise ValueError("invalid or oversized image")
        return extension, data


def cache_key(value):
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def image_for(pin, name, downloads):
    media = CONFIG["featured"]["media"].get(pin["nameWithOwner"].casefold())
    if media and (ROOT / media["path"]).is_file():
        return media["path"], media["alt"]
    if not pin["usesCustomOpenGraphImage"]:
        return None

    url = https_url(pin["openGraphImageUrl"], "repository-images.githubusercontent.com")
    if url is None:
        return None
    prefix = cache_key(pin["id"]) + "-"
    stem = prefix + cache_key(url)
    directory = ROOT / IMAGE_DIR
    previous = sorted(
        path for path in directory.glob(prefix + "*")
        if path.suffix != ".svg" and CACHE_NAME.fullmatch(path.name) and path.is_file()
    )
    if cached := next((path for path in previous if path.stem == stem), None):
        return cached.relative_to(ROOT).as_posix(), name + " preview"
    try:
        extension, data = download_image(url)
    except (URLError, OSError, HTTPException, ValueError) as error:
        print(f"featured: could not fetch image for {pin['nameWithOwner']} ({error})")
        if previous:
            return previous[0].relative_to(ROOT).as_posix(), name + " preview"
        return None
    path = IMAGE_DIR / f"{stem}.{extension}"
    downloads[path] = data
    return path.as_posix(), name + " preview"


def title_image(pin, name, downloads):
    """Generate a 16:9 title card for pins without an available image."""
    path = IMAGE_DIR / f"{cache_key(pin['id'])}-title.svg"
    image = render_thumbnail(name, pin["name"], f'{CONFIG["user"].lower()}.github.io')
    target = ROOT / path
    if not target.is_file() or target.read_bytes() != image:
        downloads[path] = image
    return path.as_posix(), name + " title card"


def card(pin, downloads, used_images):
    owner, _, repo = pin["nameWithOwner"].partition("/")
    user = CONFIG["user"].casefold()
    name = CONFIG["names"].get(repo, pin["name"]) if owner.casefold() == user else pin["nameWithOwner"]
    source = https_url(pin["url"], "github.com")
    if source is None:
        raise ValueError("invalid repository URL in GitHub pin list")
    homepage = https_url(pin["homepageUrl"])
    destination = homepage or source
    if homepage:
        parts = urlsplit(homepage)
        if not (parts.query or parts.fragment) and (parts.path == "/" or parts.hostname == f"{user}.github.io"):
            destination = homepage.rstrip("/")
    link = f'<a href="{escape(destination)}">'
    lines = ['    <td width="50%" valign="top">']
    path, alt = image_for(pin, name, downloads) or title_image(pin, name, downloads)
    used_images.add(path)
    lines.append(f'      {link}<img src="{escape(path)}" alt="{escape(alt)}"></a>')
    title = f'<b>{link}{escape(name)}</a></b> · <a href="{escape(source)}">Source</a>'
    lines.append("      <br>" + title)
    if description := description_for(pin):
        lines.append("      <br>" + escape(description, quote=False))
    lines.append("    </td>")
    return "\n".join(lines)


def prepare(pins):
    """Validate the README and prepare everything before writing generated files."""
    text = README.read_text(encoding="utf-8")
    for marker in ("<!-- featured:start -->", "<!-- featured:end -->"):
        if marker not in text.splitlines():
            raise ValueError(f"README.md must contain {marker} on its own line")
    replace_block(text, "featured", "")
    downloads, used_images = {}, set()
    cards = [card(pin, downloads, used_images) for pin in pin_cards(pins)]
    if not cards:
        return "", downloads, used_images
    rows = ["  <tr>\n" + "\n".join(cards[i:i + 2]) + "\n  </tr>" for i in range(0, len(cards), 2)]
    return "### Featured\n\n<table>\n" + "\n".join(rows) + "\n</table>", downloads, used_images


def apply(prepared):
    block, downloads, used_images = prepared
    text = README.read_text(encoding="utf-8")
    updated = replace_block(text, "featured", block)
    for path, data in downloads.items():
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(target)
    if updated != text:
        README.write_text(updated, encoding="utf-8", newline="\n")
    for path in (ROOT / IMAGE_DIR).glob("*"):
        if CACHE_NAME.fullmatch(path.name) and path.relative_to(ROOT).as_posix() not in used_images:
            path.unlink()
    print("featured: README updated" if updated != text else "featured: no README changes")
