"""Installed version of a package on this machine: pacman, apt, brew/cask, winget, npm. Read-only queries."""

import json
import platform
import shutil
import subprocess

# Managers tried per OS, in order. npm (global CLIs) works everywhere.
BY_OS = {"Linux": ["pacman", "apt", "npm"], "Darwin": ["brew", "cask", "npm"], "Windows": ["winget", "npm"]}
EXECUTABLE = {"cask": "brew", "apt": "dpkg-query"}
_npm_cache = None


def _run(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def available_managers():
    names = BY_OS.get(platform.system(), ["npm"])
    return [m for m in names if shutil.which(EXECUTABLE.get(m, m))]


def parse_apt(out):
    """`dpkg-query -W -f '${db:Status-Abbrev}${Version}'`: 'ii 1:0.37.0-1ubuntu1' -> version when installed."""
    status, _, version = (out or "").strip().partition(" ")
    return version.strip() or None if status.startswith("ii") else None


def parse_pacman(out):
    """'noctalia 5.6.0-1.1' -> '5.6.0-1.1'."""
    parts = (out or "").split()
    return parts[1] if len(parts) >= 2 else None


def parse_brew(out):
    """'ghostty 1.3.0 1.4.0' -> '1.4.0' (newest installed)."""
    parts = (out or "").split()
    return parts[-1] if len(parts) >= 2 else None


def parse_winget(out, package_id):
    """Row of `winget list --id <Id> --exact`: the column after the Id is the version."""
    for line in (out or "").splitlines():
        cols = line.split()
        if package_id in cols:
            i = cols.index(package_id)
            return cols[i + 1] if i + 1 < len(cols) else None
    return None


def parse_npm(out, name):
    deps = json.loads(out or "{}").get("dependencies") or {}
    return (deps.get(name) or {}).get("version")


def query(manager, name):
    global _npm_cache
    if manager == "pacman":
        return parse_pacman(_run(["pacman", "-Q", name]))
    if manager == "apt":  # a removed package keeps an 'rc' row in dpkg: only 'ii' counts as installed
        return parse_apt(_run(["dpkg-query", "-W", "-f", "${db:Status-Abbrev}${Version}", name]))
    if manager == "brew":
        return parse_brew(_run(["brew", "list", "--formula", "--versions", name]))
    if manager == "cask":
        return parse_brew(_run(["brew", "list", "--cask", "--versions", name]))
    if manager == "winget":
        return parse_winget(_run(["winget", "list", "--id", name, "--exact", "--accept-source-agreements",
                                  "--disable-interactivity"]), name)
    if manager == "npm":
        if _npm_cache is None:
            _npm_cache = _run(["npm", "ls", "-g", "--depth=0", "--json"]) or "{}"
        return parse_npm(_npm_cache, name)
    return None


def installed(spec, managers=None):
    """(manager, version) for an entry's `package`, or (None, None) when not installed here.

    `spec` is one name (tried with every manager of this OS) or {manager: name}.
    """
    if not spec:
        return None, None
    for manager in managers if managers is not None else available_managers():
        name = spec.get(manager) if isinstance(spec, dict) else spec
        if name:
            version = query(manager, name)
            if version:
                return manager, version
    return None, None
