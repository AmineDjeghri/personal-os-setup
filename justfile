set shell := ["bash", "-cu"]
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
set dotenv-load

# Colors (just built-in constants; they work on every shell, including PowerShell)
NC := NORMAL

# uv installs to ~/.local/bin; keep it reachable even when the shell profile does not list it.
export PATH := if os_family() == "windows" { env('PATH') } else { env('PATH') + ":" + home_directory() + "/.local/bin" }

# ============================================================================
# Help
# ============================================================================

# List the available recipes (default recipe)
[group('help')]
default:
    @just --list

alias help := default

# Show the available recipes, then report completion
[group('help')]
all: default
    @echo "{{ GREEN }}all complete{{ NC }}"

# ============================================================================
# Setup
# ============================================================================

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

# ============================================================================
# Check format
# ============================================================================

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
    @echo "{{ YELLOW }}=========> Running pre-commit...{{ NC }}"
    uv run --no-sync prek run "$@"

# Lint code with Ruff
[group('quality')]
lint:
    @echo "Linting code..."
    @uv run --no-sync ruff check .

# Format code with Ruff
[group('quality')]
format:
    @echo "Formatting code..."
    @uv run --no-sync ruff format .

# Build strict documentation without starting a server
[group('docs')]
docs-build:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "{{ YELLOW }}=========> Building documentation (strict)...{{ NC }}"
    site=$(mktemp -d)
    trap 'rm -rf "$site"' EXIT
    uv run --no-sync properdocs build -f properdocs.yml --strict --site-dir "$site"

# Run all static/docs hooks and self-contained software checks
[group('test')]
check:
    @just pre-commit-status
    @just pre-commit
    @just test-all
    @just docs-build
    @echo "{{ YELLOW }}=========> All quality gates passed.{{ NC }}"

# ============================================================================
# Run
# ============================================================================

# Run the Application
[group('run')]
run:
    @echo "Starting server..."
    @uv run python src/personal_os_setup/frontend/main.py

# ============================================================================
# Tests
# Self-contained checks are safe locally. OS integration is an explicit, separate recipe.
# ============================================================================

# Full gates reject diagnostic options instead of reporting partial execution as validation.
[positional-arguments]
[private]
_require-full-tests recipe args='':
    #!/usr/bin/env bash
    extra="${2:-} ${PYTEST_ADDOPTS:-}"
    if [ -n "${extra//[[:space:]]/}" ]; then
        echo "$1 requires complete execution; use test-local -k ... for focused or collection-only runs" >&2
        exit 1
    fi

# Build and verify artifacts, then smoke-check the installed wheel
[group('test')]
test-installation: build-package
    @just test-wheel

# Install the existing verified wheel in isolation and load its entry point without starting the app
[group('test')]
test-wheel:
    #!/usr/bin/env bash
    set -euo pipefail
    wheel=$(uv run --no-sync python scripts/check_artifacts.py --wheel)
    version=$(uv run --no-sync python scripts/check_artifacts.py --version)
    uv run --isolated --no-project --with "$wheel" python scripts/check_installation.py "$version"

# Run unit and isolated skills tests (4 workers by default; empty collection fails)
[group('test')]
[positional-arguments]
test-local workers='4' *args:
    #!/usr/bin/env bash
    workers="$1"; shift
    # `just test-local -k foo`: the first word is a pytest option, not a worker count
    if ! [[ "$workers" =~ ^([0-9]+|auto|logical)$ ]]; then set -- "$workers" "$@"; workers=4; fi
    uv run --no-sync python -m pytest tests/unit tests/skills --numprocesses="$workers" "$@"

# Run safe local suites and the built-wheel smoke; OS integration remains separate
[group('test')]
test-all *args: (_require-full-tests "test-all" args)
    #!/usr/bin/env bash
    set -euo pipefail
    if [ "${TEST_COVERAGE:-}" = 1 ]; then
        just test-local --cov=personal_os_setup --cov=scripts --cov-report=term-missing --cov-report=xml:reports/coverage.xml
    else
        just test-local
    fi
    just test-installation

# Coverage reuses test-all, without running the same suites twice in CI.
# Run safe checks and report coverage separately from OS integration completeness
[group('test')]
test-coverage *args: (_require-full-tests "test-coverage" args)
    @TEST_COVERAGE=1 just test-all

# Serial: real package managers cannot safely share state across parallel tests.
# The reporting plugin allows other platforms' skips, but requires complete execution.
# CI/disposable hosts only: Linux/macOS mutate packages; Windows checks are read-only
[group('test')]
test-integration *args: (_require-full-tests "test-integration" args)
    @uv run --no-sync python -m pytest -p scripts.integration_results tests/integration -v -ra

# ============================================================================
# Clean
# ============================================================================

# Removes all unused cache entries
[group('clean')]
prune-uv:
    @echo "{{ YELLOW }}=========> Prune uv cache...{{ NC }}"
    @uv cache prune

# Removes all cache entries from the cache directory,
[group('clean')]
clean-uv-cache:
    @echo "{{ YELLOW }}=========> Cleaning uv cache...{{ NC }}"
    @uv cache clean

# Clean up cache and temp files
[group('clean')]
clean: clean-uv-cache
    #!/usr/bin/env bash
    set -euo pipefail
    echo "Cleaning up..."
    rm -rf .pytest_cache
    rm -rf .ruff_cache
    rm -rf __pycache__
    find . -type d -name "__pycache__" -exec rm -rf {} +

# ============================================================================
# CI (local GitHub Actions)
# ============================================================================

# Install GitHub Actions act for local testing
[group('ci')]
install-act:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "{{ YELLOW }}=========> Installing github actions act to test locally{{ NC }}"
    curl --proto '=https' --tlsv1.2 -sSf https://raw.githubusercontent.com/nektos/act/master/install.sh | bash
    echo "{{ YELLOW }}Github act version is :{{ NC }}"
    ./bin/act --version

# Run Github Actions locally
[group('ci')]
act: install-act
    @echo "{{ YELLOW }}Running Github Actions locally...{{ NC }}"
    @./bin/act --env-file .env

# Clear GitHub local caches
[group('ci')]
clear_ci_cache:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "{{ YELLOW }}Clearing CI cache...{{ NC }}"
    echo "{{ YELLOW }}Clearing Github ACT local cache...{{ NC }}"
    rm -rf ~/.cache/act ~/.cache/actcache

# ============================================================================
# Build and docs
# ============================================================================

# Build and verify a complete wheel/sdist pair for the current version
[group('build')]
build-package:
    @echo "{{ YELLOW }}=========> Building python package and wheel...{{ NC }}"
    @uv build --clear
    @uv run --no-sync python scripts/check_artifacts.py

# Deploy documentation locally
[group('docs')]
deploy-doc-local:
    @echo "{{ YELLOW }}Deploying documentation locally...{{ NC }}"
    @uv run --no-sync properdocs serve -f properdocs.yml

# Deploy it to the gh-pages branch in your GitHub repository (you need to setup the GitHub Pages in github settings to use the gh-pages branch)
# Deploy documentation to GitHub Pages
[group('docs')]
deploy-doc-gh:
    @echo "{{ YELLOW }}Deploying documentation in github actions..{{ NC }}"
    @uv run --no-sync properdocs gh-deploy -f properdocs.yml --strict

# ============================================================================
# Release
# Release logic is shared by manual releases and the main/dev workflow.
# ============================================================================

# Report whether a release can run: branch, tree, origin sync, tag, GitHub release
[group('release')]
release-status:
    @uv run --no-sync python scripts/release_status.py

# Version/tag/push from main/dev; build and smoke-check before publishing the tag
[group('release')]
release-version:
    @bash scripts/release.sh version

# Validate the clean tagged checkout and assets, then upload the pair (replacing same-named files)
[group('release')]
release-assets:
    @bash scripts/release.sh assets

# Version and verify artifacts, then finish or recover GitHub publication
[group('release')]
release:
    @bash scripts/release.sh release

# ============================================================================
# Virtual machines
# KVM/QEMU/libvirt for testing this app in a clean OS.
# Linux host only, any distro -- vm-deps auto-detects pacman/apt/dnf.
# VM disks/ISOs are cached under .vm/ (gitignored); see scripts/vm.sh for the logic.
# vm-macos is Quickemu (plain QEMU, not libvirt) and a manual install, not part of vm-deps.
# WIN_ISO, MACOS_VERSION and the other knobs are environment variables read by scripts/vm.sh.
# ============================================================================

# Package names mirror packages.yaml's Dev_tools VM entries (cachyos/ubuntu/debian) -- keep in sync.
# swtpm is the emulated TPM 2.0 for vm-windows.
# Verify qemu/libvirt/virt-manager are installed and enable libvirtd
[group('vm')]
vm-deps:
    #!/usr/bin/env bash
    echo "{{ YELLOW }}=========> checking qemu/libvirt/virt-manager are installed {{ NC }}"
    if command -v pacman >/dev/null 2>&1; then
        pkgs="qemu-full libvirt virt-manager virt-viewer dnsmasq edk2-ovmf cloud-image-utils swtpm"
        check() { pacman -Qi "$1" >/dev/null 2>&1; }
    elif command -v apt-get >/dev/null 2>&1; then
        pkgs="qemu-system qemu-utils libvirt-daemon-system libvirt-clients virtinst virt-manager virt-viewer dnsmasq-base ovmf cloud-image-utils swtpm swtpm-tools"
        check() { dpkg -s "$1" >/dev/null 2>&1; }
    elif command -v dnf >/dev/null 2>&1; then
        pkgs="qemu-kvm libvirt virt-install virt-manager virt-viewer dnsmasq edk2-ovmf cloud-utils swtpm swtpm-tools"
        check() { rpm -q "$1" >/dev/null 2>&1; }
    else
        echo "Unsupported package manager (no pacman/apt/dnf found)."
        echo "Install qemu/kvm, libvirt, virt-manager, virt-viewer, dnsmasq, OVMF firmware, cloud-image-utils, and swtpm manually for your distro, then re-run 'just vm-deps'."
        exit 1
    fi
    missing=""
    for pkg in $pkgs; do check "$pkg" || missing="$missing $pkg"; done
    if [ -n "$missing" ]; then
        echo "Missing packages:$missing"
        echo "Install them from the app's Packages tab (Dev_tools category) if available for your distro, or manually otherwise, then re-run 'just vm-deps'."
        exit 1
    fi
    set -x
    sudo systemctl enable --now libvirtd.service || exit 1
    sudo usermod -aG libvirt,kvm "${USER:-$(id -un)}" 2>/dev/null || sudo usermod -aG libvirt "${USER:-$(id -un)}" || exit 1
    sudo virsh net-autostart default 2>/dev/null || true
    sudo virsh net-start default 2>/dev/null || true
    set +x
    echo "{{ GREEN }}Done. Log out and back in for the libvirt/kvm group membership to take effect.{{ NC }}"

# Create/start a CachyOS VM (manual ISO install, GUI console)
[group('vm')]
vm-cachyos:
    @./scripts/vm.sh cachyos

# Create/start an Ubuntu Server 26.04 VM (unattended autoinstall)
[group('vm')]
vm-ubuntu-server:
    @./scripts/vm.sh ubuntu-server-auto

# Create/start an Ubuntu Server 26.04 VM (manual ISO install, GUI console)
[group('vm')]
vm-ubuntu-server-manual:
    @./scripts/vm.sh ubuntu-server-manual

# Create/start an Ubuntu Desktop 26.04 VM (manual ISO install, GUI console)
[group('vm')]
vm-ubuntu:
    @./scripts/vm.sh ubuntu-desktop

# Create/start a Windows VM from YOUR ISO: WIN_ISO=/path/to.iso just vm-windows (UEFI+TPM, GUI console)
[group('vm')]
vm-windows:
    @./scripts/vm.sh windows

# Create/start a macOS guest via Quickemu (not libvirt, not in vm-list): MACOS_VERSION=sonoma just vm-macos (default tahoe = macos-latest)
[group('vm')]
vm-macos:
    @./scripts/vm.sh macos

# List this project's libvirt VMs and their state (the Quickemu macOS guest is not shown)
[group('vm')]
vm-list:
    @./scripts/vm.sh list

# Destroy and undefine all this project's VMs, wipe disks and the Quickemu macOS guest (keeps cached ISOs)
[group('vm')]
vm-clean:
    @./scripts/vm.sh clean

# Delete cached VM install ISOs (re-downloaded on next just vm-*)
[group('vm')]
vm-clean-isos:
    @./scripts/vm.sh clean-isos

# Allow VM internet access through ufw's virbr0 bridge (asks first)
[group('vm')]
vm-ufw-allow:
    @./scripts/vm.sh ufw-allow

# Undo vm-ufw-allow's ufw rules (asks first)
[group('vm')]
vm-ufw-revert:
    @./scripts/vm.sh ufw-revert

# ============================================================================
# Agent skills
# Canonical repo-scoped skills live in .claude/skills; .agents/skills holds git symlinks so
# non-Claude agents (Hermes, Codex, OpenCode, skills CLI) see the same files.
# Global skills: ONE authored tree (SKILLS_SRC) deployed to ~/.claude/skills. Hermes reads that
# dir via skills.external_dirs, so a name must never also exist under ~/.hermes/skills
# (`just skills-status` flags it). Codex gets per-skill links in ~/.agents/skills.
# The list of deliberately saved skills is skills.keep.
#
# FORCE=1 (environment variable) overrides the drift gates of BOTH classes, and so of the
# skills-all-* recipes, since child recipes inherit it.
# Overridable environment variables: SKILLS_DST (else CLAUDE_CONFIG_DIR or ~/.claude, plus /skills),
# SKILLS_CODEX_DST, SKILLS_PYTHON, HERMES_SKILLS_LIVE, LIVE_SKILLS_LOCK, AGENTS, XDG_STATE_HOME.
# ============================================================================

CLAUDE_SKILLS := ".claude/skills"
AGENTS_SKILLS := ".agents/skills"

# Global deploy: the chezmoi source doubles as the container/CLI deploy source.
SKILLS_SRC := "src/personal_os_setup/config/chezmoi/dot_claude/skills"
_CLAUDE_CONFIG_DIR := env('CLAUDE_CONFIG_DIR', '')
SKILLS_DST := env('SKILLS_DST', (if _CLAUDE_CONFIG_DIR != "" { _CLAUDE_CONFIG_DIR } else { home_directory() + "/.claude" }) + "/skills")
SKILLS_CODEX_DST := env('SKILLS_CODEX_DST', home_directory() + "/.agents/skills")
SKILLS_PYTHON := env('SKILLS_PYTHON', 'python3')
SKILLS_SUPPORT := "src/personal_os_setup/config/chezmoi/dot_claude/skills_support.py"
SKILLS_LINK := SKILLS_PYTHON + " " + SKILLS_SUPPORT + ' link --source "' + SKILLS_SRC + '" --claude "' + SKILLS_DST + '" --codex "' + SKILLS_CODEX_DST + '"'

# Never deploy here: Hermes already reads SKILLS_DST; skills-status flags duplicates.
HERMES_SKILLS_LIVE := env('HERMES_SKILLS_LIVE', home_directory() + "/.hermes/skills")
SKILLS_KEEP := "skills.keep"

# "repo <time>  live <time>  -> <which is newer>" from the newest file mtime under each dir (args: repo live).
SKILLS_NEWER := SKILLS_PYTHON + " -c '" + '''import os,sys,time; m=lambda d: max((os.path.getmtime(os.path.join(r,f)) for r,_,fs in os.walk(d) for f in fs if f!=".DS_Store"),default=0); a,b=m(sys.argv[1]),m(sys.argv[2]); g,y,n=sys.argv[3:6]; t=lambda x: time.strftime("%Y-%m-%d %H:%M:%S",time.localtime(x)); c=lambda x,o: (g if x>o else y if x<o else n); print("repo "+c(a,b)+t(a)+n+"  live "+c(b,a)+t(b)+n+"  -> "+(g+"live is NEWER" if b>a else g+"repo is NEWER" if a>b else "same time")+n)''' + "'"

# Third-party skills (npx skills): `npx skills` is the mechanism for third-party SKILLS-ONLY packs.
# Its lock lives OUTSIDE any repo (a global install: $XDG_STATE_HOME/skills/.skill-lock.json).
THIRD_PARTY_LOCK := "third-party-skills.lock.json"
_XDG_STATE_HOME := env('XDG_STATE_HOME', '')
XDG_STATE := if _XDG_STATE_HOME != "" { _XDG_STATE_HOME } else { home_directory() + "/.local/state" }
LIVE_SKILLS_LOCK := env('LIVE_SKILLS_LOCK', XDG_STATE + "/skills/.skill-lock.json")
JQ_TP_NAMES := ".skills | keys[]"
TARGET_AGENTS := env('AGENTS', 'claude-code codex')

# The replay logic lives in ONE script shared with chezmoi (run_after_ in the same dir).
THIRD_PARTY_REPLAY := "src/personal_os_setup/config/chezmoi/dot_claude/run_after_replay-third-party-skills.sh"

# Shell helpers for the aggregates: run() prints a numbered banner then the step, skip() records a
# skipped one; both feed the summary table printed last. Needs rc, n, total and summary set first.
SKILLS_STEPS := "G='" + GREEN + "'; R='" + RED + "'; Y='" + YELLOW + "'; C='" + CYAN + "'; N='" + NORMAL + "'; " + '''run() { n=$((n+1)); printf "\n${C}━━━━━━━━ [%s/%s] %s ━━━━━━━━${N}\n" "$n" "$total" "$1"; label=$1; shift; if "$@"; then summary="$summary  ${G}OK${N}       $label\n"; else summary="$summary  ${R}FAILED${N}   $label\n"; rc=1; fi; }; skip() { n=$((n+1)); summary="$summary  ${Y}SKIPPED${N}  $1 ($2)\n"; }; finish() { printf "\n${C}━━━━━━━━ summary ━━━━━━━━${N}\n$summary"; exit $rc; }'''

# Create/refresh .agents/skills symlinks -> .claude/skills
[group('skills')]
skills-link:
    #!/usr/bin/env bash
    set -e
    mkdir -p {{ AGENTS_SKILLS }}
    # Prune dangling symlinks left behind by deleted skills
    for l in {{ AGENTS_SKILLS }}/*; do
        [ -L "$l" ] && [ ! -e "$l" ] && rm -f "$l" && printf "{{ YELLOW }}pruned{{ NC }} $l\n"
    done || true
    for d in {{ CLAUDE_SKILLS }}/*/; do
        [ -d "$d" ] || continue
        name=${d%/}; name=${name##*/}
        ln -sfn ../../{{ CLAUDE_SKILLS }}/$name {{ AGENTS_SKILLS }}/$name && printf "{{ GREEN }}linked{{ NC }} $name\n" || exit 1
    done

# Verify every .claude/skills skill has a working .agents/skills symlink
[group('skills')]
skills-check:
    #!/usr/bin/env bash
    rc=0
    for d in {{ CLAUDE_SKILLS }}/*/; do
        [ -d "$d" ] || continue
        name=${d%/}; name=${name##*/}
        if [ -L {{ AGENTS_SKILLS }}/$name ] && [ -f {{ AGENTS_SKILLS }}/$name/SKILL.md ]; then
            printf "{{ GREEN }}OK  {{ NC }} $name\n"
        else
            printf "{{ RED }}MISS{{ NC }} $name  (run: just skills-link)\n"; rc=1
        fi
    done
    for l in {{ AGENTS_SKILLS }}/*; do
        [ -L "$l" ] || continue
        [ -e "$l" ] && continue
        printf "{{ RED }}STALE{{ NC }} $l  (run: just skills-link)\n"; rc=1
    done
    exit $rc

# Deploy personal (authored/modified) skills repo -> ~/.claude/skills (Claude/Hermes) and link each one for Codex
[group('skills')]
skills-personal-repo-to-live:
    #!/usr/bin/env bash
    set -e
    if [ "${FORCE:-}" = 1 ]; then
        printf "{{ YELLOW }}skills-personal-repo-to-live: drift check SKIPPED (FORCE=1){{ NC }}\n"
    else
        just _skills-scan drift || { echo; printf "{{ RED }}skills-personal-repo-to-live: ABORTED{{ NC }} -- the live copies above differ from git.\n"; echo "Reconcile the live version into git first, or re-run with FORCE=1 to overwrite them."; exit 1; }
    fi
    {{ SKILLS_LINK }} --preflight
    mkdir -p "{{ SKILLS_DST }}"
    cp -R "{{ SKILLS_SRC }}/." "{{ SKILLS_DST }}/"
    {{ SKILLS_LINK }}
    printf "{{ GREEN }}deployed{{ NC }} skills to {{ SKILLS_DST }}\n"

# Internal scan behind skills-status (mode "all": MISSING or DIFFERS -> exit 1, full OK/DIFFERS/MISSING
# report + Codex link check) and the skills-personal-repo-to-live gate (mode "drift": DIFFERS only -> exit 1;
# MISSING is fine, i.e. never deployed yet).
[positional-arguments]
[private]
_skills-scan mode:
    #!/usr/bin/env bash
    SKILLS_SCAN_MODE=$1
    rc=0
    [ "$SKILLS_SCAN_MODE" = "all" ] && printf "{{ CYAN }}== {{ SKILLS_SRC }} -> {{ SKILLS_DST }}{{ NC }}\n"
    for d in {{ SKILLS_SRC }}/*/; do
        [ -d "$d" ] || continue; name=$(basename "$d")
        if [ ! -e "{{ SKILLS_DST }}/$name" ]; then
            [ "$SKILLS_SCAN_MODE" = "all" ] && { printf "  {{ YELLOW }}MISSING{{ NC }}  $name\n"; rc=1; }
        elif ! diff -rq --exclude=.DS_Store --exclude=__pycache__ "$d" "{{ SKILLS_DST }}/$name" >/dev/null 2>&1; then
            printf "  {{ RED }}DIFFERS{{ NC }}  $name  ($({{ SKILLS_NEWER }} "$d" "{{ SKILLS_DST }}/$name" "{{ GREEN }}" "{{ YELLOW }}" "{{ NC }}"))\n"; diff -rq --exclude=.DS_Store --exclude=__pycache__ "$d" "{{ SKILLS_DST }}/$name" | sed 's/^/           /'; rc=1
        elif [ "$SKILLS_SCAN_MODE" = "all" ]; then printf "  {{ GREEN }}OK{{ NC }}       $name\n"; fi
    done
    if [ "$SKILLS_SCAN_MODE" = "drift" ]; then
        if [ $rc -ne 0 ]; then printf "{{ RED }}drift check: DRIFT found{{ NC }} (live differs from git; see DIFFERS above)\n"
        else printf "{{ GREEN }}drift check: no drift{{ NC }} (live copies match git, or are not yet deployed)\n"; fi
    fi
    [ $rc -eq 0 ] || exit $rc
    if [ "$SKILLS_SCAN_MODE" = all ]; then {{ SKILLS_LINK }} --check; else {{ SKILLS_LINK }} --preflight; fi

# One read-only report: repo vs live copies, Codex links, Hermes name clashes, skills missing from skills.keep, third-party lock/content
[group('skills')]
skills-status:
    #!/usr/bin/env bash
    rc=0
    just _skills-scan all || rc=1
    printf "{{ CYAN }}== names in BOTH {{ SKILLS_DST }} and {{ HERMES_SKILLS_LIVE }} (Hermes reads both: unloadable -- remove the ~/.hermes copy){{ NC }}\n"
    n=0; for d in {{ SKILLS_DST }}/*/; do
        [ -d "$d" ] || continue; name=$(basename "$d")
        hit=$(find {{ HERMES_SKILLS_LIVE }} -maxdepth 2 -name "$name" 2>/dev/null)
        if [ -n "$hit" ]; then printf '  {{ RED }}DUPLICATE{{ NC }}   %s\n' "$hit"; n=$((n+1)); fi
    done; [ $n -gt 0 ] && rc=1 || printf "  {{ GREEN }}(none){{ NC }}\n"
    printf "{{ CYAN }}== repo skills missing from {{ SKILLS_KEEP }}{{ NC }}\n"
    m=0; for d in {{ SKILLS_SRC }}/*/; do
        [ -d "$d" ] || continue; name=$(basename "$d")
        if ! grep -v '^[[:space:]]*#' {{ SKILLS_KEEP }} 2>/dev/null | grep -qx "$name"; then printf "  {{ YELLOW }}UNLISTED{{ NC }}    $name\n"; m=$((m+1)); fi
    done; [ $m -gt 0 ] && rc=1 || printf "  {{ GREEN }}(none){{ NC }}\n"
    printf "{{ CYAN }}== third-party skills ({{ TARGET_AGENTS }}){{ NC }}\n"
    if [ -f "{{ LIVE_SKILLS_LOCK }}" ]; then
        {{ SKILLS_PYTHON }} {{ SKILLS_SUPPORT }} verify --lock "{{ THIRD_PARTY_LOCK }}" --live-lock "{{ LIVE_SKILLS_LOCK }}" --agents "{{ TARGET_AGENTS }}" --claude "{{ SKILLS_DST }}" --codex "{{ SKILLS_CODEX_DST }}" || rc=1
        {{ SKILLS_PYTHON }} {{ SKILLS_SUPPORT }} drift --lock "{{ THIRD_PARTY_LOCK }}" --live-lock "{{ LIVE_SKILLS_LOCK }}" --agents "{{ TARGET_AGENTS }}" --claude "{{ SKILLS_DST }}" --codex "{{ SKILLS_CODEX_DST }}" || rc=1
    else echo "  (no live lock at {{ LIVE_SKILLS_LOCK }} -- nothing installed via npx here)"; fi
    exit $rc

# Save live personal skills into the repo: a skill name for one, --all for every unlisted one
[group('skills')]
[positional-arguments]
skills-personal-live-to-repo which='':
    #!/usr/bin/env bash
    set -e
    if [ -n "$1" ] && [ "$1" != "--all" ]; then names="$1"
    elif [ "$1" = "--all" ]; then
        names=$(for d in "{{ SKILLS_DST }}"/*/; do
            [ -d "$d" ] || continue; n=$(basename "$d")
            grep -v '^[[:space:]]*#' {{ SKILLS_KEEP }} 2>/dev/null | grep -qxF "$n" && continue
            grep -qE "^[[:space:]]+\"$n\": \{" {{ THIRD_PARTY_LOCK }} 2>/dev/null && continue
            echo "$n"
        done)
        [ -n "$names" ] || { printf "{{ YELLOW }}skills-personal-live-to-repo:{{ NC }} no unlisted live skill to capture\n"; exit 0; }
    else printf "{{ RED }}usage:{{ NC }} just skills-personal-live-to-repo <name> | --all\n"; exit 1; fi
    for NAME in $names; do
        [ -d "{{ SKILLS_DST }}/$NAME" ] || { printf "{{ RED }}skip{{ NC }} %s: not live at %s\n" "$NAME" "{{ SKILLS_DST }}/$NAME"; continue; }
        mkdir -p "{{ SKILLS_SRC }}/$NAME"
        cp -R "{{ SKILLS_DST }}/$NAME/." "{{ SKILLS_SRC }}/$NAME/"
        touch {{ SKILLS_KEEP }}
        grep -qxF "$NAME" {{ SKILLS_KEEP }} || echo "$NAME" >> {{ SKILLS_KEEP }}
        printf "{{ GREEN }}kept{{ NC }} %s\n" "$NAME"
    done

# Deploy EVERYTHING out: personal tree + third-party replay + Codex links, then verify (FORCE=1 overrides both drift gates)
[group('skills')]
skills-all-repo-to-live:
    #!/usr/bin/env bash
    rc=0; n=0; total=5; summary=""; {{ SKILLS_STEPS }}
    run "personal skills: repo -> live" just skills-personal-repo-to-live
    run "personal skills: Codex links" just skills-link
    run "third-party skills: install (npx)" just skills-thirdparty-repo-to-live
    run "check: .agents/skills links" just skills-check
    run "status: repo vs live, third-party, clashes" just skills-status
    finish

# Capture EVERYTHING back: unlisted live skills + the npx lock, then verify
[group('skills')]
skills-all-live-to-repo:
    #!/usr/bin/env bash
    rc=0; n=0; total=3; summary=""; {{ SKILLS_STEPS }}
    run "personal skills: live -> repo" just skills-personal-live-to-repo --all
    if [ -f "{{ LIVE_SKILLS_LOCK }}" ]; then run "third-party skills: live lock -> repo" just skills-thirdparty-live-to-repo
    else skip "third-party skills: live lock -> repo" "no live npx lock"; fi
    run "status: repo vs live, third-party, clashes" just skills-status
    finish

# Copy the live npx lock into the repo (the record we ship)
[group('skills')]
skills-thirdparty-live-to-repo:
    #!/usr/bin/env bash
    set -e
    test -f "{{ LIVE_SKILLS_LOCK }}" || { printf '{{ RED }}no live lock{{ NC }} at %s\n' "{{ LIVE_SKILLS_LOCK }}"; exit 1; }
    jq . "{{ LIVE_SKILLS_LOCK }}" > "{{ THIRD_PARTY_LOCK }}"  # jq also adds the trailing newline the end-of-file hook requires
    printf '{{ GREEN }}recorded{{ NC }} %s -- %s entries\n' "{{ THIRD_PARTY_LOCK }}" "$(jq -r '{{ JQ_TP_NAMES }}' {{ THIRD_PARTY_LOCK }} | wc -l | tr -d ' ')"

# Install and verify third-party skills for AGENTS (default Claude + Codex, Claude entry linked to the Codex-side copy); no-op when unchanged, FORCE=1 reinstalls and skips the drift gate
[group('skills')]
skills-thirdparty-repo-to-live:
    #!/usr/bin/env bash
    set -e
    if [ "${FORCE:-}" != 1 ]; then
        {{ SKILLS_PYTHON }} {{ SKILLS_SUPPORT }} drift --lock "{{ THIRD_PARTY_LOCK }}" --live-lock "{{ LIVE_SKILLS_LOCK }}" --agents "{{ TARGET_AGENTS }}" --claude "{{ SKILLS_DST }}" --codex "{{ SKILLS_CODEX_DST }}" || { echo; printf "{{ RED }}skills-thirdparty-repo-to-live: ABORTED{{ NC }} -- the installed copies above were edited after install.\n"; echo "Port the edit somewhere safe first, or re-run with FORCE=1 to overwrite them."; exit 1; }
    fi
    AGENTS="{{ TARGET_AGENTS }}" LOCK="{{ justfile_directory() }}/{{ THIRD_PARTY_LOCK }}" SKILLS_DST="{{ SKILLS_DST }}" SKILLS_CODEX_DST="{{ SKILLS_CODEX_DST }}" SKILLS_PYTHON="{{ SKILLS_PYTHON }}" LIVE_SKILLS_LOCK="{{ LIVE_SKILLS_LOCK }}" FORCE=$([ "${FORCE:-}" = 1 ] && echo 1 || echo 0) STRICT=1 bash {{ THIRD_PARTY_REPLAY }}
