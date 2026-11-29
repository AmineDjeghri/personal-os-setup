"""release-review: offline tests of the watchlist, version ranges, notes, state and `mark`.

Every network and package-manager call is replaced by a fixture: nothing is fetched or queried.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

repo_root = Path(__file__).resolve().parents[2]
scripts = (
    repo_root / "src/personal_os_setup/config/chezmoi/dot_claude/skills/release-review/scripts"
)
sys.path.insert(0, str(scripts))

from release_lib import github, inventory, review, watchlist  # noqa: E402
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


# newest first, as github.releases returns them
RELEASES = [
    rel("v5.6.0", "2026-11-20T00:00:00Z", "## 5.6.0\nfont_scale"),
    rel("v5.5.0", "2026-11-12T00:00:00Z", "## 5.5.0"),
    rel("v5.4.1", "2026-10-29T00:00:00Z", "## 5.4.1"),
]


def entry(**kw):
    return {
        "name": "noctalia",
        "repo": "noctalia-dev/noctalia",
        "config": [],
        "source": "watchlist",
        **kw,
    }


# --- versions ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        ("v5.6.0", (5, 6)),
        ("5.6.0-1.1", (5, 6)),  # pacman pkgrel dropped
        ("1:0.42.0-3.1", (0, 42)),  # pacman epoch dropped
        ("26.08.04", (26, 8, 4)),
        ("arch-7.3.6-1", (7, 3, 6)),
        ("tip", None),
        (None, None),
    ],
)
def test_version_key(raw, key):
    assert version_key(raw) == key


def test_version_key_trailing_zero_equal():
    assert version_key("v1.2") == version_key("1.2.0")


# --- repo / list URLs ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "repo"),
    [
        ("https://github.com/hyprwm/Hyprland", "hyprwm/Hyprland"),
        ("https://github.com/hyprwm/Hyprland.git", "hyprwm/Hyprland"),
        ("hyprwm/Hyprland", "hyprwm/Hyprland"),
        ("https://gitlab.com/coolercontrol/coolercontrol", None),
    ],
)
def test_parse_repo(value, repo):
    assert github.parse_repo(value) == repo


def test_star_list_needs_full_url():
    assert github.parse_list_url(LIST) == ("someone", "follow-for-releases")
    with pytest.raises(ReviewError, match="star-list URL"):
        github.parse_list_url("follow-for-releases")


# --- watchlist -----------------------------------------------------------------------------------

YAML = f"""\
# comment kept by mark
config_root: chezmoi
star_lists:
  - {LIST}
packages:
  noctalia:
    repo: https://github.com/noctalia-dev/noctalia
    package: noctalia
    config: [dot_config/noctalia/config.toml]
  hyprland:
    repo: https://github.com/hyprwm/Hyprland  # inline comment
    reviewed: "v0.55.0"
    config: [dot_config/hypr/]

  ghostty:
    notes: https://ghostty.org/docs/install/release-notes
"""


def test_parse_watchlist():
    wl = watchlist.parse(YAML, "/repo/config/release-watch.yaml")
    assert wl.entries["noctalia"]["repo"] == "noctalia-dev/noctalia"
    assert wl.entries["hyprland"]["reviewed"] == "v0.55.0"
    assert wl.star_lists == [LIST]
    assert wl.config_location("dot_config/hypr/") == "/repo/config/chezmoi/dot_config/hypr"


def test_remote_watchlist_config_is_a_url():
    wl = watchlist.parse(
        YAML, "https://raw.githubusercontent.com/o/r/main/src/x/config/release-watch.yaml"
    )
    assert (
        wl.config_location("dot_zshrc")
        == "https://raw.githubusercontent.com/o/r/main/src/x/config/chezmoi/dot_zshrc"
    )


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ("packages:\n  x:\n    repo: https://gitlab.com/a/b\n", "GitHub URL"),
        ("packages:\n  x:\n    package: x\n", "needs `repo`"),
        ("packages:\n  x:\n    repo: a/b\n    typo: 1\n", "unknown key"),
        ("packages:\n  x:\n    repo: a/b\n    package: {dnf: x}\n", "package managers"),
        ("packages:\n  x:\n    repo: a/b\n    tags: '['\n", "valid regex"),
        ("star_lists: [follow-for-releases]\npackages: {}\n", "star-list URL"),
    ],
)
def test_watchlist_rejects(bad, message):
    with pytest.raises(ReviewError, match=message):
        watchlist.parse(bad, "w.yaml")


def test_star_list_merge_skips_covered_repos_and_keeps_going_on_error():
    wl = watchlist.parse(YAML, "w.yaml")
    wl.star_lists.append("https://github.com/stars/someone/lists/broken")

    def fetch(url):
        if url.endswith("broken"):
            raise ReviewError("HTTP 504")
        return ["hyprwm/hyprland", "NousResearch/hermes-agent", "other/noctalia"]

    added, errors = watchlist.merge_star_lists(wl, fetch)
    assert added == [
        "hermes-agent",
        "other-noctalia",
    ]  # Hyprland already covered (case-insensitive)
    assert wl.entries["hermes-agent"]["source"] == "star-list"
    assert errors == ["HTTP 504"]


def test_locate_finds_the_repo_checkout(tmp_path, monkeypatch):
    monkeypatch.delenv("RELEASE_WATCH", raising=False)
    target = tmp_path / watchlist.IN_REPO
    target.parent.mkdir(parents=True)
    target.write_text("packages: {}\n")
    assert watchlist.locate(cwd=tmp_path / "src") == str(target)
    monkeypatch.setenv("RELEASE_WATCH", "https://example.org/w.yaml")
    assert watchlist.locate(cwd=tmp_path) == "https://example.org/w.yaml"


def test_locate_without_checkout_fails(tmp_path, monkeypatch):
    monkeypatch.delenv("RELEASE_WATCH", raising=False)
    with pytest.raises(ReviewError, match="no watchlist"):
        watchlist.locate(cwd=tmp_path)


# --- mark ----------------------------------------------------------------------------------------


def test_mark_inserts_and_keeps_comments():
    out = watchlist.set_reviewed(YAML, "noctalia", "v5.6.0")
    assert (
        '    config: [dot_config/noctalia/config.toml]\n    reviewed: "v5.6.0"\n  hyprland:' in out
    )
    assert out.count("\n") == YAML.count("\n") + 1
    assert "# comment kept by mark" in out and "# inline comment" in out
    assert watchlist.parse(out, "w.yaml").entries["noctalia"]["reviewed"] == "v5.6.0"


def test_mark_replaces_existing_value_before_blank_line():
    out = watchlist.set_reviewed(YAML, "hyprland", "v0.57.2")
    assert out.count("reviewed:") == 1
    assert '    reviewed: "v0.57.2"\n    config: [dot_config/hypr/]\n\n  ghostty:' in out


def test_mark_last_entry_without_newline():
    out = watchlist.set_reviewed(YAML.rstrip("\n"), "ghostty", "1.4.0")
    assert out.endswith('ghostty.org/docs/install/release-notes\n    reviewed: "1.4.0"\n')


def test_mark_unknown_or_inline_entry():
    with pytest.raises(ReviewError, match="no block-style entry"):
        watchlist.set_reviewed(YAML, "zed", "v1")
    with pytest.raises(ReviewError, match="no block-style entry"):
        watchlist.set_reviewed("packages:\n  zed: {repo: a/b}\n", "zed", "v1")


def test_mark_ignores_a_nested_key_with_the_entry_name():
    text = (
        "packages:\n  pacman:\n    repo: a/b\n  noctalia:\n    package:\n      pacman: noctalia\n"
    )
    out = watchlist.set_reviewed(text, "pacman", "v2")
    assert out == text.replace("    repo: a/b\n", '    repo: a/b\n    reviewed: "v2"\n')


# --- ranges --------------------------------------------------------------------------------------


def test_select_without_floor_is_newest_only():
    assert [r["tag"] for r in review.select(RELEASES, None)] == ["v5.6.0"]
    assert [r["tag"] for r in review.select(RELEASES, None, version_key("5.5.0-1"))] == ["v5.5.0"]


def test_select_between_reviewed_and_installed():
    assert [r["tag"] for r in review.select(RELEASES, version_key("v5.4.1"))] == [
        "v5.6.0",
        "v5.5.0",
    ]
    assert [
        r["tag"] for r in review.select(RELEASES, version_key("v5.4.1"), version_key("5.5.0"))
    ] == ["v5.5.0"]


def test_select_orders_by_publish_time_when_tag_scheme_changed():
    # hermes-agent moved from date tags to semver: the old v2026.* tag must not count as newer
    rels = [
        rel("v0.23.5", "2026-11-28T00:00:00Z"),
        rel("v0.23.4", "2026-11-25T00:00:00Z"),
        rel("v2026.9.24", "2026-09-24T00:00:00Z"),
    ]
    assert [r["tag"] for r in review.select(rels, version_key("v0.23.4"))] == ["v0.23.5"]
    assert [r["tag"] for r in review.select(rels, version_key("v2026.9.24"))] == [
        "v0.23.5",
        "v0.23.4",
    ]


def test_assess_splits_installed_from_not_yet_installed():
    row, _ = review.assess(
        entry(reviewed="v5.4.1", package="noctalia"),
        fetch=lambda *a: RELEASES,
        lookup=lambda spec: ("pacman", "5.5.0-1"),
    )
    assert row["latest"] == "v5.6.0"
    assert row["pending"] == ["v5.6.0", "v5.5.0"]
    assert row["available"] == ["v5.5.0"]
    assert row["installed"] == "5.5.0-1" and row["manager"] == "pacman"


def test_assess_notified_state_hides_what_was_told():
    row, _ = review.assess(
        entry(reviewed="v5.4.1"), use_installed=False, notified="v5.6.0", fetch=lambda *a: RELEASES
    )
    assert row["pending"] == []


def test_assess_records_errors_and_link_only_entries():
    def boom(*a):
        raise ReviewError("HTTP 500")

    row, _ = review.assess(entry(), use_installed=False, fetch=boom)
    assert row["error"] == "HTTP 500"
    row, _ = review.assess(entry(), use_installed=False, fetch=lambda *a: [])
    assert "prereleases" in row["error"]
    row, _ = review.assess(
        {"name": "ghostty", "notes": "https://ghostty.org", "config": []}, use_installed=False
    )
    assert row["error"] is None and row["notes"] == "https://ghostty.org"


# --- notes ---------------------------------------------------------------------------------------


def test_notes_text_has_range_config_diff_and_bodies():
    wl = watchlist.parse(YAML, "/repo/config/release-watch.yaml")
    e = entry(
        reviewed="v5.4.1", reference="example.toml", config=["dot_config/noctalia/config.toml"]
    )
    calls = []

    def diff(repo, path, old, new):
        calls.append((repo, path, old, new))
        return "+font_scale = 1.0"

    text = review.notes_text(e, wl, RELEASES, diff=diff)
    assert calls == [("noctalia-dev/noctalia", "example.toml", "v5.4.1", "v5.6.0")]
    assert "releases to read: v5.5.0, v5.6.0" in text
    assert "/repo/config/chezmoi/dot_config/noctalia/config.toml" in text
    assert text.index("## v5.5.0") < text.index("## v5.6.0")  # oldest first
    assert "+font_scale = 1.0" in text


def test_notes_budget_goes_to_newest_release():
    wl = watchlist.parse(YAML, "w.yaml")
    rels = [
        rel("v3", "2026-03-01T00:00:00Z", "C" * 50),
        rel("v2", "2026-02-01T00:00:00Z", "B" * 50),
        rel("v1", "2026-01-01T00:00:00Z", "A" * 50),
    ]
    text = review.notes_text(entry(reviewed="v1"), wl, rels, max_chars=60)
    assert "C" * 50 in text
    assert "B" * 10 in text and "B" * 11 not in text and "cut: open the link" in text


def test_reference_diff_unchanged_is_empty():
    files = {"v1": "a = 1\n", "v2": "a = 1\nb = 2\n"}
    assert "+b = 2" in review.reference_diff(
        "o/r", "x.toml", "v1", "v2", fetch=lambda r, t, p: files[t]
    )
    assert review.reference_diff("o/r", "x.toml", "v1", "v1", fetch=lambda r, t, p: files[t]) == ""
    assert (
        review.reference_diff("o/r", "x.toml", "v1", "v9", fetch=lambda r, t, p: files.get(t)) == ""
    )


# --- state ---------------------------------------------------------------------------------------


def test_state_round_trip(tmp_path):
    path = tmp_path / "deep/state.json"
    assert review.load_state(path) == {"notified": {}}
    review.save_state(path, {"notified": {"noctalia": "v5.6.0"}})
    assert review.load_state(path)["notified"] == {"noctalia": "v5.6.0"}
    assert json.loads(path.read_text())["updated"].endswith("Z")
    path.write_text("{oops")
    with pytest.raises(ReviewError, match="not JSON"):
        review.load_state(path)


# --- inventory -----------------------------------------------------------------------------------


def test_inventory_parsers():
    assert inventory.parse_pacman("noctalia 5.6.0-1.1\n") == "5.6.0-1.1"
    assert inventory.parse_brew("ghostty 1.3.0 1.4.0\n") == "1.4.0"
    table = (
        "Name  Id                 Version Source\n----\nZed   ZedIndustries.Zed  1.30.2  winget\n"
    )
    assert inventory.parse_winget(table, "ZedIndustries.Zed") == "1.30.2"
    assert (
        inventory.parse_npm(
            '{"dependencies": {"@anthropic-ai/claude-code": {"version": "2.1.331"}}}',
            "@anthropic-ai/claude-code",
        )
        == "2.1.331"
    )
    assert inventory.parse_pacman("") is None
    assert inventory.parse_apt("ii 1:0.37.0-1ubuntu1") == "1:0.37.0-1ubuntu1"
    assert inventory.parse_apt("rc 1:0.37.0-1ubuntu1") is None  # removed, config left behind
    assert inventory.parse_apt("") is None


def test_floor_is_the_later_release_by_publish_time():
    rels = [
        rel("v0.23.5", "2026-11-28T00:00:00Z"),
        rel("v0.23.4", "2026-11-25T00:00:00Z"),
        rel("v2026.9.24", "2026-09-24T00:00:00Z"),
    ]
    # reviewed on the old date tag, notified on the newer semver one: the later publish wins, not the bigger number
    assert review.floor_of(rels, "v2026.9.24", "v0.23.4") == version_key("v0.23.4")
    assert review.floor_of(rels, None, "v0.23.4") == version_key("v0.23.4")
    assert review.floor_of(rels, None, None) is None
    assert review.floor_of([], "v1.0", "v2.0") == version_key("v2.0")  # not listed: by version


def test_notes_start_after_what_was_notified():
    wl = watchlist.parse(YAML, "w.yaml")
    text = review.notes_text(entry(reviewed="v5.4.1"), wl, RELEASES, notified="v5.5.0")
    assert "releases to read: v5.6.0" in text and "## v5.5.0" not in text


def test_installed_tries_managers_in_order(monkeypatch):
    seen = []

    def query(manager, name):
        seen.append((manager, name))
        return "1.4.0" if manager == "cask" else None

    monkeypatch.setattr(inventory, "query", query)
    assert inventory.installed({"pacman": "ghostty", "cask": "ghostty"}, ["brew", "cask"]) == (
        "cask",
        "1.4.0",
    )
    assert seen == [("cask", "ghostty")]  # no brew name given: brew not queried
    assert inventory.installed(None) == (None, None)


# --- the real watchlist and the CLI --------------------------------------------------------------


def test_repo_watchlist_is_valid_and_its_config_paths_exist():
    path = repo_root / watchlist.IN_REPO
    wl = watchlist.load(str(path))
    assert wl.entries, "empty watchlist"
    for e in wl.entries.values():
        for rel_path in e["config"]:
            assert Path(wl.config_location(rel_path)).exists(), (
                f"{e['name']}: {rel_path} does not exist"
            )


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(scripts / "release_review.py"), *args], capture_output=True, text=True
    )


def test_cli_usage_errors_exit_3():
    assert run_cli("notes").returncode == 3
    assert run_cli("ack").returncode == 3
    assert run_cli("bogus").returncode == 3


def test_cli_ack_records_the_ledger_not_a_recount(tmp_path):
    ledger, state = tmp_path / "pending.json", tmp_path / "state.json"
    ledger.write_text('{"noctalia": "v5.6.0"}\n')
    out = run_cli("ack", "--state", str(state), "--from", str(ledger))
    assert out.returncode == 0, out.stderr
    assert json.loads(state.read_text())["notified"] == {"noctalia": "v5.6.0"}
    assert run_cli("ack", "--state", str(state)).returncode == 3  # --from is required
    assert (
        run_cli("ack", "--state", str(state), "--from", str(tmp_path / "none.json")).returncode == 3
    )


def test_cli_missing_watchlist_exits_3(tmp_path):
    out = run_cli("status", "--watchlist", str(tmp_path / "nope.yaml"))
    assert out.returncode == 3 and "no such file" in out.stderr
