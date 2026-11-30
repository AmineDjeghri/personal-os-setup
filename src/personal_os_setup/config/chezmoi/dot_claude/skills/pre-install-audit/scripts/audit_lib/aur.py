"""AUR: single-package audit and update diff audit (installed version -> AUR HEAD)."""

import re
import shutil
import subprocess
import time
import urllib.parse
from pathlib import Path

from .core import AuditError, Finding, age_days, clone, get_json, git, history, is_hook, norm, scan_file_text, scan_tree
from .pending import ANSI, parse_arrows

NAME = "AUR"
VCS_SUFFIXES = ("-git", "-svn", "-hg", "-bzr", "-fossil", "-darcs")


def rpc_info(names):
    """AUR RPC records keyed by package name (batched, one request per 100 names)."""
    out, names = {}, list(dict.fromkeys(names))
    for i in range(0, len(names), 100):
        q = "&".join("arg[]=" + urllib.parse.quote(n) for n in names[i : i + 100])
        for r in get_json("https://aur.archlinux.org/rpc/v5/info?" + q).get("results", []):
            out[r["Name"]] = r
    return out


def meta_notes(pkg, r):
    notes, sev = [], []
    notes.append(f"pkgbase={r.get('PackageBase', pkg)} maintainer={r.get('Maintainer') or 'ORPHAN'} comaint={r.get('CoMaintainers', [])}")
    notes.append(f"votes={r['NumVotes']} popularity={r['Popularity']:.2f} first_submitted={age_days(r['FirstSubmitted'])}d ago last_modified={age_days(r['LastModified'])}d ago")
    notes.append(f"upstream={r.get('URL')}  out_of_date={'yes' if r.get('OutOfDate') else 'no'}")
    if not r.get("Maintainer"):
        sev.append(Finding("REVIEW", "orphan", pkg, 0, "", "orphaned: anyone can adopt it and push changes"))
    if age_days(r["FirstSubmitted"]) < 30:
        sev.append(Finding("REVIEW", "new-package", pkg, 0, f"{age_days(r['FirstSubmitted'])}d old", "package is under 30 days old"))
    if r["NumVotes"] < 5 and r["Popularity"] < 0.1:
        sev.append(Finding("REVIEW", "low-trust", pkg, 0, f"votes={r['NumVotes']}", "few votes and low popularity"))
    return notes, sev


def git_url(r):
    # Split packages share one git repo named after the pkgbase, not the pkgname.
    return f"https://aur.archlinux.org/{urllib.parse.quote(r['PackageBase'])}.git"


def audit(pkg, tmp, previous=None):
    r = rpc_info([pkg]).get(pkg)
    if not r:
        return ["package not found in AUR"], [Finding("AVOID", "not-found", pkg, 0, "", "no such AUR package")], []
    if previous:
        return audit_update(r["PackageBase"], [pkg], previous, "latest", r, tmp)
    notes, sev = meta_notes(pkg, r)
    repo = Path(tmp) / r["PackageBase"]
    clone(git_url(r), repo)
    n2, s2 = history(repo, flag_authors=True)
    findings, files = scan_tree(repo)
    return notes + n2, sev + s2 + findings, files


# --- updates -------------------------------------------------------------------------------------

def parse_pending(text):
    """`name old -> new` lines (paru/yay -Qua, or pasted `paru -Syu` output).

    Official-repo lines are dropped: a `==> Repo Packages:` section, or a `core/`, `extra/`... prefix.
    """
    out, in_repo_section = [], False
    for line in ANSI.sub("", text).splitlines():
        if line.lstrip().startswith("==>"):
            in_repo_section = "aur" not in line.lower()
            continue
        if in_repo_section:
            continue
        out += [i for i in parse_arrows(line) if i.pop("repo") in (None, "aur")]
    return out


def pending():
    for helper in ("paru", "yay"):
        if shutil.which(helper):
            r = subprocess.run([helper, "-Qua"], capture_output=True, text=True, timeout=180)
            return parse_pending(r.stdout)  # exit 1 just means "nothing to update"
    raise AuditError("neither paru nor yay found: pipe the update list in with `updates -`")


def is_official(name):
    """True when pacman's sync db knows the name: an official package, not an AUR one."""
    return bool(shutil.which("pacman")) and subprocess.run(["pacman", "-Si", name], capture_output=True).returncode == 0


def prepare(items):
    """Group split packages by pkgbase; official names are skipped, unknown names are AVOID."""
    records = rpc_info([i["name"] for i in items])
    groups, done, skipped = {}, [], []
    for i in items:
        n = i["name"]
        if n not in records:
            if is_official(n):
                skipped.append(n)
            else:
                done.append({"base": n, "names": [n], "old": i["old"], "new": i["new"], "verdict": "AVOID", "notes": ["not in the AUR (deleted or renamed)"],
                             "files": [], "findings": [Finding("AVOID", "not-found", n, 0, "", "no such AUR package")]})
            continue
        base = records[n]["PackageBase"]
        g = groups.setdefault(base, {"base": base, "names": [], "old": i["old"], "new": i["new"], "record": records[n]})
        g["names"].append(n)
    return list(groups.values()), done, skipped


def audit_group(g, tmp):
    return audit_update(g["base"], g["names"], g["old"], g["new"], g["record"], tmp)


def install_hint(items):
    return [f"paru -S --needed {' '.join(n for i in items for n in i['names'])}"]


def srcinfo_version(text):
    v = {}
    for k, val in re.findall(r"^\s*(epoch|pkgver|pkgrel)\s*=\s*(\S+)", text, re.M):
        v.setdefault(k, val)  # pkgbase section comes first; split sections may not override it
    if "pkgver" not in v:
        return None
    return (v["epoch"] + ":" if v.get("epoch", "0") != "0" else "") + v["pkgver"] + "-" + v.get("pkgrel", "1")


def install_date(name, version):
    """Install time from the local pacman db, or None (other machine, not installed)."""
    try:
        desc = Path(f"/var/lib/pacman/local/{name}-{version}/desc").read_text()
    except OSError:
        return None
    m = re.search(r"%INSTALLDATE%\n(\d+)", desc)
    return int(m.group(1)) if m else None


def find_baseline(repo, names, old):
    """Commit the installed version was built from: by .SRCINFO version, else by install date."""
    for c in git(repo, "log", "--format=%H", "--", ".SRCINFO").split():
        if srcinfo_version(git(repo, "show", f"{c}:.SRCINFO")) == old:
            return c, f"baseline {c[:10]} (.SRCINFO {old})"
    for n in names:
        ts = install_date(n, old)
        if ts:
            c = git(repo, "rev-list", "-1", f"--before={ts}", "HEAD").strip()
            if c:
                return c, f"baseline {c[:10]} (last AUR commit before install on {time.strftime('%Y-%m-%d', time.localtime(ts))}, approximate)"
    return None, f"no baseline for {old}: full audit of current PKGBUILD"


def scan_rev(repo, rev, files):
    out = []
    for f in files:
        text = git(repo, "show", f"{rev}:{f}")
        if text:
            found = scan_file_text(f, text)
            out += found if is_hook(f) else [x for x in found if x.severity == "AVOID"]
    return out


def vcs_note(names, old, srcinfo):
    """-git packages change upstream, not in the PKGBUILD: point at the upstream range."""
    m = re.search(r"\.(?:g|r\d+\.)([0-9a-f]{7,40})", old) or re.search(r"(?:^|\.)([0-9a-f]{7,40})-\d+$", old)
    src = re.search(r"^\s*source\s*=\s*(?:[^:]+::)?git\+(https://[^\s#]+?)(?:\.git)?(?:#.*)?$", srcinfo, re.M)
    url = src.group(1) if src else "the upstream repo"
    rng = f"{url}/compare/{m.group(1)}...HEAD" if m and "github.com" in url else f"{url} since {m.group(1) if m else 'your build'}"
    return Finding("REVIEW", "vcs-upstream", names[0], 0, rng, "upstream code since your build is not audited: skim this range")


def audit_update(base, names, old, new, record, tmp):
    """Audit only what changed in the AUR repo between the installed version and HEAD."""
    notes, sev = meta_notes(names[0], record)
    repo = Path(tmp) / base
    clone(git_url(record), repo, depth=None)  # AUR repos are tiny; full history for authors
    head = git(repo, "rev-parse", "HEAD").strip()
    srcinfo = git(repo, "show", "HEAD:.SRCINFO")
    head_ver = srcinfo_version(srcinfo)
    if new not in ("latest-commit", "latest", head_ver):
        notes.append(f"AUR HEAD is {head_ver}, helper offered {new}: auditing HEAD")
    if any(n.endswith(VCS_SUFFIXES) for n in names) or new == "latest-commit":
        sev.append(vcs_note(names, old, srcinfo))
    c, why = find_baseline(repo, names, old)
    notes.append(why)
    if c is None:
        n2, s2 = history(repo, flag_authors=True)
        findings, files = scan_tree(repo)
        return notes + n2, sev + s2 + findings, files
    if c == head:
        notes.append("AUR repo unchanged since your build")
        return notes, sev, []
    changed = [line.split("\t") for line in git(repo, "diff", "--name-status", "--no-renames", c, head).splitlines()]
    files = [p for st, p in changed if st != "D"]
    for st, p in changed:
        if st == "A" and is_hook(p) and p != ".SRCINFO":
            sev.append(Finding("REVIEW", "new-hook-file", p, 0, "", "install-time file added in this update"))
    before = {norm(f) for f in scan_rev(repo, c, files)}
    # AVOID is never diffed away: digits-only changes (a new raw IP) must still surface
    sev += [f for f in scan_rev(repo, head, files) if f.severity == "AVOID" or norm(f) not in before]
    old_authors = set(git(repo, "log", "--format=%an", c).split("\n"))
    new_authors = [a for a in dict.fromkeys(git(repo, "log", "--format=%an", f"{c}..{head}").splitlines()) if a not in old_authors]
    if new_authors:
        sev.append(Finding("REVIEW", "new-author", base, 0, ", ".join(new_authors), "first commit by this author in the update range: possible takeover"))
    n_commits = git(repo, "rev-list", "--count", f"{c}..{head}").strip()
    notes.append(f"{n_commits} AUR commit(s) since your build; changed: {', '.join(p for _, p in changed) or 'nothing'}")
    return notes, sev, files
