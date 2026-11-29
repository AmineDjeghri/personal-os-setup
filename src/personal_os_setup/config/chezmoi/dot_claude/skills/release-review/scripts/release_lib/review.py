"""Which releases are still to review for an entry, their notes, and the reference-file diff."""

import difflib
import json
from datetime import UTC, datetime
from pathlib import Path

from . import github, inventory
from .core import ReviewError, version_key

MAX_DIFF_LINES = 400


def _anchor(releases, key):
    """Publish time of the release whose version equals `key`, or None when it is not listed."""
    return next((r["published"] for r in releases if r["key"] == key), None)


def newer(releases, key):
    """Releases after version `key`: by publish time when that release is listed, else by version."""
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


def floor_of(releases, reviewed=None, notified=None):
    """The later of `reviewed` and `notified`: by publish time when both are listed, else by version."""
    keys = [k for k in (version_key(reviewed), version_key(notified)) if k is not None]
    if len(keys) < 2:
        return keys[0] if keys else None
    times = [_anchor(releases, k) for k in keys]
    if all(times):
        return keys[0] if times[0] >= times[1] else keys[1]
    return max(keys)


def assess(entry, use_installed=True, notified=None, fetch=github.releases, lookup=inventory.installed):
    """One status row. Errors are recorded on the row so one bad upstream does not stop the rest."""
    row = {
        "name": entry["name"], "source": entry.get("source", "watchlist"), "repo": entry.get("repo"),
        "notes": entry.get("notes"), "reviewed": entry.get("reviewed"), "installed": None, "manager": None,
        "latest": None, "pending": [], "available": [], "error": None,
    }
    if use_installed and entry.get("package"):
        row["manager"], row["installed"] = lookup(entry["package"])
    if not entry.get("repo"):
        return row, []
    try:
        releases = fetch(entry["repo"], entry.get("prereleases", False), entry.get("tags"))
    except ReviewError as e:
        row["error"] = str(e)
        return row, []
    if not releases:
        row["error"] = ("no versioned GitHub releases: set `prereleases: true` if they are all marked prerelease, "
                        "else `notes:` with the project's release-notes page")
        return row, []
    row["latest"] = releases[0]["tag"]
    todo = select(releases, floor_of(releases, entry.get("reviewed"), notified))
    usable = {id(r) for r in upto(releases, version_key(row["installed"]))}
    row["pending"] = [r["tag"] for r in todo]
    row["available"] = [r["tag"] for r in todo if id(r) in usable]
    return row, releases


def reference_diff(repo, path, old_tag, new_tag, fetch=github.raw_file):
    """Unified diff of the upstream reference file between two tags; '' when it cannot be built."""
    old, new = fetch(repo, old_tag, path), fetch(repo, new_tag, path)
    if old is None or new is None or old == new:
        return ""
    lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), f"{path}@{old_tag}", f"{path}@{new_tag}",
                                      lineterm="", n=2))
    if len(lines) > MAX_DIFF_LINES:
        lines = [*lines[:MAX_DIFF_LINES], f"... diff cut at {MAX_DIFF_LINES} lines"]
    return "\n".join(lines)


def notes_text(entry, wl, releases, ceiling=None, max_chars=40000, diff=reference_diff, notified=None):
    """Markdown the agent reads: range, config files, reference diff, then each release's notes.

    `notified` (scheduled digest) starts the range after what was already told, so a package not `mark`ed
    yet does not resend its older releases every week.
    """
    out = [f"# {entry['name']}"]
    if not entry.get("repo"):
        out.append(f"No GitHub releases: read {entry.get('notes')} by hand.")
    floor = floor_of(releases, entry.get("reviewed"), notified)
    todo = list(reversed(select(releases, floor, ceiling)))  # oldest first
    configs = [wl.config_location(c) for c in entry.get("config", [])]
    out.append(f"repo: {entry.get('repo') or '-'} · reviewed: {entry.get('reviewed') or 'never'} · "
               f"releases to read: {', '.join(r['tag'] for r in todo) or 'none'}")
    out.append("config: " + (", ".join(configs) if configs else "none in this repo (digest only)"))
    if not todo:
        return "\n".join(out) + "\n"
    oldest = next(i for i, r in enumerate(releases) if r is todo[0])
    older = releases[oldest + 1:]  # newest-first list: everything after the oldest release to read
    if entry.get("reference") and older:
        text = diff(entry["repo"], entry["reference"], older[0]["tag"], todo[-1]["tag"])
        out += ["", f"## Reference `{entry['reference']}`: {older[0]['tag']} -> {todo[-1]['tag']}", "",
                f"```diff\n{text}\n```" if text else "(unchanged, or missing at one of the tags)"]
    budget = max_chars
    for rel in reversed(todo):  # newest first gets the budget; older ones fall back to a link
        rel["_shown"] = rel["body"][:budget] if budget > 0 else ""
        budget -= len(rel["_shown"])
    for rel in todo:
        out += ["", f"## {rel['tag']} ({rel['date']}) {rel['url']}", ""]
        shown = rel.pop("_shown")
        if not shown:
            out.append("(notes not included: over --max-chars; open the link)")
        else:
            out.append(shown + ("\n... cut: open the link for the rest" if len(shown) < len(rel["body"]) else ""))
    return "\n".join(out) + "\n"


def load_state(path):
    path = Path(path).expanduser()
    if not path.is_file():
        return {"notified": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ReviewError(f"{path}: not JSON ({e})") from e
    data.setdefault("notified", {})
    return data


def save_state(path, state):
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
