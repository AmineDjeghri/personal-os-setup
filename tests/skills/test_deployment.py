"""Black box deployment tests of the APM install script: HOME and `apm` are fakes."""

from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import pytest

pytestmark = pytest.mark.skipif(
    os.name == "nt" or not shutil.which("bash"),
    reason="requires POSIX bash; never installs host packages",
)

repo = Path(__file__).resolve().parents[2]
chezmoi_dir = repo / "src/personal_os_setup/config/chezmoi"
script = chezmoi_dir / "dot_apm/run_after_install-apm-skills.sh"
manifest = (chezmoi_dir / "dot_apm/apm.yml").read_text()
authored = {p.parent.name for p in (chezmoi_dir / "dot_claude/skills").glob("*/SKILL.md")}

# Records each call; the script's job ends at `apm install`.
FAKE_APM = """import os, pathlib, sys
with (pathlib.Path(os.environ["HOME"]) / "apm.log").open("a") as log:
    log.write(" ".join(sys.argv[1:]) + "\\n")
"""


def sandbox(tmp_path):
    """A temp HOME with the fake apm first on PATH."""
    home, bins = tmp_path / "home", tmp_path / "bin"
    home.mkdir()
    bins.mkdir()
    apm = bins / "apm"
    apm.write_text("#!" + sys.executable + "\n" + FAKE_APM)
    apm.chmod(0o755)
    env = dict(os.environ, HOME=str(home), PATH=str(bins) + ":" + os.environ["PATH"])
    for name in ("APM_HOME", "CHEZMOI_SOURCE_DIR", "STRICT", "FORCE"):
        env.pop(name, None)
    return home, env


def install(env, **updates):
    return subprocess.run(
        [shutil.which("bash"), str(script)],
        env=dict(env, **updates),
        text=True,
        capture_output=True,
    )


def check_package(home):
    package = home / ".apm/personal-skills"
    assert {p.parent.name for p in package.glob(".apm/skills/*/SKILL.md")} == authored
    assert (package / "apm.yml").is_file()
    assert not list(package.rglob("__pycache__"))


def test_script_builds_the_package(tmp_path):
    home, env = sandbox(tmp_path)
    result = install(env)
    assert result.returncode == 0, result.stderr
    check_package(home)

    (home / ".apm/personal-skills/.apm/skills/removed").mkdir()
    assert install(env, FORCE="1").returncode == 0
    check_package(home)
    assert (home / "apm.log").read_text().splitlines() == [
        "install -g --no-frozen",
        "install -g --no-frozen --force",
    ]


def test_missing_apm_skips_unless_strict(tmp_path):
    _, env = sandbox(tmp_path)
    env["PATH"] = str(tmp_path / "empty")
    result = install(env)
    assert result.returncode == 0 and "SKIPPED" in result.stderr
    assert install(env, STRICT="1").returncode != 0


def test_failed_install_only_fails_when_strict(tmp_path):
    _, env = sandbox(tmp_path)
    (tmp_path / "bin/apm").write_text("#!/bin/sh\nexit 1\n")
    result = install(env)
    assert result.returncode == 0 and "FAILED" in result.stderr
    assert install(env, STRICT="1").returncode != 0


@pytest.mark.skipif(not shutil.which("chezmoi"), reason="chezmoi is not installed")
@pytest.mark.parametrize("source", ["checkout", "packaged"])
def test_chezmoi_apply_leaves_skill_directories_to_apm(tmp_path, source):
    home, env = sandbox(tmp_path)
    root = repo
    if source == "packaged":
        root = tmp_path / "source"
        shutil.copytree(chezmoi_dir / "dot_apm", root / "dot_apm")
        shutil.copytree(chezmoi_dir / "dot_claude", root / "dot_claude")
        shutil.copy(chezmoi_dir / ".chezmoiignore", root)
    config = tmp_path / "config.toml"
    config.write_text("")
    command = ["chezmoi", "--source", str(root), "--destination", str(home)]
    command += ["--config", str(config), "--cache", str(tmp_path / "cache")]
    command += ["--persistent-state", str(tmp_path / "state.boltdb"), "--refresh-externals=never"]
    command += ["apply", "--force", str(home / ".apm"), str(home / ".claude")]
    result = subprocess.run(command, cwd=home, env=env, text=True, capture_output=True)
    assert result.returncode == 0, (result.stdout[-10000:], result.stderr)
    check_package(home)
    assert not (home / ".claude/skills").exists()
    assert (home / "apm.log").is_file()


def test_third_party_dependencies_are_sha_pinned_and_do_not_shadow_authored_skills():
    entries = re.findall(r"^    - (.+)$", manifest, re.MULTILINE)
    third_party = [e for e in entries if not e.startswith("~/")]
    assert third_party and all(re.fullmatch(r"\S+#[0-9a-f]{40} # \S+", e) for e in third_party)
    assert not authored & {e.split("#")[0].rsplit("/", 1)[1] for e in third_party}
