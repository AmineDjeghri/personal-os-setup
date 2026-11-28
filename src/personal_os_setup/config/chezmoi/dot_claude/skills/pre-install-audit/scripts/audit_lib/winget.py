"""winget: manifests from microsoft/winget-pkgs. The installer binary itself is opaque; the manifest is not."""

import re
import shutil
import subprocess
import urllib.error

from .core import FORGES, AuditError, Finding, get, get_json_or_none, host_of, scan_text, site
from .pending import ANSI, parse_arrows

NAME = "winget"
REPO = "microsoft/winget-pkgs"
RAW = f"https://raw.githubusercontent.com/{REPO}/master/"


def manifest_dir(pid):
    return f"manifests/{pid[0].lower()}/" + "/".join(pid.split("."))


def vkey(v):
    """Sort key: version-looking dirs first (Mozilla/Firefox also holds locale sub-package dirs like `fr`)."""
    return (v[:1].isdigit(), [(1, int(p)) if p.isdigit() else (0, p) for p in re.split(r"[.\-+_]", v)])


def field(text, name):
    m = re.search(rf"^\s*{name}:\s*(.+?)\s*$", text or "", re.M)
    return m.group(1).strip("'\"") if m else None


def fetch(path):
    try:
        return get(RAW + path).decode(errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def load(pid, ver):
    """(installer.yaml, default-locale yaml) for one version, or None if the dir is not a version."""
    base = f"{manifest_dir(pid)}/{ver}/{pid}"
    inst = fetch(base + ".installer.yaml")
    if inst is None:
        return None
    locale = field(fetch(base + ".yaml"), "DefaultLocale") or "en-US"
    return inst, fetch(f"{base}.locale.{locale}.yaml") or ""


def checks(pid, inst, loc, prev=None):
    """Pure manifest checks (unit-testable). prev = (installer, locale) of the version being replaced."""
    notes, sev = [], []
    urls = re.findall(r"^\s*-?\s*InstallerUrl:\s*(\S+)", inst, re.M)
    types = sorted(set(re.findall(r"^\s*-?\s*InstallerType:\s*(\S+)", inst, re.M)))
    publisher, pub_url, pkg_url = field(loc, "Publisher"), field(loc, "PublisherUrl"), field(loc, "PackageUrl")
    notes.append(f"publisher={publisher} publisher_url={pub_url} package_url={pkg_url}")
    notes.append(f"installer types={', '.join(types) or 'n/a'} elevation={field(inst, 'ElevationRequirement') or 'n/a'} scope={field(inst, 'Scope') or 'n/a'}")
    notes.append("installer binary not inspected; winget-pkgs PRs pass Microsoft's validation pipeline (incl. malware scan)")
    sites = {site(host_of(u)) for u in (pub_url, pkg_url) if u}
    for u in dict.fromkeys(urls):
        h = host_of(u)
        if u.startswith("http://"):
            sev.append(Finding("AVOID", "plain-http", pid, 0, u[:160], "installer downloaded over plain HTTP"))
        if sites and site(h) not in sites and not re.search(FORGES, h):
            # vendors use CDN domains, and winget-pkgs is moderated: a note; a *changed* host is the signal
            note = f"installer host {h} is not the publisher's site ({', '.join(sorted(sites))})"
            if note not in notes:
                notes.append(note)
    if prev:
        p_inst, p_loc = prev
        old_hosts = {host_of(u) for u in re.findall(r"^\s*-?\s*InstallerUrl:\s*(\S+)", p_inst, re.M)}
        new_hosts = sorted({host_of(u) for u in urls} - old_hosts)
        if old_hosts and new_hosts:
            sev.append(Finding("REVIEW", "installer-host-changed", pid, 0, ", ".join(new_hosts), f"installer host changed (was {', '.join(sorted(old_hosts))})"))
        if field(p_loc, "Publisher") and publisher and field(p_loc, "Publisher") != publisher:
            sev.append(Finding("REVIEW", "publisher-changed", pid, 0, f"{field(p_loc, 'Publisher')} -> {publisher}", "publisher name changed between versions"))
    return notes, sev + scan_text(f"{pid}.installer.yaml", inst) + scan_text(f"{pid}.locale.yaml", loc)


def audit(target, tmp=None, previous=None):
    pid, _, ver = target.partition("@")
    listing = get_json_or_none(f"https://api.github.com/repos/{REPO}/contents/{manifest_dir(pid)}")
    if listing is None:
        # not a squat risk (winget only installs what is in winget-pkgs): most often the Id's case
        raise AuditError(f"{pid} not found in winget-pkgs; Ids are case-sensitive here, use the exact Id from `winget search`")
    dirs = sorted((d["name"] for d in listing if d["type"] == "dir"), key=vkey, reverse=True)
    if ver and ver not in dirs:
        raise AuditError(f"{pid} {ver} is not in winget-pkgs")
    order = dirs[dirs.index(ver):] if ver else dirs
    cur = None
    for i, v in enumerate(order[:6]):  # skip sub-package dirs (e.g. Mozilla/Firefox/fr) that are not versions
        cur = load(pid, v)
        if cur:
            ver, rest = v, order[i + 1:]
            break
    if cur is None:
        raise AuditError(f"no installer manifest found for {pid}")
    # your installed version when winget-pkgs still has it, else the next older one (old versions get pruned)
    prev_ver, prev = None, None
    for v in ([previous] if previous in dirs else []) + rest[:6]:
        prev = load(pid, v)
        if prev:
            prev_ver = v
            break
    notes, sev = checks(pid, *cur, prev)
    notes.insert(0, f"{pid} {ver} ({len(dirs)} versions in winget-pkgs)" + (f", compared with {prev_ver}" if prev else ""))
    if previous and previous not in dirs:
        notes.append(f"installed {previous} is no longer in winget-pkgs")
    return notes, sev, [f"{manifest_dir(pid)}/{ver}/"]


# --- updates -------------------------------------------------------------------------------------

def parse_pending(text):
    """`winget upgrade` table (columns found from the header), or `Id old -> new` lines."""
    lines = [line.rsplit("\r", 1)[-1] for line in ANSI.sub("", text).splitlines()]
    hdr = next((i for i, line in enumerate(lines) if re.search(r"\bId\b", line) and re.search(r"\bAvailable\b", line)), None)
    if hdr is None:
        return [{"name": i["name"], "old": i["old"], "new": i["new"]} for i in parse_arrows(text)]
    h = lines[hdr]
    cols = [h.index(c) for c in ("Id", "Version", "Available")]
    src = h.find("Source")
    out = []
    for line in lines[hdr + 1:]:
        if not line.strip() or set(line.strip()) <= {"-"}:
            continue
        if re.match(r"^\d+ (upgrades?|package)", line.strip()):
            break
        pid = line[cols[0]:cols[1]].strip()
        old, new = line[cols[1]:cols[2]].strip(), line[cols[2]:src if src > 0 else None].strip()
        source = line[src:].strip() if src > 0 else "winget"
        if pid and new and source == "winget":
            out.append({"name": pid, "old": old, "new": new})
    return out


def pending():
    if not shutil.which("winget"):
        raise AuditError("winget not found: pipe the `winget upgrade` table in with `updates --manager winget -`")
    r = subprocess.run(["winget", "upgrade", "--disable-interactivity"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return parse_pending(r.stdout)


def audit_group(g, tmp):
    return audit(f"{g['base']}@{g['new']}", tmp, previous=g["old"])


def install_hint(items):
    return [f"winget upgrade --id {n} --exact" for i in items for n in i["names"]]
