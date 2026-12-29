# Agent skills

Skills are small `SKILL.md` folders that coding agents (Claude Code, Hermes, ...) load on demand. Each skill's
short description is loaded into every session; the body is read only when the task matches. This page covers
what skills this repo provides, how they get onto a machine, and how to add or change them.

- [Skill catalog](#skill-catalog): every skill, grouped by layer
- [How skills are installed](#how-skills-are-installed): TUI and `just`
- [Adding skills](#adding-skills): your own, third-party, repo-local
- [Reference](#reference): `just` recipes and internals

## The three layers

| Layer           | What it is                                           | Source of truth                                                                     | Lands in                                | Reaches                       |
|-----------------|------------------------------------------------------|-------------------------------------------------------------------------------------|-----------------------------------------|-------------------------------|
| **Authored**    | Skills you write and keep                            | `src/personal_os_setup/config/chezmoi/dot_claude/skills/` (listed in `skills.keep`) | `~/.claude/skills` + `~/.agents/skills` | Claude Code, Codex and Hermes |
| **Third-party** | Skills from other repos, installed with `npx skills` | `third-party-skills.lock.json` (repo root)                                          | `~/.claude/skills` + `~/.agents/skills` | Claude Code, Codex and Hermes |
| **Repo-local**  | Runbooks for working on this repo only               | `.claude/skills/` (+ `.agents/skills/` symlinks)                                    | read in place                           | whoever opens this repo       |

Hermes also loads and creates skills in `personal-notes/.claude/skills`; this repo does not manage them.

Each skill exists once on disk, and the other agent sees it through a symlink. Claude Code reads
`~/.claude/skills`; Codex reads `~/.agents/skills`.

| Layer                        | Real copy                 | Link                                                      |
|------------------------------|---------------------------|-----------------------------------------------------------|
| **Authored (written by me)** | `~/.claude/skills/<name>` | `~/.agents/skills/<name>` → `~/.claude/skills/<name>`     |
| **Third-party (npx skills)** | `~/.agents/skills/<name>` | `~/.claude/skills/<name>` → `../../.agents/skills/<name>` |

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

| Skill                            | Use it for                                                                           |
|----------------------------------|--------------------------------------------------------------------------------------|
| `github-auth`                    | Setting up GitHub access: `gh` login, or a PAT/SSH key as a last resort              |
| `github-pr-workflow`             | Issues and the PR lifecycle: file and triage issues, branch, commit, open, CI, merge |
| `github-code-review`             | Reviewing a local diff or a PR, with inline comments via `gh` or REST                |
| `github-repo-management`         | Clone, create, fork; remotes and releases; adding missing community health files     |

Skills and the Hermes box:

| Skill                           | Use it for                                                                 |
|---------------------------------|----------------------------------------------------------------------------|
| `agent-skills-architecture`     | Organizing, deploying, installing, auditing and retiring skills            |
| `skill-deployment`              | Deploying the shared skills with chezmoi, and fixing "not managed" errors  |

Packages and updates:

| Skill               | Use it for                                                                                                                                                                   |
|---------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `pre-install-audit` | Before installing or updating an AUR, brew, winget, npm or PyPI package, a GitHub repo or an install script: static audit first; verdicts saved and shared (`settings.yaml`) |
| `release-review`    | What the apps we follow shipped after the installed version, against our config and per-app prompts (`release-watch.yaml`); the weekly update briefing                       |

Media:

| Skill                         | Use it for                                                                                                                                          |
|-------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------|
| `html-output`                 | Reports (PDF/HTML/PNG from one JSON spec), architecture diagrams with real logos (PNG) and offline HTML slide decks                                 |
| `interactive-course`          | Learn or teach a topic as an offline course site: lessons, labs, quizzes, exam; lint, screenshots, slides; diagrams via `html-output`               |
| `ffmpeg-video-editing`        | Cut time ranges out of a video and burn timed captions into it with ffmpeg; `ffedit.py` does the maths and checks the length                        |

### Third-party skills (19)

Installed with `npx skills`, tracked in `third-party-skills.lock.json`.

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

### Repo-local skills (7)

Runbooks for working on this repo. They are not deployed to `~/.claude/skills`.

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

### Using the TUI

Open the **Sync dotfiles** tab, expand `.claude`, and select the **whole `.claude` folder** (not single files).

| Button          | What it does                                                                                                                                                                              |
|-----------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| diff selected   | Shows what would change in `~/.claude`                                                                                                                                                    |
| apply selected  | Writes the files first, then runs scripts: links authored skills for Codex and replays third-party skills (one `npx` call per skill, both agents). The confirm dialog previews the counts |
| re-add selected | Pulls a skill you edited live back into the repo's source tree                                                                                                                            |
| clean backups   | (action button above the list) Deletes every backup the app made before changing a file (all under `~/.local/state/personal-os-setup/backups`); live files are untouched                  |

Things to know:

- **Select the folder.** The authored link script (`run_after_zz-link-authored-skills.sh`) and replay script
  (`run_after_replay-third-party-skills.sh`) only run when their own entries are selected. Selecting a
  single file applies that file and skips both scripts. Linking uses Python 3; replay also needs Node (`npx`) and `jq`.
  Optional replay logs `SKIPPED` if tooling is missing and records no successful install.
- **Settings come along.** The `.claude` folder also carries `settings.json` (theme, `syncClaudeAiSkills`); applying it
  overwrites the live file, so keep any local-only key (such as `model`) in the repo source first.
- **It never deletes.** A skill removed from the repo stays in `~/.claude/skills` until you delete it by hand.
- **Each apply leaves backups, never next to the live file.** Before overwriting, it copies the files that will change
  to
  `~/.local/state/personal-os-setup/backups/<timestamp>/<path under ~>`, so `just skills-status` never sees them. Every
  action that backs up a file first (including the Windows Terminal settings edits) uses the same place. Use **clean
  backups** to remove them.
- **It does not check for drift.** Apply overwrites a live skill that was edited and not yet pulled back with
  re-add. Run `just skills-status` first if an agent may have edited a live skill.
- **Re-add only handles files already tracked.** For a brand-new live-only skill, use
  `just skills-personal-live-to-repo`.

### The Skills tab

For skills only, the **Skills** tab (Linux/macOS) does what the `just skills-*` targets do, without the dotfile tree:

| Button                              | Equivalent                                    | Notes                                                                                 |
|-------------------------------------|-----------------------------------------------|---------------------------------------------------------------------------------------|
| status: repo vs live                | `just skills-status`                          | Read-only: in sync / repo newer / not deployed / live newer, Codex links, third-party |
| deploy skills: repo -> live         | `just skills-personal-repo-to-live`           | Refuses while a live skill is newer than the repo's                                   |
| force deploy (overwrite live edits) | `FORCE=1 just skills-personal-repo-to-live`   | Confirm first                                                                         |
| save live skills to repo            | `just skills-personal-live-to-repo`           | Prompt: a name, or `all` for every unlisted non-third-party skill                     |
| third-party: install / repair (npx) | `just skills-thirdparty-repo-to-live`         | Network install; lock drift ends as a warning                                         |
| third-party: force reinstall all    | `FORCE=1 just skills-thirdparty-repo-to-live` | Overwrites hand edits                                                                 |
| third-party: save live lock to repo | `just skills-thirdparty-live-to-repo`         | Review upstream first: changes the pinned versions                                    |

### Setting up a new machine

Clone the repo, then apply `.claude` from the TUI. The third-party lock is replayed for you. Without the TUI:
`just skills-personal-repo-to-live` (authored skills) and `just skills-thirdparty-repo-to-live` (third-party skills).

## Adding skills

### Your own (authored)

1. Create `src/personal_os_setup/config/chezmoi/dot_claude/skills/<name>/SKILL.md`.
2. Add `<name>` to `skills.keep`.
3. Deploy from the TUI or with `just skills-personal-repo-to-live`, then run `just skills-status` to confirm every skill
   reports `OK`.

To keep a skill that already exists live (for example one an agent created), run
`just skills-personal-live-to-repo <name>`.

### From another repo (third-party)

```bash
npx skills add <owner>/<repo> -s <skill> -a claude-code -a codex -g -y
just skills-thirdparty-live-to-repo     # copy the live lock into third-party-skills.lock.json
```

Then run `just skills-thirdparty-repo-to-live` to verify both agents.
Commit the updated lock after review. Rules:

- **Use `-a claude-code -a codex`.** Hermes already reads the Claude directory, so adding
  `-a hermes-agent` makes names ambiguous. Never use `-a '*'`.
- **Use npx, not a Claude plugin, for plain skills.** One install channel per pack per agent; a plugin and npx copy
  of the same pack would show every skill twice. A Claude plugin reaches Claude only, while
  npx targets Claude Code and Codex, with Hermes reading the Claude copy. Replay restores these
  installations from the lock on a new machine.
- **Keep names unique.** A third-party name must not match an authored, repo-local or built-in skill. npx cannot
  rename a skill on install.
- **Install only what you use.** Every installed skill adds its description to every session.
- **Updates are manual.** Replays fetch the latest upstream version, not a pinned one. `just skills-status`
  reports `DRIFT` when the live lock differs from the committed lock.

### Plugin packs (Claude Code)

A pack that needs its hooks (for example `ponytail`) is a plugin, not an npx skill. Declare its marketplace in
`extraKnownMarketplaces` and enable it in `enabledPlugins` in
`src/personal_os_setup/config/chezmoi/dot_claude/settings.json`. Claude Code fetches it on the next session after
`chezmoi apply`. Apply overwrites the live file, so a plugin enabled by hand must be added here to survive.

### For this repo only (repo-local)

Create `.claude/skills/<name>/SKILL.md`, run `just skills-link`, then `just skills-check`. Procedures that only
matter inside this repo belong here as skills, not under `docs/`: a skill loads itself at task time and a doc does
not.

## Reference

### `just` recipes

| Command                                  | Purpose                                                                                                                                                                                                                              |
|------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `just skills-status`                     | One read-only report: repo vs live copy per skill (`OK` / `DIFFERS` / `MISSING`), Codex links, names present in both `~/.claude/skills` and `~/.hermes/skills`, repo skills missing from `skills.keep`, third-party lock and content |
| `just skills-personal-repo-to-live`      | Copy the personal (authored/modified) skills repo → `~/.claude/skills` and link them into `~/.agents/skills`; refuses drift or link conflicts (`FORCE=1` overrides)                                                                  |
| `just skills-personal-live-to-repo`      | Save live personal skills into the repo and add them to `skills.keep`: `<name>` for one, `--all` for every live skill not yet listed (third-party names are skipped)                                                                 |
| `just skills-thirdparty-live-to-repo`    | Copy the live `npx skills` lock into the repo as `third-party-skills.lock.json`                                                                                                                                                      |
| `just skills-thirdparty-repo-to-live`    | Install and verify third-party skills for Claude Code and Codex (`AGENTS=codex` selects only Codex); no-op when unchanged, refuses hand-edited installs (`FORCE=1` reinstalls anyway)                                                |
| `just skills-all-repo-to-live`           | Both classes outward, in one shot: personal tree + Codex links + third-party replay, then `skills-check` and `skills-status`. Keeps going after a failed step and exits non-zero at the end                                          |
| `just skills-all-live-to-repo`           | Both classes inward, in one shot: every unlisted live skill into the repo (`--all`) + the npx lock when one exists, then `skills-status`                                                                                             |
| `just skills-link` / `just skills-check` | Create / verify the `.agents/skills` symlinks for repo-local skills                                                                                                                                                                  |

> Recipe names carry the skill class: `personal-*` = the authored/modified tree in this repo, `thirdparty-*` = the
> `npx skills` lock. Each class has both directions (`-repo-to-live`, `-live-to-repo`).

### What `skills-thirdparty-repo-to-live` does

The replay installs each locked skill with ONE `npx skills add … -a claude-code -a codex` call. Naming both agents in a
single call is what makes npx keep one canonical copy in `~/.agents/skills` (read by Codex) and link
`~/.claude/skills/<name>` (read by Claude Code and Hermes) to it; a call naming one agent writes an independent copy and
replaces an existing link. This setup targets Linux and macOS.
Use `AGENTS=codex` or `AGENTS="claude-code codex"` to select the agents explicitly. Hermes is never a
separate target. Python 3 and Node (`npx`) are required; explicit `just` replay fails when a tool
is missing. A packaged chezmoi source without the repository lock still links authored skills,
and optional third-party replay reports `SKIPPED`; set `LOCK` to a reviewed lock to enable replay.
Windows Git Bash follows the same path and reports failures instead of silently succeeding.

The replay is idempotent. It installs only the skills that are missing, broken (dangling link, no valid
`SKILL.md`), unlinked (an independent copy where the Claude link should be, which it turns back into a link) or
whose live-lock entry differs from the committed one; `FORCE=1` reinstalls everything.
After each install it checks the result, because `npx` exits 0 even when it cancels. Verification (`just skills-status`)
checks the lock identities, that each agent has a usable `SKILL.md` and, when both agents
are selected, that the Claude entry links to the Codex-side copy (`UNLINKED` otherwise). With `AGENTS=codex` or
`AGENTS=claude-code` only that agent is installed and no link is expected.

Hand edits are detected without any extra state file: the npx lock records when each skill was installed
(`updatedAt`), so installed files that are newer than that are reported as `DIFFERS`, with both dates.
`just skills-thirdparty-repo-to-live` refuses to run over such edits unless `FORCE=1` is given, like the
personal gate. `FORCE=1` applies to both classes, including `skills-all-repo-to-live`.

Optional chezmoi replay reports `SKIPPED` when tooling is unavailable; this is not installation success.
The `just` recipe treats missing tooling as an error.

Replay fetches current upstream versions. If an upstream folder ID changed, verification fails:
review the update, run `just skills-thirdparty-live-to-repo`, then replay again.
The committed lock remains an inventory and drift reference, not an immutable source pin.

### Where the `npx skills` lock lives

The CLI keeps its own live lock outside the repo: `$XDG_STATE_HOME/skills/.skill-lock.json`
(`~/.local/state/skills/` by default). The repo never shares that file with chezmoi, so a sync can't overwrite the CLI's live lock with a stale one.

### Deployment regression tests

`just test-local` includes `tests/skills/`: isolated `just` and chezmoi applies with a fixture `npx`,
plus the unit checks for links, manifests, conflicts and edit detection. These never install
real skills or packages. The chezmoi case skips if chezmoi is unavailable.

### Governance

The full rules (private skills, never vendoring third-party packs, bundled skills being read-only) are in
`AGENTS.md` under "Skills & plugins". Deeper material lives in the `agent-skills-architecture` and `skill-deployment`
skills.
