"""What is installed on this machine, mapped to the GitHub repos we follow. Read-only package-manager queries.

One pass per manager lists every installed package with its version and upstream URL:
pacman (`-Qi`), apt (`dpkg-query`), brew + cask (`brew info --json=v2 --installed`), npm (`npm ls -g`).
winget has no URL field, so winget apps are matched by an explicit `package: {winget: Id}` only.
"""

import json
import os
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass

GITHUB = re.compile(r"github\.com[/:]([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/#?].*)?$", re.I)
SUFFIXES = ("", "-bin", "-git", "-appimage")


@dataclass(frozen=True)
class Pkg:
    manager: str
    name: str
    version: str
    url: str = ""

    @property
    def repo(self):
        match = GITHUB.search(self.url or "")
        return f"{match.group(1)}/{match.group(2)}".lower() if match else None


def _run(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                             env={**os.environ, "LC_ALL": "C"})  # English field names (pacman -Qi is localized)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def parse_pacman(text):
    """`pacman -Qi` blocks -> Pkg list (Name, Version, URL)."""
    out, cur = [], {}
    for line in (text or "").splitlines() + [""]:
        if not line.strip():
            if cur.get("Name"):
                out.append(Pkg("pacman", cur["Name"], cur.get("Version", ""), cur.get("URL", "")))
            cur = {}
            continue
        key, sep, value = line.partition(":")
        if sep and not line[0].isspace():
            cur[key.strip()] = value.strip()
    return out


def parse_dpkg(text):
    """`dpkg-query -W -f '${Package}\\t${Version}\\t${Homepage}\\t${db:Status-Abbrev}\\n'`: 'ii' rows only."""
    out = []
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 4 and parts[3].startswith("ii"):
            out.append(Pkg("apt", parts[0], parts[1], parts[2]))
    return out


def parse_brew(text):
    data = json.loads(text or "{}")
    out = []
    for f in data.get("formulae", []):
        installed = f.get("installed") or []
        if installed:
            out.append(Pkg("brew", f["name"], installed[-1].get("version", ""), f.get("homepage") or ""))
    for c in data.get("casks", []):
        if c.get("installed"):
            url = c.get("homepage") or c.get("url") or ""
            out.append(Pkg("cask", c["token"], str(c["installed"]), url))
    return out


def parse_npm(text):
    deps = json.loads(text or "{}").get("dependencies") or {}
    out = []
    for name, d in deps.items():
        repo = d.get("repository") or {}
        url = repo.get("url", "") if isinstance(repo, dict) else str(repo)
        out.append(Pkg("npm", name, d.get("version", ""), url or d.get("homepage") or ""))
    return out


def parse_winget(text, package_id):
    """Row of `winget list --id <Id> --exact`: the column after the Id is the version."""
    for line in (text or "").splitlines():
        cols = line.split()
        if package_id in cols:
            i = cols.index(package_id)
            return cols[i + 1] if i + 1 < len(cols) else None
    return None


class Inventory:
    """Installed packages of this machine. `packages` can be given directly (tests, a host without managers)."""

    def __init__(self, packages=None):
        self.packages = list(packages) if packages is not None else self._collect()
        self._winget = {}

    @staticmethod
    def _collect():
        pkgs = []
        system = platform.system()
        if system == "Linux":
            if shutil.which("pacman"):
                pkgs += parse_pacman(_run(["pacman", "-Qi"]))
            elif shutil.which("dpkg-query"):
                pkgs += parse_dpkg(_run(["dpkg-query", "-W", "-f",
                                         "${Package}\t${Version}\t${Homepage}\t${db:Status-Abbrev}\n"]))
        if shutil.which("brew"):
            pkgs += parse_brew(_run(["brew", "info", "--json=v2", "--installed"]))
        if shutil.which("npm"):
            pkgs += parse_npm(_run(["npm", "ls", "-g", "--depth=0", "--json", "--long"]))
        return pkgs

    def winget(self, package_id):
        if package_id not in self._winget:
            out = _run(["winget", "list", "--id", package_id, "--exact", "--accept-source-agreements",
                        "--disable-interactivity"]) if shutil.which("winget") else None
            version = parse_winget(out, package_id)
            self._winget[package_id] = Pkg("winget", package_id, version) if version else None
        return self._winget[package_id]

    def by_name(self, manager, name):
        if manager == "winget":
            return self.winget(name)
        return next((p for p in self.packages if p.manager == manager and p.name == name), None)

    def find(self, repo, package=None):
        """Installed Pkg for a followed repo, or None.

        Order: explicit `package` (one name, or {manager: name}) > upstream URL equal to the repo > a package named
        like the repo (`<name>`, `-bin`, `-git`, `-appimage`). Several URL matches: the one named like the repo wins.
        """
        if package:
            for manager, name in package.items() if isinstance(package, dict) else ((None, package),):
                hits = [p for p in self.packages if p.name == name and manager in (None, p.manager)]
                hit = hits[0] if hits else (self.winget(name) if manager == "winget" else None)
                if hit:
                    return hit
            return None
        if not repo:
            return None
        short = repo.split("/")[1].lower()
        names = [short + s for s in SUFFIXES]
        by_url = [p for p in self.packages if p.repo == repo.lower()]
        if by_url:
            return sorted(by_url, key=lambda p: (p.name.lower() not in names, len(p.name)))[0]
        return next((p for n in names for p in self.packages if p.name.lower() == n), None)
