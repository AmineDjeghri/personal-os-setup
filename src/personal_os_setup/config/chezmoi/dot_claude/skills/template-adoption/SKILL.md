---
name: template-adoption
description: "Use when starting a NEW app/package/project (pick the right forkable house template), aligning an existing repo with one, repairing its shared lint/pre-commit/release tooling, or fixing CRLF/LF churn."
version: 1.0.0
author: Hermes Curator
license: MIT
metadata:
  hermes:
    origin: repo:personal-os-setup
    tags: [Template, Repo-Audit, Refactor, CI, Line-Endings, Delegation]
    related_skills: [coding-workflow, github-pr-workflow]
---

# House templates — start a new project, or align an existing repo

## 0. Starting a NEW project — pick a template

Never start from an empty repo. Fork the template matching the project type — all three already ship CI/CD,
a GitHub Pages docs site, pre-commit and release tooling, so you replace content, not plumbing.

| Build target                                              | Fork                                                                                             | Stack / notes                                                                  |
|-----------------------------------------------------------|--------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| Python package / library                                  | [python-package-template](https://github.com/AmineDjeghri/python-package-template)               | uv-based package, tests, pre-commit, semantic-release                          |
| Generative-AI project, or full-stack (backend + frontend) | [generative-ai-project-template](https://github.com/AmineDjeghri/generative-ai-project-template) | FastAPI + NiceGUI; litellm/ollama (cloud + local LLMs); langfuse observability |
| Home Assistant addon                                      | [ha-addons](https://github.com/AmineDjeghri/ha-addons)                                           | octo-fiesta pattern: per-addon `config.yaml`/`Dockerfile`/`run.sh`, HA Store release flow; or fork as the base for your own addon collection |

1. **Match the type first** (package vs gen-ai/full-stack vs addon) — don't retrofit a template.
2. **Fork, don't clone** — keep the upstream link so template improvements can be pulled in later.
3. **After forking, make the repo self-describing**: add `AGENTS.md`/`CLAUDE.md` + `.claude/skills/` (see `coding-workflow` § 5) so any agent works in it correctly from day one.
4. Rebrand/rename the package per the template's own README before first use.
5. An **existing** repo that should match a template → the rest of this skill.

## Aligning an existing repo with a template

The deliverable is a verified gap matrix, the user's decisions, then the committed change.

## 1. Establish the facts before proposing anything

1. **Enumerate every candidate ref before comparing.** `git branch -r`, `gh pr list --state all`, and the root
   tree of each branch (`git ls-tree -r --name-only <ref>`). A branch whose name says nothing about the template
   can still carry the ported files; the branch that looks like the port can be stale.
2. **Compare file sets, not file names — and strip CR when either side may be CRLF:**
   `diff <(git show <ref>:$f | tr -d '\r') <(git -C $TPL show HEAD:$f)`. Byte identity (`md5sum`) is false the
   moment one side is CRLF: files can differ on every line and still be content-identical. Never repeat
   "already ported, byte-identical" until you know which claim is true.
3. **Check the port branch's position against its base first:**
   `git rev-list --left-right --count origin/main...HEAD`. A long-lived port branch is usually many commits
   behind and will not merge at all — that is the headline finding, ahead of any further adoption work.
4. **Dry-run the merges without touching the working tree:**
   `GIT_OBJECT_DIRECTORY=$(mktemp -d) GIT_ALTERNATE_OBJECT_DIRECTORIES=<repo>/.git/objects git merge-tree --write-tree --name-only --messages <A> <B>`.
   Run it for the base branch and for every other open branch, and report the conflict sets as measured.
5. **Verify the template's own files.** A file lifted from a template can be stale, wrong, or not from the
   template at all (confirm each candidate exists in the template today), and its contact details, emails and
   URLs are the template author's — adapt them, never copy them verbatim. The user's privacy rule applies: no
   real address, domain or tunnel placeholder in a repo; when the user asks for a placeholder rather than a real
   contact, use an obvious `*@example.invalid` plus a TODO comment.
6. **Report a gap matrix, not a narrative.** One row per item: name, present on each side, how it differs with
   the command behind the claim, action (adopt / adapt / skip) and WHY. Group the rows so the user can scan them.

## 2. The decisions to surface (each with a recommendation)

Ask before planning commits — these change which files are adopted:

- **Directory layout:** renaming package dirs to match the template invalidates the lockfile, Docker/compose
  paths and every other open branch. Recommend keeping the repo's names as a documented deviation.
- **Lint/format thresholds** (e.g. line length 100 vs 120): adopting the template's value reformats source,
  collides with other branches and buries the real diff. Keep the repo's value and say so.
- **Task runner** (`make` vs `just`): decides which files are adopted, what CI calls, and the remaining
  conflicts. House repos are on `just`; when the target repo still uses make, get the
  decision first.
- **Docs tool** (mkdocs / properdocs / none): check whether the release workflow already calls a docs target — a
  job running `deploy-doc-gh` against a repo with no docs config is broken today, which is itself a finding.
- **Governance files** (`CONTRIBUTING`, `SECURITY`, `CODE_OF_CONDUCT`, `CHANGELOG` stub): adopt adapted, never
  verbatim.

## 3. Then delegate the execution

Every in-repo edit belongs to the coding delegate; this skill plans and verifies. Two-phase beats one long run:

1. **Phase 1 — plan-only brief.** Forbid commits and pushes. Make the artifact a plan file written INCREMENTALLY
   outside the repo (e.g. `../<topic>-plan.md`) holding the gap matrix, per-item risk, the decisions,
   the commit sequence with the validation command per commit, and an OUT-OF-SCOPE list. Require it to **verify
   the context you hand it, never trust it** — expect part of your premise to be wrong (a branch you assumed was
   current can be many commits behind and unmergeable; "byte-identical" can be CRLF-vs-LF). Budget ~45 turns.
2. **Between phases — the user decides.** Put the decisions in one form so the user can answer them together;
   recommend the first option in each.
3. **Phase 2 — resume the SAME session** with a short decisions brief (`--resume <session_id>`), so the analysis
   already paid for is kept. Budget `--max-turns 120`.
   - **Commit and push approvals follow `coding-workflow` § 2**; the brief is the delegate's only brake (`--permission-mode acceptEdits` prompts nothing) — name what is forbidden, not only what is allowed; push only after you verified the artifact yourself.

## 4. Verify the result yourself — and keep the write with the delegate

- **Re-derive the load-bearing claims.** A run's summary drifts from the filesystem, and its own commit list can
  name a target the files never contained. Re-check that the tree is conflict-free (`git ls-files -u` empty),
  that the lock resolves (`uv lock --check`), that the line endings actually moved, that guideline files and other
  branches are untouched, and that a dry-run merge against the base is clean. Report which checks you executed
  and which you only inspected.
- **A runner the box lacks is not a dead end.** Drive missing tools through uv rather than declaring the artifact
  unverifiable: `uv tool run --from rust-just -- just --list` (the PyPI package carrying the `just` binary),
  `uv tool run pre-commit run --all-files`, `uv run ruff format --check <files>` (the pinned venv version).
- **Line-ending hygiene is part of the port:** adopt the template's `.gitattributes` + `mixed-line-ending` hook; convert only files the PR introduced; exclude third-party CRLF assets (font licences).
- **Don't promise mergeability you did not measure.** Adoption can leave the conflict count with another open
  branch unchanged while changing only its nature (deletion conflicts become textual ones). State the measured
  sets and let the user pick the merge order.
- **Exception to the delegate rule:** a fix the user hands you in the moment ("yes, add that small style commit") — do exactly that one thing, then re-run the hooks yourself and report the CI state.
- **Check attribution before pushing anything** (`coding-workflow` § 5): `git log --format='%an <%ae>'` over the
  delegate's commits, plus its default `Co-Authored-By:` trailer, which the author field does not show.

## 5. Porting the lint/format and dependency tooling

- **One ruff config file.** Ruff resolves `.ruff.toml` > `ruff.toml` > `[tool.ruff]`: delete the standalone file and confirm with `ruff check --show-settings <file>` (it must name the pyproject you edited).
- **A hook's `rev` and the dev-group pin must be the same version** — re-run `pre-commit run --all-files` until a clean second pass and include the reformat in the bump commit.
- **A dependency refresh is ONE commit** — `uv.lock`, pins and the `src/` compatibility fixes together.
- **A pin raise is verified only by CI's service-backed job** — locally skipped tests are unverified.
- **Repairing the shared stack** (release blocked by a stale `uv.lock`, MD060 tables, ruff/markdownlint bumps,
  Renovate opt-ins, gates that pass having run nothing, porting between the three repos):
  `references/tooling-stack-repair.md`. Scripts: `scripts/align_md_tables.py` (pad tables by display width,
  `--check` to report), `scripts/cross_repo_drift.py` (read-only blob-SHA drift table across the sibling clones).
  A shared actions repo or helper package was decided against: CI is a thin wrapper over per-repo `just` recipes,
  the templates must stay forkable standalone, and Renovate already handles version drift. Don't re-propose it.

## 6. Line endings (CRLF/LF churn)

All repos are normalized; this is for a new repo or a one-line edit that diffs the whole file.

- Diagnose with `git ls-files --eol` (`i/crlf` or `i/mixed` = bad blobs). A clean `git status` proves nothing.
- `.gitattributes` only governs future commits: `* text=auto`, `eol=lf` for shell scripts and workflows,
  `eol=crlf` only for Windows-runtime files (it forces CRLF on every platform).
- Normalize once on `chore/normalize-line-endings` (`chore:` cuts no release): `git add --renormalize .`, then
  `git checkout-index -f --all` so the worktree is LF too; `git ls-files --eol | grep -E 'i/(crlf|mixed)'` must be
  empty. Evidence of no content change: symmetric N/N insertions/deletions in `--stat`.
- Other clones self-heal on `git pull`; no manual renormalize there.
