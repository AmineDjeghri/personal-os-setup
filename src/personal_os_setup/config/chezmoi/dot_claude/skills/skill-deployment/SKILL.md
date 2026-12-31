---
name: skill-deployment
description: Use when deploying agent skills or reconciling live edits.
metadata:
  hermes:
    origin: repo:personal-os-setup
---

# Skill deployment with APM

APM (`apm-cli`) installs all global skills — authored (`src/personal_os_setup/config/chezmoi/dot_claude/skills/`) and
third-party (SHA-pinned in `dot_apm/apm.yml`, bumped by Renovate) — as real copies into `~/.claude/skills`,
`~/.agents/skills` (Codex) and `$HERMES_HOME/skills`. One script, `dot_apm/run_after_install-apm-skills.sh`, does it:

```bash
cd <repo> && just skills-repo-to-live          # or the TUI Skills tab; network
cd ~ && chezmoi apply -v --source <repo> .apm  # same script, via chezmoi
```

Without `apm` a chezmoi apply logs `SKIPPED`; the just recipe fails.

> Scope: repo-specific skills are NOT deployed here — they live in `.claude/skills/` + `.agents/skills/` (`just skills-link` / `just skills-check`; see `agent-skills-architecture` → "Repo-local skills").

Repo-scoped skills (`<repo>/.hermes/skills` + `.agents/skills`) load *only* when the session's
working dir resolves to the repo's git root **and** that root is in `skills.trusted_project_dirs`.
A session rooted at HOME (global `terminal.cwd`) resolves no repo, so nothing loads. Never park repo skills in `external_dirs`
(N repos × M skills doesn't scale): promote a repo's skills to the global tree if they must be
always-on, otherwise they're read on demand.

Loading internals: `agent-skills-architecture` → "What actually loads".

Rules for chezmoi: `--source` = repo **ROOT** (git-backed, `.chezmoiroot` points at the nested dir — never the nested dir); run from **HOME** (targets resolve against CWD).

⚠️ The nested `config/chezmoi` dir must **never** contain its own `.chezmoiroot`: the app
(`src/personal_os_setup/tasks/system/chezmoi.py`) passes that dir directly as `--source`, so a
nested `.chezmoiroot` would double-redirect and break the app's deploy path.

Redeploy after `git pull`. On the container apply only `.apm`: the package source also holds desktop config.

Pin authored names the Curator manages, per machine: `hermes curator pin <skill>` (`unpin`/`status`/`run`/`pause`/`list-unmanaged` also exist).

Then make running sessions see the edit **without `/new`**: `hermes sessions refresh-prompts` (all continuing
sessions) or `--session <id> --json` for one. Each refreshed session pays one prompt-cache miss; history and
session ids are kept.

⚠️ **A `hermes curator lock`ed skill cannot be deployed by the agent.** Lock refuses `skill_manage`,
`write_file`, `patch` *and* terminal writes, and `hermes curator unlock` is also refused to the agent ("Only the user
can unlock a skill"). Ask the user to run the unlock, then deploy.

Prefer `lock` over `pin` when the goal is "the agent must not rewrite this skill": pin is curator-only,
lock is enforced against every writer including a deploy run from a session.

## Live edits and drift

- The repo is the truth. `just skills-status` compares it with the **Hermes** copies (`OK` / `NOT DEPLOYED` /
  `REPO NEWER` / `LIVE NEWER`), reports name clashes and runs `apm audit`.
- APM keeps a file edited since it deployed it; if the repo changed that file too, the whole install fails.
  `FORCE=1 just skills-repo-to-live` overwrites live edits and unmanaged files — only after porting them.
- `just skills-live-to-repo [name]` saves from `$HERMES_HOME/skills` only; port edits made under `~/.claude/skills`
  or `~/.agents/skills` by hand.
- A skill removed from the repo is removed live on the next deploy.
- APM refuses to overwrite a skill directory it did not create: remove the old copy first.

Decision tree: `references/deploy-drift-and-reconciliation.md`.

## Bundled (addon-shipped) skills are read-only

Never edit a bundled skill (a modified copy is skipped by the sync forever). Local additions go in a skill we own; the
`hermes skills diff/reset/repair-official` workflow and its two traps (backup dir inside the scanned tree, interactive
prompt) are in `hermes-instance-audit` → `references/skills-loading-and-sync.md` § 6 "Bundled skills are read-only".
