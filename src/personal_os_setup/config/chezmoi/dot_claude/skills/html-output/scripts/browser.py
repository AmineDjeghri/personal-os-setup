"""Find a Chromium-based browser for headless PDF/PNG rendering on Linux, macOS and Windows."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


# Names resolved on PATH (Linux, and anything the user put on PATH elsewhere).
PATH_NAMES = (
    "chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge",
    "microsoft-edge-stable", "brave", "brave-browser", "helium", "helium-browser", "vivaldi",
    "vivaldi-stable", "opera", "thorium-browser", "ungoogled-chromium", "chrome", "msedge",
)
# macOS apps are not on PATH.
MACOS_APPS = (
    "/Applications/Helium.app/Contents/MacOS/Helium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Vivaldi.app/Contents/MacOS/Vivaldi",
)
# Windows installs are not on PATH either: per-machine under Program Files, per-user under LOCALAPPDATA.
WINDOWS_ROOTS = ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
WINDOWS_APPS = (
    r"Google\Chrome\Application\chrome.exe",
    r"Microsoft\Edge\Application\msedge.exe",  # shipped with Windows 10/11
    r"BraveSoftware\Brave-Browser\Application\brave.exe",
    r"Chromium\Application\chrome.exe",
    r"Vivaldi\Application\vivaldi.exe",
)
# Edge is selected on macOS only through --browser or CHROME_BIN.
EDGE_PREFIXES = ("microsoft-edge", "msedge")
NAME_HINTS = ("chrom", "helium", "brave", "edge", "vivaldi", "opera", "thorium")
NOT_BROWSERS = ("chromedriver", "chrome-gnome-shell", "chrome-remote", "crashpad")


def _windows_apps():
    for root in WINDOWS_ROOTS:
        base = os.environ.get(root)
        if base:
            for app in WINDOWS_APPS:
                yield str(Path(base) / app)


def _scan_path():
    """Executables on PATH whose name looks like a Chromium-based browser (last resort)."""
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            low = name.lower()
            full = os.path.join(folder, name)
            if (
                any(hint in low for hint in NAME_HINTS)
                and not (sys.platform == "darwin" and low.startswith(EDGE_PREFIXES))
                and not any(bad in low for bad in NOT_BROWSERS)
                and os.access(full, os.X_OK)
                and not os.path.isdir(full)
            ):
                yield full


def find_browser(explicit=None):
    """Honor overrides; on macOS prefer the installed apps in MACOS_APPS and require opt-in for Edge."""
    override = explicit if explicit is not None else os.environ.get("CHROME_BIN")
    if override is not None:
        candidates = [override]
    elif sys.platform == "darwin":
        candidates = [*MACOS_APPS, *(name for name in PATH_NAMES if not name.startswith(EDGE_PREFIXES))]
    else:
        candidates = [*PATH_NAMES, *_windows_apps()]
    for candidate in filter(None, candidates):
        found = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
        if found:
            return found
    if override is not None:
        raise SystemExit(f"Configured browser not found: {override}. Pass --browser or set CHROME_BIN to an executable.")
    for found in _scan_path():
        print(f"browser: {found} (found by scanning PATH)")
        return found
    raise SystemExit(
        "No Chromium-based browser found (Chrome, Edge, Brave, Chromium, Helium, Vivaldi...). "
        "Pass --browser /path/to/browser or set CHROME_BIN. Find one with "
        "`ls /usr/bin /opt | grep -i -E 'chrom|helium|brave|edge|vivaldi'` or `flatpak list` (Linux), "
        "`ls /Applications` (macOS), or `where /r \"%ProgramFiles%\" msedge.exe` (Windows)."
    )


def run_headless(browser, args, timeout=90):
    """Run once with an isolated profile; stop on startup, process or timeout errors."""
    with tempfile.TemporaryDirectory(prefix="html-browser-profile-") as profile:
        command = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                   "--no-first-run", "--no-default-browser-check", f"--user-data-dir={profile}"]
        if sys.platform.startswith("linux") and os.geteuid() == 0:
            command.append("--no-sandbox")
        try:
            result = subprocess.run(command + list(args), capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SystemExit(f"Browser launch failed ({browser}): {error}. No automatic retry.") from error
    if result.returncode:
        raise SystemExit(f"Browser failed ({browser}), exit {result.returncode}. "
                         f"No automatic retry.\n{result.stderr[-1200:]}")
    return result


_VERIFIED = set()


def verify_browser(browser):
    """Require a fresh PNG from one offline smoke page before rendering user content (once per process)."""
    if browser in _VERIFIED:
        return
    with tempfile.TemporaryDirectory(prefix="html-browser-check-") as tmp:
        output = Path(tmp) / "probe.png"
        run_headless(browser, ["--window-size=320,200", f"--screenshot={output}",
                               "data:text/html,<html><body>html-output browser check</body></html>"],
                     timeout=30)
        if not output.is_file() or output.stat().st_size < 24:
            raise SystemExit("Browser verification produced no PNG. Rendering stopped; no automatic retry.")
        if output.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            raise SystemExit("Browser verification produced an invalid PNG. Rendering stopped.")
    _VERIFIED.add(browser)
    print(f"Browser verified: {browser}")


def main():
    parser = argparse.ArgumentParser(description="Verify browser startup before rendering; installs nothing.")
    parser.add_argument("--browser", help="browser executable (else CHROME_BIN, then discovery)")
    args = parser.parse_args()
    verify_browser(find_browser(args.browser))


if __name__ == "__main__":
    main()
