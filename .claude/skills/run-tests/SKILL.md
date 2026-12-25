---
name: run-tests
description: Use when writing/running tests, interpreting coverage, or checking documented behavior against just recipes, quality gates and validation claims in personal-os-setup.
metadata:
  hermes:
    origin: repo:personal-os-setup
---

# Testing in personal-os-setup

Read `docs/developer/4.testing.md` for the test suites and current recipes.

## Safe local checks

1. `just test-local` runs `tests/unit` and `tests/skills` with xdist (4 workers; `just test-local 1`
   for debugging). Plain `pytest` has the same safe testpaths. Empty collection fails.
2. `just test-all` adds real wheel/sdist identity/resource checks and isolated wheel installation.
   The console callable loads without starting the app (startup can self-update and prepare sudo).
3. `just test-coverage` reuses `test-all` with separate Python coverage in `reports/coverage.xml`.
   Coverage does not establish OS integration completeness; no threshold is imposed yet.
4. `just check` runs `pre-commit-status` (hook warning), static/docs hooks, `test-all` and `docs-build`.
   `just install-dev` prepares the environment and the Git hooks; checks never install them.

Full validation recipes reject extra arguments and `PYTEST_ADDOPTS`. Use
`just test-local -k release` for focused debugging, including collection-only runs.

## Isolation conventions

- Patch at the import site: frontend chezmoi functions at `personal_os_setup.frontend.app.chezmoi_*`,
  managers at `personal_os_setup.tasks.managers.<backend>.run` / `sudo_non_interactive_ok`.
  `shutil.which` is patched globally because managers access it through that module.
- Frontend tests live in `tests/unit/frontend`; its shared autouse fixture supplies a synthetic
  catalog, sections and managed paths, and fails on unexpected real manager/chezmoi actions.
  Override only the calls a test intentionally exercises. Never wire tests to real system actions.
- Compare paths as `Path` objects, never as strings: code that round-trips through `Path` returns backslashes on
  the Windows CI job while a Linux run stays green.
- Fake results with `TaskResult`, `InstallResult` or `MagicMock(returncode=..., stdout=..., stderr=...)`.
  Use `tmp_path` and `monkeypatch`; xdist workers must share no mutable state.
- Textual async tests need `pytest.mark.asyncio` in strict mode. Poll `app.is_busy` with Pilot pauses
  for thread workers, and find dynamic TabPanes through a known child rather than fixed generated IDs.
- Settings tests set environment values and reload the settings module; values are read at import.
- Release regressions use explicit Git/uv/just/GitHub stubs. Docs generators use temporary source/output
  trees; integration-report tests launch pytest only against synthetic modules.
- `tests/skills` deploys into temporary roots with a fake installer. POSIX Bash/jq are required;
  its chezmoi case skips when absent, and native Windows skips the POSIX harness.

## OS validation boundary

`just test-integration` and `tests/archlinux` can run real host-mutating commands on Linux/macOS.
Never run either without explicit authorization; a generic request to test means safe local suites.
Windows integration is deliberately read-only.

Hosted CI requires self-contained tests and executed integration on Ubuntu/macOS/Windows.
Other operating systems' skips are expected, but zero passing integration tests, deselection and
collection-only runs fail through `scripts/integration_results.py`.
CachyOS integration is not exercised by hosted CI; the Arch container is an interactive sandbox.
A local `just check` pass does not establish that required CI passed.

## Tooling boundaries and gate gotchas

- Bare `just` shows help. `just install-uv` installs only when missing; `just update-uv` updates. `just install-prod`
  = runtime deps only; `just install-dev` = tools + Git hooks (`pre-commit-install` repeats, `pre-commit-status` checks).
- `just pre-commit` runs prepared tools without sync or hook install. New untracked files need
  `just pre-commit --files <paths>`; `--all-files` sees only tracked files.
- The strict docs hook calls `just docs-build`. Installation smoke checks a real isolated wheel and loads the
  `personal-os-setup` callable without starting the app; artifact checks also need matching sdist metadata/resources.
- actionlint **and zizmor** are enabled; pip-audit, bandit and markdown-link-check remain commented out in
  `.pre-commit-config.yaml`.
- commitizen runs only at the `commit-msg` stage — a green pre-commit says nothing about message format.
- detect-secrets is stateless: allowlist false positives inline, never whole-file. Existing exclusions cover only
  generated payload/lock content and binary artifacts.
- Formatting hooks can rewrite files and fail the first run — recheck final content.
- `properdocs.yml` uses `docs_dir: .` — new top-level output dirs need an exclude entry (see [[docs-site]]).
- `packages.yaml` manager registrations are checked by `tests/unit/test_detect_os.py::TestPackagesYaml`.
- CI releases from `main` (stable) and `dev` (rc) bind to the tested revision; local `just release` uses `HEAD`;
  interrupted tag/version publication can resume verified asset uploads (see the release guide).
- `just act` may mutate its execution environment — not a `test-local` replacement. `tests/archlinux` is a manual
  interactive sandbox, not CachyOS validation.
