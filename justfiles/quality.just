# Quality: git hooks, lint and format.

# Install the git hooks once after install-dev
[group('quality')]
pre-commit-install:
    @echo "{{ YELLOW }}=========> Installing pre-commit...{{ NC }}"
    uv run --no-sync prek install --hook-type pre-commit --hook-type commit-msg

# Used by install-dev: install the Git hooks in a real checkout only (not in CI or Docker)
[private]
_pre-commit-install-auto:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -z "${CI:-}" ] && git rev-parse --git-dir >/dev/null 2>&1; then
        just pre-commit-install || echo "{{ YELLOW }}Git hooks not installed (see the error above); fix it, then run: just pre-commit-install{{ NC }}"
    fi

# Warn when the Git hooks are not installed (non-fatal; skipped in CI)
[group('quality')]
pre-commit-status:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -z "${CI:-}" ] && git rev-parse --git-dir >/dev/null 2>&1; then
        hooks=$(git rev-parse --git-path hooks)
        if [ -f "$hooks/pre-commit" ] && [ -f "$hooks/commit-msg" ]; then
            echo "{{ GREEN }}Git hooks installed.{{ NC }}"
        else
            echo "{{ YELLOW }}WARNING: Git hooks are not installed, so commits and commit messages go unchecked. Run: just pre-commit-install{{ NC }}"
        fi
    fi

# Run checks using the prepared development environment
[group('quality')]
[positional-arguments]
pre-commit *args='--all-files':
    @echo "{{ CYAN }}=========> pre-commit...{{ NC }}"
    uv run --no-sync prek run "$@"
    @echo "{{ GREEN }}pre-commit complete{{ NC }}"

# Lint code with Ruff
[group('quality')]
lint:
    @echo "{{ CYAN }}=========> lint...{{ NC }}"
    @uv run --no-sync ruff check .
    @echo "{{ GREEN }}lint complete{{ NC }}"

# Format explicitly selected changed paths with Ruff
[group('quality')]
[unix]
[positional-arguments]
format +paths:
    uv run --no-sync python scripts/format_paths.py "$@"

# Format explicitly selected changed paths with Ruff
[group('quality')]
[windows]
[script("powershell.exe", "-NoLogo", "-NoProfile", "-File")]
[extension(".ps1")]
[positional-arguments]
format +paths:
    $ErrorActionPreference = 'Stop'
    uv run --no-sync python scripts/format_paths.py @args
    exit $LASTEXITCODE
