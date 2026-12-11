"""Check just recipe boundaries without installing software or running integration tests."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(
    os.name == "nt" or not (shutil.which("just") and shutil.which("bash")),
    reason="POSIX just/Bash stub harness",
)


def test_windows_install_uv_recipe_uses_literal_powershell_variables():
    text = (REPO / "justfiles/setup.just").read_text()
    match = re.search(r"\[windows\]\ninstall-uv:\n((?:    .*\n)+)", text)
    assert match, "the windows install-uv recipe is missing"
    script = match.group(1)
    assert "$ErrorActionPreference = 'Stop'" in script
    assert "$uv = Get-Command uv" in script
    assert "if ($uv)" in script and "$uv.Source" in script
    assert "https://astral.sh/uv/install.ps1" in script


@pytest.fixture
def just_tests(tmp_path):
    log = tmp_path / "uv.jsonl"
    uv = tmp_path / "bin" / "uv"
    uv.parent.mkdir()
    uv.write_text(
        f"#!{sys.executable}\n"
        "import json, os, pathlib, sys\n"
        "with pathlib.Path(os.environ['COMMAND_LOG']).open('a') as stream:\n"
        "    stream.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "sys.exit(int(os.environ.get('UV_STUB_EXIT_CODE', '0')))\n"
    )
    uv.chmod(0o755)
    shutil.copyfile(REPO / "justfile", tmp_path / "justfile")
    shutil.copytree(REPO / "justfiles", tmp_path / "justfiles")
    just = shutil.which("just")

    def run(recipe, *args, **updates):
        env = dict(os.environ, COMMAND_LOG=str(log))
        env["PATH"] = str(uv.parent) + os.pathsep + env["PATH"]
        env.pop("PYTEST_ADDOPTS", None)
        env.pop("TEST_COVERAGE", None)
        env.pop("NO_COLOR", None)
        env.pop("FORCE_COLOR", None)
        result = subprocess.run(
            [just, recipe, *args],
            cwd=tmp_path,
            env=dict(env, **updates),
            capture_output=True,
            text=True,
        )
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return result, calls

    return run


@pytest.mark.parametrize("recipe", ["test-all", "test-coverage", "test-integration"])
@pytest.mark.parametrize(
    "options", [["--collect-only"], ["-k", "one"], ["-m", "unit"], ["--deselect=one"]]
)
def test_comprehensive_recipes_reject_reduced_runs(just_tests, recipe, options):
    result, calls = just_tests(recipe, *options)
    assert result.returncode == 1
    assert "test-local" in result.stderr, result.stderr
    assert not calls, "reject reduced runs before launching pytest or building artifacts"


@pytest.mark.parametrize("recipe", ["test-all", "test-coverage", "test-integration"])
@pytest.mark.parametrize("option", ["--collect-only", "-k one", "-m unit", "--deselect=one"])
def test_environment_cannot_reduce_comprehensive_checks(just_tests, recipe, option):
    result, calls = just_tests(recipe, PYTEST_ADDOPTS=option)
    assert result.returncode == 1 and not calls
    assert "test-local" in result.stderr, result.stderr


def test_focused_recipe_accepts_filters(just_tests):
    result, calls = just_tests("test-local", "-k", "one")
    assert result.returncode == 0, result.stderr
    assert calls[0][-2:] == ["-k", "one"]
    assert "--numprocesses=4" in calls[0]


def test_focused_recipe_accepts_a_worker_count(just_tests):
    result, calls = just_tests("test-local", "2", "-k", "one")
    assert result.returncode == 0, result.stderr
    assert "--numprocesses=2" in calls[0] and calls[0][-2:] == ["-k", "one"]


@pytest.mark.parametrize("recipe", ["test-all", "test-coverage"])
@pytest.mark.parametrize("inherited_coverage", [None, "1"])
def test_full_recipes_run_both_safe_suites_and_installation(just_tests, recipe, inherited_coverage):
    updates = {} if inherited_coverage is None else {"TEST_COVERAGE": inherited_coverage}
    result, calls = just_tests(recipe, **updates)
    assert result.returncode == 0, result.stderr
    assert calls[0][:7] == [
        "run",
        "--no-sync",
        "python",
        "-m",
        "pytest",
        "tests/unit",
        "tests/skills",
    ]
    assert ("--cov=personal_os_setup" in calls[0]) == (
        recipe == "test-coverage" or bool(inherited_coverage)
    )
    assert calls[1] == ["build", "--clear"]
    assert calls[-1][-2:] == ["scripts/check_installation.py", ""]


def test_format_requires_explicit_paths(just_tests):
    result, calls = just_tests("format")
    assert result.returncode != 0
    assert not calls, "format must fail before invoking tools when no paths were selected"


def test_format_preserves_argument_boundaries(just_tests):
    paths = ["path with spaces.py", "literal$(touch unsafe).py"]
    result, calls = just_tests("format", *paths)
    assert result.returncode == 0, result.stderr
    assert calls == [["run", "--no-sync", "python", "scripts/format_paths.py", *paths]]


def test_formatter_forwards_literal_paths_and_failure_status(monkeypatch):
    import runpy

    module = runpy.run_path(str(REPO / "scripts/format_paths.py"))
    calls = []

    def run(arguments, **kwargs):
        calls.append((arguments, kwargs))
        return subprocess.CompletedProcess(arguments, 7)

    monkeypatch.setattr(subprocess, "run", run)
    paths = ["path with spaces.py", "literal$(touch unsafe).py"]
    assert module["main"](paths) == 7
    assert calls == [(["uv", "run", "--no-sync", "ruff", "format", "--", *paths], {"check": False})]
    with pytest.raises(SystemExit, match="Select changed paths"):
        module["main"]([])


def test_windows_formatter_script_has_powershell_filename_suffix(tmp_path):
    text = (REPO / "justfiles/quality.just").read_text()
    start = text.index('[script("powershell.exe", "-NoLogo", "-NoProfile", "-File")]')
    recipe = text[start:].split("\n\n", 1)[0]  # up to the next blank line, or the end of the file
    # Exercise the actual Windows recipe on POSIX with a harmless interpreter stub.
    (tmp_path / "justfile").write_text(recipe.rstrip("\n") + "\n")
    stub = tmp_path / "powershell.exe"
    stub.write_text(
        f"#!{sys.executable}\n"
        "import json, pathlib, sys\n"
        "position = sys.argv.index('-File') + 1\n"
        "script = pathlib.Path(sys.argv[position])\n"
        "print(json.dumps({'suffix': script.suffix, 'body': script.read_text(), "
        "'arguments': sys.argv[position + 1:]}))\n"
    )
    stub.chmod(0o755)
    paths = ["path with spaces.py", "literal$(touch unsafe).py"]
    result = subprocess.run(
        [shutil.which("just"), "format", *paths],
        cwd=tmp_path,
        env=dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ["PATH"]),
        capture_output=True,
        text=True,
        check=True,
    )
    recorded = json.loads(result.stdout)
    assert recorded["suffix"] == ".ps1"
    assert recorded["arguments"] == paths
    assert "uv run --no-sync python scripts/format_paths.py @args" in recorded["body"]
    assert "exit $LASTEXITCODE" in recorded["body"]
    assert "$ErrorActionPreference = 'Stop'" in recorded["body"]
    assert not (tmp_path / "unsafe").exists()


@pytest.mark.parametrize(
    "updates,colored",
    [({}, False), ({"FORCE_COLOR": "1"}, True), ({"FORCE_COLOR": "1", "NO_COLOR": "1"}, False)],
)
def test_native_lint_banners(just_tests, updates, colored):
    result, calls = just_tests("lint", **updates)
    assert result.returncode == 0, result.stderr
    assert "lint complete" in result.stdout
    assert ("\x1b[36m" in result.stdout) == colored
    assert calls == [["run", "--no-sync", "ruff", "check", "."]]


def test_native_lint_does_not_report_success_after_failure(just_tests):
    result, calls = just_tests("lint", UV_STUB_EXIT_CODE="7")
    assert result.returncode != 0
    assert "lint complete" not in result.stdout
    assert calls == [["run", "--no-sync", "ruff", "check", "."]]
