# Tests: the check gate and the test suites.
# Self-contained checks are safe locally. OS integration is an explicit, separate recipe.

# Run all static/docs hooks and self-contained software checks
[group('test')]
check:
    @echo "{{ CYAN }}=========> check...{{ NC }}"
    @just pre-commit-status
    @just pre-commit
    @just test-all
    @just docs-build
    @echo "{{ GREEN }}=========> All quality gates passed.{{ NC }}"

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
    echo "{{ CYAN }}=========> test-wheel...{{ NC }}" >&2
    wheel=$(uv run --no-sync python scripts/check_artifacts.py --wheel)
    version=$(uv run --no-sync python scripts/check_artifacts.py --version)
    uv run --isolated --no-project --with "$wheel" python scripts/check_installation.py "$version"
    echo "{{ GREEN }}test-wheel complete{{ NC }}" >&2

# Run unit and isolated skills tests (4 workers by default; empty collection fails)
[group('test')]
[positional-arguments]
test-local workers='4' *args:
    #!/usr/bin/env bash
    set -e
    workers="$1"; shift
    # `just test-local -k foo`: the first word is a pytest option, not a worker count
    if ! [[ "$workers" =~ ^([0-9]+|auto|logical)$ ]]; then set -- "$workers" "$@"; workers=4; fi
    echo "{{ CYAN }}=========> test-local...{{ NC }}" >&2
    uv run --no-sync python -m pytest tests/unit tests/skills --numprocesses="$workers" "$@"
    echo "{{ GREEN }}test-local complete{{ NC }}" >&2

# Run safe local suites and the built-wheel smoke; OS integration remains separate
[group('test')]
test-all *args: (_require-full-tests "test-all" args)
    #!/usr/bin/env bash
    set -euo pipefail
    echo "{{ CYAN }}=========> test-all...{{ NC }}" >&2
    if [ "${TEST_COVERAGE:-}" = 1 ]; then
        just test-local --cov=personal_os_setup --cov=scripts --cov-report=term-missing --cov-report=xml:reports/coverage.xml
    else
        just test-local
    fi
    just test-installation
    echo "{{ GREEN }}test-all complete{{ NC }}" >&2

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
