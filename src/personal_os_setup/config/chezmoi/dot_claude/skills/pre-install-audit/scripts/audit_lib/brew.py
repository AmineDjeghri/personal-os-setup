"""Homebrew formulae and casks: core/cask via the formulae.brew.sh API, third-party taps via a shallow clone."""

import json
import re
import shutil
import subprocess
from pathlib import Path

from . import github
from .core import FORGES, AuditError, Finding, clone, get, get_json_or_none, git, host_of, not_found, scan_text, site
from .pending import parse_arrows

NAME = "Homebrew"
OFFICIAL_TAPS = {("homebrew", "core"), ("homebrew", "cask")}
HOOK_BLOCKS = r"^\s*(preflight|postflight|uninstall_preflight|uninstall_postflight|post_install)\b|^\s*installer\s+script:"


# Blocks that never run on install: `brew test`, version polling, and caveat text.
INERT_BLOCK = re.compile(r"^([ \t]*)(test|livecheck|caveats)\s+do\b.*?^\1end\b|^([ \t]*)def\s+caveats\b.*?^\3end\b", re.M | re.S)


def strip_inert(text):
    """Blank out test/livecheck/caveats blocks, keeping newlines so line numbers stay right."""
    return INERT_BLOCK.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def ruby_checks(name, text, homepage=None, official=False):
    """Formula/cask Ruby: checksums, download hosts, code that runs at install (unit-testable).

    official: homebrew-core/cask already enforce `verified:` for off-homepage hosts, so host-mismatch is skipped.
    """
    out = []
    body = strip_inert(text)
    homepage = homepage or (re.search(r'^\s*homepage\s+"([^"]+)"', body, re.M) or [None, None])[1]
    if re.search(r"^\s*sha256\s+:no_check", body, re.M):
        out.append(Finding("REVIEW", "checksum-skip", name, 0, "sha256 :no_check", "download is not checksummed: content can change after review"))
    # `url "...",` continues on the next line(s) with `verified:`/`user_agent:` arguments
    for m in re.finditer(r'^\s*url\s+"([^"]+)"((?:[^\n]*,[ \t]*\n)*[^\n]*)', body, re.M):
        url, rest = m.group(1), m.group(2)
        ln = body.count("\n", 0, m.start()) + 1
        if url.startswith("http://"):
            out.append(Finding("REVIEW", "plain-http", name, ln, url[:160], "download over plain HTTP (checksum still applies)"))
        host = host_of(url)
        if not official and homepage and site(host) != site(host_of(homepage)) and not re.search(FORGES, host) and "verified:" not in rest:
            out.append(Finding("REVIEW", "host-mismatch", name, ln, url[:160], f"download host {host} is not the homepage's ({host_of(homepage)}) and has no verified:"))
    for m in re.finditer(HOOK_BLOCKS, body, re.M):
        ln = body.count("\n", 0, m.start()) + 1
        out.append(Finding("REVIEW", "install-hook-block", name, ln, m.group(0).strip(), "runs code at install/uninstall time: read the block"))
    if re.search(r'^\s*pkg\s+"', body, re.M):
        out.append(Finding("REVIEW", "pkg-installer", name, 0, "", "macOS .pkg runs its own (root) scripts: not visible to this scan"))
    return out


def tap_candidates(name, cask):
    first = name[0].lower()
    if cask:
        return [f"Casks/{name}.rb", f"Casks/{first}/{name}.rb", f"{name}.rb"]
    return [f"Formula/{name}.rb", f"Formula/{first}/{name}.rb", f"HomebrewFormula/{name}.rb", f"{name}.rb"]


def audit_tap(user, tap, name, tmp, cask):
    slug = f"{user}/homebrew-{tap}"
    notes, sev = github.meta(slug)
    sev.append(Finding("REVIEW", "third-party-tap", f"{user}/{tap}", 0, slug, "not reviewed by Homebrew maintainers: trust = the tap owner"))
    repo = Path(tmp) / slug.replace("/", "_")
    clone(f"https://github.com/{slug}.git", repo)
    path = next((c for c in tap_candidates(name, cask) if (repo / c).is_file()), None)
    if path is None:
        raise AuditError(f"{name} not found in {slug}")
    text = (repo / path).read_text(errors="replace")
    authors = list(dict.fromkeys(git(repo, "log", "--format=%an", "-n", "30", "--", path).splitlines()))
    notes.append(f"{path}: recent authors {', '.join(authors) or 'n/a'}")
    return notes, sev + scan_text(path, strip_inert(text)) + ruby_checks(path, text), [path]


def audit(target, tmp, previous=None, cask=False):
    parts = target.split("/")
    if len(parts) == 3 and (parts[0].lower(), parts[1].lower()) not in OFFICIAL_TAPS:
        return audit_tap(*parts, tmp, cask)
    name = parts[-1]
    if len(parts) == 3:
        cask = parts[1].lower() == "cask"
    kind = "cask" if cask else "formula"
    j = get_json_or_none(f"https://formulae.brew.sh/api/{kind}/{name}.json")
    if j is None:
        return [], [not_found(name, f"Homebrew ({kind})")], []
    repo = "Homebrew/homebrew-cask" if cask else "Homebrew/homebrew-core"
    path = j.get("ruby_source_path") or (f"Casks/{name[0]}/{name}.rb" if cask else f"Formula/{name[0]}/{name}.rb")
    text = get(f"https://raw.githubusercontent.com/{repo}/HEAD/{path}").decode(errors="replace")
    version = j.get("version") or (j.get("versions") or {}).get("stable")
    installs = next(iter(((j.get("analytics") or {}).get("install") or {}).get("30d", {}).values()), None)
    notes = [f"{kind} {name} {version} from {repo} (reviewed by Homebrew maintainers)",
             f"homepage={j.get('homepage')} installs_30d={installs}" + (" auto_updates=yes" if j.get("auto_updates") else "")]
    if previous:
        notes.append(f"installed {previous}: Homebrew's API serves only the current definition, so this is a full audit")
    sev = []
    if j.get("deprecated") or j.get("disabled"):
        sev.append(Finding("REVIEW", "deprecated", name, 0, str(j.get("deprecation_reason") or j.get("disable_reason") or ""), "deprecated/disabled in Homebrew"))
    return notes, sev + scan_text(path, strip_inert(text)) + ruby_checks(path, text, j.get("homepage"), official=True), [path]


def audit_cask(target, tmp, previous=None):
    return audit(target, tmp, previous, cask=True)


# --- updates -------------------------------------------------------------------------------------

def parse_pending(text):
    """`brew outdated --json=v2`, `brew outdated --verbose` (`name (1.0) < 1.1`), or `name old -> new`."""
    try:
        data = json.loads(text)
        return [{"name": x["name"], "old": ",".join(x.get("installed_versions") or ["?"]), "new": x["current_version"], "cask": kind == "casks"}
                for kind in ("formulae", "casks") for x in data.get(kind, [])]
    except ValueError:
        pass
    out = []
    for m in re.finditer(r"^(\S+) \(([^)]+)\) (?:<|!=) (\S+)", text, re.M):
        out.append({"name": m.group(1), "old": m.group(2), "new": m.group(3), "cask": False})
    return out or [{"name": i["name"], "old": i["old"], "new": i["new"], "cask": False} for i in parse_arrows(text)]


def pending():
    if not shutil.which("brew"):
        raise AuditError("brew not found: pipe `brew outdated --json=v2` in with `updates --manager brew -`")
    r = subprocess.run(["brew", "outdated", "--json=v2"], capture_output=True, text=True, timeout=300)
    return parse_pending(r.stdout or "{}")


def audit_group(g, tmp):
    return audit(g["base"], tmp, previous=g["old"], cask=g.get("cask", False))


def install_hint(items):
    formulae = [n for i in items if not i.get("cask") for n in i["names"]]
    casks = [n for i in items if i.get("cask") for n in i["names"]]
    return ([f"brew upgrade {' '.join(formulae)}"] if formulae else []) + ([f"brew upgrade --cask {' '.join(casks)}"] if casks else [])
