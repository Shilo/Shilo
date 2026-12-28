"""Shared data files and text helpers for the generators."""
import json
import re
import unicodedata
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


IDENTITY = load("identity")
SKILLS = load("skills")
SHOWCASE = load("showcase")
HISTORY = load("history")
USER = IDENTITY["user"]

DESCRIPTION_URL = re.compile(r"<https?://[^\s<>]+>|https?://[^\s<>]+")


def plus(n):
    """Round down for "N+" counts: 104 -> 100, 252 -> 250, 47 -> 40. Under 10 stays exact."""
    if n < 10:
        return n
    step = 10 if n < 100 else 50
    return n // step * step


def md_inline(s):
    """Escape plain text for a Markdown line: no stray emphasis, code spans or @mentions."""
    return md_text(s).replace("@", "&#64;")


def md_text(s):
    """Escape characters that would break Markdown link text, or read as an entity such as &copy;."""
    return re.sub(r"([\[\]\\*_`<>])", r"\\\1", s).replace("&", "&amp;")


def label_chips(labels):
    """Labels to show beside a name, such as " · [Pinball] [Fantasy]". One never breaks across lines."""
    def safe(label):  # Markdown stays active inside <code>
        return re.sub(r"[\\*_`\[\]~@]", lambda m: f"&#{ord(m[0])};", escape(label)).replace(" ", "&nbsp;")
    chips = " ".join(f"<code>{safe(label)}</code>" for label in labels)
    return f" · {chips}" if chips else ""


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


def tidy_link(url):
    """Drop the trailing slash of a bare domain or a project page, as people type them."""
    parts = urlsplit(url)
    if not (parts.query or parts.fragment) and (parts.path == "/" or parts.hostname == f"{USER.lower()}.github.io"):
        return url.rstrip("/")
    return url


def project_link(repo_url, homepage):
    """The project's own site (from GitHub, else data/showcase.json homepages), otherwise the repository."""
    key = repo_url.removeprefix("https://github.com/").casefold()
    home = https_url(homepage or SHOWCASE["homepages"].get(key))
    if home and urlsplit(home).hostname not in SHOWCASE["third_party_hosts"]:
        return tidy_link(home)
    return repo_url


# --------------------------------------------------------------------- names


def _word(word):
    lower = word.lower()
    if lower in SHOWCASE["words"]:
        return SHOWCASE["words"][lower]
    return word[:1].upper() + word[1:] if word.islower() else word


def humanize(slug):
    """my-repo_name -> My Repo Name; keeps CamelCase words such as PixelDoll."""
    return " ".join(_word(w) for w in re.split(r"[-_\s]+", slug) if w)


def clean_heading(raw):
    """README heading -> plain title, or None when it doesn't look like a name."""
    if not raw:
        return None
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", raw)           # images
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)       # links
    text = re.sub(r"<[^>]+>", "", text)                         # html
    text = "".join(c for c in text if unicodedata.category(c)[0] not in "SC" or c in "+&")
    text = re.sub(r"\s*\[.*?\]\s*", " ", text)                  # [Steam / Windows] notes
    text = " ".join(text.replace("*", "").replace("`", "").split()).strip(" -:")
    if not text or len(text) > 32 or not any(c.isalnum() for c in text):
        return None
    return text


def display_name(repo_name, repos_by_name=None):
    if name := SHOWCASE["names"].get(repo_name):
        return name
    repo = (repos_by_name or {}).get(repo_name)
    heading = clean_heading(repo.get("heading")) if repo else None
    if heading and heading != repo_name:  # a heading that just repeats the slug gets Title Case below
        return heading
    return humanize(repo_name)


def gist_title(gist):
    if title := SHOWCASE["gists"]["titles"].get(gist["id"]):
        return title
    first = gist["files"][0]["name"] if gist["files"] else gist["id"]
    stem = first.rsplit(".", 1)[0] if "." in first.lstrip(".") else first
    return humanize(stem.replace(".", " "))  # ref.svelte.js -> Ref Svelte


# --------------------------------------------------------------- descriptions


def clean_description(text, key=""):
    """Strip URLs and stray brackets from a GitHub description, then apply data/showcase.json edits."""
    text = text or ""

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
    cleaned = re.sub(r"[,;:]\s*([)\]])", r"\1", cleaned)          # "(Credit: Name, <url>)" -> "(Credit: Name)"
    cleaned = re.sub(r"\(\s*(?:more info|see|source|demo)?(?: here)?\s*\)|\[\s*\]", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+([,.!?\)\]])(?=\s|$|[,.!?\)\]])", r"\1", " ".join(cleaned.split()))
    override = SHOWCASE["descriptions"].get(key.casefold(), {})
    if suffix := override.get("remove_suffix"):
        if cleaned.endswith(" " + suffix) or cleaned == suffix:
            cleaned = cleaned.removesuffix(suffix).rstrip()
    if cleaned == override.get("append_to"):
        cleaned += " " + override["append"]
    return cleaned
