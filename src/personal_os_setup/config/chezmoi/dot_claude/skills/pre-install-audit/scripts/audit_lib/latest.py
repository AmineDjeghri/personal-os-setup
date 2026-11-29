"""Newest version of a package in its catalog, and a fingerprint of what an audit of it reads. Read-only.

The fingerprint changes when the audited content can change without a version bump, so a saved verdict is only
reused when both match: AUR `LastModified` (a PKGBUILD edit keeps the version), the Homebrew cask sha256 or
formula checksum, the npm tarball integrity. winget manifests are immutable per version: no fingerprint.
"""

from . import aur, brew, npm, winget
from .core import AuditError, get_json_or_none

MANAGERS = ("aur", "brew", "cask", "winget", "npm")
ALIASES = {"paru": "aur", "yay": "aur"}


def lookup(manager, name):
    """{"manager", "package", "version", "fingerprint"} for the newest version in the catalog."""
    manager = ALIASES.get(manager, manager)
    if manager == "aur":
        r = aur.rpc_info([name]).get(name)
        if not r:
            raise AuditError(f"{name}: not in the AUR")
        return _row(manager, name, r["Version"], f"aur-modified:{r['LastModified']}")
    if manager in ("brew", "cask"):
        parts = name.split("/")
        if len(parts) == 3 and (parts[0].lower(), parts[1].lower()) not in brew.OFFICIAL_TAPS:
            raise AuditError(f"{name}: third-party tap has no catalog API; audit it with `{manager} {name}`")
        kind = "cask" if manager == "cask" else "formula"
        j = get_json_or_none(f"https://formulae.brew.sh/api/{kind}/{parts[-1]}.json")
        if j is None:
            raise AuditError(f"{name}: not in Homebrew ({kind})")
        version = j.get("version") or (j.get("versions") or {}).get("stable")
        checksum = j.get("sha256") if kind == "cask" else ((j.get("urls") or {}).get("stable") or {}).get("checksum")
        return _row(manager, name, version, f"sha256:{checksum}" if checksum and checksum != "no_check" else None)
    if manager == "winget":
        listing = get_json_or_none(f"https://api.github.com/repos/{winget.REPO}/contents/{winget.manifest_dir(name)}")
        if listing is None:
            raise AuditError(f"{name}: not in winget-pkgs (Ids are case-sensitive)")
        dirs = sorted((d["name"] for d in listing if d["type"] == "dir"), key=winget.vkey, reverse=True)
        version = next((d for d in dirs if d[:1].isdigit()), dirs[0] if dirs else None)
        if version is None:
            raise AuditError(f"{name}: no version in winget-pkgs")
        return _row(manager, name, version, None)
    if manager == "npm":
        doc = get_json_or_none(npm.REGISTRY + npm.enc(name), accept="application/vnd.npm.install-v1+json",
                               limit=40 * 1024 * 1024)
        if doc is None:
            raise AuditError(f"{name}: not on npm")
        version = doc["dist-tags"]["latest"]
        integrity = ((doc["versions"].get(version) or {}).get("dist") or {}).get("integrity")
        return _row(manager, name, version, integrity)
    raise AuditError(f"latest: {manager} is not auditable here (official repos are out of scope); use {', '.join(MANAGERS)}")


def _row(manager, name, version, fingerprint):
    return {"manager": manager, "package": name, "version": str(version), "fingerprint": fingerprint}
