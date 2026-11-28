"""npm: registry metadata, publisher change, install scripts, and the published tarball's install-time files."""

import base64
import hashlib
import json
import re
import shutil
import subprocess
import urllib.parse
from pathlib import Path

from . import osv
from .core import AuditError, Finding, download, get_json, get_json_or_none, iso_age_days, not_found, safe_extract, scan_file_text, scan_tree
from .pending import parse_arrows

NAME = "npm"
REGISTRY = "https://registry.npmjs.org/"
INSTALL_HOOKS = ("preinstall", "install", "postinstall")


def split_spec(spec):
    """`@scope/name@1.2.3` -> (`@scope/name`, `1.2.3`); version None when absent."""
    head, sep, ver = spec[1:].partition("@") if spec.startswith("@") else spec.partition("@")
    name = ("@" + head) if spec.startswith("@") else head
    return name, (ver or None) if sep else None


def enc(name):
    return urllib.parse.quote(name, safe="@")  # scoped: @scope%2Fname


def previous_version(versions, times, ver):
    """The version published just before `ver` (by publish time when known, else listing order)."""
    order = sorted(versions, key=lambda v: times.get(v, "")) if times else list(versions)
    i = order.index(ver) if ver in order else -1
    return order[i - 1] if i > 0 else None


def checks(name, ver, doc, prev_doc, times, weekly):
    """Pure metadata checks (unit-testable): publisher, install scripts, release age, popularity."""
    notes, sev = [], []
    publisher = (doc.get("_npmUser") or {}).get("name")
    notes.append(f"version={ver} publisher={publisher} maintainers={[m.get('name') for m in doc.get('maintainers', [])]}")
    notes.append(f"provenance={'yes' if (doc.get('dist') or {}).get('attestations') else 'no'} weekly_downloads={weekly if weekly is not None else 'n/a'}"
                 + (f" deprecated={doc['deprecated']!r}" if doc.get("deprecated") else ""))
    hooks = {k: v for k, v in (doc.get("scripts") or {}).items() if k in INSTALL_HOOKS}
    for k, v in hooks.items():
        sev.append(Finding("REVIEW", "install-script", "package.json", 0, f"{k}: {v}"[:160], "runs on `npm install`"))
    if doc.get("gypfile"):
        notes.append("native addon: node-gyp builds it on install")
    if prev_doc is not None:
        prev_ver = prev_doc.get("version")
        known = {m.get("name") for m in prev_doc.get("maintainers", [])} | {(prev_doc.get("_npmUser") or {}).get("name")}
        if publisher and publisher not in known:
            sev.append(Finding("REVIEW", "new-publisher", name, 0, f"{publisher} (not a maintainer of {prev_ver})", "published by someone new: possible account takeover"))
        prev_hooks = {k for k in (prev_doc.get("scripts") or {}) if k in INSTALL_HOOKS}
        if set(hooks) - prev_hooks:
            sev.append(Finding("REVIEW", "install-script-added", "package.json", 0, ", ".join(sorted(set(hooks) - prev_hooks)), f"install script added since {prev_ver} (classic hijacked-release move)"))
        if (prev_doc.get("dist") or {}).get("attestations") and not (doc.get("dist") or {}).get("attestations"):
            sev.append(Finding("REVIEW", "provenance-dropped", name, 0, "", f"{prev_ver} had build provenance, this version does not"))
    if times.get(ver) and iso_age_days(times[ver]) < 3:
        sev.append(Finding("REVIEW", "fresh-release", name, 0, times[ver], "published under 3 days ago: malicious releases are usually pulled within days"))
    if times.get("created") and iso_age_days(times["created"]) < 30:
        sev.append(Finding("REVIEW", "new-package", name, 0, times["created"], "package is under 30 days old"))
    if weekly is not None and weekly < 100:
        sev.append(Finding("REVIEW", "low-trust", name, 0, f"{weekly}/week", "very few downloads"))
    return notes, sev


def referenced_files(hooks, pkgdir):
    """Files an install hook runs (`node install.js`, `sh ./scripts/x.sh`): scanned as install-time code."""
    out = []
    for cmd in hooks:
        for tok in re.findall(r"[\w./-]+\.(?:c?js|mjs|sh|py|ps1)\b", cmd):
            p = (pkgdir / tok).resolve()
            if p.is_relative_to(pkgdir.resolve()) and p.is_file():
                out.append(p)
    return out


def verify_integrity(data, integrity):
    algo, _, digest = (integrity or "").partition("-")
    if algo not in ("sha512", "sha256", "sha1"):
        return None
    return base64.b64encode(hashlib.new(algo, data).digest()).decode() == digest


def audit(spec, tmp, previous=None):
    name, ver = split_spec(spec)
    abbrev = get_json_or_none(REGISTRY + enc(name), accept="application/vnd.npm.install-v1+json", limit=40 * 1024 * 1024)
    if abbrev is None:
        return [], [not_found(name, "npm")], []
    ver = ver or abbrev["dist-tags"]["latest"]
    if ver not in abbrev["versions"]:
        raise AuditError(f"{name}@{ver} is not published")
    doc = get_json(f"{REGISTRY}{enc(name)}/{ver}")
    try:  # the full packument carries publish times; huge for big packages, so it is optional
        times = get_json(REGISTRY + enc(name), limit=40 * 1024 * 1024).get("time", {})
    except Exception:  # noqa: BLE001
        times = {}
    prev = previous or previous_version(abbrev["versions"], times, ver)
    prev_doc = get_json_or_none(f"{REGISTRY}{enc(name)}/{prev}") if prev else None
    try:
        weekly = get_json(f"https://api.npmjs.org/downloads/point/last-week/{name}").get("downloads")
    except Exception:  # noqa: BLE001
        weekly = None
    notes, sev = checks(name, ver, doc, prev_doc, times, weekly)
    notes.append(f"compared with {prev}" if prev_doc else "no previous version to compare")
    n, s = osv.check("npm", name, ver)
    notes, sev = notes + n, sev + s

    dist = doc.get("dist") or {}
    tgz, _, data = download(dist["tarball"], Path(tmp) / "npm" / "pkg.tgz")
    ok = verify_integrity(data, dist.get("integrity"))
    if ok is False:
        return notes, sev + [Finding("AVOID", "integrity-mismatch", dist["tarball"], 0, "", "tarball does not match the registry integrity hash")], []
    root = safe_extract(tgz, Path(tmp) / "npm" / "x")
    pkgdir = next((p for p in root.iterdir() if p.is_dir()), root)  # npm tarballs nest under package/
    findings, files = scan_tree(pkgdir, only_hooks=True)
    findings = [f for f in findings if f.rule != "lifecycle-script"]  # install-script above is the precise version
    hooks = [v for k, v in (doc.get("scripts") or {}).items() if k in INSTALL_HOOKS]
    for p in referenced_files(hooks, pkgdir):
        rel = str(p.relative_to(pkgdir))
        if rel not in files:
            files.append(rel)
            findings += scan_file_text(rel, p.read_text(errors="replace"))
    return notes, sev + findings, files


# --- updates -------------------------------------------------------------------------------------

def parse_pending(text):
    """`npm outdated -g --json`, its text table, or `name old -> new` lines."""
    try:
        data = json.loads(text)
        return [{"name": n, "old": v.get("current") or "?", "new": v.get("latest") or v.get("wanted")} for n, v in data.items() if v.get("current") != v.get("latest")]
    except ValueError:
        pass
    out = [{k: v for k, v in i.items() if k != "repo"} for i in parse_arrows(text)]
    if out:
        return out
    for line in text.splitlines()[1:]:  # Package Current Wanted Latest Location ...
        cols = line.split()
        if len(cols) >= 4 and cols[1] != cols[3]:
            out.append({"name": cols[0], "old": cols[1], "new": cols[3]})
    return out


def pending():
    if not shutil.which("npm"):
        raise AuditError("npm not found: pipe `npm outdated -g --json` in with `updates --manager npm -`")
    r = subprocess.run(["npm", "outdated", "-g", "--json"], capture_output=True, text=True, timeout=180)
    return parse_pending(r.stdout or "{}")  # exit 1 just means "something is outdated"


def audit_group(g, tmp):
    return audit(f"{g['base']}@{g['new']}", tmp, previous=g["old"] if g["old"] not in ("?", "MISSING") else None)


def install_hint(items):
    return [f"npm install -g {' '.join(n + '@' + i['new'] for i in items for n in i['names'])}"]
