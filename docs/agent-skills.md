# Agent skills

Skills are small `SKILL.md` folders that coding agents (Claude Code, Hermes, ...) load on demand. Each skill's
short description is loaded into every session; the body is read only when the task matches. This page covers
what skills this repo provides, how they get onto a machine, and how to add or change them.

- [Skill catalog](#skill-catalog): every skill, grouped by layer
- [How skills are installed](#how-skills-are-installed): TUI and `just`
- [Adding skills](#adding-skills): your own, third-party, repo-local
- [Reference](#reference): `just` recipes and internals

## The three layers

| Layer           | What it is                             | Source of truth                                           |
|-----------------|----------------------------------------|-----------------------------------------------------------|
| **Authored**    | Skills you write and keep              | `src/personal_os_setup/config/chezmoi/dot_claude/skills/` |
| **Third-party** | Skills from other repos                | `src/personal_os_setup/config/chezmoi/dot_apm/apm.yml`    |
| **Repo-local**  | Runbooks for working on this repo only | `.claude/skills/` (+ `.agents/skills/` symlinks)          |

[APM](https://microsoft.github.io/apm) installs the authored and third-party layers as real files into
`~/.claude/skills` (Claude Code), `~/.agents/skills` (Codex) and `~/.hermes/skills` (Hermes). Repo-local skills
are read in place. Hermes also loads and creates skills in `personal-notes/.claude/skills`; this repo does not
manage them.

The Claude account skill sync is turned off: `dot_claude/settings.json` sets `syncClaudeAiSkills: false`, so
`~/.claude/skills/synced/` must not exist.

## Skill catalog

### Authored skills (13)

General workflow:

| Skill               | Use it for                                                                                                                         |
|---------------------|------------------------------------------------------------------------------------------------------------------------------------|
| `coding-workflow`   | Any coding task: plan, confirm, implement, verify, open a PR. Also the pre-push checklist and how to find a repo's own conventions |
| `template-adoption` | Starting a new project from a house template, or aligning an existing repo with one                                                |

GitHub:

| Skill                    | Use it for                                                                           |
|--------------------------|--------------------------------------------------------------------------------------|
| `github-auth`            | Setting up GitHub access: `gh` login, or a PAT/SSH key as a last resort              |
| `github-pr-workflow`     | Issues and the PR lifecycle: file and triage issues, branch, commit, open, CI, merge |
| `github-code-review`     | Reviewing a local diff or a PR, with inline comments via `gh` or REST                |
| `github-repo-management` | Clone, create, fork; remotes and releases; adding missing community health files     |

Skills and the Hermes box:

| Skill                       | Use it for                                                                |
|-----------------------------|---------------------------------------------------------------------------|
| `agent-skills-architecture` | Organizing, deploying, installing, auditing and retiring skills           |
| `skill-deployment`          | Deploying agent skills and reconciling live edits                         |

Packages and updates:

| Skill               | Use it for                                                                                                                                                                   |
|---------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `pre-install-audit` | Before installing or updating an AUR, brew, winget, npm or PyPI package, a GitHub repo or an install script: static audit first; verdicts saved and shared (`settings.yaml`) |
| `release-review`    | What the apps we follow shipped after the installed version, against our config and per-app prompts (`release-watch.yaml`); the weekly update briefing                       |

Media:

| Skill                  | Use it for                                                                                                                            |
|------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| `html-output`          | Reports (PDF/HTML/PNG from one JSON spec), architecture diagrams with real logos (PNG) and offline HTML slide decks                   |
| `interactive-course`   | Learn or teach a topic as an offline course site: lessons, labs, quizzes, exam; lint, screenshots, slides; diagrams via `html-output` |
| `ffmpeg-video-editing` | Cut time ranges out of a video and burn timed captions into it with ffmpeg; `ffedit.py` does the maths and checks the length          |

### Third-party skills (20)

Pinned in `dot_apm/apm.yml`.

| Skill                                | Source                       | Use it for                                                                       |
|--------------------------------------|------------------------------|----------------------------------------------------------------------------------|
| `grill-me`                           | `mattpocock/skills`          | Being interviewed about a plan or design until every branch is resolved          |
| `grill-with-docs`                    | `mattpocock/skills`          | The same interview, plus building a `GLOSSARY.md` and decision records as you go |
| `grilling`                           | `mattpocock/skills`          | The reusable interview primitive the two skills above call                       |
| `domain-modeling`                    | `mattpocock/skills`          | Keeping the `GLOSSARY.md` and decision records; called by `grill-with-docs`      |
| `tdd`                                | `mattpocock/skills`          | Test-first development, one red-green-refactor slice at a time                   |
| `diagnosing-bugs`                    | `mattpocock/skills`          | A gated loop for hard bugs and performance regressions                           |
| `handoff`                            | `mattpocock/skills`          | Compacting a conversation into a document another agent can continue from        |
| `code-review`                        | `mattpocock/skills`          | Reviewing the changes since a commit, branch or tag                              |
| `differential-review`                | `trailofbits/skills`         | Security-focused review of a PR, commit or diff                                  |
| `thermo-nuclear-code-quality-review` | `cursor/plugins`             | Very strict maintainability review of a branch's changes, run on request         |
| `find-skills`                        | `vercel-labs/skills`         | Discovering and installing skills                                                |
| `home-assistant-best-practices`      | `homeassistant-ai/skills`    | Home Assistant configuration practices                                           |
| `modern-python`                      | `trailofbits/skills`         | Modern Python project tooling                                                    |
| `bash-script-validator`              | `akin-ozer/cc-devops-skills` | Validating Bash scripts                                                          |
| `github-actions-validator`           | `akin-ozer/cc-devops-skills` | Validating GitHub Actions workflows                                              |
| `makefile-validator`                 | `akin-ozer/cc-devops-skills` | Validating Makefiles                                                             |
| `skill-creator`                      | `anthropics/skills`          | Creating, improving and evaluating skills                                        |
| `webapp-testing`                     | `anthropics/skills`          | Testing local web apps with Playwright                                           |
| `supply-chain-risk-auditor`          | `trailofbits/skills`         | Auditing dependencies for supply-chain risk                                      |
| `last30days`                         | `mvanhorn/last30days-skill`  | What people said lately on Reddit, X, Hacker News, GitHub and more               |

### Repo-local skills (7)

Runbooks for working on this repo. They are not deployed.

| Skill                | Use it for                                                                      |
|----------------------|---------------------------------------------------------------------------------|
| `add-system-action`  | Adding a TUI button or action, or a new package-manager backend                 |
| `chezmoi-scripts`    | Writing and debugging chezmoi `run_` scripts, and why they sometimes don't fire |
| `docs-site`          | Adding doc pages and building, previewing or deploying the properdocs site      |
| `run-tests`          | Running and writing tests, gate gotchas; no local integration runs              |
| `ship-feature`       | Branching, conventional commits and the PR / squash-merge flow                  |
| `vm-lab`             | The local KVM/QEMU VM lab (`just vm-*`): CachyOS, Ubuntu, Windows, macOS guests |
| `fork-and-customize` | Forking and rebranding this repo for your own setup                             |

## How skills are installed

One script, `dot_apm/run_after_install-apm-skills.sh`, copies the manifest and the authored package to `~/.apm`
and runs `apm install -g`. The install scripts provide `apm` (`apm-cli`).

### Using the TUI

The **Skills** tab (Linux/macOS):

| Button                              | Equivalent                         | Notes                                                      |
|-------------------------------------|------------------------------------|------------------------------------------------------------|
| status: repo vs live                | `just skills-status`               | Read-only: repo vs Hermes copy, name clashes, `apm audit`  |
| deploy skills: repo -> live         | `just skills-repo-to-live`         | Network install; live edits are kept                       |
| force deploy (overwrite live edits) | `FORCE=1 just skills-repo-to-live` | `apm install -g --force`: also overwrites unmanaged files  |
| save live skills to repo            | `just skills-live-to-repo`         | Prompt: a Hermes skill name, or `all` for every edited one |

The **Sync dotfiles** tab deploys too: apply with the `.apm` folder selected. Without `apm` the step logs `SKIPPED`.
Applying `.claude` writes `settings.json` (theme, `syncClaudeAiSkills`) over the live file, so keep local-only keys
in the repo source.

### Live edits

- APM keeps a file edited since it deployed it. If the repo changed that file too, the whole install fails.
- **Save** reads `~/.hermes/skills` only; an edit made under `~/.claude/skills` or `~/.agents/skills` is ported by hand.
- A skill removed from the repo is removed live on the next deploy.
- `~/.apm/apm.lock.yaml` records what this machine has deployed.

### Setting up a new machine

Clone the repo, run the install script, then `just skills-repo-to-live` (or the Skills tab). APM refuses to
overwrite skill directories it did not create, so remove old copies of these names first.

## Adding skills

### Your own (authored)

1. Create `src/personal_os_setup/config/chezmoi/dot_claude/skills/<name>/SKILL.md`.
2. Deploy, then run `just skills-status`.

To keep a skill that already exists in `~/.hermes/skills/<name>`, run `just skills-live-to-repo <name>`.

### From another repo (third-party)

Add `<owner>/<repo>/<path-to-skill>#<sha> # main` to `dot_apm/apm.yml`, then deploy. Renovate proposes updates.

- **Keep names unique** across authored, third-party, repo-local and built-in skills.
- **Install only what you use.** Every installed skill adds its description to every session.

### Plugin packs (Claude Code)

A pack that needs its hooks (for example `ponytail`) is a plugin, not an APM skill. Declare its marketplace in
`extraKnownMarketplaces` and enable it in `enabledPlugins` in
`src/personal_os_setup/config/chezmoi/dot_claude/settings.json`. Claude Code fetches it on the next session after
`chezmoi apply`. Apply overwrites the live file, so a plugin enabled by hand must be added here to survive.

### For this repo only (repo-local)

Create `.claude/skills/<name>/SKILL.md`, run `just skills-link`, then `just skills-check`. Procedures that only
matter inside this repo belong here as skills, not under `docs/`: a skill loads itself at task time and a doc does
not.

## Reference

### `just` recipes

| Command                                  | Purpose                                                             |
|------------------------------------------|---------------------------------------------------------------------|
| `just skills-status`                     | Repo vs Hermes copy per authored skill, name clashes, `apm audit`   |
| `just skills-repo-to-live`               | Install all skills with `apm` (`FORCE=1` overwrites live edits)     |
| `just skills-live-to-repo [name]`        | Save edited Hermes copies (or one named skill) into the repo        |
| `just skills-link` / `just skills-check` | Create / verify the `.agents/skills` symlinks for repo-local skills |

### Deployment regression tests

`tests/skills/test_deployment.py` runs the install script and a chezmoi apply in a temp HOME with a fake `apm`.
The chezmoi cases skip if chezmoi is unavailable.

### Governance

The full rules (private skills, never vendoring third-party packs, bundled skills being read-only) are in
`AGENTS.md` under "Skills & plugins". Deeper material lives in the `agent-skills-architecture` and `skill-deployment`
skills.
