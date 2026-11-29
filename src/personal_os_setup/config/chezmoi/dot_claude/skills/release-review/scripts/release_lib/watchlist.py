"""Load release-watch.yaml (local file or URL), merge star lists, and move `reviewed` in place."""

import os
import re
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from . import github
from .core import ReviewError, get

IN_REPO = Path("src/personal_os_setup/config/release-watch.yaml")
KEYS = {"repo", "notes", "package", "config", "reference", "reviewed", "prereleases", "tags"}
MANAGERS = {"pacman", "apt", "brew", "cask", "winget", "npm"}


@dataclass
class Watchlist:
    location: str  # path or URL
    entries: dict = field(default_factory=dict)  # name -> entry dict
    star_lists: list = field(default_factory=list)
    config_root: str = "chezmoi"

    @property
    def is_url(self):
        return self.location.startswith(("http://", "https://"))

    def config_location(self, rel):
        """Where a `config` path lives: a local path, or a URL next to a remote watchlist."""
        rel = f"{self.config_root.strip('/')}/{rel.lstrip('/')}"
        if self.is_url:
            return urllib.parse.urljoin(self.location, rel)
        return str(Path(self.location).parent / rel)


def locate(explicit=None, cwd=None):
    """--watchlist, else $RELEASE_WATCH, else the repo checkout containing the working directory."""
    if explicit or os.environ.get("RELEASE_WATCH"):
        return explicit or os.environ["RELEASE_WATCH"]
    here = Path(cwd or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / IN_REPO).is_file():
            return str(folder / IN_REPO)
    raise ReviewError(
        "no watchlist: run inside the personal-os-setup checkout, set RELEASE_WATCH, or pass --watchlist "
        "(a path or a raw URL)"
    )


def parse(text, location):
    """Validate the YAML. Raises ReviewError naming the bad entry."""
    try:
        import yaml
    except ImportError as e:
        raise ReviewError("PyYAML missing: run with `uv run --script release_review.py`") from e
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict) or not isinstance(data.get("packages") or {}, dict):
        raise ReviewError(f"{location}: expected a mapping with `packages:`")
    lists = data.get("star_lists") or []
    for url in lists:
        github.parse_list_url(url)  # full URLs only: a fork must point at its own list
    entries = {}
    for name, entry in (data.get("packages") or {}).items():
        entry = dict(entry or {})
        unknown = set(entry) - KEYS
        if unknown:
            raise ReviewError(f"{name}: unknown key(s) {sorted(unknown)}; allowed: {sorted(KEYS)}")
        if entry.get("repo"):
            repo = github.parse_repo(entry["repo"])
            if not repo:
                raise ReviewError(f"{name}: repo must be a GitHub URL; use `notes:` for other forges")
            entry["repo"] = repo
        elif not entry.get("notes"):
            raise ReviewError(f"{name}: needs `repo` (GitHub) or `notes` (release-notes page)")
        if entry.get("tags"):
            try:
                re.compile(entry["tags"])
            except re.error as e:
                raise ReviewError(f"{name}: tags is not a valid regex ({e})") from e
        package = entry.get("package")
        if isinstance(package, dict) and set(package) - MANAGERS:
            raise ReviewError(f"{name}: package managers must be among {sorted(MANAGERS)}")
        if entry.get("reviewed") is not None:
            entry["reviewed"] = str(entry["reviewed"])
        entry["config"] = list(entry.get("config") or [])
        entry["name"] = str(name)
        entry["source"] = "watchlist"
        entries[str(name)] = entry
    return Watchlist(location, entries, list(lists), str(data.get("config_root") or "chezmoi"))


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


def merge_star_lists(wl, fetch=github.star_list_repos):
    """Add every starred repo that no entry covers, as a digest-only entry.

    Returns (added names, errors): a list that cannot be read is reported, not fatal, so the
    watchlist entries are still reviewed.
    """
    covered = {e["repo"].lower() for e in wl.entries.values() if e.get("repo")}
    added, errors = [], []
    for url in wl.star_lists:
        try:
            repos = fetch(url)
        except ReviewError as e:
            errors.append(str(e))
            continue
        for repo in repos:
            if repo.lower() in covered:
                continue
            covered.add(repo.lower())
            name = repo.split("/")[1].lower()
            if name in wl.entries:
                name = repo.replace("/", "-").lower()
            wl.entries[name] = {"name": name, "repo": repo, "config": [], "source": "star-list"}
            added.append(name)
    return added, errors


def set_reviewed(text, name, version):
    """Return `text` with packages.<name>.reviewed set to `version`, keeping every comment and line."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, l in enumerate(lines) if re.match(r"^packages:\s*(#.*)?$", l)), None)
    if start is None:
        raise ReviewError("no top-level `packages:` in the watchlist")
    head = re.compile(rf"^(\s+){re.escape(name)}:\s*(#.*)?$")
    entry_indent = None  # entries sit at the indent of the first key under `packages:`; deeper = their fields
    for i in range(start + 1, len(lines)):
        if lines[i].strip() and not lines[i][0].isspace():
            break  # left the packages block
        if lines[i].strip() and not lines[i].lstrip().startswith("#") and entry_indent is None:
            entry_indent = len(lines[i]) - len(lines[i].lstrip())
        match = head.match(lines[i])
        if not match or len(match.group(1)) != entry_indent:
            continue
        indent = entry_indent
        end, child = i + 1, None
        while end < len(lines):
            line = lines[end]
            if line.strip() and not line.lstrip().startswith("#"):
                if len(line) - len(line.lstrip()) <= indent:
                    break
                child = child or line[: len(line) - len(line.lstrip())]
            end += 1
        new = f'{child or " " * (indent + 2)}reviewed: "{version}"\n'
        for j in range(i + 1, end):
            if re.match(r"^\s+reviewed:", lines[j]):
                lines[j] = new
                return "".join(lines)
        last = max((j for j in range(i, end) if lines[j].strip()), default=i)
        if not lines[last].endswith("\n"):
            lines[last] += "\n"
        lines.insert(last + 1, new)
        return "".join(lines)
    raise ReviewError(f"{name}: no block-style entry under `packages:` (inline `{{...}}` entries cannot be marked)")
