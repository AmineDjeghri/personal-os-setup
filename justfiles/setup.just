# Setup: install uv and the project dependencies.

# Install uv only when missing
[group('setup')]
[unix]
install-uv:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "{{ YELLOW }}=========> installing uv {{ NC }}"
    if command -v uv >/dev/null 2>&1; then
        echo "{{ GREEN }}uv exists at $(command -v uv) {{ NC }}"
    else
        echo "{{ YELLOW }}Installing uv{{ NC }}"
        curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" sh
    fi

# Install uv only when missing
[group('setup')]
[windows]
install-uv:
    $ErrorActionPreference = 'Stop'; $uv = Get-Command uv -ErrorAction SilentlyContinue; if ($uv) { Write-Host 'uv exists at' $uv.Source -ForegroundColor Green } else { Write-Host 'Installing uv' -ForegroundColor Yellow; irm https://astral.sh/uv/install.ps1 | iex }

# Explicitly update an existing uv installation
[group('setup')]
update-uv:
    uv self update

# Install quality and docs tools without application dependencies
[group('setup')]
install-tools:
    uv sync --locked --only-group dev --only-group docs

# Install release tools without application dependencies
[group('setup')]
install-release:
    uv sync --locked --only-group dev

# Install all dev dependencies
[group('setup')]
install-dev:
    @echo "{{ YELLOW }}=========> Installing dependencies... Development dependencies (dev & docs) will be installed by install-dev.{{ NC }}"
    uv sync --locked --all-groups
    @just _pre-commit-install-auto
    @echo "{{ GREEN }}Dependencies installed.{{ NC }}"

# Install prod dependencies only (installs uv first when missing)
[group('setup')]
install-prod: install-uv
    @echo "{{ YELLOW }}=========> Installing dependencies (PROD)...{{ NC }}"
    uv sync
    @echo "{{ GREEN }}Dependencies installed.{{ NC }}"
