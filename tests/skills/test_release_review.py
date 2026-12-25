"""release-review: offline tests of the watchlist, the inventory mapping, ranges, notes, config context, settings.

Every network and package-manager call is replaced by a fixture: nothing is fetched or queried.
"""

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

repo_root = Path(__file__).resolve().parents[2]
scripts = (
    repo_root / "src/personal_os_setup/config/chezmoi/dot_claude/skills/release-review/scripts"
)
sys.path.insert(0, str(scripts))

from release_lib import context, github, inventory, review, settings, watchlist  # noqa: E402
from release_lib.core import ReviewError, version_key  # noqa: E402

LIST = "https://github.com/stars/someone/lists/follow-for-releases"


def rel(tag, published, body="notes"):
    return {
        "tag": tag,
        "key": version_key(tag),
        "published": published,
        "date": published[:10],
        "url": f"https://github.com/o/r/releases/tag/{tag}",
        "body": body,
    }


RELEASES = [  # newest first, as github.releases returns them
    rel("v5.6.0", "2026-11-20T00:00:00Z", "## 5.6.0\nfont_scale"),
    rel("v5.5.0", "2026-11-12T00:00:00Z", "## 5.5.0"),
    rel("v5.4.1", "2026-10-29T00:00:00Z", "## 5.4.1"),
]


def entry(**kw):
    return {
        "name": "noctalia",
        "repo": "noctalia-dev/noctalia",
        "source": "star-list",
        "config": None,
        "reference": [],
        "prompt": "",
        **kw,
    }


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """No test reads the real ~/.config/personal-os-setup/settings.yaml or writes the real state folder."""
    monkeypatch.setenv("POS_SETTINGS", str(tmp_path / "settings.yaml"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


# --- versions and URLs ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        ("v5.6.0", (5, 6)),
        ("5.6.0-1.1", (5, 6)),
        ("1:0.42.0-3.1", (0, 42)),
        ("26.08.04", (26, 8, 4)),
        ("5.13.0.r4.g4f64806-1", (5, 13)),
        ("tip", None),
        (None, None),
    ],
)
def test_version_key(raw, key):
    assert version_key(raw) == key


@pytest.mark.parametrize(
    ("value", "repo"),
    [
        ("https://github.com/hyprwm/Hyprland", "hyprwm/Hyprland"),
        ("hyprwm/Hyprland", "hyprwm/Hyprland"),
        ("https://gitlab.com/coolercontrol/coolercontrol", None),
    ],
)
def test_parse_repo(value, repo):
    assert github.parse_repo(value) == repo


# --- watchlist -----------------------------------------------------------------------------------------

YAML = f"""\
star_lists: [{LIST}]
defaults:
  prompt: Flag breaking changes first.
packages:
  hyprwm/Hyprland:
    config: [dot_config/hypr/]
    reference: example/hyprland.lua
    prompt: Lua config.
  Viren070/AIOStreams: {{tags: "^v"}}
  glzr-io/glazewm: {{package: {{winget: glzr-io.glazewm}}}}
not_on_github:
  ghostty: {{notes: https://ghostty.org/docs, package: ghostty}}
"""


def test_parse_watchlist():
    wl = watchlist.parse(YAML, "/repo/config/release-watch.yaml")
    hypr = wl.apps["hyprwm/hyprland"]
    assert hypr["config"] == ["dot_config/hypr/"] and hypr["reference"] == ["example/hyprland.lua"]
    assert (
        hypr["name"] == "hyprland"
        and hypr["source"] == "watchlist"
        and hypr["prompt"] == "Lua config."
    )
    assert wl.apps["viren070/aiostreams"]["config"] is None  # None = find the folder automatically
    assert wl.links["ghostty"]["notes"] == "https://ghostty.org/docs"
    assert wl.defaults_prompt == "Flag breaking changes first."
    assert Path(wl.config_location("dot_config/hypr")) == Path(
        "/repo/config/chezmoi/dot_config/hypr"
    )


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ("packages:\n  justaname: {}\n", "GitHub repos"),
        ("packages:\n  a/b: {typo: 1}\n", "unknown key"),
        ("packages:\n  a/b: {package: {dnf: x}}\n", "package managers"),
        ("packages:\n  a/b: {tags: '['}\n", "valid regex"),
        ("packages:\n  a/b: {reference: {x: 1}}\n", "list of paths"),
        ("not_on_github:\n  x: {package: x}\n", "`notes`"),
        ("star_lists: [follow-for-releases]\n", "star-list URL"),
    ],
)
def test_watchlist_rejects(bad, message):
    with pytest.raises(ReviewError, match=message):
        watchlist.parse(bad, "w.yaml")


def test_star_list_merge_keeps_yaml_exceptions_and_dedupes_names():
    wl = watchlist.parse(YAML, "w.yaml")
    added = watchlist.merge_star_lists(
        wl, lambda url: ["hyprwm/hyprland", "other/hyprland", "NousResearch/hermes-agent"]
    )
    assert added == ["other/hyprland", "NousResearch/hermes-agent"]
    assert wl.apps["hyprwm/hyprland"]["source"] == "star-list"  # starred + exceptions from the YAML
    assert wl.apps["hyprwm/hyprland"]["config"] == ["dot_config/hypr/"]
    assert wl.apps["other/hyprland"]["name"] == "other-hyprland"  # same short name: owner-repo


def test_star_list_falls_back_to_cache_then_warns():
    wl = watchlist.parse(YAML, "w.yaml")
    watchlist.merge_star_lists(wl, lambda url: ["a/cached"])

    def boom(url):
        raise ReviewError("HTTP 504")

    wl2 = watchlist.parse(YAML, "w.yaml")
    watchlist.merge_star_lists(wl2, boom)
    assert "a/cached" in wl2.apps and "using the copy from" in wl2.warnings[0]

    watchlist._cache_file().unlink()
    wl3 = watchlist.parse(YAML, "w.yaml")
    watchlist.merge_star_lists(wl3, boom)
    assert "a/cached" not in wl3.apps and "no cached copy" in wl3.warnings[0]


def test_config_location_expands_variables(monkeypatch):
    wl = watchlist.parse(YAML, "/repo/config/release-watch.yaml")
    monkeypatch.setenv("HERMES_HOME", "/box")
    assert Path(wl.config_location("$HERMES_HOME/config.yaml")) == Path("/box/config.yaml")
    monkeypatch.delenv("HERMES_HOME")
    unset = Path(wl.config_location("$HERMES_HOME/config.yaml"))
    assert unset == Path("$HERMES_HOME/config.yaml")


def test_locate(tmp_path, monkeypatch):
    monkeypatch.delenv("RELEASE_WATCH", raising=False)
    target = tmp_path / watchlist.IN_REPO
    target.parent.mkdir(parents=True)
    target.write_text("{}\n")
    assert watchlist.locate(cwd=tmp_path / "src") == str(target)
    with pytest.raises(ReviewError, match="no watchlist"):
        watchlist.locate(cwd=tmp_path.parent)


def test_repo_watchlist_is_valid_and_its_config_paths_exist():
    wl = watchlist.load(str(repo_root / watchlist.IN_REPO))
    assert wl.apps and wl.star_lists
    for e in wl.entries():
        for rel_path in e["config"] or []:
            if rel_path.startswith(("/", "~/", "$")):
                continue  # box-local file: may not exist where the tests run
            assert Path(wl.config_location(rel_path)).exists(), (
                f"{e['name']}: {rel_path} does not exist"
            )


# --- settings ------------------------------------------------------------------------------------------


def test_settings_defaults_and_file(tmp_path, monkeypatch):
    assert settings.state_dir("x") == tmp_path / "state/personal-os-setup/x"
    assert settings.shared_records_dir() is None
    (tmp_path / "settings.yaml").write_text(
        "paths:\n  state: ~/st  # local\n  shared_records: /v/records\n"
    )
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Path.expanduser reads this on Windows
    assert settings.state_dir("x") == tmp_path / "st/x"
    assert settings.shared_records_dir() == Path("/v/records")


def test_settings_minimal_reader_matches_yaml():
    text = "paths:\n  state: '~/a'   # c\n  shared_records: /b\nwatchtower:\n  config: ~/w\n"
    assert settings._minimal_yaml(text) == {
        "paths": {"state": "~/a", "shared_records": "/b"},
        "watchtower": {"config": "~/w"},
    }


# --- inventory -----------------------------------------------------------------------------------------

PACMAN = """\
Name            : noctalia
Version         : 5.6.0-1.1
URL             : https://github.com/noctalia-dev/noctalia
Depends On      : qt6-base

Name            : hyprland-debug
Version         : 0.57.2-1
URL             : https://github.com/hyprwm/Hyprland

Name            : hyprland
Version         : 0.57.2-1.1
URL             : https://github.com/hyprwm/Hyprland

Name            : zed
Version         : 1.29.3-2
URL             : https://zed.dev
"""


def test_parsers():
    pkgs = inventory.parse_pacman(PACMAN)
    assert [(p.name, p.version, p.repo) for p in pkgs][:2] == [
        ("noctalia", "5.6.0-1.1", "noctalia-dev/noctalia"),
        ("hyprland-debug", "0.57.2-1", "hyprwm/hyprland"),
    ]
    dpkg = "mpv\t1:0.37.0-1\thttps://mpv.io\tii \nold\t1.0\t\trc \n"
    assert [(p.name, p.version) for p in inventory.parse_dpkg(dpkg)] == [("mpv", "1:0.37.0-1")]
    brew = {
        "formulae": [
            {
                "name": "chezmoi",
                "homepage": "https://chezmoi.io",
                "installed": [{"version": "2.74.2"}],
            }
        ],
        "casks": [
            {"token": "ghostty", "homepage": "https://ghostty.org", "installed": "1.4.0"},
            {"token": "gone", "installed": None},
        ],
    }
    assert [(p.manager, p.name, p.version) for p in inventory.parse_brew(json.dumps(brew))] == [
        ("brew", "chezmoi", "2.74.2"),
        ("cask", "ghostty", "1.4.0"),
    ]
    npm = {
        "dependencies": {
            "@anthropic-ai/claude-code": {
                "version": "2.1.331",
                "repository": {"url": "git+https://github.com/anthropics/claude-code.git"},
            }
        }
    }
    assert inventory.parse_npm(json.dumps(npm))[0].repo == "anthropics/claude-code"
    table = (
        "Name  Id                 Version Source\n----\nZed   ZedIndustries.Zed  1.30.2  winget\n"
    )
    assert inventory.parse_winget(table, "ZedIndustries.Zed") == "1.30.2"


def test_find_by_url_then_name_then_explicit():
    inv = inventory.Inventory(inventory.parse_pacman(PACMAN))
    assert inv.find("noctalia-dev/noctalia").name == "noctalia"
    assert (
        inv.find("hyprwm/Hyprland").name == "hyprland"
    )  # several URL matches: the one named like the repo
    assert inv.find("zed-industries/zed").name == "zed"  # URL is zed.dev: found by name
    assert inv.find("someone/unknown") is None
    assert inv.find("x/y", package="zed").name == "zed"
    assert inv.find("x/y", package={"pacman": "nope", "brew": "zed"}) is None  # manager must match


# --- ranges --------------------------------------------------------------------------------------------


def test_select_and_since():
    assert [r["tag"] for r in review.select(RELEASES, None)] == ["v5.6.0"]
    assert [r["tag"] for r in review.select(RELEASES, version_key("5.4.1-1"))] == [
        "v5.6.0",
        "v5.5.0",
    ]
    now = datetime(2026, 11, 25, tzinfo=UTC)
    assert [r["tag"] for r in review.since(RELEASES, 14, now)] == ["v5.6.0", "v5.5.0"]


def test_select_by_publish_time_when_tag_scheme_changed():
    rels = [
        rel("v0.23.5", "2026-11-28T00:00:00Z"),
        rel("v0.23.4", "2026-11-25T00:00:00Z"),
        rel("v2026.9.24", "2026-09-24T00:00:00Z"),
    ]
    assert [r["tag"] for r in review.select(rels, version_key("v2026.9.24"))] == [
        "v0.23.5",
        "v0.23.4",
    ]


def test_assess_installed_to_latest():
    pkg = inventory.Pkg("pacman", "noctalia", "5.5.0-1")
    row, _ = review.assess(entry(), pkg, fetch=lambda *a: RELEASES)
    assert row["latest"] == "v5.6.0" and [r["tag"] for r in row["releases"]] == ["v5.6.0"]
    row, _ = review.assess(entry(), pkg, previous="5.4.1-1", fetch=lambda *a: RELEASES)
    assert [r["tag"] for r in row["releases"]] == [
        "v5.6.0",
        "v5.5.0",
    ]  # upgraded recently: from the old version
    row, _ = review.assess(
        entry(), inventory.Pkg("pacman", "noctalia", "5.6.0-1"), fetch=lambda *a: RELEASES
    )
    assert row["releases"] == []


def test_assess_not_installed_and_errors():
    row, _ = review.assess(entry(), None, fetch=lambda *a: RELEASES)
    assert [r["tag"] for r in row["releases"]] == ["v5.6.0"]  # nothing installed: newest only

    def boom(*a):
        raise ReviewError("HTTP 500")

    assert review.assess(entry(), None, fetch=boom)[0]["error"] == "HTTP 500"
    assert "prereleases" in review.assess(entry(), None, fetch=lambda *a: [])[0]["error"]


def test_recent_upgrades(tmp_path):
    log = tmp_path / "pacman.log"
    log.write_text(
        "[2026-11-01T10:00:00+0100] [ALPM] upgraded noctalia (5.4.0-1 -> 5.4.1-1)\n"
        "[2026-11-22T12:25:11+0100] [ALPM] upgraded noctalia (5.5.0-1.1 -> 5.6.0-1.1)\n"
        "[2026-11-23T12:25:11+0100] [ALPM] upgraded noctalia (5.6.0-1.1 -> 5.6.0-2)\n"
        "[2026-11-23T12:25:11+0100] [ALPM] installed foo (1.0-1)\n"
    )
    got = review.recent_upgrades(14, log, now=datetime(2026, 11, 29, tzinfo=UTC))
    assert got == {"noctalia": "5.5.0-1.1"}  # oldest "from" inside the window
    assert review.recent_upgrades(14, tmp_path / "missing.log") == {}


# --- notes ---------------------------------------------------------------------------------------------


def test_notes_range_references_and_bodies():
    calls = []

    def diff(repo, path, old, new):
        calls.append((path, old, new))
        return "+font_scale = 1.0"

    e = entry(reference=["example.toml", "docs/config.md"])
    text = review.notes_text(e, RELEASES, floor=version_key("5.4.1"), diff=diff)
    assert calls == [("example.toml", "v5.4.1", "v5.6.0"), ("docs/config.md", "v5.4.1", "v5.6.0")]
    assert "releases to read: v5.5.0, v5.6.0" in text and text.index("## v5.5.0") < text.index(
        "## v5.6.0"
    )
    assert "+font_scale = 1.0" in text


def test_notes_budget_goes_to_newest():
    rels = [
        rel("v3", "2026-03-01T00:00:00Z", "C" * 50),
        rel("v2", "2026-02-01T00:00:00Z", "B" * 50),
        rel("v1", "2026-01-01T00:00:00Z", "A" * 50),
    ]
    text = review.notes_text(entry(), rels, floor=version_key("v1"), max_chars=60)
    assert "C" * 50 in text and "B" * 10 in text and "B" * 11 not in text


def test_notes_link_only_entry():
    assert "read https://ghostty.org/docs by hand" in review.notes_text(
        {"name": "ghostty", "notes": "https://ghostty.org/docs"}, []
    )


# --- config context ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rel_path", "target"),
    [
        ("dot_config/hypr/binds.lua", "~/.config/hypr/binds.lua"),
        ("private_dot_ssh/config.tmpl", "~/.ssh/config"),
        ("dot_config/hypr/executable_hdr-toggle.sh", "~/.config/hypr/hdr-toggle.sh"),
        ("dot_zshrc", "~/.zshrc"),
    ],
)
def test_describe_targets(rel_path, target):
    assert context.describe(rel_path)[0] == target


def test_describe_scripts():
    assert (
        context.describe("dot_config/noctalia/run_onchange_after_x.sh.tmpl")[0]
        == "script (on change)"
    )


def test_find_folders_and_render(tmp_path):
    root = tmp_path / "chezmoi"
    (root / "dot_config/OpenRGB").mkdir(parents=True)
    (root / "dot_config/hypr/__pycache__").mkdir(parents=True)
    (root / "dot_config/hypr/hyprland.lua").write_text("x = 1\n")
    (root / "dot_config/hypr/__pycache__/junk.pyc").write_bytes(b"\0\1")
    (root / "dot_config/hypr/big.lua").write_text("y" * 50)
    (root / "dot_config/hypr/img.png").write_bytes(b"\x89PNG\0\0")
    assert context.find_folders(root, ["openrgb"]) == ["dot_config/OpenRGB/"]
    text = context.render(root, ["dot_config/hypr/"], file_cap=20, app_cap=1000)
    assert "→ ~/.config/hypr/hyprland.lua" in text and "x = 1" in text
    assert "cut: 30 more characters" in text and "(binary," in text and "junk" not in text


# --- CLI -----------------------------------------------------------------------------------------------


def run_cli(*args, **env):
    return subprocess.run(
        [sys.executable, str(scripts / "release_review.py"), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**__import__("os").environ, **env},
    )


def test_cli_usage_errors_exit_3(tmp_path):
    assert run_cli("notes").returncode == 3
    assert run_cli("bogus").returncode == 3
    out = run_cli("status", "--watchlist", str(tmp_path / "nope.yaml"))
    assert out.returncode == 3 and "no such file" in out.stderr


def test_cli_context_offline(tmp_path):
    out = run_cli(
        "context",
        "hyprland",
        "--no-stars",
        "--no-installed",
        "--watchlist",
        str(repo_root / watchlist.IN_REPO),
    )
    assert out.returncode == 0, out.stderr
    assert "## Preferences" in out.stdout and "→ ~/.config/hypr/hyprland.lua" in out.stdout


def test_context_reads_absolute_config_and_skips_missing(tmp_path):
    from release_lib import context

    f = tmp_path / "c.yaml"
    f.write_text("model: x\n")
    out = context.render(str(tmp_path), [str(f), str(tmp_path / "nope.yaml")])
    assert (
        "c.yaml" in out and "model: x" in out and "nope" not in out
    )  # path separators differ on Windows
