"""Pending-update audits for every manager: list -> group -> audit each in parallel -> one table."""

import platform
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from . import aur, brew, latest, npm, records, winget
from .core import AuditError
from .core import collapse, verdict

MANAGERS = {"aur": aur, "brew": brew, "winget": winget, "npm": npm}


def default_manager():
    system = platform.system()
    if system == "Linux" and (shutil.which("paru") or shutil.which("yay")):
        return "aur"
    if system == "Darwin":
        return "brew"
    if system == "Windows":
        return "winget"
    return "aur"  # pasted lists (`-`) are most often AUR


def default_prepare(items):
    return [{"base": i["name"], "names": [i["name"]], **i} for i in items], [], []


def record_key(manager, g):
    """(manager, package, version, fingerprint) when the pending version is the catalog's newest, else None."""
    mgr = "cask" if g.get("cask") else manager
    name = g["names"][0]
    try:
        row = latest.lookup(mgr, name)
    except (AuditError, OSError, ValueError):
        return None
    return (mgr, name, row["version"], row["fingerprint"]) if row["version"] == str(g.get("new")) else None


def run(manager, source, as_json, report, use_records=True, force=False):
    m = MANAGERS[manager]
    items = m.parse_pending(sys.stdin.read()) if source == "-" else m.pending()
    if not items:
        return 0, ('{"verdict": "OK", "packages": []}' if as_json else f"No pending {m.NAME} updates.")
    groups, results, skipped = (getattr(m, "prepare", None) or default_prepare)(items)
    tmp = tempfile.mkdtemp(prefix="pre-install-audit-")

    def one(g):
        base = {k: g[k] for k in ("base", "names", "old", "new")} | ({"cask": g["cask"]} if "cask" in g else {})
        try:
            key = record_key(manager, g) if use_records else None
            saved = records.find(*key, previous=g.get("old")) if key and not force else None
            if saved:
                return base | {"verdict": saved["verdict"], "notes": [report.saved_note(saved)], "files": [], "findings": []}
            notes, findings, files = m.audit_group(g, tmp)
            findings = collapse(findings)
            v = verdict(findings)
            if key:
                records.add(*key, v, previous=g.get("old"), findings=len(findings))
            return base | {"verdict": v, "notes": notes, "files": files, "findings": findings}
        except Exception as e:  # noqa: BLE001 - one broken package must not hide the others
            return base | {"verdict": "ERROR", "notes": [f"{type(e).__name__}: {e}"], "files": [], "findings": []}

    try:
        with ThreadPoolExecutor(max_workers=4) as ex:
            results += list(ex.map(one, groups))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    worst, text = report.updates(manager, results, skipped, m.install_hint, as_json)
    return {"OK": 0, "REVIEW": 1, "AVOID": 2, "ERROR": 3}[worst], text
