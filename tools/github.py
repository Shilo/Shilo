"""GitHub data layer: one fetch, normalized into a snapshot (standard library only).

The snapshot (generated/github.json) is the single input for every generated file.
It is also the fallback when part of the API is unavailable, and the input for
`refresh.py --offline`. Volatile fields (push times, default social images,
follower counts) are left out so an unchanged profile produces an unchanged snapshot.
"""
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "generated" / "github.json"
API = "https://api.github.com"

REPO_FIELDS = """
        name description url homepageUrl stargazerCount isArchived createdAt
        primaryLanguage { name }
        repositoryTopics(first: 30) { nodes { topic { name } } }
        latestRelease { tagName publishedAt url }
        readme: object(expression: "HEAD:README.md") { ... on Blob { text } }
"""

PROFILE_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    login name bio company websiteUrl location createdAt
    itemShowcase { hasPinnedItems }
    pinnedItems(first: 6) {
      totalCount
      nodes {
        __typename
        ... on Gist { name }
        ... on Repository {
          id name nameWithOwner description url homepageUrl visibility
          isDisabled isArchived isFork usesCustomOpenGraphImage openGraphImageUrl
        }
      }
    }
    repositories(first: 50, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false,
                 orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes {""" + REPO_FIELDS + """      }
    }
  }
}
"""

EXTRA_REPO_QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) { visibility """ + REPO_FIELDS + """ }
}
"""

GISTS_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    gists(first: 100, after: $after, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes { name description url isFork stargazerCount createdAt files(limit: 5) { name language { name } } }
    }
  }
}
"""

PIN_FIELDS = (
    "id", "name", "nameWithOwner", "description", "url", "homepageUrl",
    "visibility", "isDisabled", "isArchived", "isFork",
    "usesCustomOpenGraphImage", "openGraphImageUrl",
)


def tokens():
    """Tokens to try in order: PROFILE_TOKEN (reads gist stars), then the Actions or local token."""
    found = [os.environ.get(k) for k in ("PROFILE_TOKEN", "GITHUB_TOKEN", "GH_TOKEN")]
    found = [t for t in dict.fromkeys(found) if t]
    if not found and shutil.which("gh"):  # local convenience: the GitHub CLI's login
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip():
            found.append(out.stdout.strip())
    return found


def token():
    return next(iter(tokens()), None)


def _request(url, data=None, auth=True):
    """Tries each token in turn (an expired PROFILE_TOKEN falls back to the Actions token, then to
    no token for public REST endpoints), and retries brief network or server errors."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-refresh"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    candidates = (tokens() if auth else []) + ([None] if data is None or not auth else [])
    last = None
    for i, tok in enumerate(candidates or [None]):
        attempt = dict(headers, **({"Authorization": f"Bearer {tok}"} if tok else {}))
        for retry in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=attempt), timeout=60) as res:
                    return json.load(res)
            except urllib.error.HTTPError as e:
                e.close()
                last = e
                if e.code in (500, 502, 503, 504) and retry < 2:
                    time.sleep(2 * (retry + 1))
                    continue
                if e.code != 401:
                    raise
                print("::warning::A GitHub token was rejected (401); trying the next one."
                      " Replace PROFILE_TOKEN if it expired.")
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = e
                if retry < 2:
                    time.sleep(2 * (retry + 1))
                    continue
                raise
    raise last


def _graphql(query, variables):
    if not tokens():
        raise RuntimeError("no GITHUB_TOKEN / GH_TOKEN and no `gh auth token`")
    data = _request(f"{API}/graphql", json.dumps({"query": query, "variables": variables}).encode())
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]


# ---------------------------------------------------------------- normalizing


HEADING = re.compile(
    r"^\#{1,6}[ \t]+(?P<atx>.+?)[ \t\#]*$"           # # Title
    r"|<h[1-6][^>]*>(?P<html>.*?)</h[1-6]>"            # <h1>Title</h1>, may span lines
    r"|^(?P<setext>[^\n]*\S[^\n]*)\n[ \t]*(?:=+|-+)[ \t]*$",  # Title + ===
    re.M | re.I | re.S,
)


def readme_heading(text):
    """The README's first heading of any kind, raw (content.display_name cleans it). Only a
    top-level heading counts: a README that opens with "## Install" has no name to offer."""
    if not text:
        return None
    text = re.sub(r"^(```|~~~).*?^\1", "", text, flags=re.M | re.S)  # "# comments" inside code blocks
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    match = HEADING.search(text)
    if not match:
        return None
    if match["atx"] is not None and not match[0].startswith("# "):
        return None
    if match["html"] is not None and not match[0].lower().startswith("<h1"):
        return None
    if match["setext"] is not None and "=" not in match[0].split("\n", 1)[1]:
        return None
    value = next(v for v in (match["atx"], match["html"], match["setext"]) if v is not None)
    return " ".join(value.split()) or None


def _repo(node):
    release = node["latestRelease"]
    return {
        "name": node["name"],
        "description": node["description"] or "",
        "url": node["url"],
        "homepage": node["homepageUrl"] or "",
        "stars": node["stargazerCount"],
        "archived": node["isArchived"],
        "created": node["createdAt"],
        "language": (node["primaryLanguage"] or {}).get("name"),
        "topics": sorted(t["topic"]["name"] for t in node["repositoryTopics"]["nodes"]),
        "release": release and {"tag": release["tagName"], "published": release["publishedAt"], "url": release["url"]},
        "heading": readme_heading((node.get("readme") or {}).get("text")),
    }


def _pin(node):
    if node["__typename"] == "Gist":
        return {"__typename": "Gist", "name": node["name"]}
    pin = {"__typename": "Repository", **{k: node[k] for k in PIN_FIELDS}}
    if not pin["usesCustomOpenGraphImage"]:
        pin["openGraphImageUrl"] = None  # default previews change on every push
    return pin


def validate_pins(profile):
    pins = profile["pinnedItems"]
    nodes, count = pins["nodes"], pins["totalCount"]
    if type(count) is not int or not isinstance(nodes, list) or count != len(nodes) or count > 6:
        raise ValueError("incomplete GitHub pin list")
    if profile["itemShowcase"]["hasPinnedItems"] is not bool(count):
        raise ValueError("GitHub disagreed on whether the profile has pins")
    if any(not isinstance(node, dict) or node.get("__typename") not in {"Repository", "Gist"} for node in nodes):
        raise ValueError("invalid item in GitHub pin list")
    if any(node["__typename"] == "Repository" and set(PIN_FIELDS) - node.keys() for node in nodes):
        raise ValueError("incomplete repository in GitHub pin list")
    # Only public pins are kept, so a local run with a full-access token never records a private repo.
    return [_pin(node) for node in nodes if node["__typename"] == "Gist" or node["visibility"] == "PUBLIC"]


def gist_url(owner, gist_id):
    return f"https://gist.github.com/{owner}/{gist_id}"


def _gist(node, owner):
    return {
        "id": node["name"],
        "description": (node["description"] or "").strip(),
        "url": gist_url(owner, node["name"]),
        "stars": node["stargazerCount"],
        "fork": node["isFork"],
        "created": node["createdAt"],
        "files": [{"name": f["name"], "language": (f["language"] or {}).get("name")} for f in node["files"]],
    }


# ------------------------------------------------------------------- fetching


def fetch_profile(login):
    """Profile fields, pins and every public non-fork repository. Raises on failure."""
    repos, after, user = [], None, None
    while True:
        user = _graphql(PROFILE_QUERY, {"login": login, "after": after})["user"]
        conn = user["repositories"]
        repos += [_repo(n) for n in conn["nodes"]]
        if not conn["pageInfo"]["hasNextPage"]:
            break
        after = conn["pageInfo"]["endCursor"]
    profile = {k: user[k] for k in ("login", "name", "bio", "company", "websiteUrl", "location", "createdAt")}
    try:
        pins = validate_pins(user)
    except ValueError as e:
        print(f"::warning::Could not read GitHub pins ({e}). Using the last snapshot.")
        pins = None
    return profile, pins, sorted(repos, key=lambda r: r["name"].casefold())


def fetch_extra_repos(full_names, previous):
    """Public repos of other owners, listed in data/showcase.json as owner/name. One that is gone or
    private is dropped; on any other error its last snapshot is kept."""
    known = {r["listed_as"].casefold(): r for r in previous or []}
    repos = []
    for full_name in full_names:
        owner, _, name = full_name.partition("/")
        try:
            node = _graphql(EXTRA_REPO_QUERY, {"owner": owner, "name": name})["repository"]
            if node["visibility"] != "PUBLIC":  # a local full-access token can read private repos
                raise RuntimeError("NOT_FOUND: not public")
            repos.append({"listed_as": full_name, **_repo(node)})
        except Exception as e:
            old = None if "NOT_FOUND" in str(e) else known.get(full_name.casefold())
            print(f"::warning::Could not read {full_name} ({e})."
                  f" {'Using the last snapshot' if old else 'Leaving it out'}.")
            if old:
                repos.append(old)
    return repos


def fetch_gists_graphql(login):
    gists, after = [], None
    while True:
        conn = _graphql(GISTS_QUERY, {"login": login, "after": after})["user"]["gists"]
        gists += [_gist(n, login) for n in conn["nodes"]]
        if not conn["pageInfo"]["hasNextPage"]:
            return gists
        after = conn["pageInfo"]["endCursor"]


def fetch_gists_rest(login, previous):
    """Public REST listing (no token: the Actions token is refused here). It has no star or fork
    data, so those are reused from the last snapshot."""
    known = {g["id"]: g for g in previous or []}
    gists, page = [], 1
    while True:
        batch = _request(f"{API}/users/{login}/gists?per_page=100&page={page}", auth=False)
        for g in batch:
            if g.get("public") is not True:  # an owner's own token also lists secret gists
                continue
            old = known.get(g["id"], {})
            gists.append({
                "id": g["id"],
                "description": (g["description"] or "").strip(),
                "url": gist_url(login, g["id"]),
                "stars": old.get("stars", 0),
                "fork": old.get("fork", False),
                "created": g["created_at"],
                "files": [{"name": f["filename"], "language": f.get("language")} for f in list(g["files"].values())[:5]],
            })
        if len(batch) < 100:
            return gists
        page += 1


class ShareImage(HTMLParser):
    """Finds a page's og:image."""
    url = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("property") == "og:image" and not self.url:
            self.url = attrs.get("content")


def fetch_share_images(page_urls, previous):
    """{page: its og:image address}. The picture is downloaded again when that address changes, so it
    should carry a version. A page that can't be read keeps its address from the last snapshot."""
    images = {}
    for page in page_urls:
        try:
            request = urllib.request.Request(page, headers={"User-Agent": "profile-refresh"})
            with urllib.request.urlopen(request, timeout=15) as res:
                parser = ShareImage()
                parser.feed(res.read(1_000_000).decode("utf-8", "replace"))
            if parser.url:
                images[page] = urljoin(page, parser.url)
        except Exception as e:
            print(f"::warning::Could not read the share image of {page} ({e}). Using the last one, if any.")
            if page in (previous or {}):
                images[page] = previous[page]
    return images


def load_snapshot():
    if SNAPSHOT.is_file():
        return json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    return None


def fetch_snapshot(login, extra_repos=(), share_pages=()):
    """Fetch everything. Profile and repos are required; pins and gists fall back to the last snapshot."""
    previous = load_snapshot() or {}
    profile, pins, repos = fetch_profile(login)
    if pins is None:
        pins = previous.get("pins", [])
    own = {r["url"] for r in repos}  # a listed repo that moved to this account is already there
    extra = [r for r in fetch_extra_repos(extra_repos, previous.get("extra_repos")) if r["url"] not in own]
    try:
        gists = fetch_gists_graphql(login)
    except Exception as e:
        print("::notice::GraphQL gists unavailable to this token (add a PROFILE_TOKEN secret for gist stars);"
              " using REST with stars from the last snapshot.")
        print(f"gists: {e!r}")
        try:
            gists = fetch_gists_rest(login, previous.get("gists"))
        except Exception as e2:
            print(f"::warning::Could not read gists at all ({e2!r}). Using the last snapshot.")
            gists = previous.get("gists", [])
    gists.sort(key=lambda g: (g["created"], g["id"]), reverse=True)
    return {"profile": profile, "pins": pins, "repos": repos, "extra_repos": extra, "gists": gists,
            "share_images": fetch_share_images(share_pages, previous.get("share_images"))}


def save_snapshot(snapshot):
    text = json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n"
    if SNAPSHOT.is_file() and SNAPSHOT.read_text(encoding="utf-8") == text:
        return False
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {SNAPSHOT.relative_to(ROOT).as_posix()}")
    return True
