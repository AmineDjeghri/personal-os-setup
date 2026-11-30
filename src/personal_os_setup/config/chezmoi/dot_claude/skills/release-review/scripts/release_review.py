#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6"]
# ///
"""Release review: what the apps we follow shipped after the version installed here.

Usage:
  release_review.py status            followed apps installed here, with releases newer than the installed version
  release_review.py notes <app>       release notes to read (installed -> latest) + reference-file diffs
  release_review.py context <app>     prompts + every file of the app's config folder, with its real path
  release_review.py inventory          followed apps -> installed package and version on this machine
  release_review.py discover          config folders in the repo whose app is not followed

  --all                 every followed app, installed or not (status: not installed = releases of --days days)
  --no-installed        do not query package managers (a host with none of the apps: Hermes); implies --all
  --recent DAYS         also start from the version before an upgrade done in the last DAYS days (pacman log)
  --days DAYS           with --all: releases published in the last DAYS days (default: only the newest)
  --from VERSION        notes: start after this version instead of the installed one (exclusive)
  --first TAG           notes: start at this release tag (inclusive), e.g. the oldest new one of a week
  --to VERSION          notes: stop at this version (default: latest)
  --watchlist PATH|URL  default: $RELEASE_WATCH, else the personal-os-setup checkout around the cwd
  --no-stars            skip the star lists     --json  machine output (status, inventory)

Exit code: 0 = ran (output or silence), 3 = could not run (config, network, usage).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # release_lib next to this script

from release_lib import context, github, inventory, review, watchlist  # noqa: E402
from release_lib.core import ReviewError, version_key  # noqa: E402

SKIP_CONFIG = {"dot_claude"}  # managed by other tooling, not an app's config


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERROR: {message}", file=sys.stderr)
        sys.exit(3)


def load(a):
    wl = watchlist.load(watchlist.locate(a.watchlist))
    if not a.no_stars:
        watchlist.merge_star_lists(wl)
    return wl


def inv(a):
    return inventory.Inventory([]) if a.no_installed else inventory.Inventory()


def entry_of(wl, name):
    low = name.lower()
    for e in wl.entries():
        if low in (e["name"].lower(), (e.get("repo") or "").lower()):
            return e
    raise ReviewError(f"{name}: not followed ({', '.join(sorted(e['name'] for e in wl.entries()))})")


def find_pkg(wl, entry, packages):
    """Installed package, else (no package manager knows it, e.g. a chezmoi external) its deployed config."""
    pkg = packages.find(entry.get("repo"), entry.get("package"))
    if pkg or not packages.packages or entry.get("package") or not entry.get("config") or wl.is_url:
        return pkg
    for rel in entry["config"]:
        target, _ = context.describe(rel.rstrip("/"))
        if target.startswith("~/") and Path(target).expanduser().exists():
            return inventory.Pkg("deployed", target, "")  # present here, version unknown: newest release only
    return None


def releases_of(entry):
    return github.releases(entry["repo"], entry.get("prereleases", False), entry.get("tags")) if entry.get("repo") else []


def config_rels(wl, entry, pkg):
    """The app's config: `config:` from the YAML, else its dot_config/<name>/ folder found by name."""
    if entry.get("config"):
        return entry["config"]
    if wl.is_url:
        return []
    return context.find_folders(wl.config_location(""), context.candidate_names(entry, pkg))


def rows(a, wl, packages):
    recent = review.recent_upgrades(a.recent) if a.recent else {}
    out = []
    for entry in wl.entries():
        pkg = find_pkg(wl, entry, packages)
        if pkg is None and not a.all:
            continue  # this machine reviews what it has; --all (Hermes) reviews everything
        row, _ = review.assess(entry, pkg, recent.get(pkg.name) if pkg else None, a.days)
        row["config"] = config_rels(wl, entry, pkg)
        out.append(row)
    return out


def cmd_status(a):
    wl = load(a)
    out = rows(a, wl, inv(a))
    repo_rows = [r for r in out if r["repo"]]
    if repo_rows and all(r["error"] for r in repo_rows):
        raise ReviewError(f"every upstream failed, first: {repo_rows[0]['error']}")
    if a.json:
        print(json.dumps({"rows": out, "warnings": wl.warnings}, indent=2))
        return
    for w in wl.warnings:
        print(f"WARNING star list: {w}")
    todo = [r for r in out if r["releases"] or r["error"] or not r["repo"]]
    print(f"{'app (* = star list)':<26} {'installed':<24} {'latest':<14} to read")
    for r in sorted(todo, key=lambda r: (bool(r["error"]), not r["repo"], r["name"])):
        inst = ("config deployed" if r["manager"] == "deployed" else f"{r['installed']} ({r['manager']})") if r["manager"] else "-"
        if r["error"]:
            what = f"ERROR {r['error']}"
        elif not r["repo"]:
            what = f"read {r['notes']}"
        else:
            tags = [x["tag"] for x in r["releases"]]
            what = f"{len(tags)}: {', '.join(tags[:3])}{f' +{len(tags) - 3}' if len(tags) > 3 else ''}"
            what += f" (since {r['previous']}, upgraded recently)" if r["previous"] else ""
        name = (r["name"] + (" *" if r["source"] == "star-list" else ""))[:25]
        print(f"{name:<26} {inst:<24} {r['latest'] or '-':<14} {what}")
    up_to_date = len(out) - len(todo)
    names = [r["name"] for r in out if r["releases"]]
    print(f"\n{up_to_date} up to date. " + (f"Next: release_review.py notes <app>  ({', '.join(names)})" if names else ""))


def cmd_notes(a):
    wl = load(a)
    entry = entry_of(wl, a.name)
    if not entry.get("repo"):
        print(review.notes_text(entry, []), end="")
        return
    releases = releases_of(entry)
    floor = version_key(a.frm) if a.frm else None
    if a.first:
        at = next((i for i, r in enumerate(releases) if r["tag"] == a.first), None)
        if at is None:
            raise ReviewError(f"{entry['name']}: no release {a.first} (check prereleases/tags in the YAML)")
        floor = releases[at + 1]["key"] if at + 1 < len(releases) else ()  # () = from the first release ever
    if floor is None and not a.no_installed:
        pkg = find_pkg(wl, entry, inv(a))
        recent = review.recent_upgrades(a.recent) if a.recent and pkg else {}
        floor = version_key(recent.get(pkg.name) if pkg else None) or (version_key(pkg.version) if pkg else None)
    print(review.notes_text(entry, releases, floor, version_key(a.to), a.max_chars), end="")


def cmd_context(a):
    wl = load(a)
    entry = entry_of(wl, a.name)
    pkg = None if a.no_installed else find_pkg(wl, entry, inv(a))
    rels = config_rels(wl, entry, pkg)
    out = [f"# {entry['name']}: what we want, and the config it reads", "",
           "## Preferences", "",
           f"- For every app: {wl.defaults_prompt or '(none)'}",
           f"- For {entry['name']}: {entry.get('prompt') or '(none yet: ask before suggesting taste changes)'}", "",
           f"## Config ({', '.join(rels) or 'none found'})", ""]
    if wl.is_url:
        out.append("WARNING: remote watchlist: config folders cannot be listed from a URL, so only explicit `config:` "
                   "files are named below. Point --watchlist at a personal-os-setup checkout to see the whole config."
                   + "".join(f"\n- {wl.config_location(r)}" for r in rels))
    else:
        out.append(context.render(wl.config_location(""), rels))
    print("\n".join(out))


def cmd_inventory(a):
    wl = load(a)
    packages = inv(a)
    found = []
    for entry in wl.entries():
        pkg = find_pkg(wl, entry, packages)
        found.append({"app": entry["name"], "repo": entry.get("repo"), "source": entry["source"],
                      "installed": f"{pkg.name} {pkg.version} ({pkg.manager})" if pkg else None})
    if a.json:
        print(json.dumps(found, indent=2))
        return
    for f in sorted(found, key=lambda f: (f["installed"] is None, f["app"])):
        print(f"{f['app']:<28} {f['installed'] or 'not installed here'}")


def cmd_discover(a):
    wl = load(a)
    if wl.is_url:
        raise ReviewError("discover reads the config folders: use a local checkout")
    packages = inv(a)
    root = Path(wl.config_location(""))
    covered = set()
    for entry in wl.entries():
        covered |= {c.rstrip("/") for c in config_rels(wl, entry, find_pkg(wl, entry, packages))}
    folders = [p for p in sorted((root / "dot_config").iterdir()) if p.is_dir()] if (root / "dot_config").is_dir() else []
    folders += [p for p in sorted(root.iterdir()) if p.name.startswith("dot_") and p.name != "dot_config"]
    print("Config in the repo whose app is not followed (star its repo into the list, or add it to the YAML):")
    missing = 0
    for p in folders:
        rel = p.relative_to(root).as_posix()
        if p.name in SKIP_CONFIG or any(c == rel or c.startswith(rel + "/") or rel.startswith(c + "/") for c in covered):
            continue
        missing += 1
        name = context.target_name(p.name).lstrip(".").lower()
        hit = next((x for x in packages.packages if x.name.lower() in (name, name + "-bin", name + "-git")), None)
        hint = f"installed: {hit.name} {hit.version} ({hit.manager})" + (f", upstream {hit.url}" if hit.url else "") if hit else ""
        print(f"  {rel:<36} {hint}")
    if not missing:
        print("  none")
    for w in wl.warnings:
        print(f"WARNING star list: {w}")


def main():
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252, which cannot print "→"
        stream.reconfigure(encoding="utf-8")
    ap = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "notes", "context", "inventory", "discover"])
    ap.add_argument("name", nargs="?", help="notes/context: app name or owner/repo")
    ap.add_argument("--watchlist")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--no-installed", action="store_true")
    ap.add_argument("--recent", type=int, metavar="DAYS")
    ap.add_argument("--days", type=int, metavar="DAYS")
    ap.add_argument("--from", dest="frm", metavar="VERSION")
    ap.add_argument("--first", metavar="TAG")
    ap.add_argument("--to", metavar="VERSION")
    ap.add_argument("--max-chars", type=int, default=40000)
    ap.add_argument("--no-stars", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    a.all = a.all or a.no_installed
    if a.command in ("notes", "context") and not a.name:
        ap.error(f"{a.command} needs an app name")
    try:
        {"status": cmd_status, "notes": cmd_notes, "context": cmd_context, "inventory": cmd_inventory,
         "discover": cmd_discover}[a.command](a)
    except BrokenPipeError:
        sys.exit(0)  # output piped into `head`
    except ReviewError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    main()
