"""PyPI: release metadata, then the code that runs on install (sdist build) or on every start (.pth in wheels)."""

import re
import zipfile
from pathlib import Path

from . import osv
from .core import MAX_ARCHIVE, AuditError, Finding, download, get_json_or_none, iso_age_days, not_found, safe_extract, scan_text, scan_tree

NAME = "PyPI"


def split_spec(spec):
    name, _, ver = spec.partition("==")
    return name.strip(), ver.strip() or None


def release_checks(name, ver, files, releases):
    """Pure checks on the release file list (unit-testable)."""
    notes, sev = [], []
    wheels = [f for f in files if f["packagetype"] == "bdist_wheel"]
    notes.append(f"version={ver} files: {len(wheels)} wheel(s), {len(files) - len(wheels)} sdist/other")
    if any(f.get("yanked") for f in files):
        sev.append(Finding("REVIEW", "yanked", name, 0, next((f.get("yanked_reason") or "" for f in files if f.get("yanked")), ""), "release is yanked"))
    uploaded = min((f["upload_time_iso_8601"] for f in files), default=None)
    if uploaded and iso_age_days(uploaded) < 3:
        sev.append(Finding("REVIEW", "fresh-release", name, 0, uploaded, "uploaded under 3 days ago: malicious releases are usually pulled within days"))
    first = min((f["upload_time_iso_8601"] for fs in releases.values() for f in fs), default=None)
    if first and iso_age_days(first) < 30:
        sev.append(Finding("REVIEW", "new-package", name, 0, first, "project is under 30 days old"))
    if files and not wheels:
        sev.append(Finding("REVIEW", "sdist-only", name, 0, "", "no wheel: pip runs the sdist's build code (setup.py/backend) on install"))
    return notes, sev


def pick_wheel(wheels):
    pure = [w for w in wheels if w["filename"].endswith("-none-any.whl")]
    return min(pure or wheels, key=lambda w: w["size"])


def wheel_pth(path):
    """`.pth` files at the wheel root run on every interpreter start (import lines execute)."""
    out = []
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if "/" not in n and n.endswith(".pth"):
                text = z.read(n).decode(errors="replace")
                code = [line for line in text.splitlines() if line.startswith(("import ", "import\t"))]
                out.append(Finding("REVIEW", "pth-file", n, 0, (code or text.splitlines() or [""])[0][:160],
                                   "runs at every Python start" if code else "adds a path at every Python start"))
                out += scan_text(n, text)
    return out


def build_backend(pyproject_text):
    """An in-tree build backend (backend-path) is arbitrary code run by pip."""
    if re.search(r"^\s*backend-path\s*=", pyproject_text, re.M):
        return [Finding("REVIEW", "custom-build-backend", "pyproject.toml", 0, "backend-path", "in-tree build backend runs on install")]
    return []


def audit(spec, tmp, previous=None):
    name, ver = split_spec(spec)
    proj = get_json_or_none(f"https://pypi.org/pypi/{name}/json", limit=40 * 1024 * 1024)
    if proj is None:
        return [], [not_found(name, "PyPI")], []
    ver = ver or proj["info"]["version"]
    rel = get_json_or_none(f"https://pypi.org/pypi/{name}/{ver}/json")
    if rel is None:
        raise AuditError(f"{name}=={ver} is not published")
    files = rel["urls"]
    notes, sev = release_checks(name, ver, files, proj.get("releases", {}))
    n, s = osv.check("PyPI", name, ver)
    notes, sev = notes + n, sev + s
    info = rel["info"]
    urls = info.get("project_urls") or {}
    notes.append(f"author={info.get('author') or info.get('author_email')} homepage={info.get('home_page') or next(iter(urls.values()), None)}")
    if previous:
        notes.append(f"installed {previous}: PyPI does not expose uploaders, no publisher diff")
    wheels = [f for f in files if f["packagetype"] == "bdist_wheel"]
    pick = pick_wheel(wheels) if wheels else next((f for f in files if f["packagetype"] == "sdist"), None)
    if pick is None:
        return notes, sev, []
    try:
        prov = get_json_or_none(f"https://pypi.org/integrity/{name}/{ver}/{pick['filename']}/provenance", accept="application/vnd.pypi.integrity.v1+json")
        pubs = {b.get("publisher", {}).get("repository") or b.get("publisher", {}).get("kind") for b in (prov or {}).get("attestation_bundles", [])}
        notes.append(f"provenance={'yes (' + ', '.join(sorted(p for p in pubs if p)) + ')' if prov else 'no'}")
    except Exception:  # noqa: BLE001 - advisory
        notes.append("provenance=unknown")
    if pick["size"] > MAX_ARCHIVE:
        notes.append(f"{pick['filename']} is {pick['size'] // 1024 // 1024} MB: not downloaded")
        return notes, sev, []
    path, sha, _ = download(pick["url"], Path(tmp) / "pypi" / pick["filename"])
    if sha != pick["digests"]["sha256"]:
        return notes, sev + [Finding("AVOID", "integrity-mismatch", pick["filename"], 0, "", "download does not match PyPI's sha256")], []
    if pick["packagetype"] == "bdist_wheel":
        notes.append(f"inspected {pick['filename']} (other platform wheels not inspected)")
        return notes, sev + wheel_pth(path), [pick["filename"]]
    root = safe_extract(path, Path(tmp) / "pypi" / "x")
    findings, scanned = scan_tree(root, only_hooks=True)
    for p in root.rglob("pyproject.toml"):
        findings += build_backend(p.read_text(errors="replace"))
    return notes, sev + findings, scanned
