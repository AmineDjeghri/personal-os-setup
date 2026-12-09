"""`course.py shots` failure handling; never launches a real browser."""

import argparse
import importlib.util
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

SKILLS = (
    Path(__file__).resolve().parents[2] / "src/personal_os_setup/config/chezmoi/dot_claude/skills"
)
HELIUM = "/Applications/Helium.app/Contents/MacOS/Helium"


def load_script(name, relative):
    """Import a helper without depending on the installed skills or running its CLI."""
    spec = importlib.util.spec_from_file_location(name, SKILLS / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def course(tmp_path, monkeypatch):
    """Provide several routes so continuing after a failure is observable."""
    module = load_script("tested_course_renderer", "interactive-course/scripts/course.py")
    monkeypatch.setattr(
        module, "inspect_course", lambda root: {"modules": [{"id": "one"}], "pages": []}
    )
    monkeypatch.setattr(module, "_find_browser", lambda override: HELIUM)
    args = argparse.Namespace(
        dir=str(tmp_path), out=str(tmp_path / "shots"), browser=None, width=1300, still=0.5
    )
    return module, args


def test_failed_home_probe_stops_batch(course, monkeypatch):
    """One failed launch must produce one call, not one call per route."""
    module, args = course
    run = Mock(return_value=subprocess.CompletedProcess([], 134, "", "startup failed"))
    monkeypatch.setattr(module.subprocess, "run", run)
    assert module.shots(args) == 1
    assert run.call_count == 1


def test_old_png_does_not_hide_missing_screenshot(course, monkeypatch):
    """A stale output file must not turn a failed render into success."""
    module, args = course
    Path(args.out).mkdir()
    (Path(args.out) / "home.png").write_bytes(b"old screenshot")
    run = Mock(
        side_effect=[
            subprocess.CompletedProcess([], 0, "<html></html>", ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ]
    )
    monkeypatch.setattr(module.subprocess, "run", run)
    assert module.shots(args) == 1
    assert run.call_count == 2
    assert (Path(args.out) / "home.png").read_bytes() == b"old screenshot"
