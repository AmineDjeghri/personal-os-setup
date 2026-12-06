# User-level agent rules

Canonical rules for every AI agent on this machine and in every repo (Claude Code, Codex, Hermes).
Deployed from the chezmoi source to `~/.claude/CLAUDE.md`; `~/.codex/AGENTS.md` links to it, the same way
the authored skills live in the Claude tree and are linked for Codex. A repo's own `AGENTS.md` adds to this
file and wins on conflict.

## Writing code, docs, configs and skills

- Describe the current state only. No dates, no "removed in #N", no "was migrated", no
  "obsolete", "legacy" or "deprecated" notes. History lives in git and the changelog.
- No narration of what you did in files ("spike", "TODO from the session", "as of today").
- Fix a wrong statement in place instead of appending a correction below it.

## Approval

- Never run `git commit` or `git push` without the user's explicit yes for that exact action. A plan,
  a task description or an earlier yes is not permission. Never add a `Co-Authored-By` trailer.
- Ask before any system-mutating or outward-facing action: installs, deletions, service restarts,
  pushes, publishing, writes to a live service. Look at the target before deleting or overwriting.
- A denied or timed-out prompt means stop, not retry in another way.

## Where changes go

- "Set/disable X in my config" means edit the source in the repo (chezmoi source, dotfiles repo),
  never the live file in `~`.
- Public repos hold no private content: no personal details, hostnames, keys or notes. Private
  skills, state and databases stay out of git and out of public repos.
- State and databases live outside the vault and repos; only text config, scripts and docs go in git.

## Working method

- Check the available skills before starting and load every one that matches the task.
- Load `coding-workflow` before any coding work and always before committing, pushing or opening a PR.
  It holds the pre-push checklist and how to find a repo's own conventions; the repo's rules win.
- Python projects: `uv` for environments and scripts, `ruff` for lint and format (skill `modern-python`).
- Verify a result before reporting it: a command that errored or never ran is not a pass.
- Prefer read-only inspection first; report outcomes as they are, including failures.
