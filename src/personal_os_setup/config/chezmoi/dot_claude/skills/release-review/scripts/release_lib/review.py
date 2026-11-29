"""Which releases to read for an app, their notes, and the reference-file diffs. Nothing is stored."""

import difflib
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import github
from .core import ReviewError, version_key

MAX_DIFF_LINES = 400
PACMAN_LOG = Path("/var/log/pacman.log")
_UPGRADED = re.compile(r"^\[([^\]]+)\] \[ALPM\] upgraded (\S+) \((\S+) -> (\S+)\)")


def _anchor(releases, key):
    """Publish time of the release whose version equals `key`, or None when it is not listed."""
    return next((r["published"] for r in releases if r["key"] == key), None)


def newer(releases, key):
    """Releases after version `key`: by publish time when that release is listed, else by version number."""
    when = _anchor(releases, key)
    return [r for r in releases if (r["published"] > when if when else r["key"] > key)]


def upto(releases, ceiling):
    """Releases at or before version `ceiling` (None: all of them)."""
    if ceiling is None:
        return list(releases)
    later = {id(r) for r in newer(releases, ceiling)}
    return [r for r in releases if id(r) not in later]


def select(releases, floor, ceiling=None):
    """Releases (newest first) after `floor`, up to `ceiling` included. No floor: only the newest one."""
    picked = upto(releases, ceiling)
    if floor is None:
        return picked[:1]
    after = {id(r) for r in newer(releases, floor)}
    return [r for r in picked if id(r) in after]


def since(releases, days, now=None):
    """Releases published in the last `days` days (newest first)."""
    cutoff = ((now or datetime.now(UTC)) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [r for r in releases if r["published"] >= cutoff]


def recent_upgrades(days, log=PACMAN_LOG, now=None):
    """{package: version before its first upgrade in the last `days` days}, from the pacman log ({} elsewhere)."""
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    out = {}
    for line in lines:
        match = _UPGRADED.match(line)
        if not match:
            continue
        try:
            when = datetime.fromisoformat(match.group(1).replace("Z", "+00:00"))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        if when >= cutoff:
            out.setdefault(match.group(2), match.group(3))  # keep the oldest "from" in the window
    return out


def assess(entry, pkg=None, previous=None, all_days=None, fetch=github.releases):
    """One status row. `pkg`: installed Pkg or None. `previous`: version before a recent upgrade (pacman log).

    Installed: releases newer than `previous` or the installed version, up to latest. Not installed (`--all`):
    releases of the last `all_days` days (default: only the newest one). Errors stay on the row.
    """
    row = {
        "name": entry["name"], "repo": entry.get("repo"), "source": entry["source"], "notes": entry.get("notes"),
        "installed": pkg.version if pkg else None, "manager": pkg.manager if pkg else None,
        "package": pkg.name if pkg else None, "previous": previous, "latest": None, "releases": [], "error": None,
    }
    if not entry.get("repo"):
        return row, []
    try:
        releases = fetch(entry["repo"], entry.get("prereleases", False), entry.get("tags"))
    except ReviewError as e:
        row["error"] = str(e)
        return row, []
    if not releases:
        row["error"] = ("no versioned GitHub releases: add `prereleases: true` if they are all marked prerelease, or "
                        "move the app to not_on_github with its release-notes page")
        return row, []
    row["latest"] = releases[0]["tag"]
    floor = version_key(previous) or (version_key(pkg.version) if pkg else None)
    if floor is not None:
        todo = select(releases, floor)
    elif all_days:
        todo = since(releases, all_days)
    else:
        todo = releases[:1]
    row["releases"] = [{"tag": r["tag"], "published": r["published"], "url": r["url"]} for r in todo]
    return row, releases


def reference_diff(repo, path, old_tag, new_tag, fetch=github.raw_file):
    """Unified diff of one upstream reference file between two tags; '' when it cannot be built."""
    old, new = fetch(repo, old_tag, path), fetch(repo, new_tag, path)
    if old is None or new is None or old == new:
        return ""
    lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), f"{path}@{old_tag}", f"{path}@{new_tag}",
                                      lineterm="", n=2))
    if len(lines) > MAX_DIFF_LINES:
        lines = [*lines[:MAX_DIFF_LINES], f"... diff cut at {MAX_DIFF_LINES} lines"]
    return "\n".join(lines)


def notes_text(entry, releases, floor=None, ceiling=None, max_chars=40000, diff=reference_diff):
    """Markdown the agent reads: the range, the reference diffs, then each release's notes (oldest first).

    `floor`: version key to start after (installed version, or the last tag already handled). None = newest only.
    """
    out = [f"# {entry['name']}"]
    if not entry.get("repo"):
        return "\n".join([*out, f"No GitHub releases: read {entry.get('notes')} by hand.", ""])
    todo = list(reversed(select(releases, floor, ceiling)))
    out.append(f"repo: {entry['repo']} · releases to read: {', '.join(r['tag'] for r in todo) or 'none'}")
    if not todo:
        return "\n".join(out) + "\n"
    oldest = next(i for i, r in enumerate(releases) if r is todo[0])
    base = releases[oldest + 1] if oldest + 1 < len(releases) else None
    for path in entry.get("reference") or []:
        if not base:
            out += ["", f"## Reference `{path}`: no older release to compare with"]
            continue
        text = diff(entry["repo"], path, base["tag"], todo[-1]["tag"])
        out += ["", f"## Reference `{path}`: {base['tag']} -> {todo[-1]['tag']}", "",
                f"```diff\n{text}\n```" if text else "(unchanged, or missing at one of the tags: check the path)"]
    budget = max_chars
    shown = {}
    for rel in reversed(todo):  # newest first gets the budget; older ones fall back to their link
        shown[id(rel)] = rel["body"][:budget] if budget > 0 else ""
        budget -= len(shown[id(rel)])
    for rel in todo:
        body = shown[id(rel)]
        out += ["", f"## {rel['tag']} ({rel['date']}) {rel['url']}", ""]
        if not body:
            out.append("(notes not included: over --max-chars; open the link)")
        else:
            out.append(body + ("\n... cut: open the link for the rest" if len(body) < len(rel["body"]) else ""))
    return "\n".join(out) + "\n"
