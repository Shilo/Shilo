"""Tiny GitHub GraphQL helper shared by the profile scripts (standard library only)."""
import json
import os
import shutil
import subprocess
import urllib.request

REPOS_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        description
        url
        pushedAt
        stargazerCount
        latestRelease { tagName publishedAt url }
      }
    }
  }
}
"""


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


def _graphql(query, variables):
    tok = token()
    if not tok:
        raise RuntimeError("no GITHUB_TOKEN / GH_TOKEN and no `gh auth token`")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]


def public_repos(login):
    """All public, non-fork repos owned by `login`, most recently pushed first.

    `latestRelease` is GitHub's "Latest" release: drafts and prereleases are not counted.
    """
    repos, after = [], None
    while True:
        conn = _graphql(REPOS_QUERY, {"login": login, "after": after})["user"]["repositories"]
        repos += conn["nodes"]
        if not conn["pageInfo"]["hasNextPage"]:
            return repos
        after = conn["pageInfo"]["endCursor"]


GISTS_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    gists(first: 100, after: $after, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes { isFork }
    }
  }
}
"""


def public_gist_count(login):
    """Public gists `login` wrote themselves (forks of other people's gists aren't counted)."""
    count, after = 0, None
    while True:
        conn = _graphql(GISTS_QUERY, {"login": login, "after": after})["user"]["gists"]
        count += sum(not g["isFork"] for g in conn["nodes"])
        if not conn["pageInfo"]["hasNextPage"]:
            return count
        after = conn["pageInfo"]["endCursor"]


def latest_releases(repos, exclude=()):
    """Repos that have a release, newest release first."""
    rows = [r for r in repos if r["latestRelease"] and r["name"] not in exclude]
    rows.sort(key=lambda r: r["latestRelease"]["publishedAt"], reverse=True)
    return rows
