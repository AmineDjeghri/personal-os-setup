"""release-watch.yaml: the star list(s) to follow, plus exceptions, prompts and apps without GitHub releases.

Nothing here records progress: the file is the same on every machine and only a person edits it.
"""

import json
import os
import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from . import github, settings
from .core import ReviewError, get

IN_REPO = Path("src/personal_os_setup/config/release-watch.yaml")
APP_KEYS = {"config", "reference", "prereleases", "tags", "package", "prompt"}
LINK_KEYS = {"notes", "config", "package", "prompt"}
MANAGERS = {"pacman", "apt", "brew", "cask", "winget", "npm"}


@dataclass
class Watchlist:
    location: str  # path or URL
    star_lists: list = field(default_factory=list)
    defaults_prompt: str = ""
    apps: dict = field(default_factory=dict)  # "owner/repo" (lowercase) -> entry
    links: dict = field(default_factory=dict)  # name -> entry (not on GitHub)
    config_root: str = "chezmoi"
    warnings: list = field(default_factory=list)

    @property
    def is_url(self):
        return self.location.startswith(("http://", "https://"))

    def config_location(self, rel):
        """A path under the chezmoi source: local path, or a URL next to a remote watchlist."""
        rel = f"{self.config_root.strip('/')}/{rel.lstrip('/')}" if rel else self.config_root.strip("/")
        if self.is_url:
            return urllib.parse.urljoin(self.location, rel)
        return str(Path(self.location).parent / rel)

    def entries(self):
        return [*self.apps.values(), *self.links.values()]


def locate(explicit=None, cwd=None):
    """--watchlist, else $RELEASE_WATCH, else the personal-os-setup checkout containing the working directory."""
    if explicit or os.environ.get("RELEASE_WATCH"):
        return explicit or os.environ["RELEASE_WATCH"]
    here = Path(cwd or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / IN_REPO).is_file():
            return str(folder / IN_REPO)
    raise ReviewError("no watchlist: run inside the personal-os-setup checkout, set RELEASE_WATCH, or pass --watchlist")


def _strings(value, key, name):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return value
    raise ReviewError(f"{name}: `{key}` must be a path or a list of paths")


def _check_package(package, name):
    if isinstance(package, dict) and set(package) - MANAGERS:
        raise ReviewError(f"{name}: package managers must be among {sorted(MANAGERS)}")


def _app(repo, raw, source):
    raw = dict(raw or {})
    unknown = set(raw) - APP_KEYS
    if unknown:
        raise ReviewError(f"{repo}: unknown key(s) {sorted(unknown)}; allowed: {sorted(APP_KEYS)}")
    if raw.get("tags"):
        try:
            re.compile(raw["tags"])
        except re.error as e:
            raise ReviewError(f"{repo}: tags is not a valid regex ({e})") from e
    _check_package(raw.get("package"), repo)
    return {
        "name": repo.split("/")[1].lower(), "repo": repo, "source": source,
        "config": _strings(raw.get("config"), "config", repo) or None,  # None = find the folder automatically
        "reference": _strings(raw.get("reference"), "reference", repo),
        "prereleases": bool(raw.get("prereleases")), "tags": raw.get("tags"),
        "package": raw.get("package"), "prompt": (raw.get("prompt") or "").strip(),
    }


def parse(text, location):
    try:
        import yaml
    except ImportError as e:
        raise ReviewError("PyYAML missing: run with `uv run --script release_review.py`") from e
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise ReviewError(f"{location}: expected a mapping")
    if "packages" in data and any(isinstance(v, dict) and "repo" in v for v in (data["packages"] or {}).values()):
        raise ReviewError(f"{location}: old format (`packages: <name>: {{repo: ...}}`); key apps by owner/repo instead")
    lists = data.get("star_lists") or []
    for url in lists:
        github.parse_list_url(url)  # full URLs only: a fork must point at its own list
    wl = Watchlist(location, list(lists), str((data.get("defaults") or {}).get("prompt") or "").strip(),
                   config_root=str(data.get("config_root") or "chezmoi"))
    for key, raw in (data.get("packages") or {}).items():
        repo = github.parse_repo(key)
        if not repo:
            raise ReviewError(f"{key}: keys under `packages` are GitHub repos (owner/repo or URL)")
        wl.apps[repo.lower()] = _app(repo, raw, "watchlist")
    for name, raw in (data.get("not_on_github") or {}).items():
        raw = dict(raw or {})
        if set(raw) - LINK_KEYS:
            raise ReviewError(f"{name}: unknown key(s) {sorted(set(raw) - LINK_KEYS)}; allowed: {sorted(LINK_KEYS)}")
        if not raw.get("notes"):
            raise ReviewError(f"{name}: `notes` (the release-notes page) is required under not_on_github")
        _check_package(raw.get("package"), name)
        wl.links[str(name)] = {
            "name": str(name), "repo": None, "source": "not-on-github", "notes": raw["notes"],
            "config": _strings(raw.get("config"), "config", name) or None, "reference": [],
            "package": raw.get("package"), "prompt": (raw.get("prompt") or "").strip(),
        }
    return wl


def load(location):
    if location.startswith(("http://", "https://")):
        text = get(location)
        if text is None:
            raise ReviewError(f"{location}: not found")
    else:
        path = Path(location).expanduser()
        if not path.is_file():
            raise ReviewError(f"{location}: no such file")
        text = path.read_text(encoding="utf-8")
    return parse(text, location)


def _cache_file():
    return settings.state_dir("release-review") / "star-lists.json"


def _read_cache():
    try:
        return json.loads(_cache_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_cache(cache):
    path = _cache_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except OSError:
        pass  # a cache that cannot be written only costs the fallback next time


def merge_star_lists(wl, fetch=github.star_list_repos, cache=True):
    """Add every starred repo not already an app. A list that cannot be read falls back to its cached copy.

    Returns the added repos; problems go to wl.warnings (never fatal: the YAML apps are still reviewed).
    """
    stored = _read_cache() if cache else {}
    added = []
    for url in wl.star_lists:
        try:
            repos = fetch(url)
            stored[url] = {"fetched": datetime.now(UTC).strftime("%Y-%m-%d"), "repos": repos}
        except ReviewError as e:
            if url in stored:
                repos = stored[url]["repos"]
                wl.warnings.append(f"{url}: {e}; using the copy from {stored[url]['fetched']}")
            else:
                wl.warnings.append(f"{url}: {e}; skipped (no cached copy)")
                continue
        for repo in repos:
            if repo.lower() not in wl.apps:
                wl.apps[repo.lower()] = _app(repo, {}, "star-list")
                added.append(repo)
            elif wl.apps[repo.lower()]["source"] == "watchlist":
                wl.apps[repo.lower()]["source"] = "star-list"  # starred, with exceptions from the YAML
    if cache:
        _write_cache(stored)
    _dedupe_names(wl)
    return added


def _dedupe_names(wl):
    """Two repos with the same short name (a/app, b/app): the second becomes `b-app`."""
    seen = set(wl.links)
    for entry in sorted(wl.apps.values(), key=lambda e: e["repo"].lower()):
        if entry["name"] in seen:
            entry["name"] = entry["repo"].replace("/", "-").lower()
        seen.add(entry["name"])
