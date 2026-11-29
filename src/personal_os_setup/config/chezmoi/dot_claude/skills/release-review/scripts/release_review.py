#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6"]
# ///
"""Release review: what upstream shipped since the config in this repo last caught up.

Usage:
  release_review.py status              table: reviewed / installed / latest / releases to review
  release_review.py notes <name>        release notes to read + config files + reference-file diff
  release_review.py mark <name> [TAG]   set `reviewed` in the watchlist (default: installed, else latest)
  release_review.py discover            config folders in the repo that no entry watches
  release_review.py ack --state FILE --from LEDGER
                                        record the ledger `status --save` wrote as told (scheduled jobs)

  --watchlist PATH|URL   default: $RELEASE_WATCH, else the personal-os-setup checkout around the cwd
  --state FILE           status/notes: start after what `ack` recorded (status prints nothing when nothing is new)
  --save LEDGER          status: also write {name: newest pending tag} as JSON, for `ack --from`
  --no-installed         skip the local package query (a host where the packages are not installed)
  --no-stars             do not expand the watchlist's star lists
  --json                 machine output (status)

Reads only, except `mark` (edits the watchlist file) and `ack` (writes the state file).
Exit code: 0 = ran (output or silence), 3 = could not run (config, network, usage).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # release_lib next to this script

from release_lib import github, inventory, review, watchlist  # noqa: E402
from release_lib.core import ReviewError, version_key  # noqa: E402

SKIP_CONFIG = {"dot_claude", "private_dot_ssh"}  # managed by other tooling, not an upstream's config


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERROR: {message}", file=sys.stderr)
        sys.exit(3)


def load(a):
    """Watchlist plus star lists. Returns (watchlist, warnings): an unreadable star list is a warning."""
    wl = watchlist.load(watchlist.locate(a.watchlist))
    warnings = [] if a.no_stars else watchlist.merge_star_lists(wl)[1]
    return wl, [f"star list skipped: {w}" for w in warnings]


def entry_of(wl, name):
    lowered = name.lower()
    for key, entry in wl.entries.items():
        if lowered in (key.lower(), (entry.get("repo") or "").lower()):
            return entry
    raise ReviewError(f"{name}: not in the watchlist ({', '.join(sorted(wl.entries))})")


def short(tags, n=3):
    return ", ".join(tags[:n]) + (f" +{len(tags) - n}" if len(tags) > n else "")


def cmd_status(a):
    wl, warnings = load(a)
    state = review.load_state(a.state) if a.state else None
    rows = []
    for entry in wl.entries.values():
        notified = (state or {}).get("notified", {}).get(entry["name"])
        row, _ = review.assess(entry, use_installed=not a.no_installed, notified=notified)
        rows.append(row)
    repo_rows = [r for r in rows if r["repo"]]
    if repo_rows and all(r["error"] for r in repo_rows):
        raise ReviewError(f"every upstream failed, first: {repo_rows[0]['error']}")
    if a.save:  # the exact versions this run reports: `ack --from` records these, not a later recount
        ledger = {r["name"]: r["pending"][0] for r in rows if r["pending"]}
        Path(a.save).expanduser().write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps({"rows": rows, "warnings": warnings}, indent=2))
        return
    if state is not None:  # scheduled mode: only what is new or broken, silence otherwise
        rows = [r for r in rows if r["pending"] or r["error"]]
        if not rows and not warnings:
            return
    for w in warnings:  # stdout, not stderr: a scheduled job must carry a broken list into its digest
        print(f"WARNING {w}")
    print(f"{'package (* = star list)':<26} {'reviewed':<12} {'installed':<22} {'latest':<14} to review")
    for r in sorted(rows, key=lambda r: (not r["pending"], r["name"])):
        inst = f"{r['installed']} ({r['manager']})" if r["installed"] else "-"
        if r["error"]:
            todo = f"ERROR {r['error']}"
        elif not r["repo"]:
            todo = f"read {r['notes']}"
        elif r["pending"]:
            later = len(r["pending"]) - len(r["available"])
            todo = f"{len(r['pending'])}: {short(r['pending'])}" + (f" ({later} not installed yet)" if later else "")
        else:
            todo = "up to date"
        name = (r["name"] + (" *" if r["source"] == "star-list" else ""))[:25]
        print(f"{name:<26} {r['reviewed'] or '-':<12} {inst:<22} {r['latest'] or '-':<14} {todo}")
    todo = [r["name"] for r in rows if r["pending"]]
    if todo:
        print(f"\n{len(todo)} with releases to review. Next: release_review.py notes <name>  ({', '.join(todo)})")


def cmd_notes(a):
    wl, _ = load(a)
    entry = entry_of(wl, a.name)
    releases = github.releases(entry["repo"], entry.get("prereleases", False), entry.get("tags")) if entry.get("repo") else []
    ceiling = version_key(a.to)
    if ceiling is None and not a.no_installed and entry.get("package"):
        ceiling = version_key(inventory.installed(entry["package"])[1])
    notified = review.load_state(a.state)["notified"].get(entry["name"]) if a.state else None
    print(review.notes_text(entry, wl, releases, ceiling, a.max_chars, notified=notified), end="")


def cmd_mark(a):
    wl = watchlist.load(watchlist.locate(a.watchlist))  # no star-list merge: only real entries can be marked
    if wl.is_url:
        raise ReviewError("mark edits the watchlist file: point --watchlist at a local checkout, not a URL")
    entry = entry_of(wl, a.name)
    tag = a.tag
    if not tag:
        if not entry.get("repo"):
            raise ReviewError(f"{entry['name']}: no GitHub releases, give the version: mark {entry['name']} <version>")
        releases = github.releases(entry["repo"], entry.get("prereleases", False), entry.get("tags"))
        installed = version_key(inventory.installed(entry.get("package"))[1]) if entry.get("package") else None
        fitting = review.upto(releases, installed)
        if not fitting:
            raise ReviewError(f"{entry['name']}: no release found to mark")
        tag = fitting[0]["tag"]
    path = Path(wl.location)
    path.write_text(watchlist.set_reviewed(path.read_text(encoding="utf-8"), entry["name"], tag), encoding="utf-8")
    print(f"{entry['name']}: reviewed {entry.get('reviewed') or 'never'} -> {tag} in {path}")


def cmd_ack(a):
    """Record the ledger as told. Never recounts: a release published after `status` ran stays pending."""
    path = Path(a.ledger).expanduser()
    if not path.is_file():
        raise ReviewError(f"{path}: no ledger (run status --save first)")
    try:
        ledger = json.loads(path.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError as e:
        raise ReviewError(f"{path}: not JSON ({e})") from e
    state = review.load_state(a.state)
    state["notified"].update(ledger)
    review.save_state(a.state, state)
    print(f"recorded {len(ledger)}: {', '.join(f'{k} {v}' for k, v in sorted(ledger.items())) or 'nothing new'}")


def cmd_discover(a):
    wl = watchlist.load(watchlist.locate(a.watchlist))
    if wl.is_url:
        raise ReviewError("discover reads the config folders: use a local checkout")
    root = Path(wl.config_location(""))
    watched = [c.rstrip("/") for e in wl.entries.values() for c in e["config"]]
    candidates = [p for p in sorted((root / "dot_config").iterdir()) if p.is_dir()] if (root / "dot_config").is_dir() else []
    candidates += [p for p in sorted(root.iterdir()) if p.name.startswith("dot_") and p.name != "dot_config"]
    missing = []
    for p in candidates:
        rel = p.relative_to(root).as_posix()
        if p.name in SKIP_CONFIG or any(w == rel or w.startswith(rel + "/") or rel.startswith(w + "/") for w in watched):
            continue
        missing.append(rel)
    print("Config in the repo that no entry watches (add one to release-watch.yaml if its upstream matters):")
    for rel in missing:
        name = rel.split("/")[-1].removeprefix("dot_").lower()
        mgr, ver = inventory.installed(name) if not a.no_installed else (None, None)
        print(f"  {rel:<40} {f'installed: {name} {ver} ({mgr})' if ver else ''}")
    if not missing:
        print("  none")
    if wl.star_lists and not a.no_stars:
        added, errors = watchlist.merge_star_lists(wl)
        print(f"\nFrom star lists, digest only (no config): {', '.join(added) or 'none'}")
        for e in errors:
            print(f"WARNING star list skipped: {e}")


def main():
    ap = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "notes", "mark", "discover", "ack"])
    ap.add_argument("name", nargs="?", help="notes/mark: entry name or owner/repo")
    ap.add_argument("tag", nargs="?", help="mark: the release tag to record")
    ap.add_argument("--watchlist")
    ap.add_argument("--state", help="status/notes/ack: notified-state JSON file (scheduled jobs)")
    ap.add_argument("--save", metavar="LEDGER", help="status: write the reported versions as JSON")
    ap.add_argument("--from", dest="ledger", metavar="LEDGER", help="ack: the ledger status --save wrote")
    ap.add_argument("--to", help="notes: read up to this version (default: installed, else latest)")
    ap.add_argument("--max-chars", type=int, default=40000, help="notes: total release-notes text (default 40000)")
    ap.add_argument("--no-installed", action="store_true")
    ap.add_argument("--no-stars", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.command in ("notes", "mark") and not a.name:
        ap.error(f"{a.command} needs a name")
    if a.command == "ack" and not (a.state and a.ledger):
        ap.error("ack needs --state and --from")
    try:
        {"status": cmd_status, "notes": cmd_notes, "mark": cmd_mark, "discover": cmd_discover, "ack": cmd_ack}[a.command](a)
    except ReviewError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    main()
