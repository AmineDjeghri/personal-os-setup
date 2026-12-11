"""Browser discovery, startup verification and render failure paths; no real browser is launched."""

import argparse
import importlib.util
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

SCRIPTS = (
    Path(__file__).resolve().parents[2]
    / "src/personal_os_setup/config/chezmoi/dot_claude/skills/html-output/scripts"
)
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 24
HELIUM = "/Applications/Helium.app/Contents/MacOS/Helium"
BRAVE = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
EDGE = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"


def load(name):
    """Load repo source rather than deployed skill files."""
    spec = importlib.util.spec_from_file_location("html_output_" + name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def browser(monkeypatch):
    """Keep every browser subprocess synthetic."""
    monkeypatch.syspath_prepend(str(SCRIPTS))
    module = load("browser")
    monkeypatch.setitem(sys.modules, "browser", module)
    monkeypatch.setattr(module.subprocess, "run", Mock(side_effect=AssertionError("real launch")))
    return module


@pytest.fixture
def discovery(browser, monkeypatch):
    """Isolate discovery from host browsers, PATH and environment overrides."""
    monkeypatch.setattr(browser.sys, "platform", "darwin")
    monkeypatch.delenv("CHROME_BIN", raising=False)
    monkeypatch.setattr(browser.shutil, "which", lambda candidate: None)
    monkeypatch.setattr(browser.Path, "is_file", lambda candidate: False)
    monkeypatch.setattr(browser.os, "listdir", lambda folder: [])
    return browser


@pytest.mark.usefixtures("discovery")
@pytest.mark.parametrize(
    "installed, expected", [({HELIUM, BRAVE, EDGE}, HELIUM), ({BRAVE, EDGE}, BRAVE)]
)
def test_macos_prefers_helium_then_brave(browser, monkeypatch, installed, expected):
    """Even an Edge binary on PATH must not override preferred macOS applications."""
    monkeypatch.setattr(
        browser.Path, "is_file", lambda candidate: candidate.as_posix() in installed
    )
    monkeypatch.setattr(
        browser.shutil, "which", lambda candidate: EDGE if candidate == "microsoft-edge" else None
    )
    assert browser.find_browser() == expected


@pytest.mark.usefixtures("discovery")
def test_missing_override_does_not_silently_switch(browser, monkeypatch):
    """A bad configured path should not launch some other installed browser."""
    monkeypatch.setenv("CHROME_BIN", "/missing/browser")
    monkeypatch.setattr(browser.Path, "is_file", lambda candidate: candidate.as_posix() == HELIUM)
    with pytest.raises(SystemExit, match="Configured browser not found"):
        browser.find_browser()
    assert browser.find_browser(HELIUM) == HELIUM


@pytest.mark.parametrize("failure", ["abort", "invalid"])
def test_failed_smoke_page_stops_without_retry(browser, monkeypatch, failure):
    """Process success alone must not count as a successful screenshot."""

    def run(command, **kwargs):
        if failure == "invalid":
            output = next(
                arg.split("=", 1)[1] for arg in command if arg.startswith("--screenshot=")
            )
            Path(output).write_bytes(b"not a PNG" * 10)
        return subprocess.CompletedProcess(command, -6 if failure == "abort" else 0, "", "")

    fake = Mock(side_effect=run)
    monkeypatch.setattr(browser.subprocess, "run", fake)
    with pytest.raises(SystemExit):
        browser.verify_browser("fake-browser")
    assert fake.call_count == 1


def test_verification_runs_once_per_browser(browser, monkeypatch):
    """Repeated renders in one process must not relaunch the smoke page."""

    def run(command, **kwargs):
        output = next(arg.split("=", 1)[1] for arg in command if arg.startswith("--screenshot="))
        Path(output).write_bytes(PNG)
        return subprocess.CompletedProcess(command, 0, "", "")

    fake = Mock(side_effect=run)
    monkeypatch.setattr(browser.subprocess, "run", fake)
    monkeypatch.setattr(browser, "_VERIFIED", set())
    browser.verify_browser("fake-browser")
    browser.verify_browser("fake-browser")
    assert fake.call_count == 1


def test_diagram_stale_png_does_not_hide_failure(browser, monkeypatch, tmp_path):
    """A zero-exit browser that creates no file must preserve and reject old output."""
    diagram = load("diagram")
    monkeypatch.setattr(diagram, "check", lambda root: ([], (320, 200), 0))
    monkeypatch.setattr(diagram, "find_browser", lambda override: "fake-browser")
    monkeypatch.setattr(diagram, "verify_browser", lambda executable: None)
    monkeypatch.setattr(diagram, "run_headless", Mock())
    output = tmp_path / "out.png"
    output.write_bytes(b"old")
    args = argparse.Namespace(directory=tmp_path, output=output, browser=None, force=False, scale=1)
    with pytest.raises(SystemExit, match="did not produce"):
        diagram.command_render(args)
    assert output.read_bytes() == b"old"


@pytest.mark.parametrize("kind", ["pdf", "png"])
def test_report_stale_output_does_not_hide_failure(browser, monkeypatch, tmp_path, kind):
    """Both report formats must reject stale output when no new artifact is created."""
    report = load("report")
    workdir = tmp_path / "work"
    workdir.mkdir()
    output = tmp_path / f"report.{kind}"
    output.write_bytes(b"old")
    monkeypatch.setattr(
        report, "run_browser", Mock(return_value=subprocess.CompletedProcess([], 0, "", ""))
    )
    monkeypatch.setattr(report, "page_height", lambda *args: 100)
    with pytest.raises(SystemExit):
        if kind == "pdf":
            report.write_pdf("fake-browser", {"title": "Probe"}, output, workdir)
        else:
            report.write_png("fake-browser", "<body></body>", output, workdir, 3000, 1)
    assert output.read_bytes() == b"old"
