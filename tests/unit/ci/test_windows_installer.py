"""Run the Windows bootstrap with fake Git/winget/uv/just commands and temporary paths."""

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

REPO = Path(__file__).resolve().parents[3]
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")
pytestmark = pytest.mark.skipif(POWERSHELL is None, reason="requires a PowerShell runtime")

HARNESS = r"""
$script:Fixture = $env:INSTALL_FIXTURE
$script:Scenario = $env:INSTALL_SCENARIO
$script:GitInstalled = $script:Scenario -notin @('no-git', 'git-install-failure')
$script:UvInstalled = $script:Scenario -ne 'no-uv'
$script:JustInstalled = $script:Scenario -notin @('no-just', 'no-just-winget', 'just-install-failure')
$global:LASTEXITCODE = 0

function Record-Command {
    param([string]$Name, [string[]]$Arguments)
    $record = @{ name = $Name; arguments = @($Arguments) } | ConvertTo-Json -Compress
    [System.IO.File]::AppendAllText(
        (Join-Path $script:Fixture 'calls.jsonl'), $record + [System.Environment]::NewLine
    )
}

function Get-Command {
    param([string]$Name, [string]$ErrorAction)
    switch ($Name) {
        'git' { if ($script:GitInstalled) { return [pscustomobject]@{ Source = 'Fixture-Git' } } }
        'winget' { return [pscustomobject]@{ Source = 'Fixture-Winget' } }
        'uv' { if ($script:UvInstalled) { return [pscustomobject]@{ Source = 'Fixture-Uv' } } }
        'just' { if ($script:JustInstalled) { return [pscustomobject]@{ Source = 'Fixture-Just' } } }
        'bash' { return [pscustomobject]@{ Source = 'Fixture-Bash' } }
        'chezmoi' { return [pscustomobject]@{ Source = 'Fixture-Chezmoi' } }
    }
    return $null
}

function Fixture-Git {
    Record-Command 'git' $args
    $global:LASTEXITCODE = 0
    if ($args[0] -eq 'rev-parse') {
        if ($args[1] -eq '--is-inside-work-tree') { return 'true' }
        if ($args[1] -eq '--show-toplevel') { return $script:Fixture }
    }
    if ($args[0] -eq 'pull') {
        if ($script:Scenario -eq 'pull-failure') { $global:LASTEXITCODE = 17 }
        return
    }
    throw "Unexpected Git command: $args"
}

function Fixture-Winget {
    Record-Command 'winget' $args
    $global:LASTEXITCODE = 0
    if ($args -contains 'Casey.Just') {
        $script:JustInstalled = $true
    } elseif ($args -contains 'Git.Git') {
        if ($script:Scenario -eq 'git-install-failure') {
            $global:LASTEXITCODE = 23
        } else {
            $script:GitInstalled = $true
        }
    } else {
        throw "Unexpected installation: $args"
    }
}

function Invoke-RestMethod {
    Record-Command 'irm' $args
    return 'fixture-uv-installer'
}

function Invoke-Expression {
    param([Parameter(ValueFromPipeline=$true)][string]$Command)
    Record-Command 'iex' @($Command)
    $script:UvInstalled = $true
}

function Fixture-Uv {
    Record-Command 'uv' $args
    $global:LASTEXITCODE = 0
    if ($args[0] -eq 'tool' -and $args[1] -eq 'install') {
        if ($script:Scenario -in @('no-just-winget', 'just-install-failure')) {
            $global:LASTEXITCODE = 5
        } else {
            $script:JustInstalled = $true
        }
    }
}

function Fixture-Just {
    Record-Command 'just' $args
    $global:LASTEXITCODE = 0
    if ($args -contains 'install-prod' -and $script:Scenario -eq 'install-failure') {
        $global:LASTEXITCODE = 23
    }
    if ($args -contains 'run' -and $script:Scenario -eq 'run-failure') {
        $global:LASTEXITCODE = 29
    }
}

. $env:INSTALL_SCRIPT
"""


def run_bootstrap(tmp_path, scenario, **env):
    root = tmp_path / "personal-os-setup"
    root.mkdir()
    log = root / "calls.jsonl"
    log.write_text("")
    harness = tmp_path / "harness.ps1"
    harness.write_text(HARNESS, encoding="utf-8")
    result = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(harness)],
        cwd=root,
        env=dict(
            os.environ,
            INSTALL_FIXTURE=str(root),
            INSTALL_SCRIPT=str(REPO / "install_windows.ps1"),
            INSTALL_SCENARIO=scenario,
            **env,
        ),
        capture_output=True,
        text=True,
        timeout=20,
    )
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8-sig").splitlines()]
    return result, calls


@pytest.mark.parametrize(
    ("scenario", "targets", "code"),
    [
        ("existing-git", ["install-prod", "run"], None),
        ("no-git", ["install-prod", "run"], None),
        ("no-uv", ["install-prod", "run"], None),
        ("no-just", ["install-prod", "run"], None),
        ("no-just-winget", ["install-prod", "run"], None),
        ("git-install-failure", [], "23"),
        ("pull-failure", [], "17"),
        ("install-failure", ["install-prod"], "23"),
        ("run-failure", ["install-prod", "run"], "29"),
    ],
)
def test_bootstrap_never_continues_after_critical_command_failure(
    tmp_path, scenario, targets, code
):
    result, calls = run_bootstrap(tmp_path, scenario)
    assert [call["arguments"][-1] for call in calls if call["name"] == "just"] == targets
    if code:
        assert result.returncode != 0
        assert code in result.stderr, result.stdout + result.stderr
        assert "Done" not in result.stdout
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert "Done" in result.stdout
    if scenario == "no-uv":
        assert [call["name"] for call in calls if call["name"] in ("irm", "iex", "uv")][:2] == [
            "irm",
            "iex",
        ]
    if scenario == "no-just":
        assert ["tool", "install", "rust-just==1.59.0"] in [
            call["arguments"] for call in calls if call["name"] == "uv"
        ]
    if scenario == "no-just-winget":
        assert any(call["name"] == "winget" and "Casey.Just" in call["arguments"] for call in calls)
    if scenario == "no-git":
        assert calls[0]["name"] == "winget" and "Git.Git" in calls[0]["arguments"]


def test_skip_run_stops_after_installation(tmp_path):
    result, calls = run_bootstrap(tmp_path, "existing-git", PERSONAL_OS_SETUP_SKIP_RUN="1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert [call["arguments"][-1] for call in calls if call["name"] == "just"] == ["install-prod"]
    assert "Done" not in result.stdout
