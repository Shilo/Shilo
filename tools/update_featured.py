"""Featured: cards for the first public repository pins, with cached thumbnails.

build() is pure apart from reading cached images; commit_images() writes and prunes them.
"""
import hashlib
import re
from html import escape
from http.client import HTTPException
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from content import SHOWCASE, USER, clean_description, display_name, https_url, project_link
from featured_thumbnail import render as render_thumbnail

ROOT = Path(__file__).resolve().parent.parent
IMAGE_DIR = Path("assets/featured")
IMAGE_LIMIT = 1_000_000
CACHE_NAME = re.compile(r"[0-9a-f]{16}-(?:[0-9a-f]{16}\.(?:png|jpg|gif)|title\.svg)")
IMAGE_TYPES = {
    "image/png": ("png", (b"\x89PNG\r\n\x1a\n",), b"\x00\x00\x00\x00IEND\xaeB\x60\x82"),
    "image/jpeg": ("jpg", (b"\xff\xd8\xff",), b"\xff\xd9"),
    "image/gif": ("gif", (b"GIF87a", b"GIF89a"), b";"),
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def pin_cards(pins):
    return [
        pin for pin in pins
        if pin["__typename"] == "Repository"
        and pin["visibility"] == "PUBLIC"
        and not pin["isDisabled"]
    ][:SHOWCASE["featured"]["count"]]


def description_for(pin):
    return clean_description(pin["description"], pin["nameWithOwner"])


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
    media = SHOWCASE["featured"]["media"].get(pin["nameWithOwner"].casefold())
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


def site_label(profile):
    """The address printed on generated thumbnails: the profile website, else the GitHub profile."""
    site = https_url((profile or {}).get("websiteUrl") or "")
    return site.split("://", 1)[1].rstrip("/") if site else f"github.com/{USER}"


def title_image(pin, name, downloads, site):
    """Generate a 16:9 title card for pins without an available image."""
    path = IMAGE_DIR / f"{cache_key(pin['id'])}-title.svg"
    image = render_thumbnail(name, pin["name"], site)
    target = ROOT / path
    if not target.is_file() or target.read_bytes() != image:
        downloads[path] = image
    return path.as_posix(), name + " title card"


def card(pin, downloads, used_images, repos_by_name, site):
    owner = pin["nameWithOwner"].partition("/")[0]
    known = owner.casefold() == USER.casefold() or repos_by_name.get(pin["name"], {}).get("url") == pin["url"]
    name = display_name(pin["name"], repos_by_name) if known else pin["nameWithOwner"]
    source = https_url(pin["url"], "github.com")
    if source is None:
        raise ValueError("invalid repository URL in GitHub pin list")
    destination = project_link(source, pin["homepageUrl"])
    link = f'<a href="{escape(destination)}">'
    lines = ['    <td width="50%" valign="top">']
    path, alt = image_for(pin, name, downloads) or title_image(pin, name, downloads, site)
    used_images.add(path)
    lines.append(f'      {link}<img src="{escape(path)}" alt="{escape(alt)}"></a>')
    title = f'<b>{link}{escape(name)}</a></b>'
    if destination != source:
        title += f' · <a href="{escape(source)}">Source</a>'
    lines.append("      <br>" + title)
    if description := description_for(pin):
        lines.append("      <br>" + escape(description, quote=False))
    lines.append("    </td>")
    return "\n".join(lines)


def build(pins, repos_by_name=None, profile=None):
    """Returns (markdown block, images to write, image paths in use). Raises ValueError on bad pins."""
    downloads, used_images = {}, set()
    site = site_label(profile)
    cards = [card(pin, downloads, used_images, repos_by_name or {}, site) for pin in pin_cards(pins)]
    if not cards:
        return "", downloads, used_images
    rows = ["  <tr>\n" + "\n".join(cards[i:i + 2]) + "\n  </tr>" for i in range(0, len(cards), 2)]
    return "### Featured\n\n<table>\n" + "\n".join(rows) + "\n</table>", downloads, used_images


def commit_images(downloads, used_images):
    for path, data in downloads.items():
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(target)
    for path in (ROOT / IMAGE_DIR).glob("*"):
        if CACHE_NAME.fullmatch(path.name) and path.relative_to(ROOT).as_posix() not in used_images:
            path.unlink()
