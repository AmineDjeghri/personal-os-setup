from __future__ import annotations

import platform
import shutil
import zipfile
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

from personal_os_setup.detect_os import _is_wsl

from personal_os_setup.tasks.commands import run
from personal_os_setup.tasks.managers.arch_pacman import ArchPacmanManager
from personal_os_setup.tasks.managers.base import PackageManager
from personal_os_setup.tasks.managers.darwin_brew import DarwinBrewCaskManager
from personal_os_setup.tasks.managers.ubuntu_apt import UbuntuAptManager
from personal_os_setup.tasks.managers.windows_winget import WindowsWingetManager
from personal_os_setup.tasks.task import TaskResult

_FONT_NAME = "JetBrainsMono Nerd Font"
_PACMAN_FONT_PACKAGE = "ttf-jetbrains-mono-nerd"
# apt has no real Nerd Font: plain JetBrains Mono + the Nerd icon glyphs as a fontconfig fallback.
_APT_FONT_PACKAGES = ("fonts-jetbrains-mono", "fonts-nerd-symbols")
_BREW_FONT_CASK = "font-jetbrains-mono-nerd-font"
_WINGET_FONT_ID = "DEVCOM.JetBrainsMonoNerdFont"
_TERMINAL_HINT = f"Set your terminal font to '{_FONT_NAME}' (restart the terminal if needed)."


def _install_with_manager(pm: PackageManager, package: str) -> TaskResult:
    """Install the font through a package manager, skipping when already present."""
    if pm.is_installed(package):
        return TaskResult(
            ok=True,
            summary=f"{_FONT_NAME} already installed",
            details=f"{package} ({pm.name})\n{_TERMINAL_HINT}",
        )
    res = pm.install(package)
    details = res.details if not res.ok else f"{package} ({pm.name})\n{_TERMINAL_HINT}"
    return TaskResult(ok=res.ok, summary=res.summary, details=details)


def _install_with_apt() -> TaskResult | None:
    """Install the apt font pair; return None when apt cannot provide it (caller falls back)."""
    apt = UbuntuAptManager()
    details: list[str] = []
    for package in _APT_FONT_PACKAGES:
        if apt.is_installed(package):
            details.append(f"{package} (already installed)")
            continue
        res = apt.install(package)
        if not res.ok:
            return None
        details.append(f"{package} (apt)")
    details.append(_TERMINAL_HINT)
    return TaskResult(ok=True, summary=f"{_FONT_NAME} installed", details="\n".join(details))


def _packaged_font_zip() -> Traversable:
    pkg = resources.files("personal_os_setup")
    candidates = [
        pkg / "config" / "JetBrainsMonoNerdFont-Regular.zip",
        pkg / "config" / "unix" / "JetBrainsMonoNerdFont-Regular.zip",
    ]
    for p in candidates:
        try:
            if p.is_file():
                return p
        except Exception:  # noqa: BLE001
            continue
    raise FileNotFoundError("Packaged font zip not found: JetBrainsMonoNerdFont-Regular.zip")


def _extract_font_files(*, zip_res: Traversable, dest_dir: Path) -> list[Path]:
    extracted: list[Path] = []
    with zip_res.open("rb") as fp:
        with zipfile.ZipFile(fp) as zf:
            for name in zf.namelist():
                lower = name.lower()
                if lower.endswith("/"):
                    continue
                if not (lower.endswith(".ttf") or lower.endswith(".otf")):
                    continue
                target = dest_dir / Path(name).name
                target.write_bytes(zf.read(name))
                extracted.append(target)
    return extracted


def _install_linux_zip(zip_res: Traversable) -> TaskResult:
    """Fallback for Linux distros without a Nerd Font package (apt/dnf): extract the bundled zip."""
    dest_dir = Path.home() / ".local" / "share" / "fonts" / "JetBrainsMonoNerdFont"
    dest_dir.mkdir(parents=True, exist_ok=True)

    if list(dest_dir.glob("*.ttf")) + list(dest_dir.glob("*.otf")):
        return TaskResult(ok=True, summary=f"{_FONT_NAME} already installed", details=str(dest_dir))

    try:
        extracted = _extract_font_files(zip_res=zip_res, dest_dir=dest_dir)
    except Exception as e:  # noqa: BLE001
        return TaskResult(ok=False, summary="extract fonts: failed", details=str(e))

    actions: list[str] = [f"installed {len(extracted)} font files", str(dest_dir)]
    if shutil.which("fc-cache") is not None:
        res = run(["fc-cache", "-f", str(dest_dir)], check=False)
        actions.append("ran: fc-cache -f")
        details = (res.stdout + "\n" + res.stderr).strip()
        if details:
            actions.append(details)
    actions.append(_TERMINAL_HINT)
    return TaskResult(ok=True, summary=f"{_FONT_NAME} installed", details="\n".join(actions))


def install_jetbrainsmono_nerd_font() -> TaskResult:
    """Install JetBrainsMono Nerd Font using the platform's package manager.

    macOS uses the Homebrew cask, Windows uses winget, Arch uses pacman, Ubuntu/Debian
    use apt (plain font + Nerd symbols fallback). If apt fails, or on other Linux distros,
    the bundled zip is extracted instead.
    """
    system = platform.system().lower()

    if system == "darwin":
        return _install_with_manager(DarwinBrewCaskManager(), _BREW_FONT_CASK)

    if system == "windows":
        return _install_with_manager(WindowsWingetManager(), _WINGET_FONT_ID)

    if system == "linux":
        if _is_wsl():
            return TaskResult(
                ok=False,
                summary=f"You are running WSL, {_FONT_NAME} should be installed on Windows.",
            )
        if shutil.which("pacman") is not None:
            return _install_with_manager(ArchPacmanManager(), _PACMAN_FONT_PACKAGE)
        if shutil.which("apt-get") is not None:
            apt_result = _install_with_apt()
            if apt_result is not None:
                return apt_result
        try:
            zip_res = _packaged_font_zip()
        except Exception as e:  # noqa: BLE001
            return TaskResult(ok=False, summary="locate packaged font zip: failed", details=str(e))
        return _install_linux_zip(zip_res)

    return TaskResult(ok=False, summary=f"Unsupported OS for font install: {system}")
