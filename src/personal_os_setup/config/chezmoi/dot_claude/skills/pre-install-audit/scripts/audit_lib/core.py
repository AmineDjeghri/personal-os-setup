"""Shared primitives: findings, scanning, safe fetch/clone/extract. Nothing here executes the target."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .rules import COMPILED, FIRE_IN_COMMENTS

# Files that execute at install/build time carry the most weight.
HOOK_NAMES = {
    "PKGBUILD", ".SRCINFO", "install.sh", "setup.sh", "bootstrap.sh", "Makefile", "makefile",
    "setup.py", "setup.cfg", "pyproject.toml", "package.json", "binding.gyp", "Dockerfile", "build.rs",
    "install.ps1", "postinstall", "preinstall", "CMakeLists.txt", "meson.build",
}
HOOK_SUFFIXES = (".install", ".sh", ".ps1", ".psm1", ".bat", ".cmd", ".command", ".service", ".timer", ".desktop", ".pth")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "test", "tests", "docs", "example", "examples"}
MAX_FILE = 512 * 1024
MAX_ARCHIVE = 50 * 1024 * 1024
FORGES = r"(github\.com|githubusercontent\.com|gitlab\.com|codeberg\.org|sourceforge\.net|bitbucket\.org|kernel\.org|gnu\.org|pypi\.org|pythonhosted\.org|crates\.io|npmjs\.org|archlinux\.org)$"
RANK = {"OK": 0, "REVIEW": 1, "AVOID": 2, "ERROR": 3}


@dataclass
class Finding:
    severity: str
    rule: str
    file: str
    line: int
    text: str
    msg: str


class AuditError(Exception):
    """The audit could not run (network, clone, empty repo, bad archive): never a verdict."""


def is_hook(name):
    name = Path(name).name
    return name in HOOK_NAMES or name.endswith(HOOK_SUFFIXES)


# --- network -------------------------------------------------------------------------------------

_token = None


def github_token():
    """GH_TOKEN, else GITHUB_TOKEN, else the `gh auth login` session; None when there is none."""
    global _token
    if _token is None:
        _token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
        if not _token and shutil.which("gh"):
            try:
                out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=15)
                _token = out.stdout.strip() if out.returncode == 0 else ""
            except (OSError, subprocess.SubprocessError):
                _token = ""
    return _token or None


def get(url, accept=None, limit=8 * 1024 * 1024):
    """GET with a size cap. Too big raises: a truncated archive or JSON is worse than no answer.

    api.github.com gets the GitHub token (60 requests/hour without one); no other host ever does.
    """
    headers = {"User-Agent": "pre-install-audit/1", **({"Accept": accept} if accept else {})}
    if urllib.parse.urlparse(url).hostname == "api.github.com" and github_token():
        headers["Authorization"] = f"Bearer {github_token()}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise AuditError(f"{url} is larger than {limit // 1024 // 1024} MB")
    return data


def get_json(url, accept=None, limit=8 * 1024 * 1024):
    return json.loads(get(url, accept, limit))


def post_json(url, payload, limit=8 * 1024 * 1024):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"User-Agent": "pre-install-audit/1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise AuditError(f"{url} answer is larger than {limit // 1024 // 1024} MB")
    return json.loads(data)


def get_json_or_none(url, accept=None, limit=8 * 1024 * 1024):
    """None on 404 (unknown package: a finding, not an error)."""
    try:
        return get_json(url, accept, limit)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def download(url, dest, limit=MAX_ARCHIVE):
    data = get(url, limit=limit)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest, hashlib.sha256(data).hexdigest(), data


def site(host):
    """example.com for dl.cdn.example.com: enough to compare a download host with a homepage."""
    parts = (host or "").lower().split(".")
    return ".".join(parts[-2:])


def host_of(url):
    return (urllib.parse.urlparse(url).hostname or "").lower()


# --- git -----------------------------------------------------------------------------------------

def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace").stdout


def clone(url, dest, depth=30):
    r = subprocess.run(["git", "clone", "-q", *(["--depth", str(depth)] if depth else []), "--no-checkout", url, str(dest)], capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise AuditError(f"clone failed: {r.stderr.strip()}")
    if not git(dest, "rev-parse", "--verify", "-q", "HEAD").strip():
        raise AuditError(f"{url} is an empty repository")
    checkout(dest)


def checkout(repo):
    # no hooks, no submodules, no LFS smudge: plain checkout only
    subprocess.run(["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", "-c", "filter.lfs.smudge=", "checkout", "-q"], check=True, capture_output=True)
    return repo


def history(repo, flag_authors=False, path=None):
    """Recent authors; several authors = possible maintainer change."""
    out = git(repo, "log", "--format=%an|%at|%s", "-n", "30", *(["--", path] if path else []))
    rows = [line.split("|", 2) for line in out.splitlines() if line.count("|") >= 2]
    authors = list(dict.fromkeys(a for a, *_ in rows))
    notes = [f"{len(rows)} recent commits, authors (newest first): {', '.join(authors) or 'n/a'}"]
    sev = []
    if flag_authors and len(authors) > 1:
        sev.append(Finding("REVIEW", "multiple-authors", "git log", 0, ", ".join(authors), "history has several authors: check for a maintainer change"))
    return notes, sev


# --- archives ------------------------------------------------------------------------------------

def safe_extract(archive, dest, max_bytes=200 * 1024 * 1024, max_files=20000):
    """Extract a tar/zip without path traversal, links out of the tree, or zip bombs."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            infos = z.infolist()
            if len(infos) > max_files or sum(i.file_size for i in infos) > max_bytes:
                raise AuditError(f"{Path(archive).name}: archive too large to inspect")
            for i in infos:
                if not (dest / i.filename).resolve().is_relative_to(root):
                    raise AuditError(f"{Path(archive).name}: path traversal entry {i.filename}")
            z.extractall(dest)
        return dest
    try:
        with tarfile.open(archive) as t:
            members = t.getmembers()
            if len(members) > max_files or sum(m.size for m in members) > max_bytes:
                raise AuditError(f"{Path(archive).name}: archive too large to inspect")
            t.extractall(dest, filter="data")  # rejects absolute paths, .., links out of dest, devices
    except tarfile.TarError as e:
        raise AuditError(f"{Path(archive).name}: {e}") from e
    return dest


# --- scanning ------------------------------------------------------------------------------------

def scan_text(name, text):
    out = []
    lines = text.splitlines()
    for sev, rid, rx, msg in COMPILED:
        for m in rx.finditer(text):
            ln = text.count("\n", 0, m.start()) + 1
            snippet = lines[ln - 1].strip()[:160] if ln - 1 < len(lines) else m.group(0)[:160]
            if snippet.startswith(("#", "//")) and rid not in FIRE_IN_COMMENTS:
                continue  # commented-out line
            out.append(Finding(sev, rid, name, ln, snippet, msg))
    return out


def pkgbuild_checks(name, text):
    """PKGBUILD-specific: checksum SKIP on non-VCS sources, odd source hosts."""
    out = []
    srcs = re.search(r"^source(_\w+)?=\(([^)]*)\)", text, re.M | re.S)
    sums = re.findall(r"^(?:sha\d+|md5|b2)sums(?:_\w+)?=\(([^)]*)\)", text, re.M | re.S)
    skips = sum(s.count("SKIP") for s in sums)
    vcs = bool(re.search(r"(git|svn|hg|bzr)\+|\.git\b", srcs.group(2) if srcs else ""))
    if skips and not vcs:
        out.append(Finding("REVIEW", "checksum-skip", name, 0, f"{skips}x SKIP", "checksum skipped on non-VCS source"))
    elif skips:
        out.append(Finding("REVIEW", "vcs-source", name, 0, "VCS source with SKIP", "VCS source is unpinned: content can change after review"))
    for url in re.findall(r"https?://[^\s'\")]+", srcs.group(2) if srcs else ""):
        host = host_of(url)
        if not re.search(FORGES, host):
            out.append(Finding("REVIEW", "unusual-source", name, 0, url[:160], f"source host {host} is not a common forge"))
    return out


def scan_file_text(rel, text):
    """All rules on one install-time file, plus its file-type checks."""
    found = scan_text(rel, text)
    if Path(rel).name == "PKGBUILD":
        found += pkgbuild_checks(rel, text)
    return found


def scan_tree(root, only_hooks=False):
    """Scan a dir (or one file). A single file is always treated as install-time: you are about to run it."""
    findings, files = [], []
    root = Path(root)
    single = root.is_file()
    paths = [root] if single else sorted(p for p in root.rglob("*") if p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS))
    for p in paths:
        rel = p.name if single else str(p.relative_to(root))
        hook = single or is_hook(p.name)
        if only_hooks and not hook:
            continue
        if p.stat().st_size > MAX_FILE:
            findings.append(Finding("REVIEW", "big-file", rel, 0, f"{p.stat().st_size} bytes", "scan skipped: file too large"))
            continue
        try:
            text = p.read_text(errors="strict")
        except (UnicodeDecodeError, OSError):
            if hook:
                findings.append(Finding("REVIEW", "binary-hook", rel, 0, "", "install-time file is not text"))
            continue
        files.append(rel)
        found = scan_file_text(rel, text)
        findings += found if hook else [f for f in found if f.severity == "AVOID"]  # non-hook: hard rules only
    return findings, files


def norm(f):
    # version bumps change digits in URLs/lines; a finding is "new" only if its shape is new
    return (f.rule, f.file, re.sub(r"[0-9a-f]{7,}|[\d.]+", "N", f.text))


def collapse(findings):
    """One line per (rule, file): keep the first hit, count the rest."""
    first, extra, out = {}, {}, []
    for f in findings:
        k = (f.rule, f.file)
        if k in first:
            extra[k] = extra.get(k, 0) + 1
        else:
            first[k] = f
            out.append(f)
    for k, n in extra.items():
        first[k].msg += f" (+{n} more)"
    return out


def verdict(findings):
    if any(f.severity == "AVOID" for f in findings):
        return "AVOID"
    return "REVIEW" if findings else "OK"


# --- time ----------------------------------------------------------------------------------------

def age_days(ts):
    return int((time.time() - ts) / 86400)


def iso_age_days(s):
    """Days since an ISO-8601 timestamp (2024-01-02T03:04:05.678Z / +00:00)."""
    from datetime import datetime

    return age_days(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def not_found(name, where):
    return Finding("AVOID", "not-found", name, 0, "", f"no such package on {where} (typo or squat?)")
