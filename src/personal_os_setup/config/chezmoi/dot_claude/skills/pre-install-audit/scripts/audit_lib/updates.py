"""Pending-update audits for every manager: list -> group -> audit each in parallel -> one table."""

import platform
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from . import aur, brew, npm, winget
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


def run(manager, source, as_json, report):
    m = MANAGERS[manager]
    items = m.parse_pending(sys.stdin.read()) if source == "-" else m.pending()
    if not items:
        return 0, ('{"verdict": "OK", "packages": []}' if as_json else f"No pending {m.NAME} updates.")
    groups, results, skipped = (getattr(m, "prepare", None) or default_prepare)(items)
    tmp = tempfile.mkdtemp(prefix="pre-install-audit-")

    def one(g):
        base = {k: g[k] for k in ("base", "names", "old", "new")} | ({"cask": g["cask"]} if "cask" in g else {})
        try:
            notes, findings, files = m.audit_group(g, tmp)
            findings = collapse(findings)
            return base | {"verdict": verdict(findings), "notes": notes, "files": files, "findings": findings}
        except Exception as e:  # noqa: BLE001 - one broken package must not hide the others
            return base | {"verdict": "ERROR", "notes": [f"{type(e).__name__}: {e}"], "files": [], "findings": []}

    try:
        with ThreadPoolExecutor(max_workers=4) as ex:
            results += list(ex.map(one, groups))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    worst, text = report.updates(manager, results, skipped, m.install_hint, as_json)
    return {"OK": 0, "REVIEW": 1, "AVOID": 2, "ERROR": 3}[worst], text
