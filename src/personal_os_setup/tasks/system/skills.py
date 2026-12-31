"""Agent-skills management for the TUI "Skills" tab and `just skills-*`.

APM installs all global skills: authored ones (`dot_claude/skills`) as a local package, third-party
ones pinned in `dot_apm/apm.yml`. Deploying runs the script chezmoi runs.
"""

from __future__ import annotations

import filecmp
import os
import re
import shutil
import sys
from pathlib import Path

from personal_os_setup.tasks.commands import QUIET_ENV, run, strip_terminal_noise
from personal_os_setup.tasks.system.chezmoi import chezmoi_source_dir
from personal_os_setup.tasks.task import TaskResult

_IGNORED = (".DS_Store", "__pycache__")
_STATE_LABELS = {
    "ok": "OK          ",
    "missing": "NOT DEPLOYED",
    "repo-newer": "REPO NEWER  ",
    "live-newer": "LIVE NEWER  ",
}


def authored_dir() -> Path:
    """Repo-side authored skills."""
    return chezmoi_source_dir() / "dot_claude" / "skills"


def apm_source_dir() -> Path:
    """Repo-side manifest, lock and install script."""
    return chezmoi_source_dir() / "dot_apm"


def live_dir() -> Path:
    """Hermes' copies: what status compares and save reads."""
    return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes") / "skills"


def apm_home() -> Path:
    return Path.home() / ".apm"


def _files(root: Path) -> dict[str, float]:
    """Relative path -> mtime of every real file under `root`, ignoring tool litter."""
    found: dict[str, float] = {}
    base = root.resolve()
    for path in base.rglob("*"):
        relative = path.relative_to(base)
        if path.is_file() and not any(part in _IGNORED for part in relative.parts):
            found[relative.as_posix()] = path.stat().st_mtime
    return found


def _newest_dir(root: Path) -> float:
    """Newest directory mtime under `root`: a deleted file shows only here, not in `_files`."""
    base = root.resolve()
    dirs = [base, *(p for p in base.rglob("*") if p.is_dir())]
    return max(
        d.stat().st_mtime
        for d in dirs
        if not any(part in _IGNORED for part in d.relative_to(base).parts)
    )


def _same_content(left: Path, right: Path) -> bool:
    return filecmp.cmp(left, right, shallow=False)


def _mirror(source: Path, target: Path) -> None:
    """Make `target` an exact copy of `source` (tool litter excluded), deletions included.

    The copy goes to a sibling staging dir first, so a failed copy leaves `target` untouched.
    """
    staging = target.with_name(f".{target.name}.staging")
    if staging.exists():
        shutil.rmtree(staging)
    try:
        shutil.copytree(source, staging, ignore=shutil.ignore_patterns(*_IGNORED))
    except OSError:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.exists():
        shutil.rmtree(target)
    staging.rename(target)


def _compare(name: str) -> tuple[str, str]:
    """Classify one authored skill against its live copy: `(state, note)`.

    State is `ok`, `missing`, `repo-newer` or `live-newer`.
    """
    source, live = authored_dir() / name, live_dir() / name
    if not live.exists():
        return "missing", ""
    repo_files, live_files = _files(source), _files(live)
    differing = sorted(
        path
        for path in repo_files.keys() | live_files.keys()
        if path not in repo_files
        or path not in live_files
        or not _same_content(source / path, live / path)
    )
    if not differing:
        return "ok", ""
    note = ", ".join(differing[:3]) + (
        f" (+{len(differing) - 3} more)" if len(differing) > 3 else ""
    )
    live_newest = max([*live_files.values(), _newest_dir(live)])
    repo_newest = max([*repo_files.values(), _newest_dir(source)])
    return ("live-newer" if live_newest > repo_newest else "repo-newer"), note


def _authored_names() -> list[str]:
    return sorted(p.parent.name for p in authored_dir().glob("*/SKILL.md"))


def skills_status() -> TaskResult:
    """Read-only report: repo vs Hermes copies, name clashes and `apm audit` of every target."""
    lines: list[str] = []
    problems: list[str] = []
    counts = {"ok": 0, "missing": 0, "repo-newer": 0, "live-newer": 0}
    for name in _authored_names():
        state, note = _compare(name)
        counts[state] += 1
        lines.append(f"{_STATE_LABELS[state]} {name}" + (f"  [{note}]" if note else ""))
    # A Hermes-bundled skill in a category dir with the same name makes both unloadable.
    for name in sorted({*_authored_names(), *_third_party_names()}):
        problems.extend(f"name clash: {p.parent}" for p in live_dir().glob(f"*/{name}/SKILL.md"))

    if not (apm_home() / "apm.lock.yaml").is_file() or shutil.which("apm") is None:
        lines.append("APM          not installed: run 'deploy skills'")
    else:
        audit = run(
            ["apm", "audit", "--ci", "--no-policy", "--no-drift"],
            check=False,
            cwd=apm_home(),
            env=QUIET_ENV,
        )
        if audit.returncode != 0:
            problems.append(strip_terminal_noise(f"{audit.stdout}\n{audit.stderr}".strip()))

    lines.extend(f"PROBLEM      {p}" for p in problems)
    needs_deploy = counts["missing"] + counts["repo-newer"]
    summary = (
        f"skills: {counts['ok']} in sync, {needs_deploy} to deploy, "
        f"{counts['live-newer']} edited live"
        + (f", {len(problems)} problem(s)" if problems else "")
    )
    return TaskResult(
        ok=not (problems or counts["live-newer"]),
        warning=bool(needs_deploy),
        summary=summary,
        details="\n".join(lines),
    )


def skills_deploy(*, force: bool = False) -> TaskResult:
    """Install all skills with `apm` (network). Live edits are kept unless `force`."""
    if shutil.which("bash") is None:
        return TaskResult(ok=False, summary="skills deploy: bash not found on PATH")
    res = run(
        ["bash", str(apm_source_dir() / "run_after_install-apm-skills.sh")],
        check=False,
        env={**QUIET_ENV, "STRICT": "1", "FORCE": "1" if force else "0"},
    )
    output = strip_terminal_noise((res.stdout + "\n" + res.stderr).strip())
    if res.returncode != 0:
        return TaskResult(
            ok=False, summary=f"skills deploy: failed (exit {res.returncode})", details=output
        )
    # apm exits 0 when it only skips a file edited since it deployed it.
    if "modified since APM deployed it" in output:
        return TaskResult(
            ok=True, warning=True, summary="skills deploy: live edits were kept", details=output
        )
    return TaskResult(ok=True, summary="skills deploy: skills are installed", details=output)


def _third_party_names() -> set[str]:
    manifest = (apm_source_dir() / "apm.yml").read_text()
    return set(re.findall(r"^\s*- [^\s#]+/([^/\s#]+)#", manifest, re.MULTILINE))


def skills_save_live(name: str = "") -> TaskResult:
    """Copy Hermes' copies of skills back into the repo source.

    An empty `name` or `all` saves every authored skill edited live; anything else names exactly
    one Hermes skill, which may be new to the repo.
    """
    name = name.strip()
    if name in ("", "all"):
        names = [n for n in _authored_names() if _compare(n)[0] == "live-newer"]
    elif Path(name).name != name or name.startswith(".") or name in _third_party_names():
        return TaskResult(
            ok=False,
            summary=f"skills save: {name!r} is not an authored skill name (path or third-party)",
        )
    else:
        names = [name]
    if not names:
        return TaskResult(ok=True, summary="skills save: no authored skill was edited live")

    saved: list[str] = []
    skipped: list[str] = []
    for skill in names:
        source = live_dir() / skill
        if not (source / "SKILL.md").is_file():
            skipped.append(f"{skill}: not a live skill at {source}")
            continue
        try:
            _mirror(source, authored_dir() / skill)
        except OSError as e:
            skipped.append(f"{skill}: {e}")
            continue
        saved.append(skill)
    details = "\n".join([*(f"saved {s}" for s in saved), *(f"SKIPPED {s}" for s in skipped)])
    return TaskResult(
        ok=not skipped,
        summary=f"skills save: {len(saved)} saved, {len(skipped)} skipped",
        details=details,
    )


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    result = {
        "status": skills_status,
        "deploy": lambda: skills_deploy(force=os.environ.get("FORCE") == "1"),
        "save": skills_save_live,
    }[command](*arguments)
    print(result.details, result.summary, sep="\n")
    sys.exit(not result.ok)
