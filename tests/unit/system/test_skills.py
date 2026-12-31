"""Tests for the TUI Skills tab backend, on isolated temp directories."""

from __future__ import annotations

import os
from unittest.mock import MagicMock

import pytest

from personal_os_setup.tasks.system import skills


def _skill(root, name, body="Instructions."):
    directory = root / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(f"---\nname: {name}\ndescription: fixture\n---\n{body}\n")
    return directory


@pytest.fixture
def env(tmp_path, monkeypatch):
    authored = tmp_path / "repo" / "skills-src"
    live = tmp_path / "home" / ".hermes" / "skills"
    authored.mkdir(parents=True)
    live.mkdir(parents=True)
    apm = tmp_path / "apm-source"
    apm.mkdir()
    (apm / "apm.yml").write_text("    - o/r/skills/vendor#abc # main\n")
    monkeypatch.setattr(skills, "apm_source_dir", lambda: apm)
    monkeypatch.setattr(skills, "apm_home", lambda: tmp_path / "home" / ".apm")
    monkeypatch.setattr(skills, "authored_dir", lambda: authored)
    monkeypatch.setattr(skills, "live_dir", lambda: live)
    return authored, live


def _age(path, seconds):
    stamp = path.stat().st_mtime + seconds
    os.utime(path, (stamp, stamp))


class TestStatus:
    def test_classifies_ok_missing_and_live_edited(self, env):
        authored, live = env
        for name in ("same", "gone", "edited"):
            _skill(authored, name)
        _skill(live, "same")
        edited = _skill(live, "edited", body="changed live")
        _age(edited / "SKILL.md", 100)

        state = {name: skills._compare(name)[0] for name in ("same", "gone", "edited")}
        assert state == {"same": "ok", "gone": "missing", "edited": "live-newer"}

    def test_repo_newer_is_not_a_problem_but_needs_deploy(self, env):
        authored, live = env
        _skill(live, "a", body="old")
        newer = _skill(authored, "a", body="new")
        _age(newer / "SKILL.md", 100)
        assert skills._compare("a")[0] == "repo-newer"

    def test_ignores_tool_litter(self, env):
        authored, live = env
        _skill(authored, "a")
        _skill(live, "a")
        (live / "a" / ".DS_Store").write_text("x")
        assert skills._compare("a")[0] == "ok"

    def test_status_fails_when_a_live_skill_was_edited(self, env):
        authored, live = env
        _skill(authored, "a")
        _age(_skill(live, "a", body="edited") / "SKILL.md", 100)
        result = skills.skills_status()
        assert result.ok is False
        assert "LIVE NEWER" in result.details

    def test_status_reports_a_name_clash_with_a_categorised_hermes_skill(self, env):
        authored, live = env
        _skill(authored, "a")
        _skill(live, "a")
        _skill(live / "category", "a")
        result = skills.skills_status()
        assert result.ok is False and "name clash" in result.details

    @pytest.mark.skipif(os.name == "nt", reason="fake apm is a POSIX script")
    def test_status_runs_apm_audit_in_the_apm_home(self, env, tmp_path, monkeypatch):
        home = tmp_path / "home" / ".apm"
        home.mkdir()
        (home / "apm.lock.yaml").write_text("")
        fake = tmp_path / "bin" / "apm"
        fake.parent.mkdir()
        fake.write_text('#!/bin/sh\necho "drift in $PWD"; exit 1\n')
        fake.chmod(0o755)
        monkeypatch.setenv("PATH", f"{fake.parent}{os.pathsep}{os.environ['PATH']}")

        result = skills.skills_status()

        assert result.ok is False and f"drift in {home}" in result.details


class TestDeploy:
    @pytest.mark.parametrize(
        ("force", "code", "out", "ok", "warning"),
        [
            (False, 0, "", True, False),
            (True, 0, "", True, False),
            (False, 0, "Kept x: it was modified since APM deployed it.", True, True),
            (False, 1, "boom", False, False),
        ],
    )
    def test_maps_the_script_result(self, env, monkeypatch, force, code, out, ok, warning):
        calls = []

        def fake_run(argv, **kwargs):
            calls.append(kwargs["env"])
            return MagicMock(returncode=code, stdout=out, stderr="")

        monkeypatch.setattr(skills, "run", fake_run)
        monkeypatch.setattr(skills.shutil, "which", lambda _: "/bin/bash")
        result = skills.skills_deploy(force=force)
        assert (result.ok, result.warning) == (ok, warning)
        assert (calls[0]["STRICT"], calls[0]["FORCE"]) == ("1", "1" if force else "0")


class TestSaveLive:
    def test_all_saves_only_authored_skills_edited_live(self, env):
        authored, live = env
        for name, age in (("edited", 100), ("stale", -100)):
            _skill(authored, name, body="repo")
            _age(_skill(live, name, body="live") / "SKILL.md", age)
        os.utime(live / "stale", (0, 0))
        _skill(live, "bundled")

        result = skills.skills_save_live("all")

        assert result.ok is True, result.details
        assert "live" in (authored / "edited" / "SKILL.md").read_text()
        assert "repo" in (authored / "stale" / "SKILL.md").read_text()
        assert not (authored / "bundled").exists()

    def test_named_skill_must_exist_live(self, env):
        result = skills.skills_save_live("nope")
        assert result.ok is False and "SKIPPED nope" in result.details

    def test_named_save_mirrors_live_deletions_into_the_repo(self, env):
        authored, live = env
        (_skill(authored, "a") / "old.md").write_text("stale")
        _skill(live, "a")
        result = skills.skills_save_live("a")
        assert result.ok is True, result.details
        assert not (authored / "a" / "old.md").exists()
        assert not list(authored.glob(".*.staging"))

    @pytest.mark.parametrize("bad", ["../escape", "a/b", ".hidden", "..", "vendor"])
    def test_rejects_paths_dot_names_and_third_party(self, env, bad):
        result = skills.skills_save_live(bad)
        assert result.ok is False and "not an authored skill name" in result.summary
