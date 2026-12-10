"""GitHub data layer: one fetch, normalized into a snapshot (standard library only).

The snapshot (generated/github.json) is the single input for every generated file.
It is also the fallback when part of the API is unavailable, and the input for
`refresh.py --offline`. Volatile fields (push times, default social images,
follower counts) are left out so an unchanged profile produces an unchanged snapshot.
"""
import json
import os
import shutil
import subprocess
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "generated" / "github.json"
API = "https://api.github.com"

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
      nodes {
        name description url homepageUrl stargazerCount isArchived createdAt
        primaryLanguage { name }
        repositoryTopics(first: 30) { nodes { topic { name } } }
        latestRelease { tagName publishedAt url }
        readme: object(expression: "HEAD:README.md") { ... on Blob { text } }
      }
    }
  }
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


def token():
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok
    # Local convenience: fall back to the GitHub CLI's token if it is installed.
    if shutil.which("gh"):
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    return None


def _request(url, data=None, auth=True):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-refresh"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if auth and (tok := token()):
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)


def _graphql(query, variables):
    if not token():
        raise RuntimeError("no GITHUB_TOKEN / GH_TOKEN and no `gh auth token`")
    data = _request(f"{API}/graphql", json.dumps({"query": query, "variables": variables}).encode())
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]


# ---------------------------------------------------------------- normalizing


def readme_heading(text):
    """First Markdown or HTML heading of a README, raw (content.display_name cleans it)."""
    import re
    if not text:
        return None
    match = re.search(r"^#[ \t]+(.+?)[ \t#]*$|<h1[^>]*>(.*?)</h1>", text, re.M | re.I)
    return (match[1] or match[2]).strip() if match else None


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
    return [_pin(node) for node in nodes]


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


def fetch_gists_graphql(login):
    gists, after = [], None
    while True:
        conn = _graphql(GISTS_QUERY, {"login": login, "after": after})["user"]["gists"]
        gists += [_gist(n, login) for n in conn["nodes"]]
        if not conn["pageInfo"]["hasNextPage"]:
            return gists
        after = conn["pageInfo"]["endCursor"]


def fetch_gists_rest(login, previous):
    """REST works with the Actions token but has no star or fork data: reuse it from the last snapshot."""
    known = {g["id"]: g for g in previous or []}
    gists, page = [], 1
    while True:
        batch = _request(f"{API}/users/{login}/gists?per_page=100&page={page}")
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


def load_snapshot():
    if SNAPSHOT.is_file():
        return json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    return None


def fetch_snapshot(login):
    """Fetch everything. Profile and repos are required; pins and gists fall back to the last snapshot."""
    previous = load_snapshot() or {}
    profile, pins, repos = fetch_profile(login)
    if pins is None:
        pins = previous.get("pins", [])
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
    return {"profile": profile, "pins": pins, "repos": repos, "gists": gists}


def save_snapshot(snapshot):
    text = json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n"
    if SNAPSHOT.is_file() and SNAPSHOT.read_text(encoding="utf-8") == text:
        return False
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {SNAPSHOT.relative_to(ROOT).as_posix()}")
    return True
