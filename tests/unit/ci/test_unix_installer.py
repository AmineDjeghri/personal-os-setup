"""Run the Unix installer against command stubs, never against the host package managers."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[3]
JUST_PIN = "1.59.0"
APM_CALL = ["tool", "install", "apm-cli==1.0.2"]
pytestmark = pytest.mark.skipif(os.name == "nt", reason="POSIX installer harness")

STUB = r"""import json, os, pathlib, sys
root = pathlib.Path(os.environ['INSTALL_FIXTURE'])
name, args = pathlib.Path(sys.argv[0]).name, sys.argv[1:]
with (root / 'calls.jsonl').open('a') as stream:
    stream.write(json.dumps([name, args]) + '\n')
if name == 'git':
    if args == ['rev-parse', '--is-inside-work-tree']: print('true')
    elif args == ['rev-parse', '--show-toplevel']: print(root)
    elif args in (['pull'], ['pull', '--ff-only']): sys.exit(int(os.environ.get('FAIL_PULL', '0')))
    else: raise AssertionError(args)
elif name == 'just':
    assert args in (['install-prod'], ['run']), args
    print('fixture ' + args[0], flush=True)
    sys.exit(int(os.environ.get('FAIL_' + args[0].split('-')[0].upper(), '0')))
elif name == 'script':
    if os.environ['FIXTURE_OS'] == 'Darwin':
        assert args[:3] == ['-q', '-a', args[2]] and args[-2:] == ['just', 'run'], args
    else:
        assert '-e' in args and '-c' in args and 'just run' in args, args
    sys.exit(int(os.environ.get('FAIL_RUN', '0')))
elif name == 'uname': print(os.environ['FIXTURE_OS'])
elif name == 'uv':
    assert args[:2] == ['tool', 'install'] and len(args) == 3, args
    assert os.environ['UV_TOOL_BIN_DIR'] == str(pathlib.Path(os.environ['HOME']) / '.local' / 'bin')
    if os.environ.get('FAIL_UVTOOL'): sys.exit(int(os.environ['FAIL_UVTOOL']))
    if not args[2].startswith('rust-just=='): sys.exit()
    target = pathlib.Path(os.environ['UV_TOOL_BIN_DIR']) / 'just'
    target.write_text(pathlib.Path(os.environ['JUST_STUB_SOURCE']).read_text())
    target.chmod(0o755)
elif name == 'curl':
    assert args[-1] == 'https://astral.sh/uv/install.sh', args
    print('cp "$UV_STUB_SOURCE" "$UV_INSTALL_DIR/uv" && chmod 755 "$UV_INSTALL_DIR/uv"')
elif name != 'chezmoi': raise AssertionError((name, args))
"""


@pytest.fixture(params=[shell for shell in (shutil.which("sh"), shutil.which("dash")) if shell])
def installer(tmp_path, request):
    root = tmp_path / "personal-os-setup"
    bins = root / "bin"
    bins.mkdir(parents=True)
    stubs = root / "stubs"
    stubs.mkdir()
    for name in ("git", "just", "uv", "curl", "script", "chezmoi", "uname"):
        path = stubs / name
        path.write_text(f"#!{sys.executable}\n" + STUB)
        path.chmod(0o755)
    # Only what the installer itself needs, so a just/uv/curl on the host never leaks in.
    system_bin = root / "system-bin"
    system_bin.mkdir()
    for name in (
        "mkdir",
        "basename",
        "date",
        "mktemp",
        "tee",
        "rm",
        "cat",
        "ln",
        "env",
        "cp",
        "chmod",
    ):
        (system_bin / name).symlink_to(shutil.which(name))
    (system_bin / "sh").symlink_to(request.param)

    def run(
        terminal,
        system="Darwin",
        present=("git", "just", "uv", "script", "chezmoi", "uname"),
        **settings,
    ):
        for name in present:
            (bins / name).unlink(missing_ok=True)
            (bins / name).symlink_to(stubs / name)
        for name in set(("git", "just", "uv", "curl", "script", "chezmoi", "uname")) - set(present):
            (bins / name).unlink(missing_ok=True)
        env = dict(
            os.environ,
            HOME=str(root / "home"),
            INSTALL_FIXTURE=str(root),
            FIXTURE_OS=system,
            JUST_STUB_SOURCE=str(stubs / "just"),
            UV_STUB_SOURCE=str(stubs / "uv"),
            PATH=str(bins) + os.pathsep + str(system_bin),
            **settings,
        )
        args = [request.param, str(REPO / "install_unix.sh")]
        if terminal:
            import pty

            master, slave = pty.openpty()
            try:
                result = subprocess.run(
                    args,
                    cwd=root,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=slave,
                    stderr=slave,
                    timeout=15,
                )
            finally:
                os.close(master)
                os.close(slave)
        else:
            result = subprocess.run(args, cwd=root, env=env, capture_output=True, timeout=15)
        log = root / "calls.jsonl"
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return result, calls, root

    return run


@pytest.mark.parametrize("terminal", [False, True])
@pytest.mark.parametrize("system", ["Darwin", "Linux"])
def test_failed_install_stops_before_launcher_or_app(installer, terminal, system):
    result, calls, root = installer(terminal, system, FAIL_INSTALL="23")
    assert result.returncode == 23
    assert [args for name, args in calls if name == "just"] == [["install-prod"]]
    assert not any(name == "script" for name, _ in calls)
    assert "fixture install" in next((root / ".logs").glob("*.log")).read_text()


@pytest.mark.parametrize("terminal", [False, True])
@pytest.mark.parametrize("system", ["Darwin", "Linux"])
def test_app_exit_status_reaches_installer_caller(installer, terminal, system):
    result, _, _ = installer(terminal, system, FAIL_RUN="29")
    assert result.returncode == 29


def test_successful_install_keeps_logging_and_runs_app(installer):
    result, calls, root = installer(False)
    assert result.returncode == 0
    assert [args for name, args in calls if name == "just"] == [["install-prod"], ["run"]]
    assert "fixture run" in next((root / ".logs").glob("*.log")).read_text()


def test_skip_run_stops_after_installation(installer):
    result, calls, _ = installer(False, PERSONAL_OS_SETUP_SKIP_RUN="1")
    assert result.returncode == 0
    assert [args for name, args in calls if name == "just"] == [["install-prod"]]
    assert not any(name == "script" for name, _ in calls)


def test_failed_pull_stops_before_installation(installer):
    result, calls, _ = installer(False, FAIL_PULL="19")
    assert result.returncode == 19
    assert not any(name == "just" for name, _ in calls)


def test_existing_uv_and_just_are_not_reinstalled(installer):
    result, calls, _ = installer(False)
    assert result.returncode == 0
    assert [args for name, args in calls if name == "uv"] == [APM_CALL]
    assert not any(name == "curl" for name, _ in calls)


def test_missing_just_is_installed_with_uv_at_the_pinned_version(installer):
    result, calls, root = installer(False, present=("git", "uv", "script", "chezmoi", "uname"))
    assert result.returncode == 0, result.stderr
    assert [args for name, args in calls if name == "uv"] == [
        ["tool", "install", f"rust-just=={JUST_PIN}"],
        APM_CALL,
    ]
    assert [args for name, args in calls if name == "just"] == [["install-prod"], ["run"]]
    assert (root / "home" / ".local" / "bin" / "just").exists()


def test_missing_uv_is_installed_before_just(installer):
    result, calls, root = installer(False, present=("git", "curl", "script", "chezmoi", "uname"))
    assert result.returncode == 0, result.stderr
    names = [name for name, _ in calls]
    assert names.index("curl") < names.index("uv") < names.index("just")
    assert (root / "home" / ".local" / "bin" / "uv").exists()


def test_failed_just_install_stops_with_a_manual_install_hint(installer):
    result, calls, _ = installer(
        False, present=("git", "uv", "script", "chezmoi", "uname"), FAIL_UVTOOL="3"
    )
    assert result.returncode == 1
    assert b"Could not install just" in result.stdout
    assert not any(name == "just" for name, _ in calls)


def test_missing_uv_without_a_downloader_stops(installer):
    result, calls, _ = installer(False, present=("git", "script", "chezmoi", "uname"))
    assert result.returncode == 1
    assert b"Could not install uv" in result.stdout
    assert not any(name in ("uv", "just") for name, _ in calls)


def test_just_pin_is_shared_by_every_bootstrap_path():
    shell = re.search(r'^JUST_VERSION="([^"]+)"', (REPO / "install_unix.sh").read_text(), re.M)
    windows = re.search(r"\$JustVersion = '([^']+)'", (REPO / "install_windows.ps1").read_text())
    action = re.search(
        r"just-version: '([^']+)'",
        (REPO / ".github/actions/install-python-deps/action.yml").read_text(),
    )
    assert shell and windows and action
    assert shell.group(1) == windows.group(1) == action.group(1) == JUST_PIN
    apm = re.search(r"\$ApmVersion = '([^']+)'", (REPO / "install_windows.ps1").read_text())
    assert apm and f'APM_VERSION="{apm.group(1)}"' in (REPO / "install_unix.sh").read_text()
