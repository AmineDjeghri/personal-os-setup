#!/usr/bin/env python3
"""Static pre-install audit. Fetches and reads only; never builds, installs or executes anything.

Usage:
  audit.py aur <package>              AUR: PKGBUILD, .install, git history, RPC metadata
  audit.py github <owner/repo>        GitHub repo: shallow clone, repo metadata, install-hook scan
  audit.py url <https://...>          A script you would pipe to sh / iex: download and scan
  audit.py path <dir-or-file>         A local checkout or file
  audit.py brew <formula|user/tap/f>  Homebrew formula (third-party taps: cloned and flagged)
  audit.py cask <cask|user/tap/c>     Homebrew cask (pre/postflight, .pkg, download host)
  audit.py winget <Publisher.Id>      winget-pkgs manifest (installer host, publisher, diff with previous)
  audit.py npm <name[@version]>       npm: publisher change, install scripts, tarball install-time files
  audit.py pypi <name[==version]>     PyPI: sdist build code or wheel .pth files, release age
  audit.py updates [-]                Pending updates (--manager aur|brew|winget|npm; '-' = list on stdin)
  audit.py latest <manager> <package> Newest version in the catalog + its fingerprint (aur|brew|cask|winget|npm)

  --from VERSION   the version you have now: diff against it (aur, npm, winget)
  --force          audit again even when a saved verdict covers this version (aur, brew, cask, winget, npm)
  --no-record      do not read or save verdicts (settings.yaml paths.shared_records, else the state folder)

Exit code: 0 = OK, 1 = REVIEW, 2 = AVOID, 3 = audit could not run. Add --json for machine output.
"""

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # audit_lib next to this script

from audit_lib import aur, brew, github, latest, npm, pypi, records, report, updates, url, winget  # noqa: E402
from audit_lib.core import AuditError  # noqa: E402
from audit_lib.core import collapse, verdict  # noqa: E402

KINDS = {
    "aur": aur.audit, "github": github.audit, "url": url.audit, "path": url.audit_path,
    "brew": brew.audit, "cask": brew.audit_cask, "winget": winget.audit, "npm": npm.audit, "pypi": pypi.audit,
}
NEEDS_GIT = {"aur", "github", "brew", "cask", "updates"}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERROR: {message}", file=sys.stderr)
        sys.exit(3)  # argparse's default 2 would read as AVOID


def record_key(kind, target):
    """(manager, package, version, fingerprint) when this audit is of the catalog's newest version, else None.

    Only the newest version is recorded: that is what `updates` and the weekly briefing ask about, and the only
    version the catalogs fingerprint. A pinned older version (name@1.2) or an unreachable catalog: no record.
    """
    if kind not in latest.MANAGERS:
        return None
    name, _, pinned = target.rpartition("@") if kind in ("npm", "winget") and "@" in target.lstrip("@") else (target, "", "")
    try:
        row = latest.lookup(kind, name)
    except (AuditError, OSError, ValueError):
        return None
    if pinned and pinned != row["version"]:
        return None
    return kind, name, row["version"], row["fingerprint"]


def main():
    ap = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=[*KINDS, "updates", "latest"])
    ap.add_argument("target", nargs="?", help="package/repo/url/path; for updates: '-' reads the list from stdin")
    ap.add_argument("package", nargs="?", help="latest: the package name")
    ap.add_argument("--from", dest="previous", metavar="VERSION", help="installed version to diff against")
    ap.add_argument("--manager", choices=sorted(updates.MANAGERS), help="updates: which package manager (default: this OS's)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-record", action="store_true")
    a = ap.parse_args()
    if a.kind != "updates" and not a.target:
        ap.error(f"{a.kind} needs a target")
    if a.kind == "latest":
        if not a.package:
            ap.error("latest needs <manager> <package>")
        try:
            row = latest.lookup(a.target, a.package)
        except Exception as e:  # noqa: BLE001
            print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
            sys.exit(3)
        print(json.dumps(row) if a.json else f"{row['package']} {row['version']} ({row['manager']}, fingerprint {row['fingerprint'] or '-'})")
        sys.exit(0)
    if a.kind in NEEDS_GIT and not shutil.which("git"):
        print("ERROR: git is required", file=sys.stderr)
        sys.exit(3)
    try:
        if a.kind == "updates":
            code, text = updates.run(a.manager or updates.default_manager(), a.target, a.json, report,
                                     use_records=not a.no_record, force=a.force)
            print(text)
            sys.exit(code)
        record = None if a.no_record else record_key(a.kind, a.target)
        if record and not a.force:
            saved = records.find(*record, previous=a.previous)
            if saved:
                print(report.saved(saved, a.json))
                sys.exit({"OK": 0, "REVIEW": 1, "AVOID": 2}[saved["verdict"]])
        tmp = tempfile.mkdtemp(prefix="pre-install-audit-")
        try:
            notes, findings, files = KINDS[a.kind](a.target, tmp, previous=a.previous)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    except BrokenPipeError:
        sys.exit(0)  # output piped into `head`
    except Exception as e:  # noqa: BLE001
        # exit 1/2 are verdicts: an audit that could not run must never look like one
        print(f"ERROR: audit did not run: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(3)
    findings = collapse(findings)
    v = verdict(findings)
    if record:
        records.add(*record, v, previous=a.previous, findings=len(findings))
    print(report.single(v, notes, files, findings, a.json))
    sys.exit({"OK": 0, "REVIEW": 1, "AVOID": 2}[v])


if __name__ == "__main__":
    main()
