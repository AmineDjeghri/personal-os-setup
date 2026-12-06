"""Unit tests for the JetBrainsMono Nerd Font installer (package managers mocked, no host changes)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from personal_os_setup.tasks.managers.base import InstallResult
from personal_os_setup.tasks.system import font


def _pm(*, installed: bool, ok: bool = True) -> MagicMock:
    pm = MagicMock()
    pm.name = "mock"
    pm.is_installed.return_value = installed
    pm.install.return_value = InstallResult(
        ok=ok, summary="installed" if ok else "failed", details="boom"
    )
    return pm


def test_darwin_installs_cask_even_if_plain_jetbrains_mono_exists() -> None:
    pm = _pm(installed=False)
    with (
        patch.object(font.platform, "system", return_value="Darwin"),
        patch.object(font, "DarwinBrewCaskManager", return_value=pm),
    ):
        res = font.install_jetbrainsmono_nerd_font()
    assert res.ok
    pm.install.assert_called_once_with("font-jetbrains-mono-nerd-font")


def test_darwin_skips_when_cask_installed() -> None:
    pm = _pm(installed=True)
    with (
        patch.object(font.platform, "system", return_value="Darwin"),
        patch.object(font, "DarwinBrewCaskManager", return_value=pm),
    ):
        res = font.install_jetbrainsmono_nerd_font()
    assert res.ok and "already installed" in res.summary
    pm.install.assert_not_called()


def test_windows_uses_winget() -> None:
    pm = _pm(installed=False)
    with (
        patch.object(font.platform, "system", return_value="Windows"),
        patch.object(font, "WindowsWingetManager", return_value=pm),
    ):
        res = font.install_jetbrainsmono_nerd_font()
    assert res.ok
    pm.install.assert_called_once_with("DEVCOM.JetBrainsMonoNerdFont")


def test_manager_failure_is_reported() -> None:
    pm = _pm(installed=False, ok=False)
    with (
        patch.object(font.platform, "system", return_value="Darwin"),
        patch.object(font, "DarwinBrewCaskManager", return_value=pm),
    ):
        res = font.install_jetbrainsmono_nerd_font()
    assert not res.ok and res.details == "boom"


def test_arch_uses_pacman() -> None:
    pm = _pm(installed=False)
    with (
        patch.object(font.platform, "system", return_value="Linux"),
        patch.object(font, "_is_wsl", return_value=False),
        patch.object(
            font.shutil, "which", side_effect=lambda n: "/usr/bin/pacman" if n == "pacman" else None
        ),
        patch.object(font, "ArchPacmanManager", return_value=pm),
    ):
        res = font.install_jetbrainsmono_nerd_font()
    assert res.ok
    pm.install.assert_called_once_with("ttf-jetbrains-mono-nerd")


def test_wsl_refuses() -> None:
    with (
        patch.object(font.platform, "system", return_value="Linux"),
        patch.object(font, "_is_wsl", return_value=True),
    ):
        assert not font.install_jetbrainsmono_nerd_font().ok


def test_other_linux_falls_back_to_zip(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    with (
        patch.object(font.platform, "system", return_value="Linux"),
        patch.object(font, "_is_wsl", return_value=False),
        patch.object(font.shutil, "which", return_value=None),
        patch.object(font.Path, "home", return_value=tmp_path),
    ):
        res = font.install_jetbrainsmono_nerd_font()
    assert res.ok
    assert list((tmp_path / ".local/share/fonts/JetBrainsMonoNerdFont").glob("*.ttf"))


def _only(name: str):
    return lambda n: f"/usr/bin/{name}" if n == name else None


def test_ubuntu_uses_apt_pair() -> None:
    pm = _pm(installed=False)
    with (
        patch.object(font.platform, "system", return_value="Linux"),
        patch.object(font, "_is_wsl", return_value=False),
        patch.object(font.shutil, "which", side_effect=_only("apt-get")),
        patch.object(font, "UbuntuAptManager", return_value=pm),
    ):
        res = font.install_jetbrainsmono_nerd_font()
    assert res.ok
    assert [c.args[0] for c in pm.install.call_args_list] == [
        "fonts-jetbrains-mono",
        "fonts-nerd-symbols",
    ]


def test_ubuntu_apt_failure_falls_back_to_zip(tmp_path) -> None:
    pm = _pm(installed=False, ok=False)
    with (
        patch.object(font.platform, "system", return_value="Linux"),
        patch.object(font, "_is_wsl", return_value=False),
        patch.object(font.shutil, "which", side_effect=_only("apt-get")),
        patch.object(font, "UbuntuAptManager", return_value=pm),
        patch.object(font.Path, "home", return_value=tmp_path),
    ):
        res = font.install_jetbrainsmono_nerd_font()
    assert res.ok
    assert list((tmp_path / ".local/share/fonts/JetBrainsMonoNerdFont").glob("*.ttf"))
