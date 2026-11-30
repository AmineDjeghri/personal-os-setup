"""pre-install-audit: offline tests of `latest` (catalog lookups) and saved verdicts (records).

Every catalog call is replaced by a fixture; settings point at a temporary folder.
"""

import json
import sys
from pathlib import Path

import pytest

scripts = (
    Path(__file__).resolve().parents[2]
    / "src/personal_os_setup/config/chezmoi/dot_claude/skills/pre-install-audit/scripts"
)
sys.path.insert(0, str(scripts))

from audit_lib import aur, latest, records, settings, updates  # noqa: E402
from audit_lib.core import AuditError  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("POS_SETTINGS", str(tmp_path / "settings.yaml"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


# --- latest --------------------------------------------------------------------------------------------


def test_latest_aur(monkeypatch):
    monkeypatch.setattr(
        aur, "rpc_info", lambda names: {"vicinae-bin": {"Version": "0.31.0-1", "LastModified": 42}}
    )
    assert latest.lookup("aur", "vicinae-bin") == {
        "manager": "aur",
        "package": "vicinae-bin",
        "version": "0.31.0-1",
        "fingerprint": "aur-modified:42",
    }
    with pytest.raises(AuditError, match="not in the AUR"):
        latest.lookup("aur", "nope")


def test_latest_brew_cask_npm_winget(monkeypatch):
    docs = {
        "https://formulae.brew.sh/api/cask/ghostty.json": {"version": "1.4.0", "sha256": "abc"},
        "https://formulae.brew.sh/api/formula/chezmoi.json": {
            "versions": {"stable": "2.74.2"},
            "urls": {"stable": {"checksum": "def"}},
        },
        "https://formulae.brew.sh/api/cask/self-update.json": {
            "version": "latest",
            "sha256": "no_check",
        },
        "https://registry.npmjs.org/@anthropic-ai%2Fclaude-code": {
            "dist-tags": {"latest": "2.1.332"},
            "versions": {"2.1.332": {"dist": {"integrity": "sha512-x"}}},
        },
        "https://api.github.com/repos/microsoft/winget-pkgs/contents/manifests/z/ZedIndustries/Zed": [
            {"name": "1.29.3", "type": "dir"},
            {"name": "1.30.2", "type": "dir"},
            {"name": "fr", "type": "dir"},
        ],
    }
    monkeypatch.setattr(latest, "get_json_or_none", lambda url, **kw: docs.get(url))
    assert latest.lookup("cask", "ghostty")["fingerprint"] == "sha256:abc"
    assert latest.lookup("brew", "chezmoi") == {
        "manager": "brew",
        "package": "chezmoi",
        "version": "2.74.2",
        "fingerprint": "sha256:def",
    }
    assert (
        latest.lookup("cask", "self-update")["fingerprint"] is None
    )  # :no_check is not a fingerprint
    assert latest.lookup("npm", "@anthropic-ai/claude-code")["fingerprint"] == "sha512-x"
    assert latest.lookup("winget", "ZedIndustries.Zed")["version"] == "1.30.2"


def test_latest_refuses_official_repos_and_third_party_taps():
    with pytest.raises(AuditError, match="out of scope"):
        latest.lookup("pacman", "zed")
    with pytest.raises(AuditError, match="third-party tap"):
        latest.lookup("cask", "nikitabobko/tap/aerospace")


# --- records -------------------------------------------------------------------------------------------


def test_records_path_follows_settings(tmp_path):
    assert records.path() == tmp_path / "state/personal-os-setup/pre-install-audit/audits.jsonl"
    (tmp_path / "settings.yaml").write_text(f"paths:\n  shared_records: {tmp_path}/vault/records\n")
    assert records.path() == tmp_path / "vault/records/audits.jsonl"


def test_records_round_trip_and_matching(tmp_path):
    where = tmp_path / "audits.jsonl"
    assert records.find("aur", "x", "1.0", "fp", where=where) is None
    records.add("aur", "x", "1.0", "fp", "OK", where=where)
    assert records.find("aur", "x", "1.0", "fp", where=where)["verdict"] == "OK"
    assert (
        records.find("aur", "x", "1.0", "fp-changed", where=where) is None
    )  # PKGBUILD edited since
    assert records.find("aur", "x", "1.1", "fp", where=where) is None
    assert (
        records.find("aur", "x", "1.0", "fp", previous="0.9", where=where)["verdict"] == "OK"
    )  # full covers a diff


def test_diff_verdict_only_covers_the_same_diff(tmp_path):
    where = tmp_path / "audits.jsonl"
    records.add("aur", "x", "1.0", "fp", "OK", previous="0.9", where=where)
    assert records.find("aur", "x", "1.0", "fp", previous="0.9", where=where) is not None
    assert records.find("aur", "x", "1.0", "fp", previous="0.8", where=where) is None
    assert (
        records.find("aur", "x", "1.0", "fp", where=where) is None
    )  # a full audit is not covered by a diff


def test_records_skip_errors_and_bad_lines(tmp_path):
    where = tmp_path / "audits.jsonl"
    assert records.add("aur", "x", "1.0", None, "ERROR", where=where) is None
    records.add("winget", "Z.Z", "2", None, "REVIEW", where=where)
    where.write_text(where.read_text() + "{half a line\n" + json.dumps({"no": "fields"}) + "\n")
    assert [r["verdict"] for r in records.read(where)] == ["REVIEW"]
    assert records.find("winget", "Z.Z", "2", None, where=where)["verdict"] == "REVIEW"


def test_settings_copy_matches_release_review():
    other = scripts.parents[1] / "release-review/scripts/release_lib/settings.py"
    assert (scripts / "audit_lib/settings.py").read_text() == other.read_text()


# --- updates reuse saved verdicts ----------------------------------------------------------------------


class FakeManager:
    NAME = "AUR"
    audited = []

    @staticmethod
    def parse_pending(text):
        return [{"name": "x", "old": "0.9", "new": "1.0"}]

    @classmethod
    def audit_group(cls, g, tmp):
        cls.audited.append(g["base"])
        return ["note"], [], ["PKGBUILD"]

    @staticmethod
    def install_hint(items):
        return ""


def test_updates_saves_then_reuses_verdicts(monkeypatch):
    import io

    from audit_lib import report

    monkeypatch.setitem(updates.MANAGERS, "aur", FakeManager)
    monkeypatch.setattr(
        latest,
        "lookup",
        lambda m, n: {"manager": m, "package": n, "version": "1.0", "fingerprint": "fp"},
    )
    FakeManager.audited = []
    for _ in range(2):
        monkeypatch.setattr(sys, "stdin", io.StringIO("x 0.9 -> 1.0\n"))
        code, text = updates.run("aur", "-", True, report)
        assert code == 0 and json.loads(text)["verdict"] == "OK"
    assert FakeManager.audited == ["x"]  # the second run reused the saved verdict
    monkeypatch.setattr(sys, "stdin", io.StringIO("x 0.9 -> 1.0\n"))
    updates.run("aur", "-", True, report, force=True)
    assert FakeManager.audited == ["x", "x"]
    assert [r["from"] for r in records.read()] == ["0.9", "0.9"]
    assert settings.shared_records_dir() is None


# --- GitHub token --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "sent"),
    [
        ("https://api.github.com/repos/microsoft/winget-pkgs/contents/x", True),
        ("https://raw.githubusercontent.com/o/r/HEAD/x", False),
        ("https://aur.archlinux.org/rpc/v5/info", False),
        ("https://api.github.com.evil.example/x", False),
    ],
)
def test_token_only_sent_to_api_github(monkeypatch, url, sent):
    from audit_lib import core

    seen = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            return b"{}"

    def fake_urlopen(req, timeout):
        seen.update(req.headers)
        return Response()

    monkeypatch.setattr(core, "github_token", lambda: "secret-token")  # pragma: allowlist secret
    monkeypatch.setattr(core.urllib.request, "urlopen", fake_urlopen)
    core.get(url)
    assert ("Authorization" in seen) is sent
