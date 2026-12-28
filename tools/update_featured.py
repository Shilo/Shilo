"""Featured: hand-picked extra cards, then your public repository pins, with cached thumbnails.

build() is pure apart from reading cached images; commit_images() writes and prunes them.
"""
import hashlib
import re
from html import escape
from http.client import HTTPException
from io import BytesIO
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import feed
from content import SHOWCASE, USER, clean_description, display_name, https_url, label_chips, project_link, tidy_link
from featured_thumbnail import render as render_thumbnail

ROOT = Path(__file__).resolve().parent.parent
IMAGE_DIR = Path("assets/featured")
IMAGE_LIMIT = 1_000_000
CARD_SIZE = (800, 400)
CACHE_NAME = re.compile(r"[0-9a-f]{16}-(?:[0-9a-f]{16}\.(?:png|jpg|gif|webp)|title\.svg)")
IMAGE_TYPES = {
    "image/png": ("png", (b"\x89PNG\r\n\x1a\n",), b"\x00\x00\x00\x00IEND\xaeB\x60\x82"),
    "image/jpeg": ("jpg", (b"\xff\xd8\xff",), b"\xff\xd9"),
    "image/gif": ("gif", (b"GIF87a", b"GIF89a"), b";"),
    "image/webp": ("webp", (b"RIFF",), b""),
}


class SameHostRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if https_url(newurl, urlsplit(req.full_url).hostname):
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        return None


def pin_cards(pins):
    return [
        pin for pin in pins
        if pin["__typename"] == "Repository"
        and pin["visibility"] == "PUBLIC"
        and not pin["isDisabled"]
    ][:SHOWCASE["featured"]["count"]]


def extra_cards(feeds=None):
    """The extra cards from data/showcase.json. A card without its own url or description takes it
    from the category link with the same name; one that still has no valid url is skipped."""
    links = {link["name"]: link for group in SHOWCASE["categories"]["groups"] for link in feed.group_links(group, feeds)}
    cards = []
    for extra in SHOWCASE["featured"].get("extra", []):
        entry = {"description": "", **links.get(extra["name"], {}), **extra}
        if https_url(entry.get("url")):
            cards.append(entry)
        else:
            print(f"::warning::data/showcase.json featured.extra: {extra['name']!r} is not a category link and has no https url")
    return cards


def description_for(pin):
    return clean_description(pin["description"], pin["nameWithOwner"])


def download_image(url):
    """Fetch one image, with no credentials and no redirect to another host."""
    with build_opener(SameHostRedirect()).open(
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


def fit_card(data):
    """Crop to the 2:1 shape of GitHub social previews, so the pictures of a row line up. A share
    image (1200x630) loses only 15 pixels at the top and bottom."""
    from PIL import Image, ImageOps  # not in the standard library; callers cope without it

    im = ImageOps.fit(Image.open(BytesIO(data)).convert("RGB"), CARD_SIZE, Image.Resampling.LANCZOS)
    out = BytesIO()
    im.save(out, "PNG", optimize=True)
    if out.tell() <= 250_000:
        return "png", out.getvalue()
    out = BytesIO()
    im.save(out, "JPEG", quality=88, optimize=True)
    return "jpg", out.getvalue()


def cached_image(key, url, label, downloads, fit=False):
    """The path of a downloaded image: the cached file, else a new download, else the previous one."""
    prefix = cache_key(key) + "-"
    stem = prefix + cache_key(f"{url} {CARD_SIZE}" if fit else url)
    directory = ROOT / IMAGE_DIR
    previous = sorted(
        path for path in directory.glob(prefix + "*")
        if path.suffix != ".svg" and CACHE_NAME.fullmatch(path.name) and path.is_file()
    )
    if cached := next((path for path in previous if path.stem == stem), None):
        return cached.relative_to(ROOT).as_posix()
    try:
        extension, data = download_image(url)
        if fit:
            extension, data = fit_card(data)
    except (URLError, OSError, HTTPException, ValueError, ImportError) as error:
        print(f"featured: could not fetch image for {label} ({error})")
        return previous[0].relative_to(ROOT).as_posix() if previous else None
    path = IMAGE_DIR / f"{stem}.{extension}"
    downloads[path] = data
    return path.as_posix()


def image_for(pin, name, downloads):
    """The repository's GitHub social preview, or None without one."""
    if not pin["usesCustomOpenGraphImage"]:
        return None

    url = https_url(pin["openGraphImageUrl"], "repository-images.githubusercontent.com")
    if url is None:
        return None
    path = cached_image(pin["id"], url, pin["nameWithOwner"], downloads)
    return path and (path, name + " preview")


def site_label(profile):
    """The address printed on generated thumbnails: the profile website, else the GitHub profile."""
    site = https_url((profile or {}).get("websiteUrl") or "")
    return site.split("://", 1)[1].rstrip("/") if site else f"github.com/{USER}"


def title_image(key, name, slug, downloads, site):
    """Generate a 2:1 title card for cards without an available image."""
    path = IMAGE_DIR / f"{cache_key(key)}-title.svg"
    image = render_thumbnail(name, slug, site)
    target = ROOT / path
    if not target.is_file() or target.read_bytes() != image:
        downloads[path] = image
    return path.as_posix(), name + " title card"


def repo_labels(repo):
    """Two labels for a repository, read from its GitHub topics: what it is, then its field. The
    order in data/showcase.json decides between several matches; the main language fills a gap."""
    config = SHOWCASE["featured"]["labels"]
    topics = set(repo.get("topics", []))
    found = [next((label for topic, label in config[part].items() if topic in topics), None) for part in ("kind", "field")]
    return [label for label in (*found, repo.get("language")) if label][:2]


def cell(name, link, image, description, labels=(), source=None, wide=False, status=None):
    path, alt = image
    anchor = f'<a href="{escape(link)}">'
    title = f"<b>{anchor}{escape(name)}</a></b>"
    if source and source != link:
        title += f' · <a href="{escape(source)}">Source</a>'
    title += label_chips([*labels[:2], *([status] if status else [])])
    size = 'colspan="2"' if wide else 'width="50%"'
    lines = [f'    <td {size} valign="top">',
             f'      {anchor}<img src="{escape(path)}" alt="{escape(alt)}"></a>',
             "      <br>" + title]
    if description:
        lines.append("      <br>" + escape(description, quote=False))
    return "\n".join(lines + ["    </td>"])


def extra_cell(entry, downloads, used_images, share_images):
    name, link = entry["name"], tidy_link(entry["url"])
    wide = entry.get("wide", False)
    share_image = https_url(share_images.get(entry["url"]))
    if path := share_image and cached_image("extra:" + name, share_image, name, downloads, fit=not wide):
        image = path, entry.get("alt") or name + " preview"
    else:
        image = title_image("extra:" + name, name, name, downloads, link.split("://", 1)[1])
    used_images.add(image[0])
    return cell(name, link, image, entry["description"], entry.get("genres", []), https_url(entry.get("source"), "github.com"), wide=wide, status=entry.get("status"))


def card(pin, downloads, used_images, repos_by_name, site):
    owner = pin["nameWithOwner"].partition("/")[0]
    repo = repos_by_name.get(pin["name"], {})
    if repo.get("url") != pin["url"]:
        repo = {}
    known = owner.casefold() == USER.casefold() or repo
    name = display_name(pin["name"], repos_by_name) if known else pin["nameWithOwner"]
    source = https_url(pin["url"], "github.com")
    if source is None:
        raise ValueError("invalid repository URL in GitHub pin list")
    destination = project_link(source, pin["homepageUrl"])
    image = image_for(pin, name, downloads) or title_image(pin["id"], name, pin["name"], downloads, site)
    used_images.add(image[0])
    return cell(name, destination, image, description_for(pin), repo_labels(repo), source)


def table_rows(cells):
    """Two cells to a row; a wide cell gets a row of its own. cells is a list of (html, wide)."""
    rows, open_row = [], False
    for html, wide in cells:
        if open_row and not wide:
            rows[-1].append(html)
        else:
            rows.append([html])
        open_row = not wide and not open_row
    return ["  <tr>\n" + "\n".join(row) + "\n  </tr>" for row in rows]


def build(pins, repos_by_name=None, profile=None, extras=(), share_images=None):
    """Returns (markdown block, images to write, image paths in use). Raises ValueError on bad pins."""
    downloads, used_images = {}, set()
    site = site_label(profile)
    cells = [(extra_cell(e, downloads, used_images, share_images or {}), e.get("wide", False)) for e in extras]
    cells += [(card(pin, downloads, used_images, repos_by_name or {}, site), False) for pin in pin_cards(pins)]
    if not cells:
        return "", downloads, used_images
    return "### Featured\n\n<table>\n" + "\n".join(table_rows(cells)) + "\n</table>", downloads, used_images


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
