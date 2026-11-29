"""GitHub releases, star lists and raw files. Read-only."""

import re

from .core import ReviewError, get, get_json, github_token, version_key

API = "https://api.github.com"
_REPO_URL = re.compile(r"^(?:https?://github\.com/)?([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
_LIST_URL = re.compile(r"^https?://github\.com/stars/([\w-]+)/lists/([\w.-]+)/?$")
_LIST_QUERY = """query($login: String!) { user(login: $login) { lists(first: 100) { nodes {
  slug items(first: 100) { totalCount nodes { ... on Repository { nameWithOwner } } } } } } }"""


def parse_repo(value):
    """'https://github.com/o/r', 'o/r' -> 'o/r'; anything else (GitLab, a website) -> None."""
    match = _REPO_URL.match(str(value or "").strip())
    return f"{match.group(1)}/{match.group(2)}" if match else None


def parse_list_url(url):
    """'https://github.com/stars/<user>/lists/<slug>' -> (user, slug)."""
    match = _LIST_URL.match(str(url).strip())
    if not match:
        raise ReviewError(f"not a GitHub star-list URL: {url} (expected https://github.com/stars/<user>/lists/<name>)")
    return match.group(1), match.group(2)


def star_list_repos(url):
    """Repos on a star list, as 'owner/repo'. The list API is GraphQL, which needs a token."""
    user, slug = parse_list_url(url)
    if not github_token():
        raise ReviewError(f"{url}: reading a star list needs a GitHub token (gh auth login, or GH_TOKEN)")
    data = get_json(f"{API}/graphql", payload={"query": _LIST_QUERY, "variables": {"login": user}})
    if not data or data.get("errors") or not (data.get("data") or {}).get("user"):
        raise ReviewError(f"{url}: {((data or {}).get('errors') or [{'message': 'user not found'}])[0]['message']}")
    for node in data["data"]["user"]["lists"]["nodes"]:
        if node["slug"] == slug:
            items = node["items"]
            if items["totalCount"] > len(items["nodes"]):
                raise ReviewError(f"{url}: more than {len(items['nodes'])} repos; split the list")
            return [n["nameWithOwner"] for n in items["nodes"] if n.get("nameWithOwner")]
    raise ReviewError(f"{url}: no list '{slug}' for {user} (private lists are not visible)")


PER_PAGE, PAGES = 30, 3  # 90 newest; a page of 100 can pass 4 MB on repos with many assets (chezmoi)


def releases(repo, prereleases=False, tags=None):
    """Published releases newest first by publish time: tag, key, published, date, url, body.

    `tags` is a regex a tag must match (monorepos: AIOStreams also tags its Android app `android-v*`).

    Publish time, not version, orders them: a repo that changed its tag scheme (hermes-agent went from
    v2026.9.24 to v0.23.5) would otherwise keep an old tag on top forever.
    """
    out = []
    for page in range(1, PAGES + 1):
        data = get_json(f"{API}/repos/{repo}/releases?per_page={PER_PAGE}&page={page}")
        if data is None:
            raise ReviewError(f"{repo}: repository not found")
        for rel in data:
            key = version_key(rel["tag_name"])
            if rel.get("draft") or key is None or (rel.get("prerelease") and not prereleases):
                continue
            if tags and not re.search(tags, rel["tag_name"]):
                continue
            published = rel.get("published_at") or rel.get("created_at") or ""
            out.append({
                "tag": rel["tag_name"], "key": key, "published": published, "date": published[:10],
                "url": rel.get("html_url", ""), "body": (rel.get("body") or "").strip(),
            })
        if len(data) < PER_PAGE:
            break
    out.sort(key=lambda r: r["published"], reverse=True)
    return out


def raw_file(repo, ref, path):
    """A file at a tag, or None when it does not exist there."""
    return get(f"https://raw.githubusercontent.com/{repo}/{ref}/{path.lstrip('/')}")
